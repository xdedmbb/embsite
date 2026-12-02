"""契约层测试：响应外壳、退出码、CLI 行为。"""

from __future__ import annotations

import json

import pytest

from embsite import __version__, selftest
from embsite.cli import main
from embsite.contract.errors import EmbsiteError, envelope
from embsite.contract.exits import Exit


def test_envelope_shape_is_stable() -> None:
    """R-22：成功/失败/dry-run 的外壳字段必须一致，消费者只写一套解析。"""
    ok = envelope("flash", ok=True, result={"written": 1})
    bad = envelope("flash", ok=False, error=EmbsiteError("X", "boom"))
    dry = envelope("data.write", ok=True, dry_run=True, result={"plan": "..."})
    for env in (ok, bad, dry):
        assert set(env) - {"dry_run"} == {"ok", "command", "run_id", "result", "error", "trace"}
        assert env["trace"]["run_id"] == env["run_id"]
    assert dry["dry_run"] is True


def test_exit_codes_are_unique_and_sorted() -> None:
    values = [int(e) for e in Exit]
    assert values == sorted(values)
    assert len(values) == len(set(values))


def test_selftest_passes() -> None:
    assert selftest.run()["ok"] is True


def test_cli_selftest_exit_zero(capsys) -> None:
    assert main(["selftest"]) == int(Exit.OK)
    assert "项通过" in capsys.readouterr().out


def test_cli_selftest_json_is_single_line_utf8(capsys) -> None:
    assert main(["selftest", "--json"]) == int(Exit.OK)
    out = capsys.readouterr().out
    assert out.count("\n") == 1
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["command"] == "selftest"


def test_cli_validate_bad_tmp_json(tmp_path, capsys) -> None:
    """评审 W1 验收：validate 失败 -> 退出码 35。"""
    case = dict(selftest.CASES[0][2])
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(case), encoding="utf-8")
    assert main(["site", "validate", str(p)]) == int(Exit.TOPO_UNREACHABLE)
    assert "TOPO_" in capsys.readouterr().out


def test_cli_validate_good_json(tmp_path) -> None:
    p = tmp_path / "ok.json"
    p.write_text(json.dumps(selftest.GOOD_SITE), encoding="utf-8")
    assert main(["site", "validate", str(p), "--json"]) == int(Exit.OK)


def test_cli_topo_path(tmp_path, capsys) -> None:
    p = tmp_path / "ok.json"
    p.write_text(json.dumps(selftest.GOOD_SITE), encoding="utf-8")
    assert main(["topo", "path", "--site", str(p), "--to", "mcu", "--service", "flash"]) == int(Exit.OK)
    out = capsys.readouterr().out
    assert "host" in out and "mcu" in out


def test_cli_topo_path_unreachable_service(tmp_path) -> None:
    p = tmp_path / "ok.json"
    p.write_text(json.dumps(selftest.GOOD_SITE), encoding="utf-8")
    # rtt 不在任何 link 的 services 里
    assert main(["topo", "path", "--site", str(p), "--to", "mcu", "--service", "rtt"]) == int(
        Exit.TOPO_UNREACHABLE
    )


def test_cli_doctor_runs(capsys) -> None:
    main(["doctor", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["result"]["embsite"] == __version__
