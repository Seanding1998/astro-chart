"""组合盘（中点盘 composite）与时空盘（Davison）——v1.17.0 接线。

判据在 `references/05-合盘.md` §7.1 与 `references/10-盘型选择与优先级.md` §3.4。
数值全部交给引擎 `kerykeion.composite_subject.CompositeSubjectFactory`，本模块只做整理与口径声明。

**两张盘的性质完全不同，口径必须分开印**：

- **中点盘（composite）**：两盘黄经取中点合成一张**抽象盘**。它**没有自己的时刻与纬度**
  （引擎注释原文：*A midpoint composite has no latitude of its own*），也就是**没有独立的儒略日**——
  所以**不能拿它做推运**（次限/三限都不行；正确路子是「双方各自推运，再取中点」，属自研口径）。
  抽象盘还可能给出**现实中不可能的位置**：本模块用「水星／金星与太阳的最大距角」当场核一遍
  （水星约 28°、金星约 46–48°），越界就写进 `abstract_warnings`，报告里逐条印出。
- **时空盘（Davison）**：取**时间中点**与**地理中点**起一张**真实天象盘**（有真实时刻与经纬度），
  因此**可以**做推演；但地理中点可能落在海上等无意义处——这一点必须随产物声明。
"""
from __future__ import annotations

from lib.engine import CUSP_KEYS, house_of
from lib.report import POINT_CN, SIGN_CN

#: 参与比较的点位（与本命盘的十大行星一致；凯龙与虚点不进合盘的中点比较）
POINTS = ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
          "uranus", "neptune", "pluto")

#: 内行星与太阳的**最大距角**（超出即「抽象盘给出的位置现实中不可能」）
MAX_ELONGATION = {"Mercury": 28.0, "Venus": 48.0}

TITLE_MIDPOINT = "组合盘（中点盘）"
TITLE_DAVISON = "时空盘（Davison）"

MIDPOINT_CAVEAT = ("中点盘**没有自己的时刻与纬度**（没有独立的儒略日），所以**不能直接拿它做推运**；"
                   "要做关系推运，正确路子是「双方各自推运，再取中点」（属自研口径）")
DAVISON_CAVEAT = ("时空盘是**时间中点 + 地理中点**上重新起算的一张**真实盘**（有真实时刻与经纬度），"
                  "因此**可以**做推演；但地理中点可能落在海上等无意义处，引用时要声明")


def _deg_in_sign(lon: float) -> float:
    return round(lon % 30.0, 4)


