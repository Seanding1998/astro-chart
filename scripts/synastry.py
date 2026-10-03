#!/usr/bin/env python3
"""合盘（synastry）：跨盘相位 + 双向叠宫 + 事实层报告（可选双轮盘 SVG）。

用法:
  python scripts/synastry.py --a 本人_params.json --b 叶_params.json \
      --name-a 本人 --name-b 叶 --outdir ./astro-out/合盘 [--chart]

产出:
  合盘_跨盘相位.csv   p1/相位/p2/误差/运动（四轴作为独立点参与）
  合盘_叠宫.csv       A 的每颗星 → 落 B 第几宫 + 宫内偏移 + 宫宽（双向）
  合盘_报告.txt       纯事实层，不含解读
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

from lib import case_dir                        # noqa: E402  ⑦ 任务目录协议
from lib import exitcodes, product_check        # noqa: E402  ⑧ 产物闸门
from lib import contexts                        # noqa: E402
from lib import ephemeris as em                 # noqa: E402
from lib.report import write_csv                # noqa: E402

# 参考脚本的计数口径：14 点 × 14 点、单向
GOLD_14 = 14


def main() -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser("两张盘的合盘")
    ap.add_argument("--a", required=True, help="A 的 _params.json")
    ap.add_argument("--b", required=True, help="B 的 _params.json")
    ap.add_argument("--name-a", default="A")
    ap.add_argument("--name-b", default="B")
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--chart", action="store_true", help="额外输出双轮盘 SVG")
    ap.add_argument("--orb-keep", type=float, default=3.0,
                    help="报告里「紧密相位」的阈值（默认 3°）")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--allow-degraded", action="store_true")
    args = console.parse(ap)

    em.quiet(args.verbose)
    import preflight
    preflight.gate(args.allow_degraded)

    pa, pb = Path(args.a), Path(args.b)
    for p in (pa, pb):
        if not p.exists():
            print(f"找不到 {p}", file=sys.stderr)
            return exitcodes.INPUT

    a = contexts.load_chart(pa, args.name_a)
    b = contexts.load_chart(pb, args.name_b)
    if set(a.points) != set(b.points):
        print("两张盘的点位不一致，无法合盘", file=sys.stderr)
        return exitcodes.INPUT

    fwd = contexts.cross_aspects(a, b)
    rev = contexts.cross_aspects(b, a)
    ov_ab = contexts.house_overlay(a, b)
    ov_ba = contexts.house_overlay(b, a)

    auto_case = not args.outdir
    if auto_case:
        outdir = case_dir.create_temp_case(label=f"{args.name_a}x{args.name_b}")
        print(f"任务文件夹（临时名，跑完自动改名）: {outdir}")
    else:
        outdir = Path(args.outdir)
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

    report = contexts.render_report(a, b, fwd, ov_ab, ov_ba, args.orb_keep)
    (outdir / "合盘_报告.txt").write_text(report, encoding="utf-8")
    print(report)

    if args.chart:
        try:
            from kerykeion import (AstrologicalSubjectFactory, ChartDataFactory,
                                   ChartDrawer)

            def subject_from(path: Path, label: str):
                d = json.loads(path.read_text(encoding="utf-8"))
                p = d.get("params", d)
                bb = p["birth"]
                loc = bb["local_datetime"]
                return AstrologicalSubjectFactory.from_birth_data(
                    name=label, year=int(loc[0:4]), month=int(loc[5:7]),
                    day=int(loc[8:10]), hour=int(loc[11:13]),
                    minute=int(loc[14:16]), lng=float(bb["longitude"]),
                    lat=float(bb["latitude"]), tz_str=bb["timezone"],
                    city=bb.get("city"), nation=bb.get("nation"), online=False)

            s1, s2 = subject_from(pa, args.name_a), subject_from(pb, args.name_b)
            data = ChartDataFactory.create_synastry_chart_data(s1, s2)
            ChartDrawer(data, chart_language="CN").save_svg(
                output_path=str(outdir), filename="合盘_双轮盘")
        except Exception as exc:                 # 画图失败不影响 CSV/报告
            print(f"  双轮盘生成失败（不影响其它产出）: {exc}", file=sys.stderr)

        # 但 `--chart` 是用户**显式要的**产物：缺了就不算交付（终审 N4）
        if not list(outdir.glob("*双轮盘*.svg")):
            print("你显式要了 --chart，但双轮盘 SVG 没生成出来 → 判不交付", file=sys.stderr)
            return exitcodes.FAIL

    # ⑧ 产物完整性闸门：产物都落盘之后才查；不通过就不改名（停在临时名上）
    chk = product_check.check_case_dir(outdir)
    if not chk.ok:
        print("\n" + product_check.render(chk), file=sys.stderr)
        print("\n产物检查未通过：**不交付**。"
              + ("任务文件夹保持临时名。" if auto_case else "请修完再重跑。"),
              file=sys.stderr)
        return exitcodes.FAIL
    print(f"产物完整性检查: 通过（{chk.kind}，{len(chk.warnings)} 项警告）")

    if auto_case:
        outdir = case_dir.finalize_case(
            outdir, f"{args.name_a}x{args.name_b}", "合盘")
        print(f"任务文件夹已改名: {outdir.name}")

    print(f"\n产出 → {outdir.resolve()}")
    print(f"  跨盘相位 {len(fwd)} 条（单向）/ {len(rev)} 条（反向）；"
          f"叠宫 {len(ov_ab)} + {len(ov_ba)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
