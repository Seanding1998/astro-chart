"""时空次限：只推进 Davison 真实盘，并与其自身本命盘比较。"""
from __future__ import annotations

from lib.composite import POINTS, _factory
from lib.report import POINT_CN, SIGN_CN

TITLE = "时空次限（Davison 的次限）"
TIGHT_ORB = 1.0
FACT_ORB = 3.0


def series(a, b, start_year: int, end_year: int, *, name: str) -> dict:
    """每年一切片；引擎 3° 结果留作事实层，判读仅取 1° 内。"""
    from kerykeion import SecondaryProgressionFactory

    davison = _factory(a, b, name=name).get_davison_composite_subject_model()
    years = []
    for year in range(start_year, end_year + 1):
        result = SecondaryProgressionFactory.compute_full(davison, target_year=year)
        aspects = [x.model_dump() for x in result.progressed_to_natal_aspects]
        tight = sorted((x for x in aspects if abs(float(x["orb"])) <= TIGHT_ORB),
                       key=lambda x: abs(float(x["orb"])))
        progressed = result.progressed_subject
        planets = {key: _point(getattr(progressed, key)) for key in POINTS}
        years.append({
            "year": year,
            "target_utc_datetime": f"{year:04d}-01-01T00:00:00+00:00",
            "progressed_datetime": progressed.iso_formatted_local_datetime,
            "progressed_utc_datetime": progressed.iso_formatted_utc_datetime,
            "planets": planets,
            "sun": planets["sun"],
            "moon": planets["moon"],
            "fact_aspects": aspects,
            "tight_aspects": tight,
        })
    return {
        "basis": "Davison 真实盘本身",
        "comparison": "时空次限 ↔ 时空盘本命",
        "davison_utc_datetime": davison.iso_formatted_utc_datetime,
        "start_year": start_year, "end_year": end_year,
        "fact_orb": FACT_ORB, "tight_orb": TIGHT_ORB,
        "slice": "每年一个切片",
        "years": years,
    }


def _point(point) -> dict:
    return {"name": point.name,
            "name_cn": POINT_CN.get(point.name, point.name),
            "sign_cn": SIGN_CN.get(point.sign, point.sign),
            "degree_in_sign": round(float(point.position), 6),
            "abs_pos": round(float(point.abs_pos), 6),
            "retrograde": bool(point.retrograde)}


def render_block(data: dict, *, width: int = 72) -> list[str]:
    """将机读结果排成合盘事实段，保留明确的比较方向。"""
    from lib.mdtable import table as md_table
    from lib.render_classical import _head

    lines = _head(TITLE, width, True, "05-7.2")
    lines += ["  口径：时空盘是真实盘（有独立时刻），所以可推进；"
              "对时空盘（Davison）本身做次限；比较对象为"
              "**时空次限 ↔ 时空盘本命**，不混入两位当事人的本命盘。",
              "  目标年按 1 月 1 日 00:00 UTC 取切片，出生后 1 天映射现实 1 年；"
              "引擎默认 3.0° 仅作事实层；判读沿用次限 **1.0° 紧容许度**筛选，"
              "不套本命 6°/8°；每年一个切片。十颗行星的完整位置见机读字段。",
              "  组合次限不做：中点盘没有独立时刻，不能直接推进。",
              "  地理中点可能落在无意义处；本段只列盘象事实，不直接判关系事件。"]
    rows = []
    for item in data["years"]:
        rows.append([item["year"], item["progressed_datetime"][:16].replace("T", " "),
                     item["sun"]["sign_cn"], item["moon"]["sign_cn"],
                     len(item["fact_aspects"]), len(item["tight_aspects"])])
    lines += md_table(["年份", "次限盘时刻", "太阳", "月亮", "事实相位≤3°", "紧相位≤1°"], rows)
    for item in data["years"]:
        lines.append(f"  {item['year']} 年紧相位（时空次限 → 时空盘本命）：")
        tight = item["tight_aspects"]
        if not tight:
            lines.append("    无 ≤1.0° 相位")
            continue
        lines += md_table(["次限点", "相位", "时空盘本命点", "误差°"],
                          [[POINT_CN.get(x["progressed_point"], x["progressed_point"]),
                            x["aspect"], POINT_CN.get(x["natal_point"], x["natal_point"]),
                            f"{abs(float(x['orb'])):.2f}"] for x in tight])
    return lines
