"""
Health checks for data feed, DB, disk, and last processed bar freshness.
"""
from __future__ import annotations
from typing import Callable, Dict
import shutil

def disk_space_ok(path: str = ".", min_free_gb: float = 1.0) -> bool:
    usage = shutil.disk_usage(path)
    return (usage.free / (1024**3)) >= min_free_gb

# Stubs for DB and feed checks; implement later

def db_writable(check_fn: Callable[[], bool]) -> bool:
    return bool(check_fn())

def feed_alive(check_fn: Callable[[], bool]) -> bool:
    return bool(check_fn())

