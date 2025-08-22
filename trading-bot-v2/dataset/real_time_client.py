"""
Twelve Data WebSocket client (initial implementation).
- Implements MarketDataProvider with continuous tick/minute streaming
- Auto-reconnect with backoff
- UTC-normalized timestamps

Notes:
- WebSocket message schema may vary by Twelve Data plan; parser is defensive.
- Configure WS URL via TWELVE_DATA_WS_URL (optional). Otherwise uses a default quotes endpoint.
- Requires TWELVE_DATA_API_KEY env var for auth.
- Falls back to lightweight REST polling if WS connection fails (for development only).
"""
from __future__ import annotations
from typing import Iterable, Dict, Any, List, Optional
from datetime import datetime, timezone
import os
import json
import time
import threading
import queue


class RealTimeClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self._symbols: List[str] = []
        self._ws_url: Optional[str] = os.getenv("TWELVE_DATA_WS_URL")
        # Default public quotes endpoint (adjust as needed per plan/docs)
        if not self._ws_url:
            # Common Twelve Data WS pattern; may differ by plan. Can be overridden via env.
            self._ws_url = "wss://ws.twelvedata.com/v1/quotes/price"
        # Health tracking
        self._last_message_ts: Optional[datetime] = None
        self._reconnects: int = 0

        # Optional minimal backfill (minutes) using REST before live stream
        try:
            backfill_env = os.getenv("TWELVE_DATA_BACKFILL_MINUTES", "0")
            self._backfill_minutes = int(backfill_env) if backfill_env is not None else 0
        except Exception:
            self._backfill_minutes = 0


    def subscribe(self, symbols: Iterable[str]) -> None:
        self._symbols = list(symbols)

    def _start_ws_thread(self, out_q: "queue.Queue[Dict[str, Any]]") -> threading.Thread:
        def runner():
            import asyncio
            try:
                import websockets  # type: ignore
            except Exception as e:
                # If websockets missing or import fails, signal fallback
                out_q.put({"_event": "ws_init_failed", "error": str(e)})
                return

            async def connect_and_stream():
                backoff = 1.0
                max_backoff = 60.0
                # Append apikey as query param if not present
                url = self._ws_url or ""
                if self.api_key and "apikey=" not in url:
                    sep = "&" if "?" in url else "?"
                    url = f"{url}{sep}apikey={self.api_key}"

                while True:
                    try:
                        async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
                            # Attempt a couple of subscription formats to be robust
                            subs = [
                                {"action": "subscribe", "params": {"symbols": ",".join(self._symbols)}},
                                {"type": "subscribe", "symbols": self._symbols},
                            ]
                            for m in subs:
                                try:
                                    await ws.send(json.dumps(m))
                                except Exception:
                                    pass

                            backoff = 1.0  # reset after successful connect
                            while True:
                                raw = await ws.recv()
                                try:
                                    data = json.loads(raw)
                                except Exception:
                                    # Skip non-JSON frames
                                    continue

                                # Detect errors or heartbeats
                                if isinstance(data, dict) and data.get("event") in {"heartbeat", "ping"}:
                                    continue

                                ev = self._parse_message_to_event(data)
                                if ev is not None:
                                    # Update health
                                    self._last_message_ts = ev.get("ts")
                                    out_q.put(ev)
                    except Exception as e:
                        self._reconnects += 1
                        out_q.put({"_event": "ws_error", "error": str(e), "reconnects": self._reconnects})
                        time.sleep(backoff)
                        backoff = min(max_backoff, backoff * 2)
                        continue

            asyncio.run(connect_and_stream())

        t = threading.Thread(target=runner, name="TD_WS_Thread", daemon=True)
        t.start()
        return t

    def _parse_message_to_event(self, data: Any) -> Optional[Dict[str, Any]]:
        """Map various Twelve Data WS message shapes into our event schema.
        Expected output:
        {"symbol": str, "price": float, "volume": float, "ts": datetime(UTC)}
        """
        try:
            if isinstance(data, dict):
                symbol = data.get("symbol") or data.get("s")
                price = data.get("price") or data.get("close") or data.get("p") or data.get("last")
                volume = data.get("volume") or data.get("v") or 0.0
                ts_val = data.get("timestamp") or data.get("t") or data.get("datetime")
            elif isinstance(data, list) and data and isinstance(data[0], dict):
                d0 = data[0]
                symbol = d0.get("symbol") or d0.get("s")
                price = d0.get("price") or d0.get("close") or d0.get("p") or d0.get("last")
                volume = d0.get("volume") or d0.get("v") or 0.0
                ts_val = d0.get("timestamp") or d0.get("t") or d0.get("datetime")
            else:
                return None

            if symbol is None or price is None:
                return None

            # Parse timestamp
            ts: datetime
            if isinstance(ts_val, (int, float)):
                # assume seconds
                ts = datetime.fromtimestamp(float(ts_val), tz=timezone.utc)
            elif isinstance(ts_val, str):
                try:
                    ts = datetime.fromisoformat(ts_val)
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    else:
                        ts = ts.astimezone(timezone.utc)
                except Exception:
                    # Fallback to now if unknown format
                    ts = datetime.now(timezone.utc)
            else:
                ts = datetime.now(timezone.utc)

            return {
                "symbol": str(symbol).replace("/", ""),  # normalize like BTCUSD
                "price": float(price),
                "volume": float(volume) if volume is not None else 0.0,
                "ts": ts,
            }
        except Exception:
            return None

    def _rest_poll_stream(self) -> Iterable[Dict[str, Any]]:
        """Fallback: poll Twelve Data REST time_series (1min) for latest price.
        This is only for development to verify end-to-end wiring if WS is unavailable.
        """
        try:
            from twelvedata import TDClient  # type: ignore
        except Exception:
            return
        if not self.api_key:
            return
        td = TDClient(apikey=self.api_key)
        symbol = self._symbols[0] if self._symbols else "BTC/USD"
        seen_ts: Optional[str] = None
        while True:
            try:
                df = td.time_series(symbol=symbol, interval="1min", outputsize=2).as_pandas()
                if df is None or len(df) == 0:
                    time.sleep(2)
                    continue
                # Pandas index might be datetime; ensure latest row
                last = df.iloc[-1]
                ts = getattr(last, "name", None)
                ts_iso = ts.isoformat() if hasattr(ts, "isoformat") else None
                if ts_iso == seen_ts:
                    time.sleep(2)
                    continue
                seen_ts = ts_iso
                price = float(last["close"]) if "close" in last else float(last.get("price", last.get("close", 0.0)))
                yield {
                    "symbol": symbol.replace("/", ""),  # normalize like BTCUSD
                    "price": price,
                    "volume": 0.0,
                    "ts": ts if isinstance(ts, datetime) else datetime.now(timezone.utc),
                }
                time.sleep(2)
            except Exception:
                time.sleep(5)
                continue

    def _rest_backfill(self) -> Iterable[Dict[str, Any]]:
        """Yield a short backfill of 1min bars before starting WS.
        Controlled by TWELVE_DATA_BACKFILL_MINUTES. 0 disables backfill.
        """
        if self._backfill_minutes is None or self._backfill_minutes <= 0:
            return

        try:
            from twelvedata import TDClient  # type: ignore
        except Exception:
            return

        if not self.api_key or not self._symbols:
            return

        td = TDClient(apikey=self.api_key)
        symbol = self._symbols[0]
        outputsize = max(1, min(1000, self._backfill_minutes))

        try:
            df = td.time_series(symbol=symbol, interval="1min", outputsize=outputsize).as_pandas()
            if df is None or len(df) == 0:
                return
            # Ensure chronological order
            for idx, row in df.sort_index().iterrows():
                ts = idx if isinstance(idx, datetime) else datetime.now(timezone.utc)
                price = float(row.get("close", row.get("price", 0.0)))
                yield {
                    "symbol": symbol.replace("/", ""),
                    "price": price,
                    "volume": float(row.get("volume", 0.0)),
                    "ts": ts if isinstance(ts, datetime) else datetime.now(timezone.utc),
                }
        except Exception:
            return
        except Exception:
            return

    def stream(self):  # -> Iterable[Dict[str, Any]]
        """Blocking event generator producing market data events.
        Tries WebSocket first; falls back to REST polling if WS unavailable.
        """
        q: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=1000)
        t = self._start_ws_thread(q)
        # Check quickly if WS init failed and fall back
        try:
            first = q.get(timeout=5)
            if first.get("_event") in {"ws_init_failed", "ws_error"}:
                # Fallback to REST polling
                yield from self._rest_poll_stream()
                return
            else:
                # Put it back for processing in normal loop
                q.put(first)
        except Exception:
            # No message yet; still proceed with WS loop
            pass

        # Optional short backfill before live stream
        for ev in self._rest_backfill() or []:
            yield ev

        while True:
            item = q.get()
            # Surface WS errors to logs by yielding a no-op; orchestrator will ignore unknown keys
            if item.get("_event") in {"ws_error"}:
                # continue to next item
                continue
            if all(k in item for k in ("symbol", "price", "ts")):
                yield item

    # Health accessors for utils.health.checks
    def last_message_ts(self) -> Optional[datetime]:
        return self._last_message_ts

    def reconnect_count(self) -> int:
        return self._reconnects

