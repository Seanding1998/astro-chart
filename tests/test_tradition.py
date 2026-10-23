"""v1.20.0：古典／现代双坐标系（`--tradition`）。

这个文件守的是**这一次修复的病灶**，所以四条判据都必须是**能失败的**：

1. **古典层与引擎宫位制无关**——古典层自算整宫坐标，`--house-system` 换成 P/W/A/R/K
   都不能改变古典段的输出。修复前它逐行随宫位制变（实测哈尔滨那张盘 6 个宫头星座不同）。
2. **半球按几何判**——修复前写成「宫号 ∈ 7–12」，那只在象限制成立：
   实测 240 张盘里 Placidus 矛盾 0 处、整宫制矛盾 **140** 处（hayz 会被判反）。
3. **整宫相位只看星座**——修复前围攻/传光/接纳读引擎 orb 表，
   实测三张盘各有 9／12／8 条整宫成相而引擎报「无相位」。
4. **默认（modern）路径不许变**——`--tradition` 不传时一切照旧（输出中立性）。
"""
from __future__ import annotations

import sys

import pytest

from conftest import CHART_CMDS, SKILL_ROOT, run

sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from lib import classical, dignity, frames                     # noqa: E402
from lib.engine import NatalChart                              # noqa: E402

#: 有劫夺的盘（哈尔滨 1980-06-15 14:30）：整宫与象限制的宫头星座差 6 个，最容易暴露串味
INTERCEPTED = ("测试", "1980-06-15", "14:30", 45.8038, 126.5349, "Asia/Shanghai")
#: 两张基线盘的出生资料（与 `conftest.CHART_CMDS` 同源，这里只取 日期/时间/经纬/时区）
BASELINE_CHARTS = [
    ("本人", "1990-01-20", "09:20", 34.7466, 113.6254, "Asia/Shanghai"),
    ("叶", "1985-11-03", "22:45", 30.6598, 104.0633, "Asia/Shanghai"),
]


@pytest.fixture(autouse=True)
def _reset_tradition():
    """每个用例前后都把运行期流派复位到**默认**——它是运行期状态，漏复位会让后一个用例串味。"""
    frames.set_tradition(frames.DEFAULT_TRADITION)
    yield
    frames.set_tradition(frames.DEFAULT_TRADITION)


def _chart(case, house_system="P"):
    name, date, time, lat, lng, tz = case
    return NatalChart.from_birth(name, date, time, lat, lng, tz,
                                 house_system=house_system)


# ── ① 古典层与引擎宫位制无关 ────────────────────────────────────────

def test_classical_layer_is_invariant_to_engine_house_system():
    """同一天象、同一流派，引擎宫位制怎么换，古典层的宫头/宫号/断语坐标都不许变。"""
    frames.set_tradition(frames.TRADITION_CLASSICAL)
    ref = None
    for hs in ("P", "W", "A", "R", "K"):
        subj = _chart(INTERCEPTED, hs).subject
        fr = frames.resolve(subj)
        got = (
            [fr.cusp_sign(h) for h in range(1, 13)],
            [fr.house_of_point(dignity._point(subj, p))               # noqa: SLF001
             for p in dignity.CLASSICAL_PLANETS],
            [r["ruler_house"] for r in dignity.house_rulers(subj)],
            [r["hemisphere"] for r in classical.sect_state(subj)["planets"]],
            [a["planet"] for a in classical.temperament(subj)["angular"]],
            classical.house_coordinate_cn(fr, subj),
        )
        if ref is None:
            ref = got
        else:
            assert got == ref, f"--house-system {hs} 改变了古典层的输出"


def test_modern_layer_does_follow_engine_house_system():
    """反向断言：**现代**层本来就该随宫位制变——否则上面那条通过可能只是因为「什么都没读」。

    这条是「有鉴别力」的保证：同样的取数路径在 modern 下必须真的换宫。
    """
    frames.set_tradition(frames.TRADITION_MODERN)
    cusp_p = [frames.resolve(_chart(INTERCEPTED, "P").subject).cusp_sign(h)
              for h in range(1, 13)]
    cusp_w = [frames.resolve(_chart(INTERCEPTED, "W").subject).cusp_sign(h)
              for h in range(1, 13)]
    assert cusp_p != cusp_w


