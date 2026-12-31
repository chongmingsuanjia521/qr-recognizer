# -*- coding: utf-8 -*-
"""QRClip - 剪贴板二维码/条码自动识别托盘工具。

监听剪贴板：只要复制/截图了一张图片，自动识别其中的二维码，
把内容写入剪贴板并弹出提示卡片。常驻托盘，右键菜单可暂停/历史/开机自启。
"""
import ctypes
import datetime
import json
import os
import queue
import sys
import threading
import tkinter as tk

from PIL import Image, ImageDraw, ImageGrab
import pystray

import qr_core

APP_DIR = os.path.dirname(os.path.abspath(__file__))
HIST_FILE = os.path.join(APP_DIR, "history.jsonl")
MUTEX_NAME = "Local\\QRClipWatcherSingleInstance"

# ---------- 配色 ----------
C_BG = "#1f2430"
C_BG2 = "#161a22"
C_FG = "#e8ebf2"
C_SUB = "#8b93a7"
C_ACCENT = "#5aa9ff"


def _single_instance():
    try:
        k32 = ctypes.windll.kernel32
        h = k32.CreateMutexW(None, False, MUTEX_NAME)
        if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return None
        return h
    except Exception:
        return 1


def _pythonw():
    exe = sys.executable
    p = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return p if os.path.exists(p) else exe


def _startup_vbs():
    startup = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
    return os.path.join(startup, "QRClip.vbs")


def autostart_enabled():
    return os.path.exists(_startup_vbs())


def set_autostart(enable):
    vbs = _startup_vbs()
    try:
        if enable:
            script = os.path.abspath(__file__)
            content = (
                'Set s = CreateObject("WScript.Shell")\r\n'
                's.Run """%s"" ""%s""", 0, False\r\n' % (_pythonw(), script)
            )
            os.makedirs(os.path.dirname(vbs), exist_ok=True)
            with open(vbs, "w", encoding="utf-16") as f:
                f.write(content)
        elif os.path.exists(vbs):
            os.remove(vbs)
    except Exception:
        pass
    return autostart_enabled()


def _tray_image():
    """画一个 64x64 的二维码风格托盘图标。"""
    n = 64
    img = Image.new("RGB", (n, n), (255, 255, 255))
    d = ImageDraw.Draw(img)
    cell = 8
    # 三个定位角
    for ox, oy in ((1, 1), (5, 1), (1, 5)):
        x, y = ox * cell, oy * cell
        d.rectangle([x - 2, y - 2, x + cell * 2 + 1, y + cell * 2 + 1], fill=(0, 0, 0))
        d.rectangle([x + 2, y + 2, x + cell * 2 - 3, y + cell * 2 - 3], fill=(255, 255, 255))
        d.rectangle([x + 5, y + 5, x + cell * 2 - 6, y + cell * 2 - 6], fill=(0, 0, 0))
    # 数据点
    pattern = [
        (4, 1), (4, 3), (3, 1), (5, 3), (7, 1), (6, 2), (4, 4),
        (3, 4), (5, 4), (6, 4), (7, 4), (3, 6), (4, 6), (6, 6), (7, 6),
        (4, 7), (5, 7), (6, 7), (7, 7), (3, 7),
    ]
    for gx, gy in pattern:
        x, y = gx * cell, gy * cell
        d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=(0, 0, 0))
    return img.resize((64, 64), Image.LANCZOS)