def _sep(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return min(d, 360.0 - d)


def abstract_warnings(planets: list[dict]) -> list[dict]:
    """抽象盘里的**不可能位置**：内行星与太阳的距角超出真实上限就逐条列出。

    这是「抽象盘」这条口径的机器可查证据——不是嘴上说说，而是当场算给读者看。
    """
    by_name = {r["planet"]: r for r in planets}
    out = []
    for inner, limit in MAX_ELONGATION.items():
        if inner in by_name and "Sun" in by_name:
            sep = _sep(by_name[inner]["abs_pos"], by_name["Sun"]["abs_pos"])
            if sep > limit:
                out.append({
                    "pair": f"{by_name[inner]['planet_cn']}—太阳",
                    "sep": round(sep, 4), "limit": limit,
                    "text": (f"组合{by_name[inner]['planet_cn']}与组合太阳相距 {sep:.2f}°，"
                             f"超出该行星在真实天象里的最大距角（约 {limit:.0f}°）——"
                             f"这是**抽象盘中现实中不可能的位置**，不得当作真实天象引用"),
                })
    return out


def _summarise(model, *, kind: str, a, b, name: str | None = None) -> dict:
    raw = model.model_dump()
    cusps = [float(getattr(model, k).abs_pos) for k in CUSP_KEYS]
    asc, mc = getattr(model, "first_house", None), getattr(model, "tenth_house", None)
    planets = []
    for key in POINTS:
        p = raw.get(key)
        if not p:
            continue
        lon = float(p["abs_pos"])
        planets.append({
            "key": key, "planet": str(p["name"]),
            "planet_cn": POINT_CN.get(str(p["name"]), str(p["name"])),
            "sign_cn": SIGN_CN.get(str(p["sign"]), str(p["sign"])),
            "degree_in_sign": _deg_in_sign(lon),
            "abs_pos": round(lon, 6),
            "house": house_of(lon, cusps),
            "retrograde": bool(p.get("retrograde")),
        })
    warnings = abstract_warnings(planets)
    data = {
        "kind": kind,
        "name": name or str(raw.get("name") or f"{a}×{b}"),
        "asc": {"sign_cn": SIGN_CN.get(str(asc.sign), str(asc.sign)),
                "degree_in_sign": _deg_in_sign(float(asc.abs_pos))} if asc else None,
        "mc": {"sign_cn": SIGN_CN.get(str(mc.sign), str(mc.sign)),
               "degree_in_sign": _deg_in_sign(float(mc.abs_pos))} if mc else None,
        "planets": planets,
        "abstract_warnings": warnings,
        "engine": "kerykeion.composite_subject.CompositeSubjectFactory",
    }
    if kind == "davison":
        data.update({
            "local_datetime": str(raw.get("iso_formatted_local_datetime") or ""),
            "utc_datetime": str(raw.get("iso_formatted_utc_datetime") or ""),
            "lat": raw.get("lat"), "lng": raw.get("lng"),
            "geo_midpoint": {
                "lat": round((float(a.lat) + float(b.lat)) / 2.0, 4),
                "lng": round((float(a.lng) + float(b.lng)) / 2.0, 4),
            },
            "sect": "日盘" if raw.get("is_diurnal") else "夜盘",
            "caveat": DAVISON_CAVEAT,
            "progressable": True,
        })
    else:
        # 中点盘没有自己的时刻/纬度：这几个键如实给 None（而不是编一个出来）
        data.update({
            "local_datetime": None, "utc_datetime": None,
            "lat": None, "lng": None, "sect": None,
            "caveat": MIDPOINT_CAVEAT,
            "progressable": False,
        })
    return data


def _factory(a, b, *, name: str | None):
    from kerykeion.composite_subject import CompositeSubjectFactory

    return CompositeSubjectFactory(a, b, chart_name=name or "合盘")


def midpoint(a, b, *, name: str | None = None) -> dict:
    """组合盘（中点盘）。`a` / `b` 为两张 `AstrologicalSubject`。"""
    f = _factory(a, b, name=name)
    return _summarise(f.get_midpoint_composite_subject_model(), kind="midpoint",
                      a=a, b=b, name=name)


def davison(a, b, *, name: str | None = None) -> dict:
    """时空盘（Davison）。"""
    f = _factory(a, b, name=name)
    return _summarise(f.get_davison_composite_subject_model(), kind="davison",
                      a=a, b=b, name=name)


def pair(a, b, *, name: str | None = None) -> dict:
    """一次给出两张关系合成盘（`{"midpoint": …, "davison": …}`）。"""
    return {"midpoint": midpoint(a, b, name=name), "davison": davison(a, b, name=name)}


def _points_table(planets: list[dict]) -> list[list[object]]:
    return [[r["planet_cn"], r["sign_cn"], f"{r['degree_in_sign']:.2f}°",
             f"{r['house']} 宫", "逆行" if r["retrograde"] else "—"] for r in planets]


def render_midpoint_block(data: dict, *, width: int = 72) -> list[str]:
    """报告段落【组合盘（中点盘）】——只印事实与口径。"""
    from lib.mdtable import table as md_table
    from lib.render_classical import _head

    L = _head(TITLE_MIDPOINT, width, True, "05-7.1")
    L.append(f"  口径：两盘**黄经取中点**合成的一张**抽象盘**；{MIDPOINT_CAVEAT}")
    if data.get("asc"):
        line = (f"  组合上升 {data['asc']['sign_cn']} {data['asc']['degree_in_sign']:.2f}°")
        if data.get("mc"):
            line += (f"／组合天顶 {data['mc']['sign_cn']} "
                     f"{data['mc']['degree_in_sign']:.2f}°")
        L.append(line)
    if data["planets"]:
        L += md_table(["行星", "星座", "度数", "落宫", "逆行"],
                      _points_table(data["planets"]),
                      align=["<", "<", ">", ">", "^"])
    if data["abstract_warnings"]:
        L.append("  ⚠ 抽象盘给出的不可能位置：")
        for w in data["abstract_warnings"]:
            L.append(f"    · {w['text']}")
    else:
        L.append("    已核：组合水星／金星与组合太阳的距角都在真实天象的可能范围内")
    L.append("    说明：抽象盘的宫位与上升由引擎按 `house_anchor` 给出，不同算法有分歧；"
             "关系主题的判读规则见 `references/05` §7.1")
    return L


def render_davison_block(data: dict, *, width: int = 72) -> list[str]:
    """报告段落【时空盘（Davison）】——只印事实与口径。"""
    from lib.mdtable import table as md_table
    from lib.render_classical import _head

    L = _head(TITLE_DAVISON, width, True, "05-7.1")
    geo = data.get("geo_midpoint") or {}
    L.append(f"  口径：{DAVISON_CAVEAT}")
    L.append(f"  盘面时刻：{str(data.get('local_datetime') or '—')[:16].replace('T', ' ')}"
             f"（UT {str(data.get('utc_datetime') or '—')[:16].replace('T', ' ')}，"
             f"{data.get('sect') or '—'}）；"
             f"地理中点 {geo.get('lat', '—')}, {geo.get('lng', '—')}")
    if data.get("asc"):
        line = (f"  时空上升 {data['asc']['sign_cn']} {data['asc']['degree_in_sign']:.2f}°")
        if data.get("mc"):
            line += (f"／时空天顶 {data['mc']['sign_cn']} "
                     f"{data['mc']['degree_in_sign']:.2f}°")
        L.append(line)
    if data["planets"]:
        L += md_table(["行星", "星座", "度数", "落宫", "逆行"],
                      _points_table(data["planets"]),
                      align=["<", "<", ">", ">", "^"])
    if data["abstract_warnings"]:
        for w in data["abstract_warnings"]:
            L.append(f"  ⚠ {w['text']}")
    L.append("    说明：时空盘可以做推演（时空次限）；与组合盘功能重叠，别混用"
             "（`references/10` §6.2）")
    return L


def render_block(pair_data: dict, *, width: int = 72) -> list[str]:
    """两段一起给（合盘产物按此顺序追加）。"""
    L = render_midpoint_block(pair_data["midpoint"], width=width)
    L += render_davison_block(pair_data["davison"], width=width)
    return L
