"""盘面坐标系（v1.20.0）：把「现代象限制」与「古典整宫制」分成两套坐标。

## 为什么要有这个模块

v1.19.1 之前，全库只有**一个**坐标系：`AstrologicalSubject` 施盘时选定的那套宫位制
（默认 Placidus），古典技法层（宫主星、接纳互容、偶然尊贵、sect 半球、气质角宫、
围攻、传光收光、断语取用神）**直接读引擎的 `house` 字段与宫头星座**。于是出现两类问题：

1. **默认拿现代盘套古典**：用户问古典占星，产物仍是 Placidus 宫头 + 现代 orb 相位，
   报告却在三处声明「本产物以古典口径为准」。
2. **换成整宫制反而静默算错**：`classical.ABOVE_HORIZON_HOUSES = (7..12)` 只在象限制
   成立；整宫制下「在地平线上」是**几何事实**（黄经落在 DSC→ASC 弧内），不是宫号。
   实测 240 张盘：Placidus 下与几何事实矛盾 0 处，整宫下矛盾 140 处
   —— hayz 会被错误授予/剥夺且不留痕。

## 口径（写死；改动要同步 `references/01` §5.3、`references/02` §5、`SKILL.md` 第 3 层）

- **整宫制（whole sign）**：第 1 宫＝**上升所落整个星座**，其余按星座序顺推。
  宫头＝星座起点，**不是**上升度数；MC 退化为浮动敏感点，不必落在第 10 宫。
  这是希腊化占星的原初宫制，本库古典层用它。
- **象限制（quadrant）**：第 1 宫宫头＝上升点，第 7 宫宫头＝下降点，宫宽一般不等。
  本库现代层用它（默认 Placidus）。
- **地平线上/下**：一律按**几何**判——黄经落在「下降点 → 沿黄道顺行 → 上升点」这段弧上
  即为地平线上。**不按宫号判**（宫号判只在象限制等价，见上）。
- **整宫相位（sign aspect）**：只按星座关系论相位（相隔 0/2·10/3·9/4·8/6 个星座＝
  合/六合/刑/三合/冲），**不看度数**——希腊化占星的相位定义。
  「相邻星座（相隔 1/5/7/11）互不相见」＝ aversion，不是相位。
  入相/出相由两天体的**黄经速度差**判定（引擎的入相表只覆盖它自己认得出来的 orb 相位）。
- **现代 orb 相位**：引擎默认（合/冲/刑/三合 6°、六合 5°，日月 +1.5°），本库现代层用它。
  两套数值**不可互相换算**（`references/02` §5.3）。

## 与既有实现的边界

本模块**只做判定**，不重算任何天体位置——位置/速度/宫头一律来自 `AstrologicalSubject`。
整宫宫号是**从上升星座顺推的算术**（与 `lib/timing.py::profection` 同一口径）。
"""
from __future__ import annotations

from lib.report import SIGN_CN

#: 星座顺序（整宫推进用）——与 `lib/timing.py::SIGN_ORDER` 同序
SIGN_ORDER = ("Ari", "Tau", "Gem", "Can", "Leo", "Vir",
              "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis")

#: 流派（`--tradition`）：现代 / 古典 / 双轨对照
TRADITION_MODERN = "modern"
TRADITION_CLASSICAL = "classical"
TRADITION_DUAL = "dual"
VALID_TRADITIONS = (TRADITION_MODERN, TRADITION_CLASSICAL, TRADITION_DUAL)

#: 各流派的**整宫坐标为主导**：古典层按整宫取数，并（dual）并列象限制对照
WHOLE_SIGN_TRADITIONS = (TRADITION_CLASSICAL, TRADITION_DUAL)

#: **默认流派＝现代盘**（v1.22.0 定稿；v1.20.0 曾默认 dual）。
#
# 为什么默认回到 modern：本 skill 的**主产物**是给普通用户看的本命/流年/次限报告，
# 现代盘（Placidus + 引擎 orb 相位）是这行的通行口径；整套古典盘（整宫制 + 整宫相位 +
# 04/05 古典技法段）只在用户**明确要古典**、或要**占卜某件具体事**时才开——
# 后者要先确认（具体事项占卜属古典占星，盘面口径会不同），见 SKILL 第 1 层。
# 需要时显式加 `--tradition classical`（纯古典）或 `--tradition dual`（两盘对照）。
DEFAULT_TRADITION = TRADITION_MODERN

