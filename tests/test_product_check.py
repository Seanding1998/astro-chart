"""产物完整性闸门（⑧）：交付前拦「空/截断/占位/降级没留痕」。

为什么值得单独一组测试：这道闸门被挂成了**改名门禁**——`forecast.py` 自动任务目录模式下
不通过就不把文件夹改成终名。所以它**误报**的代价是「正常任务永远拿不到终名」，
**漏报**的代价是「半成品当成品交付」。两侧都贵，判据必须被试过。

这里用**合成产物**（tmp_path）测两侧边界；真实产物的通过性由另一条集成测试守。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import run                      # noqa: E402

from lib import contexts, product_check      # noqa: E402
from lib.forecast_consts import EVENT_COLUMNS  # noqa: E402

MONTHS = 12


def _classical_forecast_sections() -> list[str]:
    """v1.2.0 新增段落的**最小合法形态**（product_check 现在要求它们存在）。

    这里刻意只放能让结构闸门通过的骨架：标题 + 口径声明串。真实内容由
    `tests/test_classical_report.py` 与逐字节基线看守。
    """
    return [
        "=" * 72, "  【宫主星与接纳互容（古典技法）】", "=" * 72,
        "  口径：宫主星取「宫头所在星座」的古典庙主；现代守护星仅作说明",
        "  宫  宫头   古典主星  现代守护星  主星落座 落宫  主星尊贵/损害        主星状态",
        "    1  金牛     金星       金星（同）   摩羯      9宫     三分性+界          果宫（9宫）、逆行",
        "  说明：主星尊贵/损害按本质尊贵（庙5/旺4/三分性3/界2/面1，埃及界）",
        "  接纳与互容（互容 1 条／单向接纳 1 条）",
        "  口径：接纳「存在」= 落在对方尊贵里；「生效」= 两星之间还有相位",
        "    ★互容 金星（在摩羯）被 火星 以 旺 接纳；回敬 庙；相位 合",
        "  生效统计：1/2 条有相位（生效）；其余只算存在",
        "  Lilly 互容计分（CA p.115，只庙/旺级）：金星+4、火星+5",
        "",
        # v1.12.0：古典判定两段（口径串与段落标题都是闸门要求的）
        "=" * 72, "  【古典判定（得宗派·生命主·气质）】", "=" * 72,
        "  口径：得宗派三层次（行星与盘同派／星座极性／半球），全中为 hayz；"
        "生命主＝五生命点必然尊贵累加（庙5/旺4/三分性3/界2/面1）；"
        "气质以上升星座定主档（不做冷热干湿加总分）",
        "  三层全中（hayz）：月亮；出派：金星",
        "  生命主＝金星（22.0 分）",
        "  气质与体液（主档 黏液质（phlegmatic）；上升 双鱼（冷+湿））",
        "",
        "=" * 72, "  【古典判定（围攻·传光·东西方与速度·月亮空亡）】", "=" * 72,
        "  口径：围攻＝被两颗凶星两侧夹住且无吉星射线（夹角 ≤7° 为强判）；"
        "传光/收光以入相位为前提；月亮空亡＝换座前不再与七曜形成入相主相位",
        "  围攻（两凶星夹持；7° 内为强判；无吉星射线才算围攻）：本盘没有被两颗凶星两侧夹住的行星",
        "  光的传递 / 收集：本盘没有可判定的传递或收集",
        "  东方/西方与速度快慢：东方 月亮",
        "",
        "=" * 72, "  【留与逆行段（行运）】", "=" * 72,
        "  口径：留＝视运动几乎静止的那一刻（SR＝由顺转逆、SD＝由逆转顺）；逆行区间＝该行星的 SR→SD",
        "  2027-01-10 20:59  火星  转逆  处女 10.43°",
        "  落在逆行期内的成相：1 条",
        "",
        "=" * 72, "  【三限（tertiary progression）】", "=" * 72,
        "  口径：本库主用 T I（出生后每 1 天 ≙ 1 个朔望月）；朔望月 29.530588853 天、回归年 365.2422 天；"
        "三限→本命相位按 1.0° 紧容许度筛；一年一个切片",
        "  2026  36 岁  1991-04-10 15:30  445.26  1992-12-18 11:45  白羊 19.93°  水瓶 23.78°  12 宫",
        "",
        "=" * 72, "  【太阳返照盘（逐年）】", "=" * 72,
        "  口径：返照时刻＝太阳回到本命太阳黄经度的时刻；sect 按返照时刻重判；默认按出生地起盘",
        "  2026  2026-04-22 15:00  巨蟹 12.00°  日盘  1–4（3 颗）  月亮、金星",
        "",
        "=" * 72, "  【月亮返照盘（逐月）】", "=" * 72,
        "  口径：月返＝月亮回到本命月亮黄经度的时刻起盘，有效期到下一次月返（约 27.3 天）；"
        "sect 按返照时刻重判；默认按出生地起盘",
        "  2026-04  2026-04-05 03:12  双子 08.40°  夜盘  5–8（3 颗）  火星  水星",
        "    说明：月返粒度细（约 27 天），只看月返不下月度结论",
        "",
        "=" * 72, "  【应期节点（主星限·月限·法达·太阳弧·ZR·主限）】", "=" * 72,
        "  口径：月限=整宫推进/生日起点/年÷12 等分；法达=阿布·马谢尔版",
        "  ── 主星限（年界=生日，2026–2026）──",
        "    2026  28 岁  5 宫  处女   年主星 水星 2026-01-29→2027-01-29    月限( 5) 摩羯 土星",
        "",
        "=" * 72, "  【断语模板索引（模板全文见 references/09）】", "=" * 72,
        "    求财（财帛、共享资源、人脉）：2宫头双子→水星（落摩羯9宫）",
    ]


def _classical_chart_sections() -> list[str]:
    """chart 版古典技法段的最小合法骨架（纯文本标题，无【】）。"""
    return [
        "宫主星与接纳互容（古典技法）",
        "  口径：宫主星取「宫头所在星座」的古典庙主；现代守护星仅作说明",
        "  宫  宫头   古典主星  现代守护星  主星落座 落宫  主星尊贵/损害        主星状态",
        "    1  金牛     金星       金星（同）   摩羯      9宫     三分性+界          果宫（9宫）",
        "  说明：主星尊贵/损害按本质尊贵（庙5/旺4/三分性3/界2/面1，埃及界）",
        "  接纳与互容（互容 0 条／单向接纳 1 条）",
        "  口径：接纳「存在」= 落在对方尊贵里；「生效」= 两星之间还有相位",
        "  生效统计：1/1 条有相位（生效）；其余只算存在",
        "  Lilly 互容计分（CA p.115，只庙/旺级）：金星+5",
        "古典判定（得宗派·生命主·气质）",
        "  口径：得宗派三层次（行星与盘同派／星座极性／半球），全中为 hayz；"
        "生命主＝五生命点必然尊贵累加（庙5/旺4/三分性3/界2/面1）；"
        "气质以上升星座定主档（不做冷热干湿加总分）",
        "  三层全中（hayz）：月亮",
        "  生命主＝金星（22.0 分）",
        "  气质与体液（主档 黏液质（phlegmatic）；上升 双鱼（冷+湿））",
        "古典判定（围攻·传光·东西方与速度·月亮空亡）",
        "  口径：围攻＝被两颗凶星两侧夹住且无吉星射线（夹角 ≤7° 为强判）；"
        "传光/收光以入相位为前提；月亮空亡＝换座前不再与七曜形成入相主相位",
        "  围攻（两凶星夹持；7° 内为强判；无吉星射线才算围攻）：本盘没有被两颗凶星两侧夹住的行星",
        "  光的传递 / 收集：本盘没有可判定的传递或收集",
        "  东方/西方与速度快慢：东方 月亮",
        "断语模板索引（模板全文见 references/09）",
        "    事业（事业、工作日常、本人）：10宫头水瓶→土星（落白羊12宫）",
    ]


def _report_text(y0: int = 2026, y1: int = 2026) -> str:
    L = ["=" * 72, "本命盘", "=" * 72,
         "【行星与虚点】", "  太阳 摩羯 08.4°", "  月亮 双鱼 21.5°", "",
         "【宫位 / 四轴】", "  上升 巨蟹 12.0°", "  天顶 双鱼 20.1°", "",
         "【本命相位】", "  太阳 合 土星 误差 0.39°", "",
         "=" * 72, f"逐 月 天 象  ({y0} - {y1})", "=" * 72]
    for y in range(y0, y1 + 1):
        for m in range(1, MONTHS + 1):
            L += [f"【{y} 年 {m} 月】",
                  "◆ 月相（看该月主题落在哪个生活领域）:",
                  "  新月 01-18 双鱼 28.3°  落本命第9宫",
                  "◆ 慢行星过运（长期主题）:",
                  "  2026-01-02 流年土星 三合 本命太阳 误差 0.01°",
                  "◆ 火星过运（当月触发）:", "  （无）", ""]
    for y in range(y0, y1 + 1):
        L += [f"【{y} 年次限盘】 （对应出生后第 {y - 1999} 天 = 1999-03-13）",
              "◆ 次限与本命的关键相位（误差 3° 内，按紧密程度排序）:",
              "     次限太阳    合    本命月亮       误差 0.13°", ""]
    L += _classical_forecast_sections()
    return "\n".join(L)


def _prov(y0: int = 2026, y1: int = 2026, degraded=None) -> dict:
    return {
        "generated_at": "2026-10-03T04:44:32+00:00",
        "birth": {"date": "2000-04-22", "time": "21:30"},
        "config": {"zodiac_type": "Tropical", "house_system": "Placidus",
                   "start_year": y0, "end_year": y1,
                   "transit_points": ["Sun", "Saturn"], "event_count": 2,
                   "chunking": {"block_years": 3, "block_days": 1200, "pad_days": 1}},
        "engines": {"kerykeion": "6.0.2", "libephemeris": "3.2.1",
                    "pyswisseph": "2.10.3.2", "python": "3.14.4"},
        "chiron_source": "se1 (seas_18.se1)",
        "degraded": degraded,
        "license": {"skill": "AGPL-3.0", "license_file": "LICENSE"},
    }


def _events(y0: int = 2026) -> list[dict]:
    return [{"北京时间": f"{y0}-01-02 10:19", "年": y0, "月": 1,
             "流年星": "土星", "相位": "三合", "本命点": "太阳", "残余误差": 0.012}]


def _layered(d: Path, *, kind: str, y0: int = 2026, y1: int = 2026) -> None:
    """用**同一个 writer** 生成分层产物（v1.3.0 起产物闸门要求它齐全）。

    刻意不手写这些文件：手写就会与生产格式漂移，测试也就失去意义。
    """
    from lib import layers

    steps = {}
    for key in layers.step_keys(kind):
        body = [f"  {key} 的正文（测试桩）", "  列一      列二", "  ----      ----"]
        if key == "06":
            # v1.5.0：06 必须是**断语**（五段式），闸门会查这几个标记
            body = body + ["**断语**：测试桩", "**成色**：成（强度：中等）", "P1 取用神",
                           "P2 盘面事实", "P5 依据与反证"]
        # v1.6.0：报告 schema 校验会查分步 md 的长度下限（防压缩；v1.8.5 起从磁盘读正文），
        # 测试桩也必须像真实产物一样「有内容」——否则桩本身就不合格。
        from lib.report_render import MIN_STEP_CHARS, MIN_STEP_CHARS_DEFAULT
        target = MIN_STEP_CHARS.get(key, MIN_STEP_CHARS_DEFAULT) + 400
        i = 0
        while len("\n".join(body)) < target:
            i += 1
            body.append(f"  测试桩第 {i} 行：列一      列二      列三      "
                        f"（供长度下限判据使用，非事实数据）")
        if key == "07":
            # v1.27-N2：桩产物也要有真实的审查落盘槽位，否则源/派生一致性无从校验
            from lib import report_render as _rr
            body = body + list(_rr.review_section())
        steps[key] = {
            "body": body,
            "summary": f"第 {key} 步（测试桩）",
            "command": "pytest 桩",
            "data_source": "chart-data.json#/params",
            "selfcheck": ["数据已过 verify.py（测试桩）"],
            "generator": (layers.GENERATOR_AGENT if key == "06"
                          else layers.GENERATOR_SCRIPT),
        }
    # v1.7.0（首轮独立审查 S3）：闸门新增两条**产物级**判据——命令必须含 `--outdir`（可复跑）、
    # 流年报告必须有真实计数与应期窗口。测试桩因此也必须是一个「合法产物」，
    # 而不是只有壳（否则桩本身就该被闸门拦下——那才是判据在起作用）。
    extra: dict = {}
    if kind == "forecast":
        extra["range"] = {"start_year": y0, "end_year": y1, "events": 1}
        extra["timing"] = {"profection": [{"year_start": f"{y0}-01-01",
                                           "year_end": f"{y1 + 1}-01-01",
                                           "house": 1, "lord_cn": "土星"}]}
    layers.write_layered(
        d, kind=kind, version="test",
        command='pytest 桩 --outdir "<产物目录>"', steps=steps,
        data={"params": {"birth": {"date": "2000-04-22", "time": "21:30",
                                   "timezone": "Asia/Shanghai", "city": "广州",
                                   "latitude": 29.0, "longitude": 116.7},
                         "config": {"house_system": "Placidus", "zodiac_type": "Tropical"}},
              "classical": {"house_rulers": [], "essential": [], "receptions": {},
                            "is_diurnal": True},
              "validation": {"verify": {"ok": True, "failed": []}},
              **extra},
        title="测试报告", subtitle="pytest 桩",
        absent={"02": "测试桩未含", "03": "测试桩未含", "05": "测试桩未含"}
        if kind == "chart" else None,
        appendix=layers.appendix_md(params={"birth": {}, "config": {}}, kind=kind,
                                    version="test"))


def make_forecast_dir(root: Path, y0: int = 2026, y1: int = 2026,
                      degraded=None) -> Path:
    d = root / "case"
    d.mkdir(parents=True, exist_ok=True)
    (d / "完整报告.md").write_text(_report_text(y0, y1), encoding="utf-8")
    (d / "流年相位.json").write_text(
        json.dumps(_events(y0), ensure_ascii=False), encoding="utf-8")
    (d / "流年相位.csv").write_text(
        ",".join(EVENT_COLUMNS) + "\n" + f"{y0}-01-02 10:19,{y0},1,土星,三合,太阳,0.012\n",
        encoding="utf-8-sig")
    (d / "_provenance.json").write_text(
        json.dumps(_prov(y0, y1, degraded), ensure_ascii=False), encoding="utf-8")
    _layered(d, kind="forecast", y0=y0, y1=y1)
    if degraded:
        (d / "完整报告.md").write_text(
            "⚠ 数据降级: Chiron（libephemeris-keplerian-fallback）\n" + _report_text(y0, y1),
            encoding="utf-8")
        (d / "_params.json").write_text(
            json.dumps({"degraded": degraded}, ensure_ascii=False), encoding="utf-8")
    # v1.8.4：闸门新增「磁盘上每个产物都要在目录里登记」的反向判据 → 桩也要刷新目录
    from lib import layers
    layers.refresh_toc(d, kind="forecast")
    return d


# ─────────────────────────── 正例

def test_valid_forecast_dir_passes(tmp_path):
    rep = product_check.check_products(make_forecast_dir(tmp_path), stage="draft")
    assert rep.ok, rep.problems
    assert rep.kind == "forecast"
    assert rep.facts["月份小节数"] == 12
    assert rep.facts["次限切片数"] == 1
    assert rep.facts["流年事件数"] == 1


def _make_pass_review(d: Path) -> None:
    """把 07 审查结论改成合法的独立 PASS（只用于夹具，不写入真实报告）。"""
    from lib import report_render as rr
    p = d / "07-独立校验.md"
    text = p.read_text(encoding="utf-8")
    text = text.replace("- verdict: 未审查", "- verdict: PASS")
    text = text.replace("- reviewer: —", "- reviewer: 独立审查者（测试夹具）")
    text = text.replace("- reviewed_at: —", "- reviewed_at: 2026-10-23T11:00:00+08:00")
    text = text.replace("- final_status: —", "- final_status: PASS")
    p.write_text(text, encoding="utf-8")
    rr.publish(d)


def test_delivery_consistency_passes_after_clean_rebuild(tmp_path):
    """N2：07/JSON/HTML 同源重建后，合法 PASS 状态可以通过交付检查。"""
    d = make_forecast_dir(tmp_path)
    _make_pass_review(d)
    rep = product_check.check_products(d, stage="delivery")
    assert rep.ok, rep.problems


@pytest.mark.parametrize("stage", ["draft", "delivery"])
def test_standalone_product_check_blocks_broken_html_anchor(tmp_path, stage):
    """A3：单独产物闸门也消费 HTML 锚点判据。"""
    d = make_forecast_dir(tmp_path)
    _make_pass_review(d)
    hp = d / "report.html"
    hp.write_text(hp.read_text(encoding="utf-8").replace(
        "</body>", '<a href="#v128_missing_target">测试链接</a></body>'), encoding="utf-8")
    rep = product_check.check_products(d, stage=stage)
    assert not rep.ok
    assert any("v128_missing_target" in problem for problem in rep.problems)


def test_conflicting_verdict_blocks_both_delivery_gates(tmp_path):
    """A2：冲突源重发布后两道闸门均不得取首条 PASS 放行。"""
    from lib import report_render as rr
    d=make_forecast_dir(tmp_path)
    _make_pass_review(d)
    p=d/'07-独立校验.md'
    p.write_text(p.read_text(encoding='utf-8').replace('- verdict: PASS', '- verdict: PASS\n- verdict: FAIL'),encoding='utf-8')
    rr.republish(d)
    rd=rr.load_report(d)
    assert rr.validate(rd,html=(d/'report.html').read_text(encoding='utf-8'),stage='delivery')['errors']
    assert any('重复' in x for x in product_check.check_products(d,stage='delivery').problems)


def test_confirmation_item_tamper_blocks_both_delivery_gates(tmp_path):
    """A1：同源有效夹具通过后，仅篡改确认项必须在两道闸门阻断。"""
    from lib import report_render as rr
    d=make_forecast_dir(tmp_path)
    _make_pass_review(d)
    p=d/'07-独立校验.md'
    text=p.read_text(encoding='utf-8').replace('- verdict: PASS','- verdict: FAIL')
    text=text.replace('- findings: 无','- findings: F1 S2 测试问题')
    text=text.replace('- remediated: 无','- remediated: F1 测试修复')
    conf={'status':'PASS','reviewer':'独立审查者（测试夹具）','confirmed_at':'2026-10-23T13:00:00+08:00',
          'items':[{'id':'F1','status':'PASS','evidence':'仅测试证据'}]}
    text=text.replace('- final_status: PASS', '- final_status: PASS\n- confirmation: '+json.dumps(conf,ensure_ascii=False))
    p.write_text(text,encoding='utf-8')
    rr.republish(d)
    assert product_check.check_products(d,stage='delivery').ok
    hp=d/'report.html'
    hp.write_text(hp.read_text(encoding='utf-8').replace('F1：PASS','F1：FAIL'),encoding='utf-8')
    rd=rr.load_report(d)
    assert rr.validate(rd,html=hp.read_text(encoding='utf-8'),stage='delivery')['errors']
    assert any('面板' in x for x in product_check.check_products(d,stage='delivery').problems)


def test_delivery_blocks_json_only_review_tamper(tmp_path):
    """N2：只改报告数据.json 的 review（07 仍是未审查）必须阻断。"""
    d = make_forecast_dir(tmp_path)
    rd_path = d / "报告数据.json"
    rd = json.loads(rd_path.read_text(encoding="utf-8"))
    rd["meta"]["review"] = {"verdict": "PASS", "final_status": "",
                            "reviewer": "独立审查者（伪造）",
                            "reviewed_at": "2026-10-23T11:00:00+08:00",
                            "findings": [], "remediated": [], "sections": 1}
    rd_path.write_text(json.dumps(rd, ensure_ascii=False, indent=2), encoding="utf-8")
    rep = product_check.check_products(d, stage="delivery")
    assert not rep.ok
    assert any("不一致" in m or "审查记录" in m for m in rep.problems), rep.problems


def test_delivery_blocks_html_badge_tamper(tmp_path):
    """N2：只改 HTML 徽章（07/JSON 仍是未审查）必须阻断。"""
    d = make_forecast_dir(tmp_path)
    hp = d / "report.html"
    html = hp.read_text(encoding="utf-8")
    html = html.replace("终审：待审查", "终审：已通过")
    hp.write_text(html, encoding="utf-8")
    rep = product_check.check_products(d, stage="delivery")
    assert not rep.ok
    assert any("徽章" in m for m in rep.problems), rep.problems


def test_degraded_dir_with_traceability_passes(tmp_path):
    d = make_forecast_dir(tmp_path, degraded={"chiron": "keplerian"})
    rep = product_check.check_products(d, stage="draft")
    assert rep.ok, rep.problems
    assert rep.facts["degraded"] is True


# ─────────────────────────── 反例：缺文件 / 截断 / 占位

def test_missing_provenance_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    (d / "_provenance.json").unlink()
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("_provenance.json" in m for m in rep.problems)


def test_truncated_report_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    text = (d / "完整报告.md").read_text(encoding="utf-8")
    (d / "完整报告.md").write_text(text.split("【2026 年 6 月】")[0], encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("月份小节数" in m for m in rep.problems)


def test_thin_month_block_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    text = (d / "完整报告.md").read_text(encoding="utf-8")
    # 把一个月份小节掏空（只剩标题）——典型的「有标题没内容」截断
    text = text.replace(
        "【2026 年 6 月】\n◆ 月相（看该月主题落在哪个生活领域）:\n"
        "  新月 01-18 双鱼 28.3°  落本命第9宫\n◆ 慢行星过运（长期主题）:\n"
        "  2026-01-02 流年土星 三合 本命太阳 误差 0.01°\n◆ 火星过运（当月触发）:\n  （无）\n",
        "【2026 年 6 月】\n\n")
    (d / "完整报告.md").write_text(text, encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("内容过少" in m for m in rep.problems)


def test_placeholder_text_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    with open(d / "完整报告.md", "a", encoding="utf-8") as fh:
        fh.write("\n  太阳 位置: 待补充\n")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("占位串" in m for m in rep.problems)


def test_llm_report_is_not_scanned_for_placeholders(tmp_path):
    """第三方生成的 *_llm_report.md 不归我们管，扫它会误报。"""
    d = make_forecast_dir(tmp_path)
    (d / "张_llm_report.md").write_text("Value: None", encoding="utf-8")
    from lib import layers
    layers.refresh_toc(d, kind="forecast")          # v1.8.4：新加的产物也要登记
    assert product_check.check_products(d, stage="draft").ok


# ─────────────────────────── 反例：留痕不一致 / 表头 / orb

def test_degraded_marker_without_provenance_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    (d / "完整报告.md").write_text(
        "⚠ 数据降级: Chiron\n" + _report_text(), encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("降级留痕不一致" in m for m in rep.problems)


def test_csv_header_mismatch_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    (d / "流年相位.csv").write_text("时间,星,相位\nx,y,z\n", encoding="utf-8-sig")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("表头不对" in m for m in rep.problems)


def test_non_exact_orb_event_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    (d / "流年相位.csv").write_text(
        ",".join(EVENT_COLUMNS) + "\n2026-01-02 10:19,2026,1,土星,三合,太阳,0.42\n",
        encoding="utf-8-sig")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("精准成相" in m for m in rep.problems)


def test_event_year_out_of_range_fails(tmp_path):
    d = make_forecast_dir(tmp_path)
    (d / "流年相位.csv").write_text(
        ",".join(EVENT_COLUMNS) + "\n2030-01-02 10:19,2030,1,土星,三合,太阳,0.01\n",
        encoding="utf-8-sig")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("年份不在" in m for m in rep.problems)


# ─────────────────────────── chart / synastry / 认不出的目录

def test_chart_dir_valid_and_truncated_report_fails(tmp_path):
    d = tmp_path / "chart"
    d.mkdir()
    (d / "张_params.json").write_text(json.dumps({
        "params": {"planets": {"sun": {}}, "angles": {"ASC 上升": 1.0, "MC 天顶": 2.0},
                   "houses": {f"{i}宫": {} for i in range(1, 13)}}}), encoding="utf-8")
    (d / "张_report.md").write_text(
        "\n".join(["x"] * 20 + _classical_chart_sections()), encoding="utf-8")
    _layered(d, kind="chart")
    from lib import layers
    layers.refresh_toc(d, kind="chart")             # v1.8.4：目录要登记每个产物
    assert product_check.check_products(d, stage="draft").ok

    (d / "张_report.md").write_text("x\n", encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok and any("截断" in m for m in rep.problems)


def _synastry_dir(root: Path, *, with_layers: bool = True) -> Path:
    d = root / "syn"
    d.mkdir(parents=True, exist_ok=True)
    (d / "合盘_跨盘相位.csv").write_text(
        "p1,相位,p2,误差,角度,运动\n太阳,合,月亮,0.03,0,入相\n", encoding="utf-8-sig")
    (d / "合盘_叠宫.csv").write_text(
        "方向,点,落宫,宫内偏移,宫宽\n本人→叶,太阳,5,3.2,28.1\n", encoding="utf-8-sig")
    (d / "合盘_报告.md").write_text(
        "纯事实数据\n"
        "=" * 72 + "\n  【组合盘（中点盘）】\n" + "=" * 72 + "\n"
        "  口径：两盘黄经取中点合成的一张**抽象盘**；中点盘**没有自己的时刻与纬度**，"
        "所以**不能直接拿它做推运**\n"
        "| 行星 | 星座 | 度数 | 落宫 |\n|------|------|------|------|\n"
        "| 太阳 | 射手 | 20.42° | 8 宫 |\n"
        "\n" + "=" * 72 + "\n  【时空盘（Davison）】\n" + "=" * 72 + "\n"
        "  口径：时间中点 + 地理中点起的一张**真实盘**；地理中点可能落在海上等无意义处\n"
        "| 行星 | 星座 | 度数 | 落宫 |\n|------|------|------|------|\n"
        "| 太阳 | 射手 | 20.26° | 2 宫 |\n",
        encoding="utf-8")
    if with_layers:
        _layered(d, kind="synastry")
        from lib import layers
        layers.refresh_toc(d, kind="synastry")      # v1.8.4：目录要登记每个产物
    return d


def test_synastry_dir_with_layers_passes(tmp_path):
    """合盘也要有分层交付（v1.3.0 终审 🟠4）：四轴不留方向、分层齐备 → 通过。"""
    rep = product_check.check_products(_synastry_dir(tmp_path), stage="draft")
    assert rep.ok, rep.problems


def test_gate_rejects_toc_row_removed(tmp_path):
    """回归测试（终审 🟠1 的假阴性）：只删文件清单表里那一行，闸门必须红。"""
    d = make_forecast_dir(tmp_path)
    toc = d / "00-目录.md"
    lines = [l for l in toc.read_text(encoding="utf-8").splitlines()
             if not (l.startswith("|") and "07-独立校验.md" in l)]
    toc.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("没有登记" in m for m in rep.problems), rep.problems


def test_gate_rejects_block_key_moved_into_body(tmp_path):
    """回归测试（终审 🟠1 的假阴性）：把「门禁自检：」挪出【本节·输出】块，闸门必须红。"""
    d = make_forecast_dir(tmp_path)
    f = d / "05-应期节点.md"
    text = f.read_text(encoding="utf-8").replace("- 门禁自检：", "- 门禁自检说明：")
    f.write_text(text + "\n门禁自检：（挪到正文里）\n", encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("块内缺键" in m for m in rep.problems), rep.problems


def test_gate_rejects_step06_without_verdicts(tmp_path):
    """v1.5.0：`06-断语与解读.md` 若退回空骨架（没有断语五段），闸门必须红。

    用户的原话：「报告里只有星盘信息，没有任何断语」——这条就是防止再退回去。
    """
    d = make_forecast_dir(tmp_path)
    f = d / "06-断语与解读.md"
    text = f.read_text(encoding="utf-8")
    for mark in ("**断语**", "P1 取用神", "P2 盘面事实", "P5 依据与反证", "成色"):
        text = text.replace(mark, "（略）")
    f.write_text(text, encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("缺断语要素" in m for m in rep.problems), rep.problems


def test_gate_rejects_kind_mismatch(tmp_path):
    """chart-data.json 的 kind 与实际产物类型不符 → 红。"""
    d = make_forecast_dir(tmp_path)
    data = json.loads((d / "chart-data.json").read_text(encoding="utf-8"))
    data["kind"] = "chart"
    (d / "chart-data.json").write_text(json.dumps(data, ensure_ascii=False),
                                       encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok and any("kind" in m for m in rep.problems), rep.problems


def test_synastry_axis_movement_must_be_na(tmp_path):
    d = _synastry_dir(tmp_path)
    (d / "合盘_跨盘相位.csv").write_text(
        "p1,相位,p2,误差,角度,运动\n上升,合,太阳,0.03,0,出相\n", encoding="utf-8-sig")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any(contexts.MOVEMENT_NA in m for m in rep.problems)


def test_unknown_dir_fails(tmp_path):
    (tmp_path / "nothing.txt").write_text("x", encoding="utf-8")
    rep = product_check.check_products(tmp_path, stage="draft")
    assert not rep.ok and "认不出" in rep.problems[0]


# ─────────────────────────── CLI 退出码

@pytest.mark.slow
def test_cli_exit_codes(tmp_path):
    good = make_forecast_dir(tmp_path / "good")
    bad = make_forecast_dir(tmp_path / "bad")
    (bad / "流年相位.csv").unlink()

    r = run(["scripts/product_check.py", str(good), "--stage", "draft"])
    assert r.returncode == 0, r.stdout[-800:]
    assert "草稿结构检查通过" in r.stdout
    delivery = run(["scripts/product_check.py", str(good)])
    assert delivery.returncode == 1 and "独立审查" in delivery.stdout

    r = run(["scripts/product_check.py", str(bad)])
    assert r.returncode == 1


def test_generate_report_validate_blocks_source_mismatch(tmp_path):
    """N2：只改报告数据.json（07 仍 未审查）时 --validate 必须 exit 1。"""
    d = make_forecast_dir(tmp_path)
    rp = d / "报告数据.json"
    rd = json.loads(rp.read_text(encoding="utf-8"))
    rd["meta"]["review"] = {"verdict": "PASS", "final_status": "",
                            "reviewer": "独立审查者（伪造）",
                            "reviewed_at": "2026-10-23T11:00:00+08:00",
                            "findings": [], "remediated": [], "sections": 1}
    rp.write_text(json.dumps(rd, ensure_ascii=False, indent=2), encoding="utf-8")
    r = run(["scripts/generate_report.py", "--outdir", str(d), "--validate"])
    assert r.returncode == 1
    assert "审查记录" in (r.stdout + r.stderr), (r.stdout + r.stderr)[-1000:]


def test_generate_report_validate_blocks_html_badge_mismatch(tmp_path):
    """N2：只改 HTML 徽章时 --validate 必须 exit 1 并指出徽章不一致。"""
    d = make_forecast_dir(tmp_path)
    hp = d / "report.html"
    hp.write_text(hp.read_text(encoding="utf-8").replace("终审：待审查", "终审：已通过"),
                  encoding="utf-8")
    r = run(["scripts/generate_report.py", "--outdir", str(d), "--validate"])
    assert r.returncode == 1
    assert "徽章" in (r.stdout + r.stderr), (r.stdout + r.stderr)[-1000:]


def test_generate_report_validate_blocks_07_changed_without_rebuild(tmp_path):
    """N2：07 改了但未重建 JSON/HTML → 陈旧/不一致，必须阻断。"""
    d = make_forecast_dir(tmp_path)
    p7 = d / "07-独立校验.md"
    p7.write_text(p7.read_text(encoding="utf-8") + "\n补充说明：事后手改。\n",
                  encoding="utf-8")
    r = run(["scripts/generate_report.py", "--outdir", str(d), "--validate"])
    assert r.returncode == 1
    out = r.stdout + r.stderr
    assert ("报告陈旧" in out) or ("审查记录" in out), out[-1000:]
    assert "报告校验未通过" in r.stdout

    r = run(["scripts/product_check.py", str(tmp_path / "nope")])
    assert r.returncode == 3


# ─────────────────────────── 接线：闸门必须真接上，产物目录走统一解析

def test_gate_is_wired_in_all_scripts():
    """源级守卫：三个排盘脚本都必须接产物闸门、不通过就 FAIL，且产物目录走
    `inputs.resolve_outdir()`（口径单一：给了 --outdir 就用它，不给就近桌面默认）。

    v1.3.1 起「任务目录协议」（`case_dir.create_temp_case/finalize_case`）整体删除；
    v1.10.0 起 `--outdir` 可选、默认落桌面产出目录（此前"必填"的旧决定作废）。
    """
    root = Path(__file__).resolve().parent.parent
    for name in ("forecast.py", "chart.py", "synastry.py"):
        src = (root / "scripts" / name).read_text(encoding="utf-8")
        assert "product_check.check_products(" in src, f"{name} 没接产物闸门"
        assert "exitcodes.FAIL" in src, f"{name} 产物不通过时应以 FAIL 退出"
        for dead in ("case_dir", "create_temp_case", "finalize_case"):
            assert dead not in src, f"{name} 还留着已删除的任务目录协议: {dead}"
        assert "resolve_outdir(" in src, f"{name} 的 --outdir 必须走 inputs.resolve_outdir()"


def test_missing_outdir_defaults_to_desktop(tmp_path):
    """不给 `--outdir` → 在**桌面**默认目录里落产物（exit 0）。把桌面指到临时目录验证，
    并对两个覆盖点各测一次：本 skill 的 `ASTRO_CHART_DESKTOP` 与通用的 `XDG_DESKTOP_DIR`
    （harness 无关——任何运行环境都能重定向，不必改代码）。"""
    from conftest import CHART_CMDS, run

    for var in ("ASTRO_CHART_DESKTOP", "XDG_DESKTOP_DIR"):
        desktop = tmp_path / var
        desktop.mkdir()
        r = run(["scripts/chart.py"] + CHART_CMDS["本人"], env={var: str(desktop)})
        assert r.returncode == 0, (var, r.returncode, r.stderr[-800:])
        made = list(desktop.glob("*/本人_report.md"))
        assert len(made) == 1, f"{var}: 应在桌面建默认目录并落产物，实测 {list(desktop.iterdir())}"


# ── v1.8.6（子代理实跑）：交付目录卫生 ─────────────────────────────────────

def test_backup_file_in_product_dir_is_rejected(tmp_path):
    """交付目录里不许留 `*.bak`——要提示移入 `_scratch\\`。"""
    d = make_forecast_dir(tmp_path)
    (d / "06-断语与解读.md.bak").write_text("备份", encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("临时/备份文件" in m and "_scratch" in m for m in rep.problems), rep.problems


def test_unregistered_subdirectory_is_rejected(tmp_path):
    """子目录必须在目录里声明（内部工作目录用 `_` 前缀）。"""
    d = make_forecast_dir(tmp_path)
    (d / "本命盘-独立复核").mkdir()
    (d / "本命盘-独立复核" / "x_params.json").write_text("{}", encoding="utf-8")
    rep = product_check.check_products(d, stage="draft")
    assert not rep.ok
    assert any("没有登记子目录" in m for m in rep.problems), rep.problems


def test_scratch_dir_is_not_registered_and_not_rejected(tmp_path):
    """`_scratch\\` 是本地产物区：不登记、也不判失败。"""
    from lib import layers
    d = make_forecast_dir(tmp_path)
    (d / "_scratch").mkdir()
    (d / "_scratch" / "_rewrite.py").write_text("# 临时脚本", encoding="utf-8")
    layers.refresh_toc(d, kind="forecast")
    tail = (d / "00-目录.md").read_text(encoding="utf-8").split("## 其他产出")[-1]
    assert "| `_scratch/` |" not in tail, "`_scratch/` 不该被登记成产物行"
    assert product_check.check_products(d, stage="draft").ok


def test_refresh_toc_registers_declared_subdirectory(tmp_path):
    """声明的子目录被登记后，闸门应放行。"""
    from lib import layers
    d = make_forecast_dir(tmp_path)
    (d / "本命盘-独立复核").mkdir()
    (d / "本命盘-独立复核" / "x_params.json").write_text("{}", encoding="utf-8")
    layers.refresh_toc(d, kind="forecast")
    assert "| `本命盘-独立复核/` |" in (d / "00-目录.md").read_text(encoding="utf-8")
    assert product_check.check_products(d, stage="draft").ok
