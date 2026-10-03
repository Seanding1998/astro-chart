"""跨盘关系：合盘相位与叠宫（B7 用，B5 的自检也可复用）。

口径照搬工作区参考脚本（那是前序人工结果的来源），只复制不改：
  点位    十大行星 + 凯龙 + 北交点 + 上升 + 天顶（14 个）
  相位    主相位（合/六合/刑/三合/冲）+ 半六合(30°)/梅花(150°)
  容许度  日月参与的 8°，其余 6°
  叠宫    环形跨度判定（见 lib.engine.house_of）

注意「应用/分离」：跨盘相位是两张静态盘之间的关系，没有真正的时间演化。
这里按天文惯例给出**近似**方向感（把 A 的日速与 B 的日速相加后看误差在增
还是在减），它只用于排序提示，报告里不当作结论。
"""
from __future__ import annotations

from dataclasses import dataclass

from lib.engine import house_of
from lib.report import ASPECT_CN, HOUSE_CN, POINT_CN

STAR_KEYS = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn",
             "uranus", "neptune", "pluto", "chiron", "true_north_lunar_node"]

# 点位键 → 中文（键是 pydantic 字段名，不是 POINT_CN 里的 Pydantic 名）
KEY_CN = {"sun": "太阳", "moon": "月亮", "mercury": "水星", "venus": "金星",
          "mars": "火星", "jupiter": "木星", "saturn": "土星",
          "uranus": "天王星", "neptune": "海王星", "pluto": "冥王星",
          "chiron": "凯龙星", "true_north_lunar_node": "北交点",
          "asc": "上升", "mc": "天顶"}

MAJOR = [("conjunction", 0), ("sextile", 60), ("square", 90),
         ("trine", 120), ("opposition", 180)]
MINOR = [("semi-sextile", 30), ("quincunx", 150)]

LUMINARIES = {"sun", "moon"}
# 四轴没有可靠日速：load_chart 里的 360°/天 只是占位，用它算入相/出相会给出假值。
AXIS_KEYS = {"asc", "mc"}
MOVEMENT_NA = "—"
ORB_LUM = 8.0
ORB_OTHER = 6.0


@dataclass
class Chart:
    """一张盘的最小集合：黄经、日速、宫头。"""
    label: str
    points: dict[str, float]        # key -> 黄经（key 是英文点位键或 asc/mc）
    speeds: dict[str, float]        # key -> 每日速度（度/天）
    cusps: list[float]

    def cn(self, key: str) -> str:
        return KEY_CN.get(key, POINT_CN.get(key, key))

    def house_of_lon(self, lon: float) -> tuple[int, float, float]:
        """某个黄经落在本盘的哪一宫（宫内偏移 + 宫宽）。

        **注意别用错**：叠宫要的是「A 的星落 B 的宫」，必须先取 A 的黄经
        再传进来。早先这里写成按 key 查（`dst.house_of("sun")`），
        结果算成了「B 自己的太阳落 B 自己的宫」——看着像对，其实整个
        叠宫段全是废数据（本人×叶 22 个落宫错了 16 个）。
        """
        h = house_of(lon, self.cusps)
        a = self.cusps[h - 1]
        b = self.cusps[h % 12]
        off = (lon - a) % 360
        span = (b - a) % 360
        return h, off, span

    def own_house_of_key(self, key: str) -> int:
        """**本盘自己的**某个点位落在本盘第几宫。

        命名刻意写全「own…key」，因为跨盘叠宫绝不能用它（那会静默算成
        「目标盘自己的星落自己的宫」）。跨盘请用 house_of_lon(src.points[k])。
        返回 int（与 house_of 原语一致），要偏移/宫宽用 house_of_lon。
        """
        return house_of(self.points[key], self.cusps)


