"""CLI 退出状态和自动模式的非交互约束。"""
import configparser
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

import main
from conftest import FIXTURES


@pytest.fixture
def cli(monkeypatch):
    args = ["main.py", "-a", "-f", str(Path(FIXTURES) / "test_config.ini")]
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr("builtins.input", lambda *a: pytest.fail("unexpected input"))
    runner = Mock()
    monkeypatch.setattr(main, "Yun_For_New", runner)
    return runner


@pytest.mark.parametrize("error", [
    main.RunNotPermittedError("denied"),
    main.FaceRunStopError("stopped"),
    main.FaceRequiredError("required"),
    main.BusinessException(403, "denied"),
    main.HttpStatusException(503, "https://example.invalid"),
    main.DecodeException("invalid response"),
    OSError("missing file"),
])
def test_failure_stops_without_prompt(cli, error):
    cli.return_value.start.side_effect = error
    assert main.main() == 1
    cli.return_value.start.assert_called_once()
    cli.return_value.finish_by_points_map.assert_not_called()


def test_success(cli):
    assert main.main() == 0
    cli.return_value.finish_by_points_map.assert_called_once_with()


def test_missing_token_stops_before_construction(cli, tmp_path, monkeypatch):
    cfg = configparser.ConfigParser()
    cfg.read(sys.argv[-1], encoding="utf-8")
    cfg.set("User", "token", "")
    path = tmp_path / "empty.ini"
    with path.open("w", encoding="utf-8") as stream:
        cfg.write(stream)
    sys.argv[-1] = str(path)
    monkeypatch.setattr(main.Login, "main", lambda *a, **kw: pytest.fail("unexpected login"))
    assert main.main() == 1
    cli.assert_not_called()


def test_dry_run_skips_token_check(cli, monkeypatch):
    sys.argv.append("--dry-run")
    monkeypatch.setattr(main, "set_args", lambda path: setattr(main, "my_token", ""))
    dry = Mock()
    monkeypatch.setattr(main, "run_dry", dry)
    assert main.main() == 0
    dry.assert_called_once()
    cli.assert_not_called()
