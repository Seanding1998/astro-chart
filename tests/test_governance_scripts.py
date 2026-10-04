"""治理脚本自身的测试（v1.6.0 · D9）。

审计的覆盖盲区：「完全无测试的脚本」= `setup.py` / `build_city_data.py` /
**`check_release_consistency.py`（151 项，它自己坏了没人知道）** / `release_check.py`。
本文件给这四个各补上最小但**有鉴别力**的测试：

- 一致性检查：能跑、能报全过、**改坏一项必须红**（拿真的文件系统做，见下）；
- 发布入口：`--changed` 的四条映射规则逐条断言（这是「按改动范围跑」的可执行规格）；
- setup / build_city_data：`--help` 能跑（入口没坏）、关键常量存在。

「改坏一项必须红」的做法：不需要污染工作区——`check_release_consistency.collect()`
是纯函数（读文件 + 比较），我们可以**临时改一个它读的文件的副本**吗？不行，它写死了
`SKILL_ROOT`。所以这里用一个**受控的临时改动 + 立刻还原**：改动前先把原字节读出来，
`try/finally` 保证还原。宁可这样，也不要只测「它能跑」——那等于没测。
"""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from conftest import SKILL_ROOT

SCRIPTS = SKILL_ROOT / "scripts"
PY = sys.executable


def _run(rel: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(SCRIPTS / rel), *args], cwd=SKILL_ROOT,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=600)


# ── 1. check_release_consistency.py ─────────────────────────────────────

def test_consistency_script_passes_and_reports_json():
    r = _run("check_release_consistency.py", "--json")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    data = json.loads(r.stdout)
    assert data["failed"] == 0
    assert len(data["checks"]) > 100, "一致性项数不该缩水到两位数"
    # v1.6.0 新增的看守面必须真的在
    names = " ".join(c["name"] for c in data["checks"])
    for token in ("用户可见文本", "口径 / 附论口径表", "报告 / scripts/generate_report.py"):
        assert token in names, f"一致性检查缺新看守项: {token}"


def test_consistency_detects_a_deliberately_broken_number():
    """**改坏一项 → 必须红**（否则「151 项」只是装饰）。"""
    target = SKILL_ROOT / "scripts" / "lib" / "contexts.py"
    original = target.read_bytes()
    try:
        text = original.decode("utf-8")
        assert "ORB_LUM = 8.0" in text
        target.write_bytes(text.replace("ORB_LUM = 8.0", "ORB_LUM = 3.0", 1).encode("utf-8"))
        r = _run("check_release_consistency.py")
        assert r.returncode == 1, "把 ORB_LUM 改错一致性检查却放行了"
        assert "FAIL" in r.stdout
    finally:
        target.write_bytes(original)
    # 还原后必须又能过（证明上面的红是这个改动引起的，不是本来就坏）
    assert _run("check_release_consistency.py").returncode == 0


# ── 2. release_check.py 的 --changed 映射（D2 的可执行规格）─────────────

def test_release_check_changed_mapping():
    sys.path.insert(0, str(SCRIPTS))
    import release_check as rc

    # ① 只改文档/references → 只跑一致性检查
    mode, steps = rc.plan_for(["references/06-报告口径与边界.md"])
    assert mode == "docs-only" and len(steps) == 1
    mode, steps = rc.plan_for(["SKILL.md", "docs/maintenance.md"])
    assert mode == "docs-only", (mode, steps)

    # ② 改 verdicts/narrative → 只跑相关用例（不跑全量）
    mode, steps = rc.plan_for(["scripts/lib/verdicts.py"])
    assert mode == "targeted"
    assert any("test_verdicts.py" in " ".join(s[1]) for s in steps)

    # ③ 改引擎/输入路径 → 快测（含 preflight，**不含慢测那一步**）
    mode, steps = rc.plan_for(["scripts/lib/ephemeris.py"])
    assert mode == "fast"
    assert not any(s[0].startswith("4/5") for s in steps), steps

    # ④ 只有这些才跑慢测
    for path in ("tests/baseline.json", "scripts/lib/layers.py",
                 "tests/baseline/charts/本人/本人_report.txt"):
        mode, steps = rc.plan_for([path])
        assert mode.startswith("full"), (path, mode)
        assert any(s[0].startswith("4/5") for s in steps), path


def test_release_check_changed_files_helper():
    """`changed_files()` 必须能拿到 git 视角的改动清单（拿不到就返回 None → 退全量）。

    **刻意不在这里真跑 `release_check.py --changed`**：如果工作区正好改了 `scripts/**`，
    那一步会去跑整套快测——测试里套测试，几分钟起步（第一版就是这么写的，实测把
    单文件测试拖成了 10 分钟以上）。映射规则用 `plan_for` 直接断言就够了。
    """
    sys.path.insert(0, str(SCRIPTS))
    import release_check as rc

    ch = rc.changed_files("HEAD")
    assert ch is None or isinstance(ch, list)
    if isinstance(ch, list):
        assert all(not p.startswith("/") and "\\" not in p for p in ch), ch


# ── 3. setup.py / build_city_data.py ────────────────────────────────────

@pytest.mark.parametrize("rel", ["setup.py", "build_city_data.py"])
def test_governance_entrypoints_have_help(rel):
    r = _run(rel, "--help")
    assert r.returncode == 0, r.stderr[-1000:]
    assert "usage:" in (r.stdout + r.stderr).lower()


def test_city_data_is_reproducible_and_attributed():
    """城市表：必须带 GeoNames 署名，且体量没有异常缩水。"""
    tsv = SCRIPTS / "lib" / "city_data.tsv"
    head = tsv.read_text(encoding="utf-8")[:400]
    assert "GeoNames" in head and "CC BY 4.0" in head
    rows = [ln for ln in tsv.read_text(encoding="utf-8").splitlines()
            if ln and not ln.startswith("#")]
    assert len(rows) >= 3000, f"城市表只有 {len(rows)} 行"


def test_min_tests_guard_matches_reality():
    """发布入口的「防删测试」下限必须低于实际收集数（否则闸门恒红），且不能低到没意义。"""
    sys.path.insert(0, str(SCRIPTS))
    import release_check as rc

    r = subprocess.run([PY, "-m", "pytest", "tests", "--collect-only", "-q",
                        "-o", "addopts=", "-p", "no:cacheprovider"],
                       cwd=SKILL_ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    import re
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"(\d+)\s+tests?\s+collected", out)
    n = int(m.group(1)) if m else sum(
        int(x) for x in re.findall(r"(?m)^tests/\S+:\s*(\d+)\s*$", out))
    assert n >= rc.MIN_TESTS, f"收集 {n} < 下限 {rc.MIN_TESTS}"
    assert n - rc.MIN_TESTS <= 60, f"下限 {rc.MIN_TESTS} 离实际 {n} 太远（形同虚设）"
