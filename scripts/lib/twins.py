"""两张盘的分目录交付（v1.20.0）。

## 为什么

一次排盘给**两张盘**（现代盘 + 古典盘）。主产物目录顶层放的是**共用件**
（`完整报告.md`、分步 md、CSV/JSON、`report.html`…），两张盘各自的材料
（这张盘的口径、它的星盘图、它的整宫相位表）collect 到两个子目录里：

    现代盘/   现代盘-导读.md   本命盘-现代盘.svg
    古典盘/   古典盘-导读.md   本命盘-古典盘.svg   整宫相位表.md

顶层文件**一个都不动**（目录登记、产物闸门、report.html 内嵌图都依赖它们的位置）；
子目录由 `lib/layers.refresh_toc` 自动登记，`product_check` 按「非 `_` 前缀子目录必须登记」核对。

## 边界

- 只写**本次流派实际给出的**那张/那两张：`dual` 写两个、`modern`/`classical` 各写一个。
- 内部失败**不致命**：星盘图与导读都是增益件，写不出来就打印一行并继续
  （与既有 `ChartDrawer` 的处理一致；绝不因为增益件让整盘交付失败）。
"""
from __future__ import annotations

from pathlib import Path

from lib import classical, dignity, frames
from lib.report import POINT_CN, SIGN_CN, pad

DIR_MODERN = "现代盘"
DIR_CLASSICAL = "古典盘"

MODERN_HOUSE_ID = "P"
CLASSICAL_HOUSE_ID = "W"

#: 两张盘各自吃哪些段（与 `00-目录.md` 的「两张盘」表同源）
_SECTIONS = {
    DIR_MODERN: (
        ("01-本命盘.md", "行星/宫位/四轴/本命相位（引擎口径）"),
        ("02-流年天象.md", "逐月行运与精准成相"),
        ("03-次限.md", "次限推运"),
        ("完整报告.md", "流年 / 次限段"),
    ),
    DIR_CLASSICAL: (
        ("04-宫主星与接纳互容.md", "12 宫主星、接纳互容、三分性主星"),
        ("05-应期节点.md", "主星限·月限·法达·太阳弧·ZR·主限"),
        ("完整报告.md", "【古典判定】两段（得宗派·生命主·气质 / 围攻·传光·东西方与速度·月亮空亡）"),
        ("06-断语与解读.md", "P1 取用神（宫主星与落宫）"),
    ),
}


def _cast(birth: dict, house_system: str, label: str):
    from lib.engine import NatalChart

    loc = str(birth.get("local_datetime") or "")
    return NatalChart.from_birth(
        name=str(birth.get("name") or "命盘"),
        date=loc[:10], time=loc[11:16],
        lat=float(birth["latitude"]), lng=float(birth["longitude"]),
        tz=str(birth["timezone"]), city=birth.get("city"), nation=birth.get("nation"),
        house_system=house_system).subject


def _rule(width: int) -> str:
    return "-" * width


def _chart_subject(birth: dict, house_system: str, engine_house_id: str,
                   cache: dict, label: str):
    """拿这张盘对应的 subject：引擎已经就是这个宫位制就直接复用，否则另施一张。"""
    if engine_house_id == house_system and cache.get("engine") is not None:
        return cache["engine"]
    key = f"cast:{house_system}"
    if key not in cache:
        cache[key] = _cast(birth, house_system, label)
    return cache[key]


def _house_of(subject, point) -> int | None:
    from lib.dignity import _house_number

    return _house_number(point)