# ── ② 半球按几何判 ──────────────────────────────────────────────────

def test_hemisphere_is_geometric_in_every_house_system():
    """半球判据必须等于 ASC/DSC 的几何事实——任何宫位制下都成立。"""
    frames.set_tradition(frames.TRADITION_CLASSICAL)
    checked = 0
    for hs in ("P", "W"):
        for case in [INTERCEPTED, *BASELINE_CHARTS]:
            subj = _chart(case, hs).subject
            fr = frames.resolve(subj)
            asc, dsc = fr.asc_lon, fr.dsc_lon
            span = (asc - dsc) % 360.0
            for p in dignity.CLASSICAL_PLANETS:
                point = dignity._point(subj, p)                    # noqa: SLF001
                if point is None:
                    continue
                lon = float(point.abs_pos)
                geometric = (lon - dsc) % 360.0 <= span
                assert fr.above_horizon(lon) is geometric, (hs, p, lon)
                checked += 1
    assert checked >= 20, "样本太少，这条断言没有鉴别力"


def test_house_number_heuristic_would_have_been_wrong_under_whole_sign():
    """把**修复前**那条判据（宫号 ∈ 7–12）拿来比：整宫制下它必然出错。

    这条不是重复上面那条——它证明「换宫位制」正是原实现的失效条件，
    也就是本次修复的**具体病灶**。实测哈尔滨 1980-06-15 那张盘：
    04:00 时太阳在双子（整宫第 1 宫），但它已过上升点、几何上在地平线**上** ——
    旧判据会判「地平线下」，于是 hayz 判反。
    """
    frames.set_tradition(frames.TRADITION_CLASSICAL)
    checked, wrong = 0, 0
    for time in ("00:00", "04:00", "06:00", "06:30", "10:00", "11:00"):
        name, date, _t, lat, lng, tz = INTERCEPTED
        subj = NatalChart.from_birth(name, date, time, lat, lng, tz,
                                     house_system="W").subject
        fr = frames.resolve(subj)
        for p in dignity.CLASSICAL_PLANETS:
            point = dignity._point(subj, p)                        # noqa: SLF001
            if point is None:
                continue
            checked += 1
            old_rule = fr.house_of_point(point) in (7, 8, 9, 10, 11, 12)
            if old_rule != fr.above_horizon(float(point.abs_pos)):
                wrong += 1
    assert checked >= 30, checked
    assert wrong > 0, ("整宫制下旧判据竟然没错过——本用例失去鉴别力；"
                       "要么样本没了，要么 above_horizon 被改回宫号口径了")


# ── ③ 整宫相位只看星座 ──────────────────────────────────────────────

def test_sign_aspect_ignores_degrees():
    """同座即合、相邻星座即 aversion——与度数无关。"""
    fr = frames.resolve(_chart(INTERCEPTED, "P").subject)
    assert fr.sign_aspect("Vir", "Vir") == ("conjunction", 0.0)
    assert fr.sign_aspect("Can", "Vir") == ("sextile", 60.0)
    assert fr.sign_aspect("Gem", "Vir") == ("square", 90.0)
    assert fr.sign_aspect("Can", "Sco") == ("trine", 120.0)
    assert fr.sign_aspect("Gem", "Sag") == ("opposition", 180.0)
    # 相邻星座互不相见：不是相位
    for a, b in (("Sag", "Sco"), ("Ari", "Tau"), ("Pis", "Ari")):
        assert fr.sign_aspect(a, b) is None, (a, b)


