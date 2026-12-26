"""离线测试面板预览与执行的绑定。不启动 HTTP 服务或 main.py。"""
import io
import json
import shutil
from pathlib import Path
from unittest.mock import Mock

import pytest

import web


@pytest.fixture
def panel(tmp_path, monkeypatch):
    campus = tmp_path / "tasks_fch"
    campus.mkdir()
    shutil.copyfile(Path(web.BASE_DIR) / "tasks_fch/tasklist_0.json", campus / "a.json")
    (campus / "b.json").write_text('{"pointsList":[{"point":"1,2"}]}', encoding="utf-8")
    monkeypatch.setattr(web, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(web, "SEND_DIR", str(tmp_path / "plans"))
    monkeypatch.setattr(web, "PLANS", {})
    monkeypatch.setattr(web, "run_main", Mock(return_value={"ok": True}))
    yield tmp_path
    for _, _, snapshot in web.PLANS.values():
        snapshot.cleanup()


def request(path, body=None):
    handler = object.__new__(web.H)
    handler.path = path
    handler._json = Mock()
    if body is None:
        handler.do_GET()
    else:
        raw = json.dumps(body).encode()
        handler.headers = {"Content-Length": str(len(raw))}
        handler.rfile = io.BytesIO(raw)
        handler.do_POST()
    return handler._json.call_args[0][0]


def test_two_tabs_and_failed_refresh(panel):
    first = request("/api/routes?task=a.json")["command"]
    second = request("/api/routes?task=b.json")["command"]
    assert first["plan_id"] != second["plan_id"]
    assert "error" in request("/api/routes?campus=missing")
    assert (panel / first["argv"][-1] / "a.json").read_bytes() == (
        panel / "tasks_fch/a.json").read_bytes()
    assert (panel / second["argv"][-1] / "b.json").is_file()
    for cmd in (first, second):
        result = request("/api/run", {"plan_id": cmd["plan_id"], "argv": ["--ignored"]})
        assert result["ok"]
        assert web.run_main.call_args[0][0] == cmd["argv"] + cmd["dry"]


@pytest.mark.parametrize("body", [{}, {"plan_id": "unknown"}, {"plan_id": []}, ["bad"]])
def test_invalid_plan_never_falls_back_to_latest(panel, body):
    request("/api/routes?task=b.json")
    assert "error" in request("/api/run", body)
    web.run_main.assert_not_called()


def test_non_boolean_flag_cannot_disable_dry_run(panel):
    cmd = request("/api/routes?task=b.json")["command"]
    request("/api/run", {"plan_id": cmd["plan_id"], "dry_run": 0})
    assert web.run_main.call_args[0][0] == cmd["argv"] + cmd["dry"]


def test_deform_snapshot_survives_source_changes(panel):
    url = "/api/routes?scheme=deform&src=tasks_fch/a.json"
    first = request(url + "&seed=31337")
    other = request(url + "&seed=31338")
    cmd = first["command"]
    assert cmd["argv"] != other["command"]["argv"]
    (panel / "tasks_fch/a.json").unlink()
    task = web.yun_route.generate(str(panel / cmd["argv"][-1]))
    assert [[float(v) for v in r["point"].split(",")]
            for r in task["data"]["pointsList"]] == first["send"]
    assert (panel / cmd["dry"][-1]).is_file()


def test_eviction_does_not_remove_running_snapshot(panel, monkeypatch):
    monkeypatch.setattr(web, "PLAN_LIMIT", 1)
    first = request("/api/routes?task=b.json")["command"]
    request("/api/run", {"plan_id": first["plan_id"], "dry_run": False})
    argv, snapshot = web.run_main.call_args[0]
    assert argv == first["argv"]
    request("/api/routes?task=a.json")
    assert "error" in request("/api/run", {"plan_id": first["plan_id"]})
    assert (Path(snapshot.name) / "task_pick/b.json").is_file()
    web.run_main.assert_called_once()
    snapshot.cleanup()