def _readme_text(*, which: str, subject, other, kind: str) -> str:
    from lib.mdtable import table as md_table

    is_modern = which == DIR_MODERN
    name = "现代盘（引擎宫位制）" if is_modern else "古典盘（整宫制）"
    house_txt = (f"引擎宫位制（{getattr(subject, 'houses_system_name', '—')}）"
                 if is_modern else "**整宫制**：第 1 宫＝上升所落整个星座（自算，与引擎宫位制无关）")
    asp_txt = ("引擎 orb 相位表（合/冲/刑/三合 6°、六合 5°、日月 +1.5°）"
               if is_modern else "**整宫相位**：只按星座关系（同座即合、相隔 3/9 即刑；相邻＝aversion 不成相）")
    asc = getattr(subject, "ascendant", None)
    mc = getattr(subject, "medium_coeli", None)
    L = [f"# {name}", "",
         "> 本目录是**这张盘自己的材料**。同一产物目录里还有另一张盘："
         + (f"`{DIR_CLASSICAL}/`" if is_modern else f"`{DIR_MODERN}/`")
         + "。两盘的**行星位置完全相同**，只有「落宫」与「相位口径」不同。", "",
         "## 这张盘是什么", "",
         f"- **宫位**：{house_txt}",
         f"- **相位**：{asp_txt}",
         f"- **星盘图**：`本命盘-{which}.svg`",
         f"- **上升**：{SIGN_CN.get(str(getattr(asc, 'sign', '')), '—')} "
         f"{float(getattr(asc, 'position', 0.0)):.2f}°　"
         f"**天顶**：{SIGN_CN.get(str(getattr(mc, 'sign', '')), '—')} "
         f"{float(getattr(mc, 'position', 0.0)):.2f}°　"
         f"**{'日盘' if getattr(subject, 'is_diurnal', False) else '夜盘'}**", "",
         "## 哪些段读这张盘", "",
         f"（相对产物目录顶层；`{kind}` 产物）", ""]
    L += md_table(["段", "内容"], [list(x) for x in _SECTIONS[which]],
                  align=["<", "<"])
    if not is_modern:
        L += ["", "另见 `整宫相位表.md`：古典七曜两两之间的整宫相位全表，"
                  "并标出**引擎 orb 表没有**那些条目——围攻「在光线」、传光/收光、"
                  "接纳「生效」就是按它判的。"]
    if other is not None:
        L += ["", "## 与另一张盘的差异（本题实测）", "",
              _diff_table(subject, other, is_modern)]
    L += ["", "> 口径的完整出处见顶层 `附论-精度与不确定性.md` 与各段段头；",
          "> 两张盘的分工见顶层 `00-目录.md` 的「这正是两张盘」一节。"]
    return "\n".join(L) + "\n"


def _diff_table(a, b, a_is_modern: bool) -> str:
    """两张盘的落宫/宫头差异（a＝本目录那张，b＝另一张）。"""
    from lib.mdtable import table as md_table

    rows = []
    diff_cusps = 0
    for i in range(1, 13):
        sa = str(getattr(getattr(a, f"{_CUSP_ATTR[i]}", None), "sign", ""))
        sb = str(getattr(getattr(b, f"{_CUSP_ATTR[i]}", None), "sign", ""))
        mark = "" if sa == sb else "← 不同"
        if sa != sb:
            diff_cusps += 1
        rows.append([f"{i}宫", SIGN_CN.get(sa, sa), SIGN_CN.get(sb, sb), mark])
    diff_planets = []
    for p in dignity.CLASSICAL_PLANETS:
        pa, pb = dignity._point(a, p), dignity._point(b, p)       # noqa: SLF001
        if pa is None or pb is None:
            continue
        ha, hb = _house_of(a, pa), _house_of(b, pb)
        if ha != hb:
            diff_planets.append(f"{POINT_CN.get(p, p)} {ha}→{hb}宫")
    head = (f"两盘的**宫头星座**有 **{diff_cusps}/12** 个不同；"
            f"七曜**落宫**不同的有 **{len(diff_planets)}** 颗")
    if diff_planets:
        head += "（" + "、".join(diff_planets) + "）"
    head += "。"
    if diff_cusps == 0:
        head += " 本题不是劫夺盘，所以两套宫制的宫头星座一致——但落宫编号与相位口径仍不同。"
    out = [head, ""]
    out += md_table(["宫", "本目录这张", "另一张", "备注"], rows, align=["^", "<", "<", "<"])
    return "\n".join(out)


_CUSP_ATTR = {i: k for i, k in enumerate(
    ("first_house", "second_house", "third_house", "fourth_house", "fifth_house",
     "sixth_house", "seventh_house", "eighth_house", "ninth_house", "tenth_house",
     "eleventh_house", "twelfth_house"), 1)}


def _whole_sign_aspect_text(subject) -> str:
    """古典七曜两两之间的整宫相位全表 + 「引擎 orb 表有没有这条」。"""
    from lib.mdtable import table as md_table

    fr = frames.resolve(subject)
    sign_map = classical.sign_aspect_map(subject, fr)
    engine = classical.aspect_map(subject)
    rows = []
    missed = 0
    for key, row in sign_map.items():
        p1, p2 = sorted(key)
        in_engine = key in engine
        if not in_engine:
            missed += 1
        a1 = classical._point(subject, p1)                        # noqa: SLF001
        a2 = classical._point(subject, p2)                        # noqa: SLF001
        rows.append([POINT_CN.get(p1, p1), POINT_CN.get(p2, p2),
                     classical._aspect_cn(row["aspect"]),          # noqa: SLF001
                     f"{SIGN_CN.get(str(a1.sign), '')}-{SIGN_CN.get(str(a2.sign), '')}",
                     f"{row['separation']:.2f}°",
                     {"Applying": "入相", "Separating": "出相", "Critical": "临界"}.get(row["movement"], "—"),
                     "有" if in_engine else "**无**"])
    rows.sort(key=lambda r: (r[0], r[1]))
    L = ["# 整宫相位表（古典盘）", "",
         "> 只按**星座关系**判：同座即合、相隔 2/10 个星座＝六合、3/9＝刑、4/8＝三合、6＝冲；",
         "> **相邻星座（相隔 1/5/7/11）互相看不见（aversion），不是相位**，故本表不含。",
         "> 入相/出相由两天体的黄经速度差自算。", "",
         f"共 **{len(rows)}** 条；其中 **{missed}** 条是**引擎 orb 表里没有**的关系"
         f"——古典技法（围攻「在光线」、传光/收光、接纳「生效」）按本表判，"
         f"所以这些条目在现代盘上查不到，不是错。", ""]
    if rows:
        L += md_table(["行星", "行星", "整宫相位", "星座", "实际相距", "方向", "引擎 orb 表"],
                      rows, align=["<", "<", "^", "^", ">", "^", "^"])
    L += ["", "> 只看**古典七曜**（太阳/月亮/水星/金星/火星/木星/土星）；"
          "三王星、凯龙、交点在古典体系里不参与相位判读。"]
    return "\n".join(L) + "\n"


