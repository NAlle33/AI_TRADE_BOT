"""
JSON logging with correlation IDs for traceability.
"""
from __future__ import annotations
import json
import logging
from typing import Any, Dict

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "extra") and isinstance(record.extra, dict):
            data.update(record.extra)
        # Make JSON robust to datetimes and tuples
        return json.dumps(data, default=self._default)

    @staticmethod
    def _default(o):
        try:
            import datetime as _dt
            if isinstance(o, (_dt.datetime, _dt.date, _dt.time)):
                return o.isoformat()
        except Exception:
            pass
        # Fallback to string
        return str(o)

_def_handler = None

def get_logger(name: str = "trade") -> logging.Logger:
    global _def_handler
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        _def_handler = handler
    return logger

