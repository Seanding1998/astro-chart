#!/usr/bin/env python3
"""
排单张本命盘，输出结构化参数 + 文本报告 + XML + SVG 图。

用法:
  python chart.py --name 张三 --date 1990-01-20 --time 09:20 \
      --lat 34.7466 --lng 113.6254 --tz Asia/Shanghai --city 郑州 --nation CN

产出（**必须**用 `--outdir` 指定目录；脚本不自己建目录、不改名）:
  <名字>_params.json   机器可读的完整参数
  <名字>_report.md    中文文本报告
  <名字>_context.xml   事实性 XML，喂 LLM 用（不含解读）
  <名字>_本命盘.svg   星盘图
  00-目录.md / 01-本命盘.md / 04-… / 06-… / 07-独立校验.md / 附论-…md /
  chart-data.json / 报告数据.json / report.html（分层交付）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import ephemeris as eph_mod  # noqa: E402
eph_mod.install_default_backend()     # v1.9.0：默认 C 后端（须先于 import kerykeion）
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
    from lib import frames

    b, cfg = params["birth"], params["config"]
    tradition = cfg.get("tradition") or frames.DEFAULT_TRADITION
    whole_sign = tradition in frames.WHOLE_SIGN_TRADITIONS
    L = ["=" * 66, f"  {b['name']} — 本命盘参数", "=" * 66,
         f"  出生: {b['local_datetime']}  (UTC {b['utc_datetime']})",
         f"  经纬: {b['latitude']}, {b['longitude']}   时区: {b['timezone']}",
         f"  儒略日: {b['julian_day']}   "
         f"{'日盘' if params['diurnal'] else '夜盘'}",
         f"  黄道: {cfg['zodiac_type']}  宫位制: {cfg['house_system']}"]
    # v1.22.0：默认 modern＝只出现代盘；dual/classical 才印两张盘的分工。
    # 行星位置各流派完全 same，差的是「宫位」与「相位」两套坐标——不写这句，读者会以为两处数字打架。
    if tradition == frames.TRADITION_DUAL:
        L.append(f"  现代盘: {cfg['house_system']} + 引擎 orb 相位"
                 f"（01 本命盘 / 流年 / 次限 等段）")
        L.append("  古典盘: 整宫制（上升星座起算，自算）+ 整宫相位"
                 "（04 宫主星 / 古典判定 / 06 断语 等段）")
        L.append("  ⓘ 两盘的**行星位置完全相同**（同一批星历数值），"
                 "只有「落宫」与「相位口径」不同；古典题读古典盘、现代题读现代盘")
    elif whole_sign:
        L.append("  流派: classical —— 全产物按**整宫制 + 整宫相位**（自算）")
    else:
        L.append(f"  流派: modern —— 现代盘（{cfg['house_system']} + 引擎 orb 相位）；"
                 "04/06 的古典技法段按**现代坐标**印，是口径对照版，不作古典结论")
        L.append("  ⓘ 要古典盘（整宫制 + 整宫相位）加 `--tradition classical`；"
                 "要两盘对照加 `--tradition dual`")
    if degraded:
        L.append(f"  ⚠ 数据降级: {', '.join(degraded['affected_points'])}"
                 f"（{degraded['reason']}）")
    asc_sign = params.get("houses", {}).get("1宫", {}).get("sign")
    head = ("  " + pad("天体", 10) + pad("星座", 6) + pad("度数", 9, ">")
            + "  " + pad("宫位", 14) + pad("逆行", 6))
    if whole_sign:
        head += pad("整宫宫位", 10)
    L += ["", "-" * 66, "  行星 / 虚点", "-" * 66, head]

    for p in params["planets"].values():
        # ⚠ 旧列宽**一个字符都不动**（表头 14／行内 10／逆行 6，原样保留）：
        # `test_appended_sections_do_not_touch_old_lines` 拿 v1.1.0 冻结报告比对「只追加」，
        # 整宫那列只能**接在行尾**。
        line = ("  " + pad(p.get("name_cn", p["name"]), 10)
                + pad(p["sign_cn"], 6)
                + pad(f"{p['degree_in_sign']:.2f}", 9, ">") + "  "
                + pad(HOUSE_LABEL_CN.get(p["house"] or "",
                                         (p["house"] or "").replace("_", " ")), 10)
                + pad("是" if p["retrograde"] else "", 6))
        if whole_sign:
            h = frames.whole_sign_house_of_sign(asc_sign or "", p["sign"])
            line += pad(f"第 {h} 宫" if h else "—", 10)
        L.append(line)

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
    from lib import console, frames
    console.utf8_console()
    ap = console.parser("排出西方占星本命盘参数")
    ap.add_argument("--name", default="命盘")
    ap.add_argument("--date", default=None, help="YYYY-MM-DD（除 --republish-layers 外必填）")
    ap.add_argument("--time", default=None, help="当地钟表时间 HH:MM（除 --republish-layers 外必填）")
    ap.add_argument("--lat", type=float, default=None, help="纬度（可与 --city 二选一）")
    ap.add_argument("--lng", type=float, default=None, help="经度（可与 --city 二选一）")
    ap.add_argument("--tz", default=None, help="IANA 时区；不给则用 --city 查表")
    ap.add_argument("--city", default=None, help="出生城市（查表拿经纬度与时区）")
    ap.add_argument("--nation", default=None, help="仅标注用")
    ap.add_argument("--assume-beijing-time", action="store_true",
                    help="用户确认按北京时间（UTC+8）处理时用；会在产物里留痕并提示经度差")
    ap.add_argument("--house-system", default=None,
                    help="P=Placidus（现代默认）、W=整宫、A=等分、K=Koch…；"
                         "不给则按 --tradition 取默认（modern→P，classical→W，dual→P）")
    ap.add_argument("--tradition", default=frames.DEFAULT_TRADITION,
                    metavar="modern|classical|dual",
                    help="流派坐标系。**默认 modern＝只出现代盘**（Placidus + 引擎 orb 相位）。"
                         "要古典盘（整宫制 + 整宫相位 + 04/05/06 古典技法段）加 classical；"
                         "要两盘对照加 dual。"
                         "classical 未显式给 --house-system 时默认 W。"
                         "古典技法一律按这里选的坐标系取数；modern 下 04/06 是**现代坐标的对照版**，"
                         "不能当古典结论引用")
    ap.add_argument("--outdir", default=None,
                    help="产物目录；不给则在桌面建 <今天>_<盘名>/（顶层放报告、_scratch/ 放工程文件）")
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
    ap.add_argument("--republish-layers", action="store_true",
                    help="只重渲染 report.html 与行数登记（agent 补齐 06 后用），不重算数值")
    ap.add_argument("--gender", default=None,
                    help="只写进报告抬头与文件名后缀的提示；日/夜盘由出生时刻判定，与性别无关（不给则不写）")
    # v1.14.0：重置盘（relocated）——给了新地点才出这一段（行星黄经不变，只重算宫位与四轴）
    ap.add_argument("--relocate-city", default=None,
                    help="重置盘：现居城市（查表拿经纬度与时区）；与 --relocate-lat/--relocate-lng 二选一")
    ap.add_argument("--relocate-lat", type=float, default=None, help="重置盘：现居地纬度")
    ap.add_argument("--relocate-lng", type=float, default=None, help="重置盘：现居地经度")
    ap.add_argument("--relocate-tz", default=None,
                    help="重置盘：现居地时区；不给＝沿用出生地时区（UT 不变，只是钟表表示）")
    args = console.parse(ap)

    # v1.6.0（A7）：--republish-layers —— 只重渲染报告与行数登记，**不重算任何数值**。
    # 典型用法：agent 补齐 06 的 references 摘录后，一条命令让 report.html 跟上，
    # 不再出现「HTML 是旧版 06」的陈旧副本（F-20 / F-24）。
    if args.republish_layers:
        from lib import report_render
        if not args.outdir:
            print("--republish-layers 必须配 --outdir（要重渲染的是别处已存在的产物目录）",
                  file=sys.stderr)
            sys.exit(exitcodes.INPUT)
        res = report_render.republish(Path(args.outdir))
        for c in res.get("republished") or []:
            print(f"↻ 已回写 {c}")
        for w in res.get("warnings") or []:
            print(f"⚠ {w}")
        for e in res.get("errors") or []:
            print(f"❌ {e}")
        if res.get("errors"):
            sys.exit(exitcodes.FAIL)
        print(f"重渲染完成（未重算数值）: {Path(args.outdir) / report_render.HTML_FILE}")
        return

    if not args.date or not args.time:
        ap.print_usage(sys.stderr)
        print("chart.py: --date 与 --time 是必填（只有 --republish-layers 可以不给）",
              file=sys.stderr)
        sys.exit(exitcodes.INPUT)

    # 输入校验放在首检**之前**：与 forecast.py 一致，坏参数一律给 INPUT(3)。
    # （终审 N-N1：原先首检在前，环境没就绪时同一个「日期写错」会得到 2 ENV，契约不一致。）
    y, mo, d = inputs.date_tuple(args.date)
    h, mi = inputs.time_tuple(args.time)
    # v1.20.0：流派（坐标系）先定，再决定宫位制的默认值——用户显式给的 --house-system 永远优先。
    try:
        frames.set_tradition(args.tradition)
    except frames.TraditionError as exc:
        print(f"chart.py: {exc}", file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    args.tradition = frames.get_tradition()
    if args.house_system is None:
        args.house_system = frames.default_house_system()
    hs = inputs.house_system(args.house_system)   # 非法 id → INPUT(3)，不抛裸 traceback
    # v1.6.0（C5）：三条以前会漏成「1 + traceback」的输入，现统一 INPUT(3)
    args.name = inputs.name_token(args.name)
    if args.tz:
        inputs.timezone_name(args.tz)
    if args.time_sensitive is not None:
        args.step = inputs.step_minutes(args.step)

    # 出生地：显式经纬度优先；否则查城市表；查不到就把「该反问用户什么」原样交出去
    from lib import cities
    try:
        loc = cities.resolve(city=args.city, lat=args.lat, lng=args.lng, tz=args.tz,
                             assume_beijing=args.assume_beijing_time,
                             when=f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}")
    except cities.NeedInput as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    for note in loc.notes:
        print(f"地点：{note}")

    eph_mod.quiet(args.verbose)
    # v1.7.0（审计 P1-5 结案）：历史 LMT 统一到 tzdata 口径（`lib/civil_time.py`）。
    # 装不上就**吼出来**，不许静默退回 kerykeion 的「经度/15」——那会让 verify 的「时区」项 FAIL。
    from lib import civil_time
    _ct = civil_time.install()
    if args.verbose or not _ct["installed"]:
        print(civil_time.render_status())
    # 首检闸门：未过则 exit 2（除非 --allow-degraded）
    import preflight
    gate_degraded = preflight.gate(args.allow_degraded)

    # v1.6.0（C3 / 审计 P0-4）：**星历覆盖边界要明确报 INPUT，不许静默丢行星**。
    # v1.5.0：1850-01-01 会让引擎返回 None 的 neptune/pluto，`extract` 里的
    # `if not p: continue` 静默跳过 → params 只剩 10 个天体、`degraded=None`、
    # 报告标题仍写「完整本命盘」，随后 `KeyError: 'neptune'`；2150-01-01 则是
    # 未捕获的 KerykeionException。两种情况都违反硬规则 9。
    try:
        subject = AstrologicalSubjectFactory.from_birth_data(
            name=args.name, year=y, month=mo, day=d, hour=h, minute=mi,
            lng=loc.lng, lat=loc.lat, tz_str=loc.tz,
            city=args.city, nation=args.nation,
            online=False,
            houses_system_identifier=hs,
        )
    except Exception as exc:
        msg = str(exc)
        print(f"排盘失败（{type(exc).__name__}）：{msg}", file=sys.stderr)
        if any(k in msg.lower() for k in ("coverage", "outside", "leb", "not available")):
            print("→ 出生时刻**超出星历覆盖区间**：实测可用区间 1850-01-02 … 2149-12-31。",
                  file=sys.stderr)
        print("按退出码契约，这属于 INPUT(3)（参数超出可算范围），不是数据没过自检。",
              file=sys.stderr)
        sys.exit(exitcodes.INPUT)

    # 凯龙：libephemeris 缺 body 15，退化成 Keplerian 近似（实测差 0.56~3.59 角分）。
    # 主行星/宫位不换引擎（它们与星历一致到 0.0065 角分），只把凯龙换成 se1。
    degraded = gate_degraded or eph_mod.apply_chiron(subject)

    raw = subject.model_dump()
    _missing = [k for k in MAIN_POINTS if not raw.get(k)]
    # 凯龙单独处理：某些后端（`KERYKEION_BACKEND=swisseph`）根本不返回它，
    # 那不是「超出星历覆盖」，而是**后端能力**问题 → 记降级（硬规则 9 的三处留痕），
    # 不能拿「超出覆盖区间」这句误导性的 INPUT(3) 把人赶走。
    _chiron_missing = "chiron" in _missing
    _missing = [k for k in _missing if k != "chiron"]
    if _missing:
        print(f"引擎没有返回这些天体：{_missing}", file=sys.stderr)
        print("→ 出生时刻**超出星历覆盖区间**：实测可用区间 1850-01-02 … 2149-12-31。"
              "缺天体的「完整本命盘」不许落盘（硬规则 9：不许静默降级）。", file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    if _chiron_missing and not degraded:
        degraded = {"affected_points": ["凯龙（当前引擎后端未返回该天体）"],
                    "reason": "chiron-unavailable-by-backend"}
    params = extract(subject, raw)
    # v1.6.0（P1-10）：把四柱**落盘**——「五项自检」里的四柱一项据此才有对照物
    # （v1.5.0 该检查恒 True，而 params 里没有任何四柱字段）。
    from lib import selfcheck as _selfcheck
    params["sizhu"] = {k: v for k, v in _selfcheck.four_pillars(params).items()
                       if k != "detail"}
    # v1.6.0（C1）：把**实际使用的宫位制 id**记进 params——自检与闸门据此复算，
    # 不再靠宫位制显示名反查（那是 P0-2 假 FAIL 的根因之一）。
    params["config"]["house_system_id"] = hs
    # v1.20.0：流派坐标必须落盘——报告抬头与各处段头都要靠它说明「读的是哪张盘」
    params["config"]["tradition"] = args.tradition
    params["config"]["classical_coordinate"] = (
        "whole_sign+sign_aspect" if frames.is_whole_sign()
        else "engine+engine_orb")
    # v1.6.0（C2 / P0-3）：**写盘前核对引擎真的用了我们要的宫位制**。
    # 高纬（实测 lat 66.57 起）kerykeion 会静默换成 Porphyry 而 config 仍写 Placidus，
    # 于是报告谎报宫位制、闸门根本没跑、退出码 1 还把 agent 引向「去查数据」。
    # 现在：如实记下实际用制，并按硬规则 9 走降级三处留痕。
    from lib import selfcheck as _sc
    _hs_used = _sc.detect_used_house_system(params)
    if not _hs_used["ok"]:
        params["config"]["house_system_actual"] = _hs_used["actual"]
        _pt = (f"宫位制（请求 {_hs_used['requested']}，"
               f"实际 {_hs_used['actual'] or '未知'}）")
        if degraded:
            degraded["affected_points"] = list(degraded.get("affected_points") or []) + [_pt]
            degraded["reason"] = (f"{degraded.get('reason', '')}；"
                                  f"house-system-silent-switch: {_hs_used['note']}")
        else:
            degraded = {"affected_points": [_pt],
                        "reason": f"house-system-silent-switch: {_hs_used['note']}"}

    # v1.14.0：重置盘（relocated）——**必须在写 `_params.json` 之前算**，否则机读字段落不了盘。
    # 口径：同一出生时刻（UT 不变）换到新地点；行星黄经不变，重算的是宫位/四轴/上升派生的阿拉伯点。
    relocated: dict | None = None
    if args.relocate_city or (args.relocate_lat is not None and args.relocate_lng is not None):
        from lib import relocated as relocated_mod
        try:
            rloc = cities.resolve(city=args.relocate_city, lat=args.relocate_lat,
                                  lng=args.relocate_lng, tz=args.relocate_tz,
                                  assume_beijing=False,
                                  when=str(params["birth"]["local_datetime"])[:16])
        except cities.NeedInput as exc:
            print(f"重置盘地点不可用：{exc}", file=sys.stderr)
            sys.exit(exitcodes.INPUT)
        relocated = relocated_mod.relocate(
            subject, lat=rloc.lat, lng=rloc.lng, tz=rloc.tz,
            city=args.relocate_city, nation=args.nation)
        params["relocated"] = relocated

    natal = ChartDataFactory.create_natal_chart_data(subject)
    aspects = sorted(
        ({"aspect": a.aspect, "aspect_degrees": a.aspect_degrees,
          "p1": a.p1_name, "p2": a.p2_name,
          "orb": round(a.orbit, 4),
          "movement": getattr(a, "aspect_movement", None)}
         for a in natal.aspects),
        key=lambda x: x["orb"],
    )

    # 产物目录：给了 --outdir 就用它；没给则在**桌面**建 <今天>_<盘名>/（v1.10.0）。
    outdir = inputs.resolve_outdir(args.outdir, kind="chart", name=args.name)
    outdir.mkdir(parents=True, exist_ok=True)
    stem = args.name.replace(" ", "_")

    wrapped: dict = {"params": params, "aspects": aspects}
    if degraded:
        # D5：降级必须留痕，且不掩盖原字段
        wrapped["degraded"] = degraded

    (outdir / f"{stem}_params.json").write_text(
        json.dumps(wrapped, ensure_ascii=False, indent=2), encoding="utf-8")

    base_text = render_text(params, aspects, degraded)
    # v1.8.0 新增段落：格局（事实层——只写结构判据，含义在 references/格局速查.md）
    from lib import patterns as patterns_mod
    patterns = patterns_mod.detect(subject)
    base_text = base_text.rstrip("\n") + "\n" + "\n".join(patterns_mod.report_block(patterns))
    # v1.2.0 新增段落（追加在尾部；上面本命段一个字节未动）：
    #  宫主星与接纳互容 + 断语模板索引（本命盘不给流年范围，故不含应期节点段）
    rulers_lines = render_classical.house_rulers_block(subject, width=66, bracket=False)
    recept_lines = render_classical.receptions_block(subject, width=66, bracket=False)
    # v1.12.0 新增：得宗派/生命主/气质 + 围攻/传光/东西方与速度/月亮空亡（references/11–14 接线）
    judge_lines = render_classical.judge_block(subject, width=66, bracket=False)
    struct_lines = render_classical.structure_block(subject, width=66, bracket=False)
    tpl_lines = render_classical.template_index_block(subject, None, width=66, bracket=False)
    from lib import classical as classical_mod
    classical_summary = classical_mod.summary(subject)
    # v1.14.0：重置盘段（跟着 01 本命段走；数值在写 `_params.json` 之前已算好）
    reloc_lines: list[str] = []
    if relocated is not None:
        from lib import relocated as relocated_mod
        reloc_lines = relocated_mod.render_block(relocated, width=66, bracket=False)
        base_text = base_text.rstrip("\n") + "\n" + "\n".join(reloc_lines)
    from lib import narrative as narrative_mod
    from lib import verdicts as verdicts_mod
    verdict_lines = narrative_mod.report_section(subject)
    vlist = verdicts_mod.build(subject)
    from lib import layers as layers_mod
    # v1.27-N12：继续深测里的“下一条命令”必须保留本次实际出生参数/流派/宫制。
    _cmd_ctx = {"name": args.name, "date": args.date, "time": args.time,
                "lat": loc.lat, "lng": loc.lng, "tz": loc.tz,
                "tradition": args.tradition, "house_system": hs}
    guide_lines = layers_mod.guide_text(kind="chart", cmd_context=_cmd_ctx)
    text = base_text.rstrip("\n") + "\n" + "\n".join(
        rulers_lines + recept_lines + judge_lines + struct_lines
        + tpl_lines + verdict_lines + guide_lines) + "\n"
    (outdir / f"{stem}_report.md").write_text(text, encoding="utf-8")
    print(text)

    (outdir / f"{stem}_context.xml").write_text(to_context(natal), encoding="utf-8")
    (outdir / f"{stem}_llm_report.md").write_text(
        ReportGenerator(natal).generate_report(max_aspects=15), encoding="utf-8")

    try:
        ChartDrawer(natal, chart_language="CN").save_svg(
            output_path=str(outdir), filename=f"{stem}_本命盘")
    except Exception as exc:
        print(f"\n星盘图生成失败（不影响其它产出）: {exc}")

    # v1.20.0：两张盘各一个子目录（导读 + 本命盘图 + 整宫相位表）。
    # 必须在 `layers.refresh_toc` **之前**写——目录登记是「目录 = 磁盘」双向判据。
    from lib import twins
    twins_result = twins.write(outdir, birth=params["birth"],
                               house_system_id=hs, stem=stem, kind="chart")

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
    from lib import report_render as report_render_mod
    from lib import selfcheck as selfcheck_mod
    from lib.version import skill_version

    ver_res = selfcheck_mod.verify_one(outdir / f"{stem}_params.json")
    # v1.7.0（首轮独立审查 S3.1）：命令必须**照抄可复跑**——原来缺 `--outdir`（argparse
    # required，照抄直接 exit 3）与 `--city`（查表定位的产物缺它就复现不了定位路径）。
    cmd = (f'venv/Scripts/python.exe scripts/chart.py --name {args.name} '
           f'--date {args.date} --time {args.time} --lat {loc.lat} --lng {loc.lng} '
           f'--tz {loc.tz} --house-system {hs} --tradition {args.tradition}'
           + (f' --city {args.city}' if args.city else '')
           + (f' --nation {args.nation}' if args.nation else '')
           + (' --assume-beijing-time' if args.assume_beijing_time else '')
           + (f' --time-sensitive {args.time_sensitive} --step {args.step}'
              if args.time_sensitive is not None else '')
           + ' --outdir "<产物目录>"')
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
            "04": {"body": rulers_lines + recept_lines + judge_lines + struct_lines,
                   "summary": "宫主星（古典庙主 + 现代守护星）与状态；接纳/互容（存在与生效分栏）；"
                              "得宗派/生命主/气质；围攻/传光/东西方与速度/月亮空亡",
                   "data_source": "chart-data.json#/classical（`lib/dignity.py`、`lib/classical.py`）",
                   "command": "无（由前序数据推导）",
                   "selfcheck": ["口径已印在正文（古典庙主 / 埃及界 / Lilly 计分 / "
                                 "五生命点计分 / sect 三层次 / 气质取点 / 传光收光口径）"]},
            "06": {"body": tpl_lines + narrative_mod.verdict_body(subject),
                   "summary": "断语与解读：依据 / 成立条件 / 反证条件（脚本生成底稿与五段式）",
                   "data_source": "chart-data.json#/classical + references/09（模板）",
                   "command": "无（由断语模板与盘面数据推导）",
                   "generator": layers_mod.GENERATOR_MIXED,
                   "title_note": "本节**底稿由脚本生成**（判据／强度／应期／锚点）；"
                                 "解读与 references 摘录按交付流程补齐。",
                   "selfcheck": ["底稿已生成；解读与 references 摘录由交付流程补齐"]},
            "07": {"body": selfcheck_mod.render(ver_res).splitlines() + [
                "", "## 产物闸门（运行时）", "",
                layers_mod.DELIVERY_GATE_NOTE,
                "- 结论：见命令输出；未通过即 `exit 1`，**不交付**（修完再重跑）",
                *report_render_mod.review_section()],
                "summary": "独立校验：`verify.py` 五项自检 + 产物闸门判据（事实层复核入口）",
                "data_source": "自检结果（`lib/selfcheck.py`）",
                "command": cmd + " --verify",
                "selfcheck": ["自检项与阈值见 `docs/maintenance.md`；五项自检由 `scripts/verify.py` 执行"]},
            "08": {"body": layers_mod.guide_md(kind="chart", cmd_context=_cmd_ctx).splitlines(),
                   "summary": "继续深测：本次覆盖了什么、再补哪些输入能解锁什么、下一条命令",
                   "data_source": "本产物目录（覆盖清单）＋ `SKILL.md` 路由表",
                   "command": "无（引导回路；命令见本节表内）",
                   "selfcheck": ["覆盖清单与本产物实际产出一致（13 主题 + 事实层）"]},
        },
        data={"birth": params.get("birth"), "config": params.get("config"),
              "location": {"source": loc.source, "lat": loc.lat, "lng": loc.lng,
                           "tz": loc.tz, "notes": loc.notes},
              "params": params, "aspects": aspects, "patterns": patterns,
              "classical": {**dignity_mod.summary(subject), "judgement": classical_summary},
              "relocated": relocated,
              "validation": {"verify": ver_res}},
        title=f"星盘报告 · {args.name}",
        subtitle=(f"本命盘（{args.date} {args.time}，{loc.tz}）"
                  + (f" · {args.gender}" if args.gender else "")
                  + f" · astro-chart v{skill_version()}"),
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
    # v1.8.4：把目录里**还没登记**的产物补进 00-目录.md（扫描目录，不会漂移）
    layers_mod.refresh_toc(outdir, kind="chart")
    chk = product_check.check_products(outdir, stage="draft")
    if not chk.ok:
        print("\n" + product_check.render(chk))
        print("\n产物检查未通过：**不交付**（修完再重跑）。")
        sys.exit(exitcodes.FAIL)
    print(f"草稿产物完整性检查: 通过（{chk.kind}，{len(chk.warnings)} 项警告）")
    if twins.render_status(twins_result):
        print(twins.render_status(twins_result))

    # v1.6.0（C11 / R11）：**自检结果必须影响退出码**。
    # v1.5.0 只在显式 `--verify` 时 exit 1，默认路径可以把一份自带「结论：FAIL」页的
    # 产物 exit 0 交出去，与「数据没过 verify 不得进入解读」的硬规则 5 冲突。
    if not ver_res["ok"]:
        print(f"\n数据自检未通过：{ver_res.get('failed')}")
        print("按硬规则 5，数据没过 verify 不得交付——产物已落盘，但本次 **exit 1**。")
        sys.exit(exitcodes.FAIL)

    print(f"\n产出目录: {outdir.resolve()}")


if __name__ == "__main__":
    main()