TRADITION_CN = {
    TRADITION_MODERN: "现代（象限制）",
    TRADITION_CLASSICAL: "古典（整宫制）",
    TRADITION_DUAL: "双轨（古典整宫 + 象限制对照）",
}

#: 各流派在**用户没显式给 --house-system** 时的默认宫位制 id。
#: 古典层**自算整宫坐标**、与引擎宫位制无关（所以 classical 下即使引擎用了 W 也不会算错）；
#: 这里只决定**现代段**（01-本命盘的行星宫位列、四轴、叠宫…）用哪套宫制：
#: - classical → W：整份产物是一致的「古典盘」；
#: - dual → P：现代段留在象限制，古典段走整宫，**两套坐标同时在场**才叫双轨
#:   （若 dual 也取 W，那「象限制对照」列会与主列逐行相同 = 空洞对照）。
DEFAULT_HOUSE_SYSTEM = {
    TRADITION_MODERN: "P",
    TRADITION_CLASSICAL: "W",
    TRADITION_DUAL: "P",
}

#: 星座相距几个星座 →（相位名, 精确角度）。整宫相位只认这五个。
SIGN_ASPECT_FIGURES = {
    0: ("conjunction", 0.0),
    2: ("sextile", 60.0), 10: ("sextile", 60.0),
    3: ("square", 90.0), 9: ("square", 90.0),
    4: ("trine", 120.0), 8: ("trine", 120.0),
    6: ("opposition", 180.0),
}

#: 判「入相/出相」用的探测步长（日）。够短以免跨过精确点，够长以压过浮点噪声。
_MOVEMENT_STEP_DAYS = 0.05


class TraditionError(ValueError):
    """非法流派 id——调用方应转成 INPUT(3)，不许静默退回默认。"""


# ── 运行期流派（一个进程一次排盘任务只有一个流派）─────────────────────
#
# 为什么用运行期设置而不是给每个函数加参数：流派是**一次任务的属性**，
# 不是单张盘的属性——重置盘、太阳返照、月亮返照、三限、敏感性扫描都在同一次任务里，
# 必须同流派。穿透 30 个函数签名只会增加漏改风险（本库硬规则 4：同一件事不许两套实现）。

_TRADITION = DEFAULT_TRADITION


def validate(tradition: str) -> str:
    t = str(tradition or "").strip().lower()
    if t not in VALID_TRADITIONS:
        raise TraditionError(
            f"未知流派 id `{tradition}`——可选：{' / '.join(VALID_TRADITIONS)}"
            f"（modern=只出现代盘、默认；classical=只出古典盘；dual=两盘对照）")
    return t


def set_tradition(tradition: str) -> str:
    """设置本次任务的流派。入口脚本在施盘前调用一次。"""
    global _TRADITION
    _TRADITION = validate(tradition)
    return _TRADITION


def get_tradition() -> str:
    return _TRADITION


def tradition_cn(tradition: str | None = None) -> str:
    return TRADITION_CN.get(tradition or _TRADITION, tradition or _TRADITION)


def is_whole_sign(tradition: str | None = None) -> bool:
    """古典层是否按整宫取数（classical / dual 为真）。"""
    return (tradition or _TRADITION) in WHOLE_SIGN_TRADITIONS


def default_house_system(tradition: str | None = None) -> str:
    return DEFAULT_HOUSE_SYSTEM.get(tradition or _TRADITION, "P")


# ── 帧缓存 ─────────────────────────────────────────────────────────
_FRAME_CACHE: dict[tuple, "Frame"] = {}


def _subject_key(subject) -> tuple:
    """帧缓存键。

    ⚠ **必须含上升点黄经**：整宫坐标与几何地平线**只由上升点决定**，
    而 (盘名, 时刻) 并不唯一——测试桩、重置盘、同一时刻的两个不同地点都会撞上。
    实测踩过：桩盘 A（ASC 0°）先跑并缓存，桩盘 B（ASC 180°）同名同时刻直接拿到 A 的帧，
    于是 `hemisphere_ok` 判错、hayz 用例失败。
    """
    asc = getattr(subject, "ascendant", None)
    asc_lon = getattr(asc, "abs_pos", None)
    return (str(getattr(subject, "name", "")),
            str(getattr(subject, "iso_formatted_local_datetime", "")),
            str(getattr(subject, "lat", "")), str(getattr(subject, "lng", "")),
            str(getattr(subject, "houses_system_name", "")),
            "" if asc_lon is None else f"{float(asc_lon):.9f}")


