#!/usr/bin/env python3
"""schema 驱动报告器（v1.6.0 · 目标书 A1/A3/A7）。

读 `{产物目录}/报告数据.json` → 渲染 `report.html`。**agent 不再手写任何 HTML。**

用法:
  # 1) 由产物目录现成文件重建 schema 数据并渲染（常规用法）
  python generate_report.py --outdir <产物目录>

  # 2) 只校验，不写盘（交付前闸门）
  python generate_report.py --outdir <产物目录> --validate

  # 3) 分步 md 被手工改过之后：只重渲染 + 回写行数登记，**不重算任何数值**
  python generate_report.py --outdir <产物目录> --republish-layers

输入契约（顶层五个固定域 `meta` / `natal` / `transit` / `steps` / `md_digest`，字段名不得随意增删；
正文以磁盘上的 `NN-*.md` 为唯一源，`md_digest` 只存哈希）
与渲染器支持的 markdown 子集，逐字段表见 `references/html-report-guide.md`。

退出码（`lib/exitcodes.py`）：
  0  通过（`--validate` 无 errors）
  1  校验未通过（errors 非空）——**阻断**，不许把这份产物交出去
  3  输入问题（`--outdir` 不存在 / 缺 `chart-data.json` / JSON 坏）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import exitcodes, report_render  # noqa: E402


def main() -> None:
    from lib import console
    console.utf8_console()
    ap = console.parser("由 schema 渲染报告（report.html）")
    ap.add_argument("--outdir", required=True,
                    help="产物目录（必填；其中应有 chart-data.json 与分步 md）")
    ap.add_argument("--validate", action="store_true",
                    help="只校验报告数据（顶层域/长度下限/占位文本/数值范围/口径一致性/观感判据）")
    ap.add_argument("--republish-layers", action="store_true",
                    help="重渲染 + 回写 00-目录.md 与 chart-data.json 的行数/生成者，不重算数值")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出校验结果")
    ap.add_argument("--no-look-check", action="store_true",
                    help="跳过观感判据（class/id ≥ 40、CSS ≥ 6 KB）")
    ap.add_argument("--stage", choices=("draft","delivery"), default="delivery", help="--validate 的检查阶段；默认交付")
    args = console.parse(ap)

    outdir = Path(args.outdir)
    if not outdir.is_dir():
        print(f"产物目录不存在: {outdir}", file=sys.stderr)
        sys.exit(exitcodes.INPUT)
    if not (outdir / report_render.DATA_FILE).is_file():
        print(f"缺 {report_render.DATA_FILE}：报告器只消费它，不自己算盘", file=sys.stderr)
        sys.exit(exitcodes.INPUT)

    strict_look = not args.no_look_check

    if args.republish_layers:
        # v1.8.6（子代理实跑 B3）：重渲染时顺带刷新目录——agent 加了文件就不必记得手改目录
        from lib import layers as _layers
        _layers.refresh_toc(outdir)

    try:
        if args.validate:
            # 校验**磁盘上那份**（report.html 的实际输入），而不是现算一份——
            # 否则「报告数据.json 被改坏」这类问题永远看不见。
            rd = report_render.load_report(outdir)
            warnings: list[str] = []
            if rd is None:
                rd = report_render.build_from_dir(outdir)
                warnings.append(f"缺 {report_render.REPORT_FILE}：已按磁盘分段 md 现算一份校验，"
                                f"但**没有落盘**——请跑一次不带 --validate 的渲染")
            html = (outdir / report_render.HTML_FILE)
            res = report_render.validate(
                rd, html=html.read_text(encoding="utf-8") if html.is_file() else None,
                strict_look=strict_look, stage=args.stage)
            stale = report_render.stale_steps(rd, outdir)
            res["errors"] += [f"报告陈旧：{s}" for s in stale]
            # v1.27-N2：源 07 ↔ 派生 报告数据.json 必须一致；delivery 阻断，draft 提示。
            src_errors = report_render.review_source_errors(rd, outdir)
            if src_errors:
                if args.stage == "delivery":
                    res["errors"] += src_errors
                else:
                    res.setdefault("warnings", []).extend(src_errors)
            res["warnings"] = warnings + (res.get("warnings") or [])
        elif args.republish_layers:
            res = report_render.republish(outdir, validate_look=strict_look)
        else:
            res = report_render.publish(outdir, validate_look=strict_look)
    except (ValueError, KeyError) as exc:
        print(f"报告数据不合法（{type(exc).__name__}）：{exc}", file=sys.stderr)
        sys.exit(exitcodes.FAIL)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        for w in res.get("warnings") or []:
            print(f"⚠ {w}")
        for e in res.get("errors") or []:
            print(f"❌ {e}")
        for c in res.get("republished") or []:
            print(f"↻ 已回写 {c}")
        st = res.get("stats") or {}
        if st:
            print(f"观感判据：class/id 选择器 {st.get('selectors')} 个"
                  f"（类 {st.get('classes')} / id {st.get('ids')}）；"
                  f"内嵌 CSS {st.get('css_bytes')} 字节")
        if res.get("errors"):
            print(f"\n报告校验未通过（{len(res['errors'])} 项）：**阻断**，不许交付。")
        else:
            print(("交付校验：通过（0 项错误）" if args.validate and args.stage=="delivery" else "草稿检查：通过，尚非交付确认（0 项错误）")
                  + (f"，{len(res.get('warnings') or [])} 项警告" if res.get("warnings") else ""))
            if not args.validate:
                print(f"已写出: {outdir / report_render.REPORT_FILE}、{outdir / report_render.HTML_FILE}")

    sys.exit(exitcodes.FAIL if res.get("errors") else exitcodes.OK)


if __name__ == "__main__":
    main()