class QRClip:
    POLL_MS = 600

    def __init__(self, mutex_handle):
        self.mutex = mutex_handle
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("QRClip")
        self.paused = False
        self.force_next = False
        self.last_key = None
        self.busy = False
        self.toast = None
        self.hist_win = None
        self.cmd_q = queue.Queue()
        self.res_q = queue.Queue()
        self.icon = None

        self._load_history_trim()
        self._build_tray()
        self.root.after(200, self._tick)
        self.root.after(self.POLL_MS, self._poll)

    # ---------------- 托盘 ----------------
    def _build_tray(self):
        def item_text(item):
            return "继续监听" if self.paused else "暂停监听"

        menu = pystray.Menu(
            pystray.MenuItem("识别剪贴板中的图片", lambda icon, item: self.cmd_q.put("force"), default=True),
            pystray.MenuItem(item_text, lambda icon, item: self.cmd_q.put("toggle_pause")),
            pystray.MenuItem("历史记录…", lambda icon, item: self.cmd_q.put("history")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("开机自启动", lambda icon, item: self._toggle_autostart(), checked=lambda item: autostart_enabled()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", lambda icon, item: self.cmd_q.put("quit")),
        )
        self.icon = pystray.Icon(
            "QRClip",
            _tray_image(),
            "QRClip · 自动识别剪贴板二维码",
            menu,
        )

        def _run():
            try:
                self.icon.run()
            except Exception:
                pass

        threading.Thread(target=_run, daemon=True).start()

    def _toggle_autostart(self):
        set_autostart(not autostart_enabled())
        try:
            self.icon.update_menu()
        except Exception:
            pass

    # ---------------- 主线程定时器 ----------------
    def _tick(self):
        # 处理托盘命令
        while True:
            try:
                c = self.cmd_q.get_nowait()
            except queue.Empty:
                break
            try:
                if c == "quit":
                    self._quit()
                    return
                elif c == "force":
                    self.force_next = True
                    self._poll()
                elif c == "toggle_pause":
                    self.paused = not self.paused
                    try:
                        self.icon.update_menu()
                    except Exception:
                        pass
                elif c == "history":
                    self.open_history()
            except Exception:
                pass
        # 处理识别结果
        while True:
            try:
                ju, texts, source = self.res_q.get_nowait()
            except queue.Empty:
                break
            try:
                self._on_result(texts, source)
            except Exception:
                pass
        if self.root is not None:
            try:
                self.root.after(150, self._tick)
            except Exception:
                pass

    # ---------------- 剪贴板轮询 ----------------
    def _poll(self):
        try:
            self._do_poll()
        except Exception:
            pass
        try:
            self.root.after(self.POLL_MS, self._poll)
        except Exception:
            pass

    def _do_poll(self):
        try:
            obj = ImageGrab.grabclipboard()
        except Exception:
            return
        if obj is None:
            return
        if isinstance(obj, list):
            files = [p for p in obj if isinstance(p, str) and os.path.splitext(p)[1].lower() in qr_core.IMAGE_EXTS]
            if not files:
                return
            obj = files
        key = qr_core.digest(obj)
        if key is None or (key == self.last_key and not self.force_next):
            return
        self.last_key = key
        if self.paused and not self.force_next:
            return
        self.force_next = False
        if self.busy:
            return
        self.busy = True
        src = "剪贴板" if not isinstance(obj, list) else os.path.basename(obj[0])
        threading.Thread(target=self._worker, args=(obj, src), daemon=True).start()

    def _worker(self, obj, source):
        texts = []
        try:
            if isinstance(obj, list):
                for p in obj:
                    texts += qr_core.decode_file(p)
            else:
                texts += qr_core.decode_image(obj)
        except Exception:
            pass
        seen, uniq = set(), []
        for t in texts:
            if t not in seen:
                seen.add(t)
                uniq.append(t)
        self.busy = False
        self.res_q.put((0, uniq, source))

    # ---------------- 识别成功处理 ----------------
    def _on_result(self, texts, source):
        if not texts:
            return
        out = "\n".join(texts)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(out)
            self.root.update_idletasks()
        except Exception:
            pass
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_OK)
        except Exception:
            pass
        self._save_history(out, source)
        self._show_toast(out, source)

    def _save_history(self, text, source):
        rec = {
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "text": text,
            "source": source,
        }
        try:
            with open(HIST_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _load_history_trim(self):
        try:
            if not os.path.exists(HIST_FILE):
                return
            with open(HIST_FILE, "r", encoding="utf-8") as f:
                lines = [ln for ln in f if ln.strip()]
            if len(lines) > 500:
                lines = lines[-500:]
                with open(HIST_FILE, "w", encoding="utf-8") as f:
                    f.writelines(lines)
        except Exception:
            pass

    def _load_history(self):
        recs = []
        try:
            if os.path.exists(HIST_FILE):
                with open(HIST_FILE, "r", encoding="utf-8") as f:
                    for ln in f:
                        ln = ln.strip()
                        if not ln:
                            continue
                        try:
                            recs.append(json.loads(ln))
                        except Exception:
                            pass
        except Exception:
            pass
        return recs

    # ---------------- 提示卡片 ----------------
    def _show_toast(self, text, source):
        try:
            if self.toast is not None and self.toast.winfo_exists():
                self.toast.destroy()
        except Exception:
            pass
        try:
            top = tk.Toplevel(self.root)
            self.toast = top
            top.overrideredirect(True)
            top.attributes("-topmost", True)
            top.configure(bg=C_BG)
            W = 380
            body_txt = text if len(text) <= 400 else text[:400] + " …"
            head = tk.Frame(top, bg=C_BG)
            head.pack(fill="x", padx=14, pady=(10, 2))
            tk.Label(head, text="✔ 二维码已识别 · 已复制", bg=C_BG, fg=C_ACCENT,
                     font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
            tk.Label(head, text="×", bg=C_BG, fg=C_SUB, font=("Microsoft YaHei UI", 11, "bold"),
                     cursor="hand2").pack(side="right")
            lbl = tk.Label(top, text=body_txt, bg=C_BG, fg=C_FG, wraplength=W - 30,
                           justify="left", font=("Microsoft YaHei UI", 10))
            lbl.pack(fill="x", padx=14, pady=(0, 4))
            tk.Label(top, text="来源：%s · 点击卡片可再次复制" % (source or "剪贴板"),
                     bg=C_BG, fg=C_SUB, font=("Microsoft YaHei UI", 8)).pack(anchor="w", padx=14, pady=(0, 10))
            # 点击关闭标题上的 ×
            for w in top.winfo_children():
                if isinstance(w, tk.Frame):
                    for c in w.winfo_children():
                        if isinstance(c, tk.Label) and c.cget("text") == "×":
                            c.bind("<Button-1>", lambda e: self._close_toast())
            # 点击卡片任意处：再次复制 + 关闭
            def _click(_e=None):
                try:
                    self.root.clipboard_clear()
                    self.root.clipboard_append(text)
                    self.root.update_idletasks()
                except Exception:
                    pass
                self._close_toast()
            for w in (lbl, top):
                w.bind("<Button-1>", _click)
            top.update_idletasks()
            w = max(top.winfo_width(), 260)
            h = top.winfo_height()
            sw = top.winfo_screenwidth()
            sh = top.winfo_screenheight()
            x = sw - w - 24
            y = sh - h - 70
            top.geometry("+%d+%d" % (x, y))
            top.attributes("-topmost", True)
            top.after(9000, self._close_toast)
        except Exception:
            pass

    def _close_toast(self):
        try:
            if self.toast is not None and self.toast.winfo_exists():
                self.toast.destroy()
        except Exception:
            pass
        self.toast = None

    # ---------------- 历史窗口 ----------------
    def open_history(self):
        try:
            if self.hist_win is not None and self.hist_win.winfo_exists():
                self.hist_win.lift()
                self.hist_win.focus_force()
                return
        except Exception:
            pass
        recs = self._load_history()
        win = tk.Toplevel(self.root)
        self.hist_win = win
        win.title("QRClip · 历史记录")
        win.geometry("640x430")
        win.configure(bg=C_BG2)
        win.attributes("-topmost", False)

        topf = tk.Frame(win, bg=C_BG2)
        topf.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(topf, text="双击条目复制内容", bg=C_BG2, fg=C_SUB,
                 font=("Microsoft YaHei UI", 9)).pack(side="left")

        lb = tk.Listbox(win, bg="#11141c", fg=C_FG, selectbackground="#2b4a72",
                        selectforeground="#ffffff", activestyle="none",
                        font=("Microsoft YaHei UI", 9), borderwidth=0, highlightthickness=0)
        lb.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        items = []
        for r in reversed(recs):
            one = r.get("text", "").replace("\n", "  ")
            if len(one) > 100:
                one = one[:100] + " …"
            lb.insert("end", "%s   %s" % (r.get("time", ""), one))
            items.append(r.get("text", ""))

        def _copy_sel(_e=None):
            sel = lb.curselection()
            if not sel:
                return
            t = items[sel[0]]
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(t)
                self.root.update_idletasks()
                self._show_toast(t, "历史记录")
            except Exception:
                pass

        lb.bind("<Double-Button-1>", _copy_sel)
        lb.bind("<Return>", _copy_sel)

        btns = tk.Frame(win, bg=C_BG2)
        btns.pack(fill="x", padx=10, pady=(0, 10))
        tk.Button(btns, text="复制选中", command=_copy_sel, bg="#2b4a72", fg="#ffffff",
                  relief="flat", padx=12, font=("Microsoft YaHei UI", 9)).pack(side="left")

        def _clear():
            try:
                open(HIST_FILE, "w", encoding="utf-8").close()
            except Exception:
                pass
            try:
                self.root.clipboard_get()
            except Exception:
                pass
            recs2 = self._load_history()
            lb.delete(0, "end")
            items.clear()
            for r in reversed(recs2):
                one = r.get("text", "").replace("\n", "  ")
                if len(one) > 100:
                    one = one[:100] + " …"
                lb.insert("end", "%s   %s" % (r.get("time", ""), one))
                items.append(r.get("text", ""))

        tk.Button(btns, text="清空历史", command=_clear, bg="#3a3f4b", fg="#ffffff",
                  relief="flat", padx=12, font=("Microsoft YaHei UI", 9)).pack(side="left", padx=(8, 0))

    # ---------------- 退出 ----------------
    def _quit(self):
        try:
            if self.icon is not None:
                self.icon.stop()
        except Exception:
            pass
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def run(self):
        self.root.mainloop()


def main():
    mutex = _single_instance()
    if mutex is None:
        return  # 已在运行
    app = QRClip(mutex)
    app.run()


if __name__ == "__main__":
    main()