def write(outdir: str | Path, *, birth: dict, house_system_id: str,
          stem: str, kind: str = "chart") -> dict:
    """写出两张盘的子目录。返回 `{"dirs": [...], "files": [...], "skipped": [...]}`。

    任何一步失败都只记 `skipped` 并打印一行——**不许**因增益件让整盘交付失败。
    """
    outdir = Path(outdir)
    tradition = frames.get_tradition()
    which_dirs = ([DIR_MODERN, DIR_CLASSICAL] if tradition == frames.TRADITION_DUAL
                  else [DIR_CLASSICAL if frames.is_whole_sign() else DIR_MODERN])
    engine_house_id = str(house_system_id or frames.default_house_system())
    result: dict = {"dirs": [], "files": [], "skipped": []}
    cache: dict = {}

    # 引擎那张（与顶层产物同源）总是可用；另一张按需另施
    try:
        engine_subject = _cast(birth, engine_house_id, "engine")
        cache["engine"] = engine_subject
    except Exception as exc:                                       # noqa: BLE001
        result["skipped"].append(f"两张盘分目录：施盘失败（{type(exc).__name__}: {exc}）")
        return result

    others = {}
    for which in which_dirs:
        other_name = DIR_CLASSICAL if which == DIR_MODERN else DIR_MODERN
        try:
            hs = MODERN_HOUSE_ID if which == DIR_MODERN else CLASSICAL_HOUSE_ID
            subj = _chart_subject(birth, hs, engine_house_id, cache, which)
            d = outdir / which
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{which}-导读.md").write_text(
                _readme_text(which=which, subject=subj,
                             other=others.get(other_name), kind=kind),
                encoding="utf-8")
            result["files"].append(f"{which}/{which}-导读.md")
            if which == DIR_CLASSICAL:
                (d / "整宫相位表.md").write_text(
                    _whole_sign_aspect_text(subj), encoding="utf-8")
                result["files"].append(f"{which}/整宫相位表.md")
            try:
                from kerykeion import ChartDataFactory, ChartDrawer

                ChartDrawer(ChartDataFactory.create_natal_chart_data(subj),
                            chart_language="CN").save_svg(
                    output_path=str(d), filename=f"本命盘-{which}")
                result["files"].append(f"{which}/本命盘-{which}.svg")
            except Exception as exc:                               # noqa: BLE001
                result["skipped"].append(f"{which}/ 星盘图：{type(exc).__name__}: {exc}")
            others[which] = subj
            result["dirs"].append(which)
        except Exception as exc:                                   # noqa: BLE001
            result["skipped"].append(f"{which}/ 写出失败：{type(exc).__name__}: {exc}")

    # 差异表要知道两张盘；先写的那个没拿到另一张 → 用已就绪的 subject 重写一次导读
    for which in result["dirs"]:
        try:
            other_name = DIR_CLASSICAL if which == DIR_MODERN else DIR_MODERN
            if others.get(other_name) is None:
                continue
            d = outdir / which
            hs = MODERN_HOUSE_ID if which == DIR_MODERN else CLASSICAL_HOUSE_ID
            (d / f"{which}-导读.md").write_text(
                _readme_text(which=which, subject=others[which],
                             other=others[other_name], kind=kind),
                encoding="utf-8")
        except Exception as exc:                                   # noqa: BLE001
            result["skipped"].append(f"{which}/ 导读重写：{type(exc).__name__}: {exc}")
    return result


def render_status(result: dict) -> str:
    if not result.get("dirs"):
        return ""
    line = f"盘材料子目录: {'、'.join(result['dirs'])}/（各含导读"
    if DIR_CLASSICAL in result["dirs"]:
        line += "＋整宫相位表"
    line += "＋本命盘图）"
    for s in result.get("skipped") or []:
        line += f"\n  ⚠ {s}"
    return line
