import time

import pytest

from app.platform import mumu


def test_instance_state_uses_android_and_adb(monkeypatch):
    monkeypatch.setattr(
        mumu, "instances", lambda *a, **k: {"0": {"index": 0, "is_android_started": True}}
    )
    monkeypatch.setattr(mumu, "adb_open", lambda *a, **k: False)
    assert mumu.instance_state("mgr", 0, 16384) == "android_started"

    monkeypatch.setattr(mumu, "adb_open", lambda *a, **k: True)
    assert mumu.instance_state("mgr", 0, 16384) == "ready"


def test_instance_state_starting(monkeypatch):
    monkeypatch.setattr(
        mumu,
        "instances",
        lambda *a, **k: {"0": {"index": 0, "is_android_started": False, "is_process_started": True}},
    )
    assert mumu.instance_state("mgr", 0, 16384) == "starting"


def test_wait_ready_returns_when_ready(monkeypatch):
    states = ["starting", "starting", "ready"]
    monkeypatch.setattr(mumu, "instance_state", lambda *a, **k: states.pop(0))
    ok, why = mumu.wait_ready("mgr", adb_port=16384, timeout=2.0, tick=0.01)
    assert ok is True
    assert why == ""


def test_wait_ready_timeout_explains_stage(monkeypatch):
    monkeypatch.setattr(mumu, "instance_state", lambda *a, **k: "android_started")
    ok, why = mumu.wait_ready("mgr", adb_port=16384, timeout=0.05, tick=0.01)
    assert ok is False
    assert "adb" in why and "16384" in why


def test_wait_ready_stops_on_request(monkeypatch):
    monkeypatch.setattr(mumu, "instance_state", lambda *a, **k: "starting")
    ok, why = mumu.wait_ready(
        "mgr", adb_port=16384, timeout=5.0, tick=0.01, should_stop=lambda: True
    )
    assert ok is False
    assert why == "用户停止"
