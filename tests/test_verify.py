"""B5：verify.py 五项自检 + chart.py --verify。

负面对照是重点：故意改错一个 `house` 字段，必须 FAIL 并且**点名**是哪个星体。
另外验证凯龙阈值真的有鉴别力 —— **se1 之前**的产物（凯龙走 Keplerian 回退）必须 FAIL，
当前代码（凯龙走 se1）必须 PASS。

⚠ v1.2.0 起基线**已重录为 se1 产物**（因为报告新增了段落），所以「旧产物」不再在
`tests/baseline/` 里，而是冻结在 `tests/frozen/v1.1.0_*_params.json`（自 v1.1.2 标签
字节级取出）。三盘差异实测：本人 −0.81′、叶 +3.59′、张 −0.56′ —— 与文档记载一致。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import CHART_CMDS, SKILL_ROOT, run

from lib import selfcheck

BASE = SKILL_ROOT / "tests" / "baseline"
FROZEN = SKILL_ROOT / "tests" / "frozen"


@pytest.fixture(scope="module")
def current_params(tmp_path_factory):
    """用当前代码跑一张盘，拿到 params.json。"""
    out = tmp_path_factory.mktemp("verify_chart")
    r = run(["scripts/chart.py"] + CHART_CMDS["张"] + ["--outdir", str(out)])
    assert r.returncode == 0, r.stderr[-2000:]
    return out / "张_params.json"


def test_verify_passes_on_current_output(current_params):
    res = selfcheck.verify_one(current_params)
    assert res["ok"], [c for c in res["checks"] if not c[1]["ok"]]
    assert not res["skipped"], res["skipped"]
    checks = dict(res["checks"])
    assert checks["宫位一致性"]["detail"] == "12/12 一致"
    # 凯龙走 se1 后应与 swisseph 几乎完全一致
    assert abs(checks["两引擎偏差"]["chiron"]) < 0.01
    assert checks["两引擎偏差"]["source"] == "se1"


def test_tampered_house_fails_and_names_body(current_params, tmp_path):
    d = json.loads(current_params.read_text(encoding="utf-8"))
    original = d["params"]["planets"]["chiron"]["house"]
    wrong = "Eighth_House" if original != "Eighth_House" else "Ninth_House"
    d["params"]["planets"]["chiron"]["house"] = wrong
    bad = tmp_path / "tampered.json"
    bad.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")

    res = selfcheck.verify_one(bad)
    assert not res["ok"]
    assert "宫位一致性" in res["failed"]
    detail = dict(res["checks"])["宫位一致性"]["detail"]
    # 必须点名到具体星体，并给出「反推第N宫 != 报告第M宫」
    assert "凯龙星" in detail
    assert "反推第" in detail and "报告第" in detail
    assert original not in detail


def test_legacy_chiron_fails_threshold():
    """se1 之前的产物（凯龙=Keplerian 回退）必须被判 FAIL —— 这是阈值存在的理由。

    对象是 `tests/frozen/` 的冻结副本（v1.2.0 重录基线后，旧产物不再在 baseline 里）。
    """
    res = selfcheck.verify_one(FROZEN / "v1.1.0_本人_params.keplerian.json")
    assert not res["ok"]
    assert "两引擎偏差" in res["failed"]
    ch = dict(res["checks"])["两引擎偏差"]["chiron"]
    # 实测 -0.81 角分，远大于 0.5 阈值
    assert abs(ch) > 0.5, ch


def test_current_baseline_chiron_passes_threshold():
    """现行基线（se1 产物）必须 PASS —— 说明重录后的基线自身是自洽的。"""
    res = selfcheck.verify_one(BASE / "charts" / "本人" / "本人_params.json")
    assert res["ok"], res["failed"]


# ── 冻结产物必须存在且入库（终审 🔴4：params 曾命中 .gitignore，悄悄没入库） ──

def test_frozen_artifacts_exist_and_are_tracked():
    import subprocess

    files = sorted(p.name for p in FROZEN.glob("*") if p.is_file())
    assert len(files) >= 5, files
    assert any("报告" in f for f in files) and any("keplerian" in f for f in files), files
    r = subprocess.run(["git", "ls-files", "tests/frozen"], cwd=SKILL_ROOT,
                       capture_output=True, text=True, encoding="utf-8")
    tracked = [l for l in r.stdout.splitlines() if l.strip()]
    assert len(tracked) == len(files), (
        f"冻结产物必须全部入库（否则「纯追加」与阈值鉴别力的证据会悄悄消失）：\n"
        f"  目录里有 {files}\n  git 跟踪 {tracked}")
    # 三个盘各有一份 keplerian 旧 params（阈值鉴别力的对照物）
    for n in ("本人", "叶", "张"):
        assert (FROZEN / f"v1.1.0_{n}_params.keplerian.json").is_file(), n


def test_verify_cli_json_and_exit_code(tmp_path):
    out = tmp_path / "chart"
    assert run(["scripts/chart.py"] + CHART_CMDS["本人"] +
               ["--outdir", str(out)]).returncode == 0
    r = run(["scripts/verify.py", str(out / "本人_params.json"), "--json"])
    assert r.returncode == 0, r.stderr[-2000:]
    data = json.loads(r.stdout)
    assert data[0]["ok"] is True

    # 坏盘 -> 退出码 1
    d = json.loads((out / "本人_params.json").read_text(encoding="utf-8"))
    orig = d["params"]["planets"]["mars"]["house"]
    d["params"]["planets"]["mars"]["house"] = (
        "First_House" if orig != "First_House" else "Second_House")
    bad = out / "bad.json"
    bad.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    r2 = run(["scripts/verify.py", str(bad)])
    assert r2.returncode == 1
    assert "火星" in r2.stdout
    assert orig not in r2.stdout


def test_verify_missing_file_exit_code_is_input_not_env():
    """退出码语义（⑧）：文件/参数问题 = 3 INPUT，**不是** 2 ENV。

    2 是「环境没就绪」（preflight 的语义）。上一版两个脚本都用 2，agent 见到 2 不知道
    该去修环境还是改参数。这里把两者钉开。
    """
    from lib import exitcodes
    r = run(["scripts/verify.py", "nope.json"])
    assert r.returncode == exitcodes.INPUT == 3
    assert r.returncode != exitcodes.ENV
    assert "文件不存在" in r.stderr


def test_chart_verify_flag(tmp_path):
    """chart.py --verify 对刚算出的盘做同一套自检。"""
    r = run(["scripts/chart.py"] + CHART_CMDS["叶"]
            + ["--verify", "--outdir", str(tmp_path / "v")])
    assert r.returncode == 0, r.stderr[-2000:]
    assert "PASS" in r.stdout
    assert "宫位一致性" in r.stdout