def _sign_of_lon(lon: float) -> str:
    return SIGN_ORDER[int(lon % 360.0 // 30.0)]


def whole_sign_house_of_sign(asc_sign: str, sign: str) -> int:
    """**纯函数**版整宫宫号：`sign` 是上升星座 `asc_sign` 起的第几宫（0＝判不了）。

    给只拿得到字符串的调用方用（如 `chart.py::render_text` 只有 `_params.json` 的内容，
    手上没有 subject 可以建 `Frame`）；`Frame` 内部也走这一处，保证**只有一份实现**。
    """
    if asc_sign not in SIGN_ORDER or sign not in SIGN_ORDER:
        return 0
    return ((SIGN_ORDER.index(sign) - SIGN_ORDER.index(asc_sign)) % 12) + 1


def whole_sign_house_of_lon(asc_lon: float | None, lon: float) -> int:
    if asc_lon is None:
        return 0
    return whole_sign_house_of_sign(_sign_of_lon(float(asc_lon)), _sign_of_lon(lon))


class Frame:
    """一张盘的坐标系：同时给出整宫与象限制两套读法，按流派决定哪套是主坐标。"""

    def __init__(self, subject, tradition: str) -> None:
        self.subject = subject
        self.tradition = tradition
        self.name = str(getattr(subject, "name", "") or "命盘")
        asc = getattr(subject, "ascendant", None)
        self.asc_lon: float | None = float(asc.abs_pos) if asc is not None else None
        self.asc_sign: str | None = (str(asc.sign) if asc is not None else None)
        self.asc_deg: float | None = (float(asc.position) if asc is not None else None)
        self.dsc_lon: float | None = (
            (self.asc_lon + 180.0) % 360.0 if self.asc_lon is not None else None)

    # ── 整宫坐标（自算；与引擎宫位制无关）──────────────────────────
    def has_whole_sign(self) -> bool:
        return self.asc_sign is not None

    def whole_sign_house_of_sign(self, sign: str) -> int:
        """sign 是第几宫（整宫：上升星座＝第 1 宫）。"""
        return whole_sign_house_of_sign(self.asc_sign or "", sign)

    def whole_sign_cusp_sign(self, house: int) -> str:
        """整宫制第 house 宫的宫头星座＝该宫所辖星座本身。"""
        if self.asc_sign is None:
            return ""
        return SIGN_ORDER[(SIGN_ORDER.index(self.asc_sign) + house - 1) % 12]

    def whole_sign_house_of_lon(self, lon: float) -> int:
        return whole_sign_house_of_lon(self.asc_lon, lon)

    # ── 象限制（引擎）坐标 ────────────────────────────────────────
    def engine_house_of_point(self, point) -> int | None:
        from lib.dignity import _house_number

        return _house_number(point)

    def engine_cusp_sign(self, house: int) -> str:
        from lib.engine import CUSP_KEYS

        if not 1 <= house <= 12:
            return ""
        cusp = getattr(self.subject, CUSP_KEYS[house - 1], None)
        return str(getattr(cusp, "sign", "")) if cusp is not None else ""

    # ── 主坐标（按流派）───────────────────────────────────────────
    def primary_is_whole_sign(self) -> bool:
        return self.tradition in WHOLE_SIGN_TRADITIONS and self.has_whole_sign()

    def shows_quadrant_comparison(self) -> bool:
        """报告要不要并排印「象限制对照」列。

        只在 **dual** 下印：classical 模式下引擎本身就用整宫（`DEFAULT_HOUSE_SYSTEM`），
        引擎坐标与主坐标逐行相同 —— 那样印出来的「对照」是空洞的，
        比不印更坏（读者会以为两套制真的比过了）。
        """
        return self.tradition == TRADITION_DUAL and self.has_whole_sign()

    def house_of_point(self, point) -> int | None:
        """该点的主坐标宫号（古典层取整宫，现代层取引擎）。"""
        if point is None:
            return None
        if self.primary_is_whole_sign():
            lon = getattr(point, "abs_pos", None)
            return self.whole_sign_house_of_lon(float(lon)) if lon is not None else None
        return self.engine_house_of_point(point)

    def cusp_sign(self, house: int) -> str:
        if self.primary_is_whole_sign():
            return self.whole_sign_cusp_sign(house)
        return self.engine_cusp_sign(house)

    def cusp_sign_cn(self, house: int) -> str:
        sign = self.cusp_sign(house)
        return SIGN_CN.get(sign, sign)

    def house_of_lon(self, lon: float) -> int:
        """按主坐标判黄经落在第几宫（现代层走引擎宫头的环形跨度）。"""
        if self.primary_is_whole_sign():
            return self.whole_sign_house_of_lon(lon)
        from lib.engine import CUSP_KEYS, house_of

        cusps = [getattr(self.subject, k).abs_pos for k in CUSP_KEYS]
        return house_of(lon, cusps)

    # ── 地平线：几何判（所有流派一致）─────────────────────────────
    def above_horizon(self, lon: float) -> bool | None:
        """黄经是否在地平线之上。

        **几何定义**：从下降点（DSC）沿黄道顺行到上升点（ASC）的这段弧＝地平线上
        （它含天顶）。象限制下这与「宫号 ∈ 7–12」等价，整宫制下**不等价**——
        所以这里一律按几何判，不按宫号判。
        """
        if self.asc_lon is None or self.dsc_lon is None:
            return None
        return (lon % 360.0 - self.dsc_lon) % 360.0 <= (self.asc_lon - self.dsc_lon) % 360.0

    # ── 相位：整宫（星座）口径 ────────────────────────────────────
    def sign_aspect(self, sign_a: str, sign_b: str) -> tuple[str, float] | None:
        """按星座关系判相位：返回 (相位名, 精确角度)，不成相返回 None。

        相隔 0＝合、2/10＝六合、3/9＝刑、4/8＝三合、6＝冲；
        相邻星座（1/5/7/11）＝ aversion（互不相见），不是相位。
        """
        if sign_a not in SIGN_ORDER or sign_b not in SIGN_ORDER:
            return None
        dist = (SIGN_ORDER.index(sign_b) - SIGN_ORDER.index(sign_a)) % 12
        return SIGN_ASPECT_FIGURES.get(dist)

    @staticmethod
    def _movement(lon_a: float, speed_a: float, lon_b: float, speed_b: float,
                  figure: float) -> str:
        """按最短夹角误差的瞬时变化率判方向，不跨越0°/180°折返点采样。"""
        d=(lon_b-lon_a)%360.0
        separation=min(d,360.0-d)
        error=separation-figure
        relative=speed_b-speed_a
        # 精准相位、夹角折点或等速均不能指定唯一双侧方向。
        if abs(error)<=1e-9 or separation<=1e-9 or abs(separation-180)<=1e-9 or abs(relative)<=1e-12:
            return "Critical"
        separation_rate=relative if d<180.0 else -relative
        error_rate=separation_rate if error>0 else -separation_rate
        return "Applying" if error_rate<0 else "Separating"

    def sign_aspect_between(self, pa, pb) -> dict | None:
        """两个点之间的整宫相位（含黄经相距与入相/出相）。"""
        if pa is None or pb is None:
            return None
        if pa is pb or (getattr(pa, "name", None) and getattr(pa, "name", None) == getattr(pb, "name", None)):
            return None
        sign_a, sign_b = str(getattr(pa, "sign", "")), str(getattr(pb, "sign", ""))
        hit = self.sign_aspect(sign_a, sign_b)
        if not hit:
            return None
        aspect, figure = hit
        lon_a, lon_b = float(pa.abs_pos), float(pb.abs_pos)
        sep = abs((lon_b - lon_a) % 360.0)
        sep = min(sep, 360.0 - sep)
        speed_a = float(getattr(pa, "speed", 0.0) or 0.0)
        speed_b = float(getattr(pb, "speed", 0.0) or 0.0)
        return {
            "aspect": aspect,
            "figure": figure,
            "separation": round(sep, 4),
            "deviation": round(abs(sep - figure), 4),
            "movement": self._movement(lon_a, speed_a, lon_b, speed_b, figure),
            "sign_a": sign_a, "sign_b": sign_b,
            "system": "sign",
        }


def resolve(subject, tradition: str | None = None) -> Frame:
    """取该盘的坐标系（按流派缓存）。`tradition=None` → 用本次任务的流派。"""
    if subject is None:
        raise TraditionError("resolve() 需要一张盘（AstrologicalSubject），收到 None")
    t = tradition or _TRADITION
    key = (_subject_key(subject), t)
    frame = _FRAME_CACHE.get(key)
    if frame is None:
        frame = Frame(subject, t)
        _FRAME_CACHE[key] = frame
    return frame
