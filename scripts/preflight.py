#!/usr/bin/env python3
"""强制首检：不通过就别排盘。

为什么是闸门而不是文档建议：前序会话一次首检都没做过，直接排盘，结果
（a）凯龙精度降级要靠看 stderr 才发现，而当时 stderr 已被 `2>/dev/null` 压掉；
（b）4 年区间崩溃一度被当成自己参数用错。两件事都本该被首检挡住。

六步：
  1. 解释器    venv 存在、Python >= 3.12
  2. 依赖      kerykeion / pyswisseph / sxtwl 能导入
  3. 星历文件  venv/.../swisseph/ephe/{seas_18,sepl_18,semo_18}.se1 齐且大小对
  4. 星历功能  真的用 se1 算一次凯龙（文件在但读不出来也算失败）
  5. 冒烟      kerykeion 算一个已知盘（太阳应为 Cap 29.72°）
  6. 落盘凭证  <skill>/.preflight.json

用法:
  python scripts/preflight.py            # 只检查，通过则 exit 0，否则 exit 2
  python scripts/preflight.py --fetch    # 缺星历时顺带下载
  python scripts/preflight.py --json     # 机读输出
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS.parent
VENV_PY = SKILL_ROOT / "venv" / ("Scripts/python.exe" if sys.platform == "win32"
                                 else "bin/python")
CRED = SKILL_ROOT / ".preflight.json"

sys.path.insert(0, str(SCRIPTS))

INSTRUCTION = """\
首检未通过，先按提示处理后重跑：
    cd {root}
    python scripts/setup.py            # 建 venv + 装依赖（约 1 分钟，需联网）
    venv/Scripts/python.exe scripts/preflight.py