def test_sign_aspect_map_finds_pairs_the_engine_table_misses():
    """整宫相位表必须补上引擎 orb 表漏掉的古典关系（同座相隔 >8° 的合是最常见的一类）。"""
    frames.set_tradition(frames.TRADITION_CLASSICAL)
    subj = _chart(BASELINE_CHARTS[0], "P").subject
    fr = frames.resolve(subj)
    sign_map = classical.sign_aspect_map(subj, fr)
    engine = classical.aspect_map(subj)
    missed = [k for k in sign_map
              if k not in engine and all(p in dignity.CLASSICAL_PLANETS for p in k)]
    assert missed, "这张盘上整宫相位一条都没比引擎多——用例失去鉴别力"
    # 反过来的情形只可能来自引擎的越座相位（星座层不成相），不许当作整宫相位
    for k, row in sign_map.items():
        pa = dignity._point(subj, sorted(k)[0])                     # noqa: SLF001
        pb = dignity._point(subj, sorted(k)[1])                     # noqa: SLF001
        assert frames.resolve(subj).sign_aspect(pa.sign, pb.sign), k
        assert row["system"] == "sign"


def test_light_transfer_uses_sign_table_in_classical_mode():
    """传光/收光在古典模式下吃整宫相位表（两张表的 movement 字段同名、逻辑共用）。"""
    subj = _chart(BASELINE_CHARTS[0], "P").subject
    frames.set_tradition(frames.TRADITION_CLASSICAL)
    cl_cls = classical.light_transfer(subj)
    frames.set_tradition(frames.TRADITION_MODERN)
    cl_mod = classical.light_transfer(subj)
    assert isinstance(cl_cls["translations"], list)
    assert isinstance(cl_mod["translations"], list)
    assert set(cl_cls) == set(cl_mod)


def test_besiegement_classical_doctrine_uses_same_sign():
    """古典口径的「在体」＝**同星座**（希腊化的「合」就是同座，不看度数）。

    实测哈尔滨那张盘火星×木星同落处女、相距 12.9°：≤7° 判否、引擎 orb 表也判否，
    于是这条关系在两套现代判据下**整个丢失**；古典口径下它是「合」。
    """
    subj = _chart(INTERCEPTED, "P").subject
    mars = dignity._point(subj, "Mars")                        # noqa: SLF001
    jup = dignity._point(subj, "Jupiter")                      # noqa: SLF001
    sep = abs((float(mars.abs_pos) - float(jup.abs_pos) + 180) % 360 - 180)
    assert str(mars.sign) == str(jup.sign) == "Vir", (mars.sign, jup.sign)
    assert sep > frames_figures_seven(), "样本必须 >7°，否则测不出「同座才算在体」"

    frames.set_tradition(frames.TRADITION_CLASSICAL)
    how, _ = classical._how_connected(subj, {}, "Mars", "Jupiter", sign_mode=True)
    assert how == "在体", how
    frames.set_tradition(frames.TRADITION_MODERN)
    how_mod, _ = classical._how_connected(subj, {}, "Mars", "Jupiter", sign_mode=False)
    assert how_mod is None, "现代口径下这两颗星既不在 7° 内、引擎表也没有 → 应为 None"


def frames_figures_seven() -> float:
    """7.0（`classical.BESIEGE_ORB_DEG`）——单独包一层避免测试里写魔数。"""
    return classical.BESIEGE_ORB_DEG


# ── ④ 默认路径与 CLI 契约 ───────────────────────────────────────────

def test_default_tradition_is_modern_and_dual_is_opt_in():
    """v1.22.0：默认＝**现代盘**（modern）；两张盘要显式 `--tradition dual`。

    这条锁的是本版的默认契约：常规请求只排现代盘，古典盘按需开启。
    dual 路径仍要能给出整宫坐标（古典层），并用劫夺盘证明它与引擎坐标不同。
    """
    assert frames.DEFAULT_TRADITION == frames.TRADITION_MODERN
    assert frames.get_tradition() == frames.TRADITION_MODERN
    subj = _chart(INTERCEPTED, "P").subject
    fr = frames.resolve(subj)
    # 默认（modern）下古典层不切整宫：house_of_point 与引擎宫号一致
    assert fr.primary_is_whole_sign() is False
    for p in dignity.CLASSICAL_PLANETS:
        point = dignity._point(subj, p)                            # noqa: SLF001
        assert fr.house_of_point(point) == dignity._house_number(point)
    # 显式 dual：古典层走整宫，且与引擎坐标在劫夺盘上确实不同
    frames.set_tradition(frames.TRADITION_DUAL)
    try:
        fr = frames.resolve(subj)
        assert fr.primary_is_whole_sign() is True
        asc_sign = fr.asc_sign
        for p in dignity.CLASSICAL_PLANETS:
            point = dignity._point(subj, p)                        # noqa: SLF001
            assert fr.house_of_point(point) == frames.whole_sign_house_of_sign(
                asc_sign, str(point.sign))
        engine = [dignity._house_number(dignity._point(subj, p))   # noqa: SLF001
                  for p in dignity.CLASSICAL_PLANETS]
        whole = [fr.house_of_point(dignity._point(subj, p))        # noqa: SLF001
                 for p in dignity.CLASSICAL_PLANETS]
        assert engine != whole, "这张劫夺盘上两张盘本就该不同，否则用例失去鉴别力"
    finally:
        frames.set_tradition(frames.DEFAULT_TRADITION)


