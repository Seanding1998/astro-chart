#!/usr/bin/env python3
"""一次性环境安装：在 skill 目录下建 venv、装依赖、下载星历，最后跑首检。

运行: python scripts/setup.py          # 自动选源
      python scripts/setup.py --mirror # 强制走清华镜像（国内网络推荐）

装好后所有脚本都用 <skill>/venv 里的解释器跑，见 SKILL.md。
可重复运行：已装好的依赖会跳过，失败中断的会接着装。

注意：早期版本这里有个坑 —— 只要 kerykeion 在就 `return`，导致后面
「补装可选依赖」和「校验」两步永远不执行（pyswisseph 就是这么被漏掉的，
直到要用凯龙星历时才发现）。现在改成逐项体检。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import venv
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = SKILL_ROOT / "venv"
REQ_FILE = SKILL_ROOT / "requirements.txt"
PY = VENV_DIR / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")

# 逐个导入检查用的模块名（包名与模块名不一定一致）
CORE_MODULES = ["kerykeion", "swisseph", "sxtwl", "pytest"]

MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"

SMOKE = (
    "from kerykeion import AstrologicalSubjectFactory;"
    "s=AstrologicalSubjectFactory.from_birth_data('T',1998,1,29,12,7,"
    "lng=113.6254,lat=34.7466,tz_str='Asia/Shanghai',online=False);"
    "assert s.sun.sign=='Aqu', s.sun.sign;"
    "print('  冒烟通过 — 太阳', s.sun.sign, round(s.sun.position,2))"
)


def run(cmd: list[str]) -> bool:
    print("  $", " ".join(cmd))
    return subprocess.run(cmd).returncode == 0


def has_module(mod: str) -> bool:
    if not PY.exists():
        return False
    return subprocess.run([str(PY), "-c", f"import {mod}"],
                          capture_output=True).returncode == 0


def main() -> int:
    # 这个脚本要用**系统 Python** 跑（它负责建 venv），所以不能依赖 lib/：
    # UTF-8 出口就地处理，避免 GBK 控制台把中文进度误判成异常。
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8")     # type: ignore[union-attr]
            except (AttributeError, ValueError, OSError):
                pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", action="store_true",
                    help="强制使用清华 PyPI 镜像")
    args = ap.parse_args()

    if sys.version_info < (3, 12):
        sys.exit(f"需要 Python 3.12+（Kerykeion 要求），当前 {sys.version.split()[0]}")

    if not PY.exists():
        print(f"1/4 创建 venv → {VENV_DIR}")
        venv.create(VENV_DIR, with_pip=True)
    else:
        print(f"1/4 venv 已存在 → {VENV_DIR}")

    pip_base = [str(PY), "-m", "pip", "install", "--quiet"]
    MIRROR_ARGS = ["-i", MIRROR, "--trusted-host", "pypi.tuna.tsinghua.edu.cn"]

    def pip_install(pkgs: list[str], use_mirror: bool) -> bool:
        return run(pip_base + pkgs + (MIRROR_ARGS if use_mirror else []))

    # requirements.txt 里钉死的版本必须真的对上 —— 只检查「模块能不能 import」
    # 会漏掉版本漂移：已装 6.0.4 时 import 照样成功，但数值结果就不保证与基线
    # 一致了（冷装实测过一次：装成 6.0.4）。
    def pinned_versions() -> dict[str, str]:
        out: dict[str, str] = {}
        for line in REQ_FILE.read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if "==" in line:
                name, _, ver = line.partition("==")
                out[name.strip()] = ver.strip()
        return out

    def installed_version(dist: str) -> str | None:
        """必须问 **venv 的解释器** —— setup.py 跑在系统 Python 下，
        在本地查 importlib.metadata 会查不到 venv 里装的包（假报警）。"""
        if not PY.exists():
            return None
        r = subprocess.run(
            [str(PY), "-c",
             f"from importlib.metadata import version; print(version({dist!r}))"],
            capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None

    def version_mismatch() -> dict[str, tuple]:
        bad = {}
        for name, want in pinned_versions().items():
            got = installed_version(name)
            if got != want:
                bad[name] = (got, want)
        return bad

    missing = [m for m in CORE_MODULES if not has_module(m)]
    mismatch = version_mismatch()

    print("2/4 安装依赖")
    if missing or mismatch:
        for name, (got, want) in mismatch.items():
            print(f"  版本不符: {name} 已装 {got}，requirements 钉的是 {want} → 重装")
        subprocess.run([str(PY), "-m", "pip", "install", "--quiet",
                        "--upgrade", "pip"])
        # 直接把钉死的包指到目标版本，pip 会自动降级/升级
        targets = (["-r", str(REQ_FILE)] if missing
                   else [f"{n}=={w}" for n, (_g, w) in mismatch.items()])
        if not pip_install(targets, args.mirror):
            if args.mirror:
                sys.exit("安装失败。手工排查见 references/troubleshooting.md")
            print("\n直连失败，改用清华镜像重试...")
            if not pip_install(targets, True):
                sys.exit("安装失败。手工排查见 references/troubleshooting.md")
    else:
        print("  依赖已齐且版本符合 requirements")

    # 逐个复查：requirements.txt 装完仍可能缺（例如 sxtwl 没有对应 wheel）
    still = [m for m in ("kerykeion", "swisseph") if not has_module(m)]
    if still:
        sys.exit(f"核心依赖仍不可用: {', '.join(still)}，见 troubleshooting.md")
    for mod in ("sxtwl", "pytest"):
        if not has_module(mod):
            print(f"  ! {mod} 装不上，跳过（verify.py 的四柱检查/回归测试会跳过）")

    print("3/4 下载星历（凯龙用）")
    sys.path.insert(0, str(SKILL_ROOT / "scripts"))
    from lib import ephemeris as em            # noqa: E402
    em.quiet()
    res = em.ensure_ephemeris()
    if res["downloaded"]:
        print(f"  已下载 {', '.join(res['downloaded'])} → {res['dir']}")
    for err in res["errors"]:
        print(f"  ! {err}")
    if not res["downloaded"] and not res["errors"]:
        print("  已就绪，跳过")

    print("4/4 首检")
    rc = subprocess.run([str(PY), str(SKILL_ROOT / "scripts" / "preflight.py")],
                        cwd=SKILL_ROOT).returncode
    if rc != 0:
        print("\n首检未过 —— 上面有具体原因。排盘脚本会因此拒绝运行（退出码 2），")
        print("确需在缺星历环境跑可加 --allow-degraded（必然留痕）。")

    print(f"\n解释器: {PY}")
    print("注意: Kerykeion 是 AGPL-3.0，本 skill 同样以 AGPL-3.0 发布（见 LICENSE）。")
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
