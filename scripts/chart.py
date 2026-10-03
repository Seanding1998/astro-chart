#!/usr/bin/env python3
"""
排单张本命盘，输出结构化参数 + 文本报告 + XML + SVG 图。

用法:
  python chart.py --name 张三 --date 1990-01-20 --time 12:07 \
      --lat 34.7466 --lng 113.6254 --tz Asia/Shanghai --city 彭泽 --nation CN

产出（默认写进桌面的任务文件夹，可用 --outdir 指定别处）:
  <名字>_params.json   机器可读的完整参数
  <名字>_report.txt    中文文本报告
  <名字>_context.xml   事实性 XML，喂 LLM 用（不含解读）
  <名字>_natal.svg     星盘图
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import ephemeris as eph_mod  # noqa: E402
from lib import exitcodes, product_check  # noqa: E402  —— ⑧ 产物闸门
from lib import inputs  # noqa: E402  —— 参数校验（输入错误一律 INPUT=3）
from lib import render_classical  # noqa: E402  —— v1.2.0 古典技法段（宫主星/接纳互容/模板索引）
from lib.report import (  # noqa: E402  —— 中文字典与宽度对齐统一在 lib/report.py
    ASPECT_CN, HOUSE_CN, HOUSE_LABEL_CN, MOVEMENT_CN, POINT_CN, SIGN_CN, pad, w,
)

from kerykeion import (
    AstrologicalSubjectFactory,
    ChartDataFactory,
    ChartDrawer,
    ReportGenerator,
    to_context,
)

MAIN_POINTS = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
               "uranus", "neptune", "pluto", "chiron", "true_north_lunar_node"]

HOUSE_KEYS = ["first_house", "second_house", "third_house", "fourth_house",
              "fifth_house", "sixth_house", "seventh_house", "eighth_house",
              "ninth_house", "tenth_house", "eleventh_house", "twelfth_house"]


def extract(subject, raw: dict) -> dict:
    planets = {}
    for key in MAIN_POINTS:
        p = raw.get(key)
        if not p:
            continue
        planets[key] = {
            "name": p["name"],
            "name_cn": POINT_CN.get(p["name"], p["name"]),
            "sign": p["sign"],
            "sign_cn": SIGN_CN.get(p["sign"], p["sign"]),
            "degree_in_sign": round(p["position"], 4),
            "absolute_degree": round(p["abs_pos"], 4),
            "house": p["house"],
            "retrograde": bool(p.get("retrograde")),
            "speed": round(p["speed"], 6) if p.get("speed") is not None else None,
            "declination": (round(p["declination"], 4)
                            if p.get("declination") is not None else None),
            "precision_class": p.get("precision_class"),
        }

    houses = {}
    for i, key in enumerate(HOUSE_KEYS):
        c = raw.get(key)
        if not c:
            continue
        label = {1: "ASC", 10: "MC"}.get(i + 1, "")
        houses[f"{i + 1}宫"] = {
            "label": label,
            "sign": c["sign"],
            "sign_cn": SIGN_CN.get(c["sign"], c["sign"]),
            "cusp_absolute_degree": round(c["abs_pos"], 4),
        }

    return {
        "birth": {
            "name": raw["name"],
            "city": raw.get("city"),
            "nation": raw.get("nation"),
            "local_datetime": raw["iso_formatted_local_datetime"],
            "utc_datetime": raw["iso_formatted_utc_datetime"],
            "julian_day": round(raw["julian_day"], 6),
            "latitude": raw["lat"],
            "longitude": raw["lng"],
            "timezone": raw["tz_str"],
        },
        "config": {
            "zodiac_type": raw["zodiac_type"],
            "house_system": raw["houses_system_name"],
            "perspective": raw["perspective_type"],
        },
        "angles": {
            "ASC 上升": houses.get("1宫", {}).get("cusp_absolute_degree"),
            "MC 天顶": houses.get("10宫", {}).get("cusp_absolute_degree"),
        },
        "planets": planets,
        "houses": houses,
        "diurnal": subject.is_diurnal,
    }


def render_text(params: dict, aspects: list[dict],
                degraded: dict | None = None) -> str:
    b, cfg = params["birth"], params["config"]
    L = ["=" * 66, f"  {b['name']} — 本命盘参数", "=" * 66,
         f"  出生: {b['local_datetime']}  (UTC {b['utc_datetime']})",
         f"  经纬: {b['latitude']}, {b['longitude']}   时区: {b['timezone']}",
         f"  儒略日: {b['julian_day']}   "
         f"{'日盘' if params['diurnal'] else '夜盘'}",
         f"  黄道: {cfg['zodiac_type']}  宫位制: {cfg['house_system']}"]
    if degraded:
        L.append(f"  ⚠ 数据降级: {', '.join(degraded['affected_points'])}"
                 f"（{degraded['reason']}）")
    L += ["", "-" * 66, "  行星 / 虚点", "-" * 66,
         "  " + pad("天体", 10) + pad("星座", 6) + pad("度数", 9, ">")
         + "  " + pad("宫位", 14) + pad("逆行", 6)]

    for p in params["planets"].values():
        L.append("  " + pad(p.get("name_cn", p["name"]), 10)
                 + pad(p["sign_cn"], 6)
                 + pad(f"{p['degree_in_sign']:.2f}", 9, ">") + "  "
                 + pad(HOUSE_LABEL_CN.get(p["house"] or "",
                                          (p["house"] or "").replace("_", " ")), 10)
                 + pad("是" if p["retrograde"] else "", 6))

    L += ["", "-" * 66, "  宫位 / 四轴", "-" * 66]
    for label, h in params["houses"].items():
        L.append("  " + pad(label, 8) + pad(h["sign_cn"], 6)
                 + pad(f"{h['cusp_absolute_degree']:.2f}°", 11, ">")
                 + ("  " + h["label"] if h["label"] else ""))

    L += ["", "-" * 66, f"  相位（共 {len(aspects)} 条，按误差排序）", "-" * 66]
    for a in aspects:
        L.append("  " + pad(POINT_CN.get(a["p1"], a["p1"]), 10)
                 + pad(ASPECT_CN.get(a["aspect"], a["aspect"]), 6)
                 + pad(POINT_CN.get(a["p2"], a["p2"]), 10)
                 + pad(f"误差 {a['orb']:.2f}°", 13, ">")
                 + ("  " + pad(MOVEMENT_CN.get(a["movement"] or "",
                                               a["movement"] or ""), 6)))
    return "\n".join(L)


def main() -> None:
    from lib import console
    console.utf8_console()
    ap = console.parser("排出西方占星本命盘参数")
    ap.add_argument("--name", default="命盘")
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--time", required=True, help="当地钟表时间 HH:MM")
    ap.add_argument("--lat", type=float, default=None, help="纬度（可与 --city 二选一）")
    ap.add_argument("--lng", type=float, default=None, help="经度（可与 --city 二选一）")
    ap.add_argument("--tz", default=None, help="IANA 时区；不给则用 --city 查表")
    ap.add_argument("--city", default=None, help="出生城市（查表拿经纬度与时区）")
    ap.add_argument("--nation", default=None, help="仅标注用")
    ap.add_argument("--assume-beijing-time", action="store_true",
                    help="用户确认按北京时间（UTC+8）处理时用；会在产物里留痕并提示经度差")
    ap.add_argument("--house-system", default="P", help="P=Placidus")
    ap.add_argument("--outdir", required=True,
                    help="产物目录（必填；脚本不自己建桌面文件夹）")
    ap.add_argument("--verbose", action="store_true",
                    help="恢复星历库的降级警告")
    ap.add_argument("--allow-degraded", action="store_true",
                    help="首检未过时继续（报告会显式标注降级）")
    ap.add_argument("--verify", action="store_true",
                    help="排完盘跑五项自检（宫位/四柱/时区/两引擎偏差/降级）")
    ap.add_argument("--json", action="store_true",
                    help="与 --verify 同用：自检结果以 JSON 输出")
    ap.add_argument("--time-sensitive", type=int, default=None, metavar="MIN",
                    help="出生时间敏感性扫描：以 --time 为基点扫 ±MIN 分钟，"
                         "输出会二分「时间相关/时间无关」结论")
    ap.add_argument("--step", type=int, default=10, metavar="MIN",
                    help="敏感性扫描步长（默认 10 分钟）")
    args = console.parse(ap)
    # 输入校验放在首检**之前**：与 forecast.py 一致，坏参数一律给 INPUT(3)。
    # （终审 N-N1：原先首检在前，环境没就绪时同一个「日期写错」会得到 2 ENV，契约不一致。）
    y, mo, d = inputs.date_tuple(args.date)
    h, mi = inputs.time_tuple(args.time)
    hs = inputs.house_system(args.house_system)   # 非法 id → INPUT(3)，不抛裸 traceback

    # 出生地：显式经纬度优先；否则查城市表；查不到就把「该反问用户什么」原样交出去
    from lib import cities
    try:
        loc = cities.resolve(city=args.city, lat=args.lat, lng=args.lng, tz=args.tz,
                             assume_beijing=args.assume_beijing_time)
    except cities.NeedInput as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    for note in loc.notes:
        print(f"地点：{note}")

    eph_mod.quiet(args.verbose)
    # 首检闸门：未过则 exit 2（除非 --allow-degraded）
    import preflight
    gate_degraded = preflight.gate(args.allow_degraded)

    subject = AstrologicalSubjectFactory.from_birth_data(
        name=args.name, year=y, month=mo, day=d, hour=h, minute=mi,
        lng=loc.lng, lat=loc.lat, tz_str=loc.tz,
        city=args.city, nation=args.nation,
        online=False,
        houses_system_identifier=hs,
    )

    # 凯龙：libephemeris 缺 body 15，退化成 Keplerian 近似（实测差 0.56~3.59 角分）。
    # 主行星/宫位不换引擎（它们与星历一致到 0.0065 角分），只把凯龙换成 se1。
    degraded = gate_degraded or eph_mod.apply_chiron(subject)

    raw = subject.model_dump()
    params = extract(subject, raw)

    natal = ChartDataFactory.create_natal_chart_data(subject)
    aspects = sorted(
        ({"aspect": a.aspect, "aspect_degrees": a.aspect_degrees,
          "p1": a.p1_name, "p2": a.p2_name,
          "orb": round(a.orbit, 4),
          "movement": getattr(a, "aspect_movement", None)}
         for a in natal.aspects),
        key=lambda x: x["orb"],
    )

    # 产物目录**必须显式给**：不再自动往桌面建「任务文件夹」（用户明确不要这种东西）。
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    stem = args.name.replace(" ", "_")

    wrapped: dict = {"params": params, "aspects": aspects}
    if degraded:
        # D5：降级必须留痕，且不掩盖原字段
        wrapped["degraded"] = degraded

    (outdir / f"{stem}_params.json").write_text(
        json.dumps(wrapped, ensure_ascii=False, indent=2), encoding="utf-8")

    base_text = render_text(params, aspects, degraded)
    # v1.2.0 新增段落（追加在尾部；上面本命段一个字节未动）：
    #  宫主星与接纳互容 + 断语模板索引（本命盘不给流年范围，故不含应期节点段）
    rulers_lines = render_classical.house_rulers_block(subject, width=66, bracket=False)
    recept_lines = render_classical.receptions_block(subject, width=66, bracket=False)
    tpl_lines = render_classical.template_index_block(subject, None, width=66, bracket=False)
    from lib import narrative as narrative_mod
    from lib import verdicts as verdicts_mod
    verdict_lines = narrative_mod.report_section(subject)
    vlist = verdicts_mod.build(subject)
    text = base_text.rstrip("\n") + "\n" + "\n".join(
        rulers_lines + recept_lines + tpl_lines + verdict_lines) + "\n"
    (outdir / f"{stem}_report.txt").write_text(text, encoding="utf-8")
    print(text)

    (outdir / f"{stem}_context.xml").write_text(to_context(natal), encoding="utf-8")
    (outdir / f"{stem}_llm_report.txt").write_text(
        ReportGenerator(natal).generate_report(max_aspects=15), encoding="utf-8")

    try:
        ChartDrawer(natal, chart_language="CN").save_svg(
            output_path=str(outdir), filename=f"{stem}_natal")
    except Exception as exc:
        print(f"\n星盘图生成失败（不影响其它产出）: {exc}")

    sens_lines: list[str] = []
    if args.time_sensitive is not None:
        from lib import sensitivity
        res = sensitivity.scan(
            name=args.name, date=args.date, time=args.time,
            lat=loc.lat, lng=loc.lng, tz=loc.tz,
            minutes=args.time_sensitive, step=args.step,
            city=args.city, nation=args.nation,
            house_system=hs)
        sens_text = sensitivity.render(res)
        print("\n" + sens_text)
        # v1.3.0 终审 🟡：结论此前只打到 stdout，不落盘 → 现在进 01-本命盘.md
        sens_lines = ["", "## 时间敏感扫描（`--time-sensitive`）", "",
                      f"- 扫描范围：±{args.time_sensitive} 分钟，步长 {args.step} 分钟",
                      "- 用途：出生时间不准时，看哪些结论会翻面（翻面的结论一律撤回）", ""]
        sens_lines += sens_text.splitlines()

    if args.verify:
        # 自检直接读刚落盘的 params.json：顺带验证「写出来的文件」本身自洽
        from lib import selfcheck
        res = selfcheck.verify_one(outdir / f"{stem}_params.json")
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print("\n" + selfcheck.render(res))
        if not res["ok"]:
            sys.exit(1)

    # v1.3.0 分层交付（**新增产物**；上面报告与 params/CSV/SVG 一个字节未动）：
    #   00-目录.md / 01-本命盘.md / 04-宫主星与接纳互容.md / 06-断语与解读.md /
    #   07-独立校验.md / 附论-精度与不确定性.md / chart-data.json / report.html
    from lib import dignity as dignity_mod
    from lib import layers as layers_mod
    from lib import selfcheck as selfcheck_mod
    from lib.version import skill_version

    ver_res = selfcheck_mod.verify_one(outdir / f"{stem}_params.json")
    cmd = (f'venv/Scripts/python.exe scripts/chart.py --name {args.name} '
           f'--date {args.date} --time {args.time} --lat {loc.lat} --lng {loc.lng} '
           f'--tz {loc.tz} --house-system {args.house_system}' + (' --assume-beijing-time' if args.assume_beijing_time else '')
           + (f' --time-sensitive {args.time_sensitive} --step {args.step}'
              if args.time_sensitive is not None else ''))
    layers_mod.write_layered(
        outdir, kind="chart", version=skill_version(), command=cmd,
        steps={
            "01": {"body": base_text.splitlines() + sens_lines,
                   "summary": "本命盘：星体/虚点、宫位与四轴、本命相位（事实层，逐行可核对）"
                              + ("；含时间敏感扫描" if sens_lines else ""),
                   "data_source": f"{stem}_params.json + 本命报告正文",
                   "command": cmd,
                   "selfcheck": [
                       "数据已过 `verify.py` 五项自检"
                       if ver_res["ok"] else "⚠ verify.py 未通过：" + str(ver_res.get("failed")),
                       "口径已声明（宫位制/黄道/容许度见附论口径表）"]},
            "04": {"body": rulers_lines + recept_lines,
                   "summary": "宫主星（古典庙主 + 现代守护星）与状态；接纳/互容（存在与生效分栏）",
                   "data_source": "chart-data.json#/classical（`lib/dignity.py`）",
                   "command": "无（由前序数据推导）",
                   "selfcheck": ["口径已印在正文（古典庙主 / 埃及界 / Lilly 计分）"]},
            "06": {"body": tpl_lines + narrative_mod.narrative(subject)
                   + narrative_mod.evidence_appendix(subject) + [
                "## agent 复核项（不影响脚本交付）", "",
                "- 上面 N 条断语由脚本按 `references/09` 五段式生成，**结论都指回 P2 的盘面事实**",
                "- 请按上方「已加载 references」清单**逐条摘 1–2 句关键句**（防假读门禁：只写文件名不算）",
                "- 复核：强度分项是否与盘面一致、反证条件是否已触发、应期是否满足「两套技法同指」",
                "- 未接入/引擎无实现的字段不得编造（清单见 `00-目录.md` 与附论）"],
                "summary": "断语与解读：依据 / 成立条件 / 反证条件（脚本只落骨架 + 模板索引，由 agent 填）",
                "data_source": "chart-data.json#/classical + references/09（模板）",
                "command": "无（解读层由 agent 生成）",
                "generator": layers_mod.GENERATOR_AGENT,
                "title_note": "本节是**解读层**：脚本只落骨架与「本盘适用模板索引」，内容由 agent 补齐。",
                "selfcheck": ["⛔ 待 agent 完成：断语依据 / 成立条件 / 反证条件 / references 关键句摘录"]},
            "07": {"body": selfcheck_mod.render(ver_res).splitlines() + [
                "", "## 产物闸门（运行时）", "",
                "- 判据：文件齐全 / 结构完整 / 无占位文本 / 降级三处留痕自洽 / **分层产物齐全**",
                "- 结论：见命令输出；未通过则任务**停在临时名**上（不会拿到终名）", "",
                "> 独立审查（审查不可代）：对外交付前，终审必须由**独立子代理**执行，"
                "结论追加到本节。"],
                "summary": "独立校验：`verify.py` 五项自检 + 产物闸门判据（事实层复核入口）",
                "data_source": "自检结果（`lib/selfcheck.py`）",
                "command": cmd + " --verify",
                "selfcheck": ["自检项与阈值见 `docs/maintenance.md` 与 `references/04`"]},
        },
        data={"birth": params.get("birth"), "config": params.get("config"),
              "location": {"source": loc.source, "lat": loc.lat, "lng": loc.lng,
                           "tz": loc.tz, "notes": loc.notes},
              "params": params, "aspects": aspects,
              "classical": dignity_mod.summary(subject),
              "validation": {"verify": ver_res}},
        title=f"星盘报告 · {args.name}",
        subtitle=f"本命盘（{args.date} {args.time}，{loc.tz}）· astro-chart v{skill_version()}",
        absent={"02": "只排本命盘，未生成流年天象（用 `scripts/forecast.py` 可生成）",
                "03": "同上：本任务未包含次限",
                "05": "同上：应期节点需要年份范围（用 `scripts/forecast.py`）"},
        appendix=layers_mod.appendix_md(params=params, kind="chart",
                                        version=skill_version(),
                                        degraded=degraded,
                                        tz_source=loc.source,
                                        loc_notes=[n for n in loc.notes
                                                   if n.startswith("出生地经度")]),
        degraded=degraded,
        paths=(outdir / f"{stem}_params.json",))

    # ⑧ 产物完整性闸门：产物都落盘之后才查；不通过就以退出码 1 结束（不交付）
    chk = product_check.check_products(outdir)
    if not chk.ok:
        print("\n" + product_check.render(chk))
        print("\n产物检查未通过：**不交付**（修完再重跑）。")
        sys.exit(exitcodes.FAIL)
    print(f"产物完整性检查: 通过（{chk.kind}，{len(chk.warnings)} 项警告）")

    print(f"\n产出目录: {outdir.resolve()}")


if __name__ == "__main__":
    main()
