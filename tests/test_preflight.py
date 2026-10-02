"""preflight 三路：正常 / 缺文件 / 断网。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import preflight
from lib import ephemeris as em


@pytest.fixture()
def empty_ephe(tmp_path, monkeypatch):
    """把星历目录指到一个空目录：模拟「星历缺失」。"""
    d = tmp_path / "ephe"
    d.mkdir()
    monkeypatch.setattr(em, "ephe_dir", lambda: d)
    monkeypatch.setattr(em, "_state",
                        {"ephe_checked": False, "ephe_ok": False,
                         "ephe_msg": ""})
    return d


def test_normal_check_passes():
    rep = preflight.check()
    assert rep["ok"], [s for s in rep["steps"] if not s["ok"]]
    names = [s["step"] for s in rep["steps"]]
    assert names == ["解释器", "依赖", "星历文件", "星历功能", "冒烟"]


def test_missing_ephemeris_fails(empty_ephe):
    rep = preflight.check()
    assert not rep["ok"]
    bad = {s["step"] for s in rep["steps"] if not s["ok"]}
    assert {"星历文件", "星历功能"} <= bad
    # 冒烟依赖前置，前置失败时不该假装通过
    assert "冒烟" in bad


def test_verify_ephemeris_reports_missing(empty_ephe):
    ok, msg = em.verify_ephemeris()
    assert not ok
    assert "缺失" in msg


def test_ensure_ephemeris_no_network_when_present(monkeypatch):
    """幂等：文件齐备时一次网络都不该发。"""
    def boom(*a, **k):
        raise AssertionError("不该发起网络请求")

    monkeypatch.setattr(em.urllib.request, "urlopen", boom)
    assert em.ensure_ephemeris()["errors"] == []


def test_ensure_ephemeris_offline_is_reported(empty_ephe, monkeypatch):
    """断网：必须把错误报出来，不能静默当成功。"""
    def offline(*a, **k):
        raise OSError("模拟断网")

    monkeypatch.setattr(em.urllib.request, "urlopen", offline)
    res = em.ensure_ephemeris()
    assert res["downloaded"] == []
    assert len(res["errors"]) == 3


def test_gate_exits_2_when_not_ready(empty_ephe, monkeypatch, capsys):
    monkeypatch.setattr(preflight, "credential_valid", lambda: False)
    with pytest.raises(SystemExit) as exc:
        preflight.gate(allow_degraded=False)
    assert exc.value.code == 2
    assert "首检未通过" in capsys.readouterr().err


def test_gate_allows_degraded_and_marks(empty_ephe, monkeypatch, capsys):
    monkeypatch.setattr(preflight, "credential_valid", lambda: False)
    deg = preflight.gate(allow_degraded=True)
    assert deg is not None
    assert deg["affected_points"] == ["Chiron"]
    assert "不再运行" not in capsys.readouterr().err


def test_gate_returns_none_when_ready(monkeypatch):
    monkeypatch.setattr(preflight, "credential_valid", lambda: True)
    monkeypatch.setattr(em, "ephemeris_status", lambda use_cache=True:
                        (True, "ok"))
    assert preflight.gate(allow_degraded=False) is None


def test_credential_roundtrip_and_invalidation(tmp_path, monkeypatch):
    cred = tmp_path / ".preflight.json"
    monkeypatch.setattr(preflight, "CRED", cred)
    rep = preflight.check()
    assert rep["ok"]
    assert json.loads(cred.read_text(encoding="utf-8"))["ok"] is True
    assert preflight.credential_valid()

    # 篡改星历大小 -> 凭证失效（自动重跑首检）
    cert = json.loads(cred.read_text(encoding="utf-8"))
    cert["ephe"]["seas_18.se1"] = 1
    cred.write_text(json.dumps(cert), encoding="utf-8")
    assert not preflight.credential_valid()
