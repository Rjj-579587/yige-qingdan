# -*- coding: utf-8 -*-
"""一格清单安装脚本：复制 exe 到目标目录、创建桌面快捷方式、可选开机自启。"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

APP = "一格清单"
EXE_NAME = "一格清单.exe"
RUN_KEY = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run"
DEFAULT_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / APP


def find_exe():
    here = Path(__file__).resolve().parent.parent
    for p in (here / "assets" / EXE_NAME, here / EXE_NAME):
        if p.exists():
            return p
    raise FileNotFoundError(f"找不到 {EXE_NAME}，请确认技能包 assets/ 目录完整")


def create_shortcut(target, desktop):
    desktop.mkdir(parents=True, exist_ok=True)
    lnk = desktop / f"{APP}.lnk"
    try:
        import win32com.client  # type: ignore
        shell = win32com.client.Dispatch("WScript.Shell")
        sc = shell.CreateShortcut(str(lnk))
        sc.TargetPath = str(target)
        sc.WorkingDirectory = str(target.parent)
        sc.Description = "打开一格清单桌面小组件"
        sc.save()
        print(f"[OK] 桌面快捷方式：{lnk}")
        return
    except Exception:
        pass
    ps = (
        "$ws=New-Object -ComObject WScript.Shell;"
        f"$lnk=$ws.CreateShortcut('{lnk}');"
        f"$lnk.TargetPath='{target}';"
        f"$lnk.WorkingDirectory='{target.parent}';"
        f"$lnk.Description='打开一格清单桌面小组件';$lnk.Save()"
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, text=True)
    if r.returncode == 0 and lnk.exists():
        print(f"[OK] 桌面快捷方式：{lnk}")
    else:
        print(f"[WARN] 自动创建快捷方式失败，请右键 exe 手动发送到桌面：{r.stderr.strip()}")


def set_autostart(target, enable=True):
    if sys.platform != "win32":
        return
    if enable:
        cmd = ["reg", "add", RUN_KEY, "/v", APP, "/t", "REG_SZ",
               "/d", f'"{target}"', "/f"]
    else:
        cmd = ["reg", "delete", RUN_KEY, "/v", APP, "/f"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(f"[OK] 开机自启：{'已开启' if enable else '已关闭'}" if r.returncode == 0
          else f"[WARN] 开机自启设置失败：{r.stderr.strip()}")


def main():
    ap = argparse.ArgumentParser(description="安装一格清单桌面组件")
    ap.add_argument("--dir", default=str(DEFAULT_DIR), help="安装目录")
    ap.add_argument("--desktop", default=str(Path.home() / "Desktop"), help="桌面路径")
    ap.add_argument("--autostart", action="store_true", help="设置开机自启")
    ap.add_argument("--no-autostart", action="store_true", help="关闭开机自启")
    ap.add_argument("--run", action="store_true", help="装完立即启动")
    args = ap.parse_args()

    src = find_exe()
    dest_dir = Path(args.dir).expanduser()
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / EXE_NAME
    shutil.copy2(src, dest)
    print(f"[OK] 程序已安装：{dest}")

    create_shortcut(dest, Path(args.desktop).expanduser())
    if args.autostart:
        set_autostart(dest, True)
    if args.no_autostart:
        set_autostart(dest, False)
    if args.run:
        subprocess.Popen([str(dest)], cwd=str(dest_dir))
        print("[OK] 已启动一格清单")
    else:
        print(f"提示：双击 {dest} 或桌面快捷方式即可打开")


if __name__ == "__main__":
    main()
