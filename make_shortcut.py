# -*- coding: utf-8 -*-
"""在桌面创建「QR识别器」快捷方式（用当前 Python 环境的 pythonw.exe 启动 qr_gui.py）。"""
import os
import sys

import win32com.client


def main():
    app_dir = os.path.dirname(os.path.abspath(__file__))
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(exe):
        exe = sys.executable
    script = os.path.join(app_dir, "qr_gui.py")
    icon = os.path.join(app_dir, "qr_icon.ico")
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    lnk_path = os.path.join(desktop, "QR识别器.lnk")

    shell = win32com.client.Dispatch("WScript.Shell")
    lnk = shell.CreateShortcut(lnk_path)
    lnk.TargetPath = exe
    lnk.Arguments = '"%s"' % script
    lnk.WorkingDirectory = app_dir
    lnk.IconLocation = icon + ",0"
    lnk.Description = "QR 识别器 - 自动识别剪贴板/图片中的二维码"
    lnk.Save()
    print("created:", lnk_path, os.path.exists(lnk_path))


if __name__ == "__main__":
    main()