def load_chart(path, label: str) -> Chart:
    """从 _params.json 读一张盘（兼容顶层带 degraded 的写法）。"""
    import json
    from pathlib import Path

    d = json.loads(Path(path).read_text(encoding="utf-8"))
    p = d.get("params", d)
    points: dict[str, float] = {}
    speeds: dict[str, float] = {}
    for k in STAR_KEYS:
        v = p["planets"].get(k)
        if not v:
            continue
        points[k] = float(v["absolute_degree"])
        speeds[k] = float(v.get("speed") or 0.0)
    points["asc"] = float(p["angles"]["ASC 上升"])
    points["mc"] = float(p["angles"]["MC 天顶"])
    # 四轴一天转一周，日速约 360°/天（只用于应用/分离的粗略方向）
    speeds["asc"] = 360.0
    speeds["mc"] = 360.0
    cusps = [float(p["houses"][f"{i}宫"]["cusp_absolute_degree"])
             for i in range(1, 13)]
    return Chart(label=label, points=points, speeds=speeds, cusps=cusps)


def sep(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def orb_limit(k1: str, k2: str) -> float:
    return ORB_LUM if (k1 in LUMINARIES or k2 in LUMINARIES) else ORB_OTHER


def cross_aspects(a: Chart, b: Chart) -> list[dict]:
    """A 的每个点 × B 的每个点，取落在容许度内的相位。

    **单向**（A → B）。双向总数由调用方决定怎么计（本项目并行输出另一种计数）。
    """
    out: list[dict] = []
    for k1, p1 in a.points.items():
        for k2, p2 in b.points.items():
            s = sep(p1, p2)
            limit = orb_limit(k1, k2)
            for name, angle in MAJOR + MINOR:
                orb = abs(s - angle)
                if orb > limit:
                    continue
                if k1 in AXIS_KEYS or k2 in AXIS_KEYS:
                    # 四轴参与时不给方向：占位速度算出来的是假值，
                    # 宁可标「—」也不给一条错的「出相」。
                    movement = MOVEMENT_NA
                else:
                    # 误差正在变小 = 入相。
                    # ⚠ 这里**不能**取绝对值再判符号——上一版写成
                    # `rate = abs(_orb_rate(...))` 后判 `rate < 0`，恒为假，
                    # 95 条跨盘相位的「运动」列全是「出相」（静默全错）。
                    rate = _orb_rate(p1, p2, a.speeds.get(k1, 0.0),
                                     b.speeds.get(k2, 0.0), angle)
                    movement = "入相" if rate < 0 else "出相"
                out.append({
                    "A点": a.cn(k1), "B点": b.cn(k2),
                    "相位": ASPECT_CN.get(name, name),
                    "角度": angle, "误差": round(orb, 4),
                    "运动": movement,
                    "_key": (round(orb, 4), k1, name, k2),
                })
    out.sort(key=lambda r: r["_key"])
    for r in out:
        del r["_key"]
    return out


def _orb_rate(p1: float, p2: float, v1: float, v2: float, angle: float) -> float:
    """误差对时间的导数（度/天）。< 0 表示在靠近（入相）。"""
    diff = ((p1 - p2 - angle + 180) % 360) - 180
    rel = v1 - v2
    if diff == 0:
        return rel
    # d|diff|/dt = sign(diff) * rel
    return (1.0 if diff > 0 else -1.0) * rel


def house_overlay(src: Chart, dst: Chart) -> list[dict]:
    """源盘的每个点落在**目标盘**第几宫 + 宫内偏移 + 宫宽。

    必须用 `dst.house_of_lon(src.points[k])` —— 取源盘的黄经、用目标盘的宫头。
    （早期写成 `dst.house_of(k)` 是个静默错误：那等于把目标盘自己的星
    算进目标盘自己的宫，结果全错但不报错。）

    出口带自检：`assert` 那步会独立复算一遍（见 overlay_is_self_consistent）。
    """
    out = []
    for k in src.points:
        h, off, span = dst.house_of_lon(src.points[k])
        out.append({"点": src.cn(k), "落宫": h, "落宫中文": f"第{HOUSE_CN[h - 1]}宫",
                    "宫内偏移": round(off, 2), "宫宽": round(span, 2)})
    if not overlay_is_self_consistent(src, dst, out):
        # 用显式 raise 而不是 assert：生产脚本跑在 `python -O` 下时 assert 会被剥掉，
        # 这道防线就静默消失了（⑧ 从用户既有脚本学到的：生产脚本不用 assert）。
        raise RuntimeError(
            "叠宫自检失败：疑似用错源盘黄经（跨盘叠宫不能用目标盘自己的点位）")
    return out


def overlay_is_self_consistent(src: Chart, dst: Chart,
                               rows: list[dict] | None = None) -> bool:
    """叠宫自检：每一行都必须由「**源盘**这点位的黄经」落在目标盘宫界内复现。

    这是针对那个静默 bug 的运行时防线。反例（写错时的表现）：
      本人太阳 309.042 → 应落叶第 4 宫；
      而叶自己的太阳是 345.458（落叶第 5 宫）。
    写错时两行会一起变成 5，这里就会因为「源盘黄经没落在报出的宫界内」而报错。
    """
    if rows is None:
        return True
    by_cn = {src.cn(k): k for k in src.points}
    for row in rows:
        key = by_cn.get(row["点"])
        if key is None:
            return False
        lon = src.points[key] % 360
        h = row["落宫"]
        a = dst.cusps[h - 1] % 360
        span = (dst.cusps[h % 12] % 360 - a) % 360
        if (lon - a) % 360 >= span:          # 源盘黄经其实不在这一宫
            return False
        if abs(((lon - a) % 360) - row["宫内偏移"]) > 0.06:
            return False
    return True


def render_report(a: Chart, b: Chart, fwd: list[dict], ov_ab: list[dict],
                  ov_ba: list[dict], orb_keep: float = 3.0) -> str:
    L = ["=" * 76,
         f"合盘：{a.label} × {b.label}    Placidus / Tropical，源自 params.json 原始度数",
         "=" * 76]

    L += ["", f"【一】跨盘相位：{a.label} → {b.label}"
              f"（14 点：十大行星 + 凯龙 + 北交点 + 上升 + 天顶；"
              f"主相位 + 半六合/梅花；日月 8°，其余 6°）"]
    for r in fwd:
        L.append(f"  {r['误差']:5.2f}°  {a.label}的{r['A点']:<7}"
                 f"{r['相位']:<4}{b.label}的{r['B点']:<7}({r['角度']}°)")

    L += ["", f"【二】紧密相位（误差 ≤ {orb_keep}°）"]
    tight = [r for r in fwd if r["误差"] <= orb_keep]
    for r in tight:
        L.append(f"  ★ {a.label}的{r['A点']:<7}{r['相位']:<4}"
                 f"{b.label}的{r['B点']:<7}{r['误差']:5.2f}°")
    L.append(f"  跨盘相位共 {len(fwd)} 条，其中 ≤{orb_keep}° {len(tight)} 条；"
             f"≤1° {len([r for r in fwd if r['误差'] <= 1.0])} 条")

    for title, src, dst, ov in ((f"【三】叠宫：{a.label} 的行星落在 {b.label} 的哪一宫",
                                 a, b, ov_ab),
                                (f"【四】叠宫：{b.label} 的行星落在 {a.label} 的哪一宫",
                                 b, a, ov_ba)):
        L += ["", title]
        for r in ov:
            L.append(f"  {src.label}的{r['点']:<7}→ {dst.label}{r['落宫中文']:<6}"
                     f"(宫内 {r['宫内偏移']:5.1f}° / 宫宽 {r['宫宽']:5.1f}°)")

    L += ["", "以上为纯事实数据，不含解读。"]
    return "\n".join(L)
