#!/usr/bin/env python3
"""合盘（synastry）：跨盘相位 + 双向叠宫 + 事实层报告（可选双轮盘 SVG）。

用法:
  python scripts/synastry.py --a 本人_params.json --b 叶_params.json \
      --name-a 本人 --name-b 叶 --outdir "<任务文件夹>" [--chart]

产出:
  合盘_跨盘相位.csv   p1/相位/p2/误差/运动（四轴作为独立点参与）
  合盘_叠宫.csv       A 的每颗星 → 落 B 第几宫 + 宫内偏移 + 宫宽（双向）
  合盘_报告.md       纯事实层，不含解读
  合盘_双轮盘.svg     --chart 时输出

为什么有这个脚本（B7 的立项理由）：以前 scripts/ 下只有 chart.py /
forecast.py / setup.py，没有合盘，而合盘是前序任务主线，只能手写，
第一版还因为环形宫位判定写错而返工。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

from lib import exitcodes, product_check        # noqa: E402  ⑧ 产物闸门
from lib import contexts                        # noqa: E402
from lib import ephemeris as em                 # noqa: E402
em.install_default_backend()                    # v1.9.0：默认 C 后端（须先于 import kerykeion）
from lib.report import write_csv                # noqa: E402

# 参考脚本的计数口径：14 点 × 14 点、单向
GOLD_14 = 14


def subject_from(path: Path, label: str):
    """从 `_params.json` 重建一张引擎盘（双轮盘与关系合成盘都要用）。

    与 `scripts/chart.py` 的构造口径一致：同一出生数据、`online=False`、默认宫位制。
    """
    import json as _json
    from kerykeion import AstrologicalSubjectFactory

    d = _json.loads(Path(path).read_text(encoding="utf-8"))
    p = d.get("params", d)
    bb = p["birth"]
    loc = bb["local_datetime"]
    return AstrologicalSubjectFactory.from_birth_data(
        name=label, year=int(loc[0:4]), month=int(loc[5:7]),
        day=int(loc[8:10]), hour=int(loc[11:13]),
        minute=int(loc[14:16]), lng=float(bb["longitude"]),
        lat=float(bb["latitude"]), tz_str=bb["timezone"],
        city=bb.get("city"), nation=bb.get("nation"), online=False)


def main() -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser("两张盘的合盘")
    ap.add_argument("--a", default=None, help="A 的 _params.json（除 --republish-layers 外必填）")
    ap.add_argument("--b", default=None, help="B 的 _params.json（除 --republish-layers 外必填）")
    ap.add_argument("--name-a", default="A")
    ap.add_argument("--name-b", default="B")
    ap.add_argument("--outdir", default=None,
                    help="产物目录；不给则在桌面建 <今天>_合盘_<A>×<B>/")
    ap.add_argument("--chart", action="store_true", help="额外输出双轮盘 SVG")
    ap.add_argument("--orb-keep", type=float, default=3.0,
                    help="报告里「紧密相位」的阈值（默认 3°）")
    ap.add_argument("--start-year", type=int, default=None, help="时空次限起始年；须与 --end-year 同时给出")
    ap.add_argument("--end-year", type=int, default=None, help="时空次限结束年；须与 --start-year 同时给出")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--allow-degraded", action="store_true")
    ap.add_argument("--republish-layers", action="store_true",
                    help="只重渲染 report.html 与行数登记（agent 补齐 04 后用），不重算数值")
    args = console.parse(ap)

    # v1.6.0（A7）：只重渲染，不重算——见 chart.py 同名分支。
    if args.republish_layers:
        from lib import report_render
        if not args.outdir:
            print("--republish-layers 必须配 --outdir", file=sys.stderr)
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

    if not (args.a and args.b):
        ap.print_usage(sys.stderr)
        print("synastry.py: --a 与 --b 是必填（只有 --republish-layers 可以不给）",
              file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    if (args.start_year is None) != (args.end_year is None) or (
            args.start_year is not None and
            (not 1 <= args.start_year <= args.end_year <= 9999)):
        print("时空次限须同时给有效的 --start-year 与 --end-year（起年不晚于止年）",
              file=sys.stderr)
        return exitcodes.INPUT

    # v1.6.0（C5 / F-07 的同类根因）：**输入校验必须放在环境门禁之前**。
    # chart.py/forecast.py 早就这么做了（`chart.py:181-185` 的注释写明理由），只有合盘漏了——
    # 于是环境没就绪时，同一个「文件路径写错」会得到 2 ENV 而不是 3 INPUT，契约不一致。
    pa, pb = Path(args.a), Path(args.b)
    for p in (pa, pb):
        if not p.exists():
            print(f"找不到 {p}", file=sys.stderr)
            return exitcodes.INPUT

    # v1.6.0（C5）：名字要能安全当文件名（v1.5.0 未净化 → 可写出 outdir 之外）
    from lib import inputs as inputs_mod
    args.name_a = inputs_mod.name_token(args.name_a, field="--name-a")
    args.name_b = inputs_mod.name_token(args.name_b, field="--name-b")

    em.quiet(args.verbose)
    # v1.7.0（审计 P1-5 结案）：两张盘都按 tzdata 历史 LMT 口径建（`lib/civil_time.py`）
    from lib import civil_time
    _ct = civil_time.install()
    if args.verbose or not _ct["installed"]:
        print(civil_time.render_status())
    import preflight
    gate_degraded = preflight.gate(args.allow_degraded)

    try:
        a = contexts.load_chart(pa, args.name_a)
        b = contexts.load_chart(pb, args.name_b)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        # v1.5.0：坏 JSON 会让 `--a <坏 json>` 以 1 + traceback 结束（应为 INPUT=3）
        print(f"读取 _params.json 失败（{type(exc).__name__}）：{exc}", file=sys.stderr)
        print("这两个文件必须是用 `scripts/chart.py` 产出的 `*_params.json`。", file=sys.stderr)
        return exitcodes.INPUT
    if set(a.points) != set(b.points):
        print("两张盘的点位不一致，无法合盘", file=sys.stderr)
        return exitcodes.INPUT

    fwd = contexts.cross_aspects(a, b)
    rev = contexts.cross_aspects(b, a)
    ov_ab = contexts.house_overlay(a, b)
    ov_ba = contexts.house_overlay(b, a)

    # 产物目录：给了 --outdir 就用它；没给则在桌面建 <今天>_合盘_<A>×<B>/（v1.10.0）。
    outdir = inputs_mod.resolve_outdir(args.outdir, kind="synastry",
                                       name=args.name_a, name_b=args.name_b)
    outdir.mkdir(parents=True, exist_ok=True)

    write_csv(outdir / "合盘_跨盘相位.csv",
              [{"p1": r["A点"], "相位": r["相位"], "p2": r["B点"],
                "误差": r["误差"], "角度": r["角度"], "运动": r["运动"]}
               for r in fwd],
              ["p1", "相位", "p2", "误差", "角度", "运动"])

    write_csv(outdir / "合盘_叠宫.csv",
              [{"方向": f"{args.name_a}→{args.name_b}", "点": r["点"],
                "落宫": r["落宫"], "宫内偏移": r["宫内偏移"], "宫宽": r["宫宽"]}
               for r in ov_ab]
              + [{"方向": f"{args.name_b}→{args.name_a}", "点": r["点"],
                  "落宫": r["落宫"], "宫内偏移": r["宫内偏移"], "宫宽": r["宫宽"]}
                 for r in ov_ba],
              ["方向", "点", "落宫", "宫内偏移", "宫宽"])

    report_core = contexts.render_report(a, b, fwd, ov_ab, ov_ba, args.orb_keep)
    # v1.17.0：关系合成盘（组合盘/时空盘）——两段追加在报告尾部，归入 03 层
    # （01/02 的切分基于 report_core，所以追加不会把合成盘混进叠宫层）
    from lib import composite as composite_mod
    s1, s2 = subject_from(pa, args.name_a), subject_from(pb, args.name_b)
    comp = composite_mod.pair(s1, s2, name=f"{args.name_a}×{args.name_b}")
    comp_lines = composite_mod.render_block(comp, width=72)
    progression = None
    if args.start_year is not None:
        from lib import composite_progression
        progression = composite_progression.series(
            s1, s2, args.start_year, args.end_year, name=f"{args.name_a}×{args.name_b}")
        comp_lines += composite_progression.render_block(progression, width=72)
    report = report_core.rstrip("\n") + "\n" + "\n".join(comp_lines) + "\n"
    (outdir / "合盘_报告.md").write_text(report, encoding="utf-8")
    print(report)

    # v1.3.0 分层交付（**新增产物**；上面 CSV/报告一个字节未动）：
    #   00-目录.md / 01-跨盘相位.md / 02-叠宫.md / 03-合盘报告.md / 04-断语与解读.md /
    #   05-独立校验.md / 附论-精度与不确定性.md / chart-data.json / report.html
    from lib import layers as layers_mod
    from lib import report_render as report_render_mod
    from lib import selfcheck as selfcheck_mod
    from lib.version import skill_version

    def _split_report(text: str) -> tuple[list[str], list[str]]:
        """按报告的节标记切开（事实层复用同一份文本，不重写一份实现）。"""
        i1, i3 = text.find("【一】"), text.find("【三】")
        if i1 < 0 or i3 <= i1:
            raise RuntimeError("合盘报告的节标记变了（【一】/【三】）：分层交付需要它们来切分")
        return text[i1:i3].splitlines(), text[i3:].splitlines()

    cross_lines, overlay_lines = _split_report(report_core)
    ver = {"a": selfcheck_mod.verify_one(pa), "b": selfcheck_mod.verify_one(pb)}
    both_ok = ver["a"]["ok"] and ver["b"]["ok"]
    pa_params = json.loads(pa.read_text(encoding="utf-8"))
    pa_params = pa_params.get("params", pa_params)
    cmd = (f'venv/Scripts/python.exe scripts/synastry.py --a "{pa}" --b "{pb}" '
           f'--name-a {args.name_a} --name-b {args.name_b}'
           + (' --chart' if args.chart else '')
           + (f' --start-year {args.start_year} --end-year {args.end_year}'
              if progression else '')
           + ' --outdir "<产物目录>"')
    # v1.7.0（报告首页星盘图）：`--chart` 的双轮盘必须在 `write_layered` **之前**画好——
    # 分层交付会立刻渲染 `report.html`，图晚一步写就会漏出报告。
    if args.chart:
        try:
            from kerykeion import ChartDataFactory, ChartDrawer

            # s1 / s2 已在上面（关系合成盘）建好，这里直接用，不再重复构造
            data = ChartDataFactory.create_synastry_chart_data(s1, s2)
            ChartDrawer(data, chart_language="CN").save_svg(
                output_path=str(outdir), filename="合盘_双轮盘")
        except Exception as exc:                 # 画图失败不影响 CSV/报告
            print(f"  双轮盘生成失败（不影响其它产出）: {exc}", file=sys.stderr)

        # 但 `--chart` 是用户**显式要的**产物：缺了就不算交付（终审 N4）
        if not list(outdir.glob("*双轮盘*.svg")):
            print("你显式要了 --chart，但双轮盘 SVG 没生成出来 → 判不交付", file=sys.stderr)
            return exitcodes.FAIL

    layers_mod.write_layered(
        outdir, kind="synastry", version=skill_version(), command=cmd,
        steps={
            "01": {"body": cross_lines,
                   "summary": f"跨盘相位：{args.name_a} → {args.name_b}（含紧密相位筛选）",
                   "data_source": "合盘_跨盘相位.csv（同一份数据）",
                   "command": cmd,
                   "selfcheck": [
                       "数据已过 `verify.py`（两张盘各五项）" if both_ok
                       else "⚠ verify.py 未通过：" + str([k for k, v in ver.items() if not v["ok"]]),
                       "四轴相位的「运动」列一律为 `—`（四轴无可靠日速）"]},
            "02": {"body": overlay_lines,
                   "summary": "叠宫：双方行星落在对方哪一宫（双向各一张表）",
                   "data_source": "合盘_叠宫.csv（同一份数据）",
                   "command": "无（由前序数据推导）",
                   "selfcheck": ["落宫均在 1–12", "叠宫**不**用于判断吉凶（只有领域侧重）"]},
            "03": {"body": report_core.splitlines() + comp_lines,
                   "summary": "合盘事实层全文（跨盘相位 + 紧密相位 + 双向叠宫）；"
                              "另含关系合成盘：组合盘（中点盘）与时空盘（Davison）；"
                              + ("按年附时空次限" if progression else "未给年份区间，不出时空次限"),
                   "data_source": "合盘_报告.md（本文件即其副本）+ chart-data.json#/composite"
                                  + (" + #/composite_progression" if progression else ""),
                   "command": cmd,
                   "selfcheck": ["口径已声明（跨盘相位沿用本命容许度；只给事实与功能触发）",
                                 "关系合成盘的边界已印（中点盘无独立时刻、不能推运；"
                                 "时空盘可推演但地理中点可能无意义）",
                                 "时空次限已核：1.0° 紧容许度、每年一个切片、"
                                 "仅与时空盘本命比较" if progression else
                                 "未给年份区间，不计算时空次限；补上年份可解锁"]},
            "04": {"body": [
                "## 本盘适用的断语模板（合盘）", "",
                "1. **关系主题**：按 `references/05-合盘.md` 第三节的跨盘相位分层——"
                "先看**光体与四轴**的跨盘相位，再看**内行星**，最后看外行星与虚点",
                "2. **领域侧重**：叠宫只说明「对方的行星落在你哪一宫」（注意力/领域），"
                "**不许**据此断吉凶（第四条纪律）",
                "3. **措辞**：按第六节——说「你们之间在 X 上容易……」，不说「你注定……」", "",
                "## ⛔ 待 agent 填写（防假读门禁：按上面的 references 清单逐条摘关键句，只写文件名不算）", "",
                "- 本步必须补齐：**逐条断语**（依据：点/相位/orb）+ **成立条件** + **反证条件**",
                "- 必须按上方「已加载 references」清单**逐条摘 1–2 句关键句**；只写文件名不算",
                "- 单盘结论（本命尊贵、宫主星）不在本产物里：见双方各自的本命任务"],
                "summary": "断语与解读：依据 / 成立条件 / 反证条件（脚本落骨架，由 agent 填）",
                "data_source": "chart-data.json + references/05、09",
                "command": "无（解读层由 agent 生成）",
                "generator": layers_mod.GENERATOR_AGENT,
                "title_note": "本节是**解读层**：脚本只落骨架与「本盘适用模板索引」，内容由 agent 补齐。",
                "selfcheck": ["⛔ 待 agent 完成：断语依据 / 成立条件 / 反证条件 / references 关键句摘录"]},
            "05": {"body": selfcheck_mod.render(ver["a"]).splitlines() + [
                "", f"## 另一张盘（{args.name_b}）"] + selfcheck_mod.render(ver["b"]).splitlines() + [
                "", "## 产物闸门（运行时）", "",
                "- 判据：CSV/报告齐全 / 四轴运动列为 `—` / 叠宫落宫 1–12 / **分层产物齐全** / "
                "**报告 schema 校验**",
                "- 结论：见命令输出；未通过即 `exit 1`，**不交付**（修完再重跑）",
                *report_render_mod.review_section()],
                "summary": "独立校验：两张盘各五项自检 + 合盘产物闸门判据",
                "data_source": "自检结果（`lib/selfcheck.py`）",
                "command": cmd,
                "selfcheck": ["自检项与阈值见 `docs/maintenance.md`"]},
            "06": {"body": layers_mod.guide_md(kind="synastry", start_year=args.start_year,
                                                end_year=args.end_year).splitlines(),
                   "summary": "继续深测：本次覆盖了什么、再补哪些输入能解锁什么、下一条命令",
                   "data_source": "本产物目录（覆盖清单）＋ `SKILL.md` 路由表",
                   "command": "无（引导回路；命令见本节表内）",
                   "selfcheck": ["覆盖清单与本产物实际产出一致（跨盘相位 + 双向叠宫 + 骨架）"]},
        },
        data={"birth": {"a": pa.name, "b": pb.name},
              "params": pa_params,
              "classical": {"note": "合盘不计算单盘古典尊贵；见双方各自的本命任务"},
              "cross_aspects": {"forward": len(fwd), "reverse": len(rev)},
              "overlays": {"a_to_b": len(ov_ab), "b_to_a": len(ov_ba)},
              "composite": comp,
              **({"composite_progression": progression} if progression else {}),
              "validation": {"verify": ver}},
        title=f"合盘报告 · {args.name_a} × {args.name_b}",
        subtitle=f"跨盘相位 + 双向叠宫 · astro-chart v{skill_version()}",
        appendix=layers_mod.appendix_md(params=pa_params, kind="synastry",
                                        version=skill_version(),
                                        degraded=gate_degraded),
        degraded=gate_degraded,
        paths=(pa, pb))

    # ⑧ 产物完整性闸门：产物都落盘之后才查；不通过就以退出码 1 结束（不交付）
    # v1.8.4：把目录里**还没登记**的产物补进 00-目录.md（扫描目录，不会漂移）
    layers_mod.refresh_toc(outdir, kind="synastry")
    chk = product_check.check_products(outdir)
    if not chk.ok:
        print("\n" + product_check.render(chk), file=sys.stderr)
        print("\n产物检查未通过：**不交付**（修完再重跑）。", file=sys.stderr)
        return exitcodes.FAIL
    print(f"产物完整性检查: 通过（{chk.kind}，{len(chk.warnings)} 项警告）")

    # v1.6.0（C11）：两张盘的自检结果同样必须影响退出码（数据没过 verify 不得交付）
    if not both_ok:
        print(f"\n数据自检未通过：{[k for k, v in ver.items() if not v['ok']]}",
              file=sys.stderr)
        print("按硬规则 5，数据没过 verify 不得交付——产物已落盘，但本次 **exit 1**。",
              file=sys.stderr)
        return exitcodes.FAIL

    print(f"\n产出 → {outdir.resolve()}")
    print(f"  跨盘相位 {len(fwd)} 条（单向）/ {len(rev)} 条（反向）；"
          f"叠宫 {len(ov_ab)} + {len(ov_ba)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
