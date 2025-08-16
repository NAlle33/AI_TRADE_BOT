from __future__ import annotations
from datetime import timezone
from utils.time_provider import SystemTimeProvider
from utils.health.checks import disk_space_ok


def test_system_time_provider_is_utc():
    now = SystemTimeProvider().now()
    assert now.tzinfo is not None and now.tzinfo == timezone.utc


def test_disk_space_ok(tmp_path):
    # Should not crash and should return a bool
    assert isinstance(disk_space_ok(str(tmp_path)), bool)

