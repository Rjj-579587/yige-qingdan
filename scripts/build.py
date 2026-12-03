# -*- coding: utf-8 -*-
"""从源码重新打包一格清单 exe。需先 pip install PySide6-Essentials PyInstaller pillow。"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "daily_grid_widget.py"


def main():
    ap = argparse.ArgumentParser(description="打包一格清单 exe")
    ap.add_argument("--out", default=str(ROOT / "dist"), help="输出目录")
    args = ap.parse_args()

    if not SRC.exists():
        sys.exit(f"找不到源码：{SRC}")
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        sys.exit("缺少 PyInstaller，请先运行：pip install PySide6-Essentials PyInstaller pillow")

    out = Path(args.out).expanduser()
    work = ROOT / "_build"
    cmd = [sys.executable, "-m", "PyInstaller", "--onefile", "--windowed", "--clean",
           "--hidden-import", "PySide6.QtNetwork", "--name", "一格清单",
           "--distpath", str(out), "--workpath", str(work),
           "--specpath", str(ROOT), str(SRC)]
    print("执行：", " ".join(cmd))
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(r.returncode)
    exe = out / "一格清单.exe"
    print(f"[OK] 打包完成：{exe}（{exe.stat().st_size / 1024 / 1024:.1f} MB）")
    shutil.rmtree(work, ignore_errors=True)
    (ROOT / "一格清单.spec").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
