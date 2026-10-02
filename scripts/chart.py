#!/usr/bin/env python3
"""
排单张本命盘，输出结构化参数 + 文本报告 + XML + SVG 图。

用法:
  python chart.py --name 张三 --date 1990-01-20 --time 12:07 \
      --lat 34.7466 --lng 113.6254 --tz Asia/Shanghai --city 彭泽 --nation CN

产出（默认当前目录，可用 --outdir 改）:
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

from kerykeion import (
    AstrologicalSubjectFactory,
    ChartDataFactory,
    ChartDrawer,
    ReportGenerator,
    to_context,
)

SIGN_CN = {
    "Ari": "白羊", "Tau": "金牛", "Gem": "双子", "Can": "巨蟹",
    "Leo": "狮子", "Vir": "处女", "Lib": "天秤", "Sco": "天蝎",
    "Sag": "射手", "Cap": "摩羯", "Aqu": "水瓶", "Pis": "双鱼",
}

POINT_CN = {
    "Sun": "太阳", "Moon": "月亮", "Mercury": "水星", "Venus": "金星",
    "Mars": "火星", "Jupiter": "木星", "Saturn": "土星", "Uranus": "天王星",
    "Neptune": "海王星", "Pluto": "冥王星", "Chiron": "凯龙星",
    "True_North_Lunar_Node": "北交点", "True_South_Lunar_Node": "南交点",
    "Ascendant": "上升", "Medium_Coeli": "天顶",
    "Descendant": "下降", "Imum_Coeli": "天底",
}

HOUSE_LABEL_CN = {
    "First_House": "第一宫", "Second_House": "第二宫", "Third_House": "第三宫",
    "Fourth_House": "第四宫", "Fifth_House": "第五宫", "Sixth_House": "第六宫",
    "Seventh_House": "第七宫", "Eighth_House": "第八宫",
    "Ninth_House": "第九宫", "Tenth_House": "第十宫",
    "Eleventh_House": "第十一宫", "Twelfth_House": "第十二宫",
}

MAIN_POINTS = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
               "uranus", "neptune", "pluto", "chiron", "true_north_lunar_node"]

HOUSE_KEYS = ["first_house", "second_house", "third_house", "fourth_house",
              "fifth_house", "sixth_house", "seventh_house", "eighth_house",
              "ninth_house", "tenth_house", "eleventh_house", "twelfth_house"]

HOUSE_CN = ["一", "二", "三", "四", "五", "六",
            "七", "八", "九", "十", "十一", "十二"]

ASPECT_CN = {
    "conjunction": "合", "opposition": "冲", "square": "刑",
    "trine": "三合", "sextile": "六合", "quincunx": "梅花",
    "semi-sextile": "半合", "semi-square": "半刑",
    "sesquiquadrate": "补八分", "quintile": "五分", "biquintile": "双五分",
}

MOVEMENT_CN = {"Applying": "入相", "Separating": "出相"}


def w(s: str) -> int:
    """显示宽度：中日韩字符占 2 列"""
    return sum(2 if ord(c) > 0x2E80 else 1 for c in s)


def pad(s: str, width: int, align: str = "<") -> str:
    gap = max(0, width - w(s))
    if align == ">":
        return " " * gap + s
    return s + " " * gap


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
    ap = argparse.ArgumentParser(description="排出西方占星本命盘参数")
    ap.add_argument("--name", default="命盘")
    ap.add_argument("--date", required=True, help="YYYY-MM-DD")
    ap.add_argument("--time", required=True, help="当地钟表时间 HH:MM")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lng", type=float, required=True)
    ap.add_argument("--tz", required=True, help="IANA 时区")
    ap.add_argument("--city", default=None, help="仅标注用")
    ap.add_argument("--nation", default=None, help="仅标注用")
    ap.add_argument("--house-system", default="P", help="P=Placidus")
    ap.add_argument("--outdir", default=".")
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
    args = ap.parse_args()

    eph_mod.quiet(args.verbose)
    # 首检闸门：未过则 exit 2（除非 --allow-degraded）
    import preflight
    gate_degraded = preflight.gate(args.allow_degraded)

    y, mo, d = (int(x) for x in args.date.split("-"))
    h, mi = (int(x) for x in args.time.split(":"))

    subject = AstrologicalSubjectFactory.from_birth_data(
        name=args.name, year=y, month=mo, day=d, hour=h, minute=mi,
        lng=args.lng, lat=args.lat, tz_str=args.tz,
        city=args.city, nation=args.nation,
        online=False,
        houses_system_identifier=args.house_system,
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

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    stem = args.name.replace(" ", "_")

    wrapped: dict = {"params": params, "aspects": aspects}
    if degraded:
        # D5：降级必须留痕，且不掩盖原字段
        wrapped["degraded"] = degraded

    (outdir / f"{stem}_params.json").write_text(
        json.dumps(wrapped, ensure_ascii=False, indent=2), encoding="utf-8")

    text = render_text(params, aspects, degraded)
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

    if args.time_sensitive is not None:
        from lib import sensitivity
        res = sensitivity.scan(
            name=args.name, date=args.date, time=args.time,
            lat=args.lat, lng=args.lng, tz=args.tz,
            minutes=args.time_sensitive, step=args.step,
            city=args.city, nation=args.nation,
            house_system=args.house_system)
        print("\n" + sensitivity.render(res))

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

    print(f"\n产出目录: {outdir.resolve()}")


if __name__ == "__main__":
    main()