真要在缺星历的环境里跑，加 --allow-degraded；此时报告会显式标注降级。
""".format(root=SKILL_ROOT)

MIN_PY = (3, 12)
DEPS = {"kerykeion": "核心计算", "swisseph": "凯龙星历（pyswisseph）",
        "sxtwl": "四柱复核（verify.py 用）"}
SMOKE = ("from kerykeion import AstrologicalSubjectFactory;"
         "s=AstrologicalSubjectFactory.from_birth_data('T',1990,1,20,9,20,"
         "lng=113.6254,lat=34.7466,tz_str='Asia/Shanghai',online=False);"
         "print(s.sun.sign, round(s.sun.position,2))")


def _pkg_version(dist: str) -> str | None:
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version(dist)
    except PackageNotFoundError:
        return None


def check(fetch: bool = False) -> dict:
    """跑六步，返回报告 dict。不退出进程，方便被其它脚本和测试复用。"""
    from lib import ephemeris as em

    steps: list[dict] = []

    def add(name: str, ok: bool, detail: str, *, fatal: bool = True) -> bool:
        steps.append({"step": name, "ok": ok, "detail": detail,
                      "fatal": fatal})
        return ok

    # 1 解释器
    py_ok = sys.version_info[:2] >= MIN_PY and (
        not VENV_PY.exists() or Path(sys.executable) == VENV_PY
        or sys.prefix != getattr(sys, "base_prefix", sys.prefix))
    py_detail = (f"Python {platform.python_version()} @ {sys.executable}")
    if not VENV_PY.exists():
        py_detail += f"（未找到 venv 解释器 {VENV_PY}，先跑 scripts/setup.py）"
        py_ok = False
    add("解释器", py_ok, py_detail)

    # 2 依赖
    dep_bad = []
    dep_ver: dict[str, str | None] = {}
    for mod, why in DEPS.items():
        try:
            __import__(mod)
        except Exception as exc:
            dep_bad.append(f"{mod}（{why}）: {exc}")
        else:
            dep_ver[mod] = _pkg_version("pyswisseph" if mod == "swisseph" else mod)
    add("依赖", not dep_bad,
        "全部就绪 " + ", ".join(f"{k}={v}" for k, v in dep_ver.items())
        if not dep_bad else "; ".join(dep_bad))

    # 3 星历文件
    missing = em.missing_ephemeris()
    fetched: dict | None = None
    if missing and fetch:
        fetched = em.ensure_ephemeris()
        missing = em.missing_ephemeris()
    add("星历文件", not missing,
        "三个 se1 齐备" if not missing
        else "; ".join(f"{k}({v})" for k, v in missing.items())
             + ("" if fetch else "；加 --fetch 可自动下载"))

    # 4 星历功能
    ephe_ok, ephe_msg = em.ephemeris_status(use_cache=False)
    add("星历功能", ephe_ok, ephe_msg)

    # 5 冒烟
    smoke_ok = False
    smoke_detail = "未执行（前置步骤失败）"
    if all(s["ok"] for s in steps):
        import subprocess
        r = subprocess.run([sys.executable, "-c", SMOKE],
                           capture_output=True, text=True)
        smoke_ok = r.returncode == 0 and "Cap" in r.stdout
        smoke_detail = (r.stdout.strip() or r.stderr.strip())[:200]
    add("冒烟", smoke_ok, smoke_detail + "（期望 Cap 29.72）")

    ok = all(s["ok"] for s in steps if s["fatal"])
    # 6 落盘凭证
    cert = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "executable": sys.executable,
        "versions": {k: _pkg_version("pyswisseph" if k == "swisseph" else k)
                     for k in DEPS},
        "ephe": {name: (em.ephe_dir() / name).stat().st_size
                 if (em.ephe_dir() / name).exists() else None
                 for name in em.EPHE_FILES},
        "ok": ok,
    }
    if ok:
        try:
            CRED.write_text(json.dumps(cert, ensure_ascii=False, indent=2),
                            encoding="utf-8")
        except OSError:
            pass

    return {"ok": ok, "steps": steps, "cert": cert, "fetched": fetched,
            "instruction": INSTRUCTION}


def read_credential() -> dict | None:
    try:
        return json.loads(CRED.read_text(encoding="utf-8"))
    except Exception:
        return None


def credential_valid() -> bool:
    """凭证有效 = 上次通过、且 Python/依赖版本/星历大小都没变。"""
    c = read_credential()
    if not c or not c.get("ok"):
        return False
    if c.get("python") != platform.python_version():
        return False
    from lib import ephemeris as em
    want_ver = {k: _pkg_version("pyswisseph" if k == "swisseph" else k)
                for k in DEPS}
    if c.get("versions") != want_ver:
        return False
    want_ephe = {name: (em.ephe_dir() / name).stat().st_size
                 if (em.ephe_dir() / name).exists() else None
                 for name in em.EPHE_FILES}
    return c.get("ephe") == want_ephe


def gate(allow_degraded: bool = False, verbose: bool = False) -> dict | None:
    """排盘脚本入口用：返回 degraded 标记（None=正常）。

    不通过且没给 --allow-degraded：打印指引并 sys.exit(2)。
    """
    from lib import ephemeris as em
    if credential_valid():
        ok, msg = em.ephemeris_status()
        if ok:
            return None
        degraded = {"reason": msg, "affected_points": ["Chiron"],
                    "source": "libephemeris-keplerian-fallback"}
    else:
        rep = check()
        if rep["ok"]:
            return None
        step = next((s for s in rep["steps"] if not s["ok"]), None)
        degraded = {"reason": (step or {}).get("detail", "首检未通过"),
                    "affected_points": ["Chiron"],
                    "source": "libephemeris-keplerian-fallback"}
    if not allow_degraded:
        print(INSTRUCTION, file=sys.stderr)
        sys.exit(2)
    print(f"⚠ 首检未通过，已按 --allow-degraded 继续：{degraded['reason']}",
          file=sys.stderr)
    return degraded


def main() -> int:
    from lib import console
    console.utf8_console()
    ap = console.parser("astro-chart 环境首检")
    ap.add_argument("--fetch", action="store_true",
                    help="星历缺失时自动下载")
    ap.add_argument("--json", action="store_true", help="机读输出")
    args = console.parse(ap)

    from lib import ephemeris as em
    em.quiet()

    rep = check(fetch=args.fetch)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 2

    print("astro-chart 环境首检")
    for s in rep["steps"]:
        mark = "OK" if s["ok"] else "!!"
        print(f"  [{mark}] {s['step']:<8} {s['detail']}")
    print(f"\n结论：{'PASS' if rep['ok'] else 'FAIL'}")
    if not rep["ok"]:
        print("\n" + rep["instruction"])
        return 2
    print(f"凭证 → {CRED}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
