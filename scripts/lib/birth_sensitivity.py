"""出生时间扰动的实算结果；场景幅度不等于用户提供的时间误差。

v1.27-N14：除上升星座/宫位/宫主/相位集合外，还比较 ASC/MC/DSC/IC 四轴：
- `angle_offsets`：每个场景相对**原时刻**的最短角距偏移（有向，跨 0° 安全，范围 −180°…+180°）；
- `angle_span`：三个场景两两之间的最大最短角距（跨 0° 安全），用来区分
  「相对原时刻偏了多少」与「三个样本之间最多差多少」；
- `changed.angles`：四轴是否发生可检出的变化。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from lib.engine import NatalChart
from lib import frames
from lib.dignity import get_domicile_ruler

#: 四轴在 params["angles"] 里的键（顺序固定，供报告与测试复用）
AXES = ("ASC 上升", "MC 天顶", "DSC 下降", "IC 天底")
#: 最短角距比较的浮点容差（度）
_ANGLE_EPS = 1e-9


def angle_delta(lon_a: float, lon_b: float) -> float:
    """返回 `lon_a - lon_b` 的最短有向角距，范围 (−180, 180]。

    必须用取模处理跨 0°/360°——不能直接做普通减法再取绝对值。
    """
    return ((float(lon_a) - float(lon_b) + 180.0) % 360.0) - 180.0


def max_angle_span(values: list[float]) -> float:
    """一组角度的最大两两最短角距（跨 0° 安全）。"""
    best = 0.0
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            best = max(best, abs(angle_delta(values[i], values[j])))
    return best


def compute(params: dict) -> dict:
    """保留引擎宫制，同时比较象限/整宫归属、宫主、关键相位与四轴。"""
    from kerykeion import ChartDataFactory
    birth = params['birth']
    base = datetime.fromisoformat(birth['utc_datetime'])
    system = (params.get('config') or {}).get('house_system_id', 'P')
    scenarios = []
    for minutes in (-15, 0, 15):
        local = (base + timedelta(minutes=minutes)).astimezone(ZoneInfo(birth['timezone']))
        chart = NatalChart.from_birth(birth.get('name', '命盘'), local.strftime('%Y-%m-%d'),
                                      local.strftime('%H:%M'),
                                      birth['latitude'], birth['longitude'], birth['timezone'],
                                      birth.get('city'), birth.get('nation'), system)
        p = chart.to_params()
        p['angles']['DSC 下降'] = (p['angles']['ASC 上升'] + 180) % 360
        p['angles']['IC 天底'] = (p['angles']['MC 天顶'] + 180) % 360
        asc = chart.subject.first_house.abs_pos
        sign = frames.SIGN_ORDER[int(asc // 30)]
        planets = p['planets']
        whole = {k: frames.whole_sign_house_of_lon(asc, v['absolute_degree'])
                 for k, v in planets.items()}
        cusps = [getattr(chart.subject, k).sign for k in (
            'first_house', 'second_house', 'third_house', 'fourth_house',
            'fifth_house', 'sixth_house', 'seventh_house', 'eighth_house',
            'ninth_house', 'tenth_house', 'eleventh_house', 'twelfth_house')]
        # 直接使用现有引擎主相位列表，保留判定边界是否变化。
        aspects = [{'p1': str(a.p1_name), 'p2': str(a.p2_name),
                    'aspect': str(a.aspect), 'orb': round(float(a.orbit), 6)}
                   for a in ChartDataFactory.create_natal_chart_data(chart.subject).aspects]
        scenarios.append({'offset_minutes': minutes, 'local_datetime': local.isoformat(),
                          'asc_sign': sign, 'angles': p['angles'],
                          'engine_houses': {k: v['house'] for k, v in planets.items()},
                          'whole_sign_houses': whole,
                          'engine_rulers': [get_domicile_ruler(x) for x in cusps],
                          'whole_sign_rulers': [get_domicile_ruler(
                              frames.SIGN_ORDER[(int(asc // 30) + i) % 12]) for i in range(12)],
                          'aspects': aspects})
    reference = scenarios[1]
    # 四轴：相对原时刻的有向最短偏移 + 三场景最大跨度（跨 0° 安全）
    for s in scenarios:
        s['angle_offset_from_base'] = {
            axis: round(angle_delta(s['angles'].get(axis, 0.0),
                                    reference['angles'].get(axis, 0.0)), 6)
            for axis in AXES}
    angle_spans = {
        axis: round(max_angle_span([s['angles'].get(axis, 0.0) for s in scenarios]), 6)
        for axis in AXES}
    fields = ('asc_sign', 'engine_houses', 'whole_sign_houses',
              'engine_rulers', 'whole_sign_rulers')
    changed = {field: any(s[field] != reference[field] for s in scenarios) for field in fields}
    changed['angles'] = any(s['angle_offset_from_base'][axis] > _ANGLE_EPS
                            or s['angle_offset_from_base'][axis] < -_ANGLE_EPS
                            for s in scenarios for axis in AXES)
    changed['angle_axes'] = [axis for axis in AXES if angle_spans[axis] > _ANGLE_EPS]

    def signatures(s):
        return {(tuple(sorted((a['p1'], a['p2']))), a['aspect']) for a in s['aspects']}
    changed['aspect_membership'] = any(signatures(s) != signatures(reference) for s in scenarios)
    return {'status': 'computed', 'scenario_minutes': [-15, 0, 15],
            'user_time_uncertainty': None,
            'note': '±15分钟仅为测试场景，未收到实际出生时间误差；三个采样点不能证明整个连续区间无边界变化。',
            'engine_house_system': system, 'scenarios': scenarios,
            'angle_span': angle_spans, 'changed': changed}


def markdown(result: dict | None) -> str:
    """同一份实算结果用于报告，旧产物不得假定稳定。"""
    if not result or result.get('status') != 'computed':
        return '### 出生时间敏感性\n\n未计算；不能据此声称宫位或相位稳定。\n'
    lines = ['### 出生时间敏感性', '',
             '±15分钟是分析场景，**不是已知出生误差**。三个采样点不等于连续区间保证。', '',
             '本次实际比较了 ASC/MC/DSC/IC 四轴、上升星座、引擎/整宫宫位归属、'
             '引擎/整宫宫主、引擎主相位集合。', '',
             '| 时间偏移 | 上升星座 | ASC 黄经 | MC 黄经 | DSC 黄经 | IC 黄经 |',
             '|---|---|---|---|---|---|']
    for s in result['scenarios']:
        angles = s['angles']
        lines.append(
            f"| {s['offset_minutes']:+d}分钟 | {frames.SIGN_CN[s['asc_sign']]} "
            f"| {angles['ASC 上升']:.4f}° | {angles['MC 天顶']:.4f}° "
            f"| {angles['DSC 下降']:.4f}° | {angles['IC 天底']:.4f}° |")
    # 四轴偏移与跨度：字段缺失的旧结果如实标「未记录」，不伪称稳定。
    spans = result.get('angle_span') or {}
    offsets = [s.get('angle_offset_from_base') or {} for s in result['scenarios']]
    if spans and all(offsets):
        axes_txt = []
        for axis in AXES:
            parts = []
            for s, off in zip(result['scenarios'], offsets):
                val = off.get(axis)
                if val is None:
                    continue
                parts.append(f"{s['offset_minutes']:+d}分 {val:+.4f}°")
            axes_txt.append(f"{axis}（相对原时刻：{'、'.join(parts)}；"
                            f"三场景最大跨度 {spans.get(axis, 0.0):.4f}°）")
        lines += ['', '四轴偏移（相对原时刻最短有向角距，跨 0° 已处理）：'
                  + '；'.join(axes_txt) + '。']
    else:
        lines += ['', '四轴偏移：旧结果未记录（未计算 ASC/MC/DSC/IC 的逐轴偏移）。']
    labels = {'asc_sign': '上升星座', 'engine_houses': '引擎宫位归属',
              'whole_sign_houses': '整宫宫位归属', 'engine_rulers': '引擎宫主',
              'whole_sign_rulers': '整宫宫主', 'angles': '四轴度数',
              'aspect_membership': '引擎相位集合'}
    lines += ['', '；'.join(f"{labels[k]}：{'有变化' if v else '三个样本一致'}"
                            for k, v in result['changed'].items() if k != 'angle_axes') + '。',
              '', '四轴度数与行星位置随时刻变化；相位集合一致也不表示误差角完全相同。'
                  '实际出生误差未知，超出测试范围应重新计算；涉及小时或精确四轴时不沿用此结论。', '']
    return '\n'.join(lines)