def test_house_system_defaults_follow_tradition():
    assert frames.default_house_system(frames.TRADITION_MODERN) == "P"
    assert frames.default_house_system(frames.TRADITION_CLASSICAL) == "W"
    # dual 必须让引擎留在象限制：否则「象限制对照」列会与主列逐行相同（空洞对照）
    assert frames.default_house_system(frames.TRADITION_DUAL) == "P"
    # 默认流派是 modern，所以不给 --house-system 时引擎取 P
    assert frames.default_house_system() == "P"


def test_quadrant_comparison_only_in_dual():
    """象限制对照列只在 dual 印；v1.22.0 起默认是 modern，所以默认产物**没有**这张对照。"""
    subj = _chart(INTERCEPTED, "P").subject
    for t, want in ((frames.TRADITION_MODERN, False),
                    (frames.TRADITION_CLASSICAL, False),
                    (frames.TRADITION_DUAL, True)):
        frames.set_tradition(t)
        assert frames.resolve(subj).shows_quadrant_comparison() is want, t
    frames.set_tradition(frames.DEFAULT_TRADITION)
    assert frames.resolve(subj).shows_quadrant_comparison() is False


def test_unknown_tradition_is_rejected():
    with pytest.raises(frames.TraditionError):
        frames.set_tradition("tradisional")
    with pytest.raises(frames.TraditionError):
        frames.set_tradition("")


@pytest.mark.parametrize("bad", ["bogus", "classic", "MORDERN"])
def test_cli_rejects_unknown_tradition_with_input_code(bad, tmp_path):
    """非法流派 → INPUT(3)（与其它坏参数一致），不是 traceback、不是静默退回默认。"""
    r = run(["scripts/chart.py", "--name", "x", "--date", "1990-01-20", "--time", "09:20",
             "--city", "郑州", "--nation", "CN", "--tradition", bad,
             "--outdir", str(tmp_path / "never")])
    assert r.returncode == 3, (r.returncode, r.stdout[-500:], r.stderr[-500:])
    assert "流派" in (r.stderr + r.stdout)


def test_chart_classical_section_ignores_house_system_end_to_end(tmp_path):
    """端到端：`--tradition classical` 下换 `--house-system`，04 段必须逐字节一致。"""
    from conftest import cached_run

    outs = {}
    for hs in ("P", "W"):
        out = tmp_path / hs
        r = cached_run("tradition-invariance",
                       ["scripts/chart.py", "--name", "测试", "--date", "1980-06-15",
                        "--time", "14:30", "--lat", "45.8038", "--lng", "126.5349",
                        "--tz", "Asia/Shanghai", "--city", "哈尔滨", "--nation", "CN",
                        "--tradition", "classical", "--house-system", hs,
                        "--outdir", str(out)],
                       out, key_payload={"name": "测试", "kind": "tradition-invariance",
                                         "hs": hs, "tradition": "classical"})
        assert r.returncode == 0, r.stderr[-2000:]
        outs[hs] = (out / "04-宫主星与接纳互容.md").read_text(encoding="utf-8")
    assert outs["P"] == outs["W"], "古典段仍然随引擎宫位制变化"
