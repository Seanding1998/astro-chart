"""本命盘与环形宫位判定（B6）。

`house_of` 是前序返工过的函数：本人第 12 宫跨白羊 8.49° → 金牛 19.47°（跨 0°），
裸比较 `start <= deg < end` 在这里会判错，必须取模。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

CUSP_KEYS = ["first_house", "second_house", "third_house", "fourth_house",
             "fifth_house", "sixth_house", "seventh_house", "eighth_house",
             "ninth_house", "tenth_house", "eleventh_house", "twelfth_house"]


def house_of(lon: float, cusps: Sequence[float]) -> int:
    """环形跨度判定：返回 1..12。

    **必须取模，不能裸比较** —— cusps[i] > cusps[i+1] 时（跨 0°/360°）裸比较会错。
    前序返工案例：本人第 12 宫跨 白羊 8.49° → 金牛 19.47°。

    本人盘实测的第 11 宫是 332.48° → 8.49°（跨 0°，跨度 36.01°），第 12 宫是
    直线的 8.49° → 49.466°。所以 359°、5°、1° 都在**第 11 宫**，在**第 12 宫**。

    无法判定（宫头退化、跨度不全覆盖 360°）时抛 ValueError —— 静默返回某个宫
    会让调用方以为算对了。
    """
    if len(cusps) != 12:
        raise ValueError(f"宫头必须是 12 个，收到 {len(cusps)}")
    x = lon % 360
    spans = [((cusps[(i + 1) % 12] % 360) - (cusps[i] % 360)) % 360
             for i in range(12)]
    total = sum(spans)
    if abs(total - 360.0) > 1e-6:
        raise ValueError(
            f"宫头退化：12 段跨度之和 {total:.6f}° != 360°，无法判定落宫")
    for i in range(12):
        if (x - (cusps[i] % 360)) % 360 < spans[i]:
            return i + 1
    raise ValueError(f"无法判定 {lon}° 落在哪个宫（宫头退化）")


def axes_from_house(lon: float, cusps: Sequence[float]) -> int:
    """alias，语义同 house_of（部分脚本按「四轴/宫位归属」调用）。"""
    return house_of(lon, cusps)


class NatalChart:
    """一张本命盘：点位、宫头、环形判定。

    数值全部来自 Kerykeion 的 AstrologicalSubject（凯龙已换成 se1），
    这里只做「取值 + 判定」，不重算任何天体位置。
    """

    def __init__(self, subject) -> None:
        self.subject = subject
        self._dump = subject.model_dump()
        self.name = getattr(subject, "name", None) or self._dump.get("name")
        self.lat = subject.lat
        self.lng = subject.lng
        self.tz_str = subject.tz_str
        self.cusps = [getattr(subject, k).abs_pos for k in CUSP_KEYS]

    # ── 构造 ──
    @classmethod
    def from_birth(cls, name: str, date: str, time: str, lat: float, lng: float,
                   tz: str, city: str | None = None, nation: str | None = None,
                   house_system: str = "P") -> "NatalChart":
        from kerykeion import AstrologicalSubjectFactory

        y, mo, d = (int(x) for x in date.split("-"))
        h, mi = (int(x) for x in time.split(":"))
        s = AstrologicalSubjectFactory.from_birth_data(
            name=name, year=y, month=mo, day=d, hour=h, minute=mi,
            lng=lng, lat=lat, tz_str=tz, city=city, nation=nation,
            online=False, houses_system_identifier=house_system)
        return cls(s)

    @classmethod
    def from_params(cls, path: str | Path, house_system: str = "P") -> "NatalChart":
        p = load_params(path)
        b = p["birth"]
        loc = b["local_datetime"]          # 1990-01-20T12:07:00+08:00
        return cls.from_birth(
            name=b.get("name") or "命盘",
            date=loc[:10], time=loc[11:16],
            lat=float(b["latitude"]), lng=float(b["longitude"]),
            tz=b["timezone"], city=b.get("city"), nation=b.get("nation"),
            house_system=house_system)

    # ── 取值 ──
    def house_of(self, lon: float) -> int:
        return house_of(lon, self.cusps)

    def point(self, key: str) -> float:
        """按 _params.json 的点位键（sun/moon/...）取黄经。"""
        return float(self._dump[key]["abs_pos"])

    def targets(self, stars: bool = True, axes: bool = True,
                cusps: bool = False) -> dict[str, float]:
        """可选点集：
        - stars: 本命十大行星 + 凯龙 + 真北交点
        - axes:  上升/天顶（用 1 宫头与 10 宫头，不含下降/天底——它们与上升/天顶
                 相差 180°，参与过运会制造冗余事件）
        - cusps: 其余 8 个宫头
        """
        out: dict[str, float] = {}
        if stars:
            for k, cn in (("sun", "太阳"), ("moon", "月亮"), ("mercury", "水星"),
                          ("venus", "金星"), ("mars", "火星"),
                          ("jupiter", "木星"), ("saturn", "土星"),
                          ("uranus", "天王星"), ("neptune", "海王星"),
                          ("pluto", "冥王星"), ("chiron", "凯龙星"),
                          ("true_north_lunar_node", "北交点")):
                out[f"本命{cn}"] = self.point(k)
        if axes:
            out["本命上升轴(1宫)"] = self.cusps[0]
            out["本命天顶轴(10宫)"] = self.cusps[9]
        if cusps:
            for i, c in enumerate(self.cusps, 1):
                if i in (1, 10):
                    continue
                out[f"本命{i}宫头"] = c
        return out

    def to_params(self) -> dict:
        """与 chart.py 的 _params.json 兼容的最小结构（合盘/自检复用）。"""
        return load_params_from_subject(self.subject)


def load_params(path: str | Path) -> dict:
    """读 _params.json，返回其中的 params 段（兼容顶层带 degraded 的写法）。"""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return d.get("params", d)


def load_params_from_subject(subject) -> dict:
    """把一张 AstrologicalSubject 转成 _params.json 的 params 段。

    字段名与 chart.py 保持一致：planets[<key>].absolute_degree / house / name_cn，
    houses["N宫"].cusp_absolute_degree，angles["ASC 上升"]。
    """
    from lib.report import POINT_CN, SIGN_CN

    raw = subject.model_dump()
    planets = {}
    for key in ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
                "uranus", "neptune", "pluto", "chiron",
                "true_north_lunar_node"):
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
            "speed": (round(p["speed"], 6) if p.get("speed") is not None else None),
            "precision_class": p.get("precision_class"),
        }
    houses = {}
    for i, key in enumerate(CUSP_KEYS, 1):
        c = raw.get(key)
        if not c:
            continue
        houses[f"{i}宫"] = {
            "label": {1: "ASC", 10: "MC"}.get(i, ""),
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
        "angles": {"ASC 上升": houses.get("1宫", {}).get("cusp_absolute_degree"),
                   "MC 天顶": houses.get("10宫", {}).get("cusp_absolute_degree")},
        "planets": planets,
        "houses": houses,
        "diurnal": subject.is_diurnal,
    }
