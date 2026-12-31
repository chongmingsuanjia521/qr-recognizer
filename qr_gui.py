# -*- coding: utf-8 -*-
"""QR 识别器 · 图形界面版

- 截图 / 复制图片后自动识别剪贴板里的二维码
- 也可以把图片文件拖进窗口，或点「选择图片」挑文件
- 识别结果直接写入剪贴板，可一键打开链接
"""
import datetime
import json
import os
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog

from PIL import Image, ImageGrab, ImageTk

import qr_core

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:
    HAS_DND = False

APP_DIR = os.path.dirname(os.path.abspath(__file__))
HIST_FILE = os.path.join(APP_DIR, "history.jsonl")
ICON_FILE = os.path.join(APP_DIR, "qr_icon.ico")

# 配色
BG = "#1b202a"
CARD = "#232a38"
CARD2 = "#12161f"
FG = "#e8ebf2"
SUB = "#8b93a7"
ACCENT = "#5aa9ff"
OK = "#4cd07d"
BORDER = "#3a4354"

FONT = ("Microsoft YaHei UI", 10)
FONT_S = ("Microsoft YaHei UI", 9)
FONT_B = ("Microsoft YaHei UI", 10, "bold")


class App:
    POLL_MS = 600

    def __init__(self, root):
        self.root = root
        self.last_key = None
        self.busy = False
        self.force_next = False
        self.count = 0
        self.res_q = queue.Queue()
        self.hist_texts = []

        root.title("QR 识别器")
        root.configure(bg=BG)
        root.geometry("640x660")
        root.minsize(580, 600)
        try:
            if os.path.exists(ICON_FILE):
                root.iconbitmap(ICON_FILE)
        except Exception:
            pass
        self._center(640, 660)

        self.auto_var = tk.BooleanVar(value=True)
        self._build_ui()
        self._load_history()
        root.after(300, self._poll)
        root.after(120, self._tick)

    def _center(self, w, h):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry("%dx%d+%d+%d" % (w, h, max(0, (sw - w) // 2), max(0, (sh - h) // 2 - 20)))

    # ---------------- 界面 ----------------
    def _build_ui(self):
        pad = 16

        # 标题
        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=pad, pady=(pad, 6))
        tk.Label(head, text="QR 识别器", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w")
        tk.Label(head, text="截图或复制图片后自动识别二维码，结果直接进剪贴板",
                 bg=BG, fg=SUB, font=FONT_S).pack(anchor="w", pady=(2, 0))

        # 工具条
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=pad, pady=(10, 8))

        def flat_btn(parent, text, cmd, bg=CARD, fg=FG, active="#2e3748"):
            b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=active,
                          activeforeground=fg, relief="flat", bd=0, padx=14, pady=7,
                          font=FONT, cursor="hand2")
            b.bind("<Enter>", lambda e, w=b, c=active: w.configure(bg=c))
            b.bind("<Leave>", lambda e, w=b, c=bg: w.configure(bg=c))
            return b

        self.btn_clip = flat_btn(bar, "识别剪贴板", self.decode_clipboard, bg="#2b5ea8", active="#3670c4")
        self.btn_clip.pack(side="left")
        self.btn_file = flat_btn(bar, "选择图片…", self.choose_files)
        self.btn_file.pack(side="left", padx=(8, 0))
        self.btn_paste = flat_btn(bar, "粘贴图片 (Ctrl+V)", self.paste_image, bg="#2f7d4f", active="#3a9a62")
        self.btn_paste.pack(side="left", padx=(8, 0))

        cb = tk.Checkbutton(bar, text="自动监听剪贴板", variable=self.auto_var,
                            bg=BG, fg=FG, selectcolor=CARD, activebackground=BG,
                            activeforeground=FG, highlightthickness=0, bd=0,
                            font=FONT_S, cursor="hand2")
        cb.pack(side="right")

        # 粘贴 / 拖放区
        dz = tk.Frame(self.root, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        dz.pack(fill="x", padx=pad, pady=(0, 10))
        self.dz_frame = dz

        inner = tk.Frame(dz, bg=CARD)
        inner.pack(fill="x", padx=10, pady=12)
        self.thumb = tk.Label(inner, bg=CARD)
        self.thumb.pack(side="left", padx=(0, 10))
        dz_text = "把图片拖到这里，点此选文件，或直接按 Ctrl+V 粘贴图片" if HAS_DND \
            else "点此选择图片，或直接按 Ctrl+V 粘贴剪贴板里的图片"
        lab = tk.Label(inner, text=dz_text, bg=CARD, fg=SUB, font=FONT, cursor="hand2")
        lab.pack(side="left")
        for w in (dz, lab, inner):
            w.bind("<Button-1>", lambda e: self.choose_files())
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass
        try:
            self.root.bind_all("<Control-v>", self._on_ctrl_v)
            self.root.bind_all("<Control-V>", self._on_ctrl_v)
        except Exception:
            pass

        # 结果区
        tk.Label(self.root, text="识别结果", bg=BG, fg=SUB, font=FONT_S).pack(anchor="w", padx=pad)
        self.result = tk.Text(self.root, height=4, bg=CARD2, fg=FG, insertbackground=FG,
                              relief="flat", bd=0, wrap="char", padx=10, pady=8,
                              font=("Consolas", 11), highlightthickness=1,
                              highlightbackground=BORDER, highlightcolor=ACCENT)
        self.result.pack(fill="x", padx=pad, pady=(4, 8))
        self.result.configure(state="disabled")

        rbar = tk.Frame(self.root, bg=BG)
        rbar.pack(fill="x", padx=pad, pady=(0, 12))
        self.btn_copy = flat_btn(rbar, "复制结果", self.copy_result)
        self.btn_copy.pack(side="left")
        self.btn_open = flat_btn(rbar, "打开链接", self.open_link)
        self.btn_open.pack(side="left", padx=(8, 0))
        self.btn_clear = flat_btn(rbar, "清空", self.clear_result)
        self.btn_clear.pack(side="left", padx=(8, 0))

        # 历史
        hh = tk.Frame(self.root, bg=BG)
        hh.pack(fill="x", padx=pad)
        tk.Label(hh, text="历史记录（双击复制）", bg=BG, fg=SUB, font=FONT_S).pack(side="left")
        flat_btn(hh, "清空历史", self.clear_history, bg="#2c3140", active="#3a4152").pack(side="right")

        lb_wrap = tk.Frame(self.root, bg=BG)
        lb_wrap.pack(fill="both", expand=True, padx=pad, pady=(6, 8))
        sb = tk.Scrollbar(lb_wrap, width=10)
        sb.pack(side="right", fill="y")
        self.hist = tk.Listbox(lb_wrap, bg=CARD2, fg=FG, selectbackground="#2b4a72",
                               selectforeground="#ffffff", activestyle="none", relief="flat",
                               bd=0, highlightthickness=1, highlightbackground=BORDER,
                               font=FONT_S, yscrollcommand=sb.set)
        self.hist.pack(fill="both", expand=True)
        sb.config(command=self.hist.yview)
        self.hist.bind("<Double-Button-1>", self._copy_history)
        self.hist.bind("<Return>", self._copy_history)

        # 状态栏
        st = tk.Frame(self.root, bg=BG)
        st.pack(fill="x", padx=pad, pady=(0, 10))
        self.status = tk.Label(st, text="就绪", bg=BG, fg=SUB, font=FONT_S, anchor="w")
        self.status.pack(side="left")
        self.count_lbl = tk.Label(st, text="累计识别 0 次", bg=BG, fg=SUB, font=FONT_S, anchor="e")
        self.count_lbl.pack(side="right")

    # ---------------- 状态 ----------------
    def _set_status(self, text, ok=False):
        try:
            self.status.configure(text=text, fg=(OK if ok else SUB))
        except Exception:
            pass

    def _show_result(self, text):
        self.result.configure(state="normal")
        self.result.delete("1.0", "end")
        self.result.insert("1.0", text)
        self.result.configure(state="disabled")
        try:
            self.result.see("1.0")
        except Exception:
            pass

    def _get_result(self):
        return self.result.get("1.0", "end").strip()

    def _copy_to_clip(self, text):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update_idletasks()
            return True
        except Exception:
            return False

    # ---------------- 输入处理 ----------------
    def _on_drop(self, event):
        try:
            paths = self.root.tk.splitlist(event.data)
            files = [p for p in paths if os.path.splitext(p)[1].lower() in qr_core.IMAGE_EXTS and os.path.isfile(p)]
            if files:
                self.decode_files(files)
            else:
                self._set_status("拖进来的不是图片文件")
        except Exception:
            pass

    def choose_files(self):
        paths = filedialog.askopenfilenames(
            title="选择包含二维码的图片",
            filetypes=[("图片", "*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff"), ("所有文件", "*.*")],
        )
        if paths:
            self.decode_files(list(paths))

    def _on_ctrl_v(self, _event=None):
        try:
            self.paste_image()
        except Exception:
            pass
        return "break"

    def _set_thumb(self, img):
        try:
            t = img.convert("RGB").copy()
            t.thumbnail((56, 56), Image.LANCZOS)
            self._thumb_img = ImageTk.PhotoImage(t)
            self.thumb.configure(image=self._thumb_img, text="")
        except Exception:
            pass

    def _clear_thumb(self):
        try:
            self.thumb.configure(image="", text="")
        except Exception:
            pass

    def paste_image(self):
        """把剪贴板里的图片贴进来并立刻识别。"""
        try:
            obj = ImageGrab.grabclipboard()
        except Exception:
            obj = None
        if obj is None:
            self._set_status("剪贴板里没有图片：先截图或复制一张图片，再按 Ctrl+V")
            return
        if isinstance(obj, list):
            files = [p for p in obj if isinstance(p, str) and os.path.splitext(p)[1].lower() in qr_core.IMAGE_EXTS]
            if not files:
                self._set_status("剪贴板里没有图片：先截图或复制一张图片，再按 Ctrl+V")
                return
            self._set_status("正在识别…")
            self._submit(files, os.path.basename(files[0]))
            return
        try:
            self._set_thumb(obj)
        except Exception:
            pass
        self.last_key = qr_core.digest(obj)
        self._set_status("已粘贴图片，正在识别…")
        self._submit(obj, "粘贴的图片")

    def decode_clipboard(self):
        self.force_next = True
        try:
            obj = ImageGrab.grabclipboard()
        except Exception:
            obj = None
        if obj is None:
            self._set_status("剪贴板里没有图片：先截图或复制一张图片")
            return
        if isinstance(obj, list):
            files = [p for p in obj if isinstance(p, str) and os.path.splitext(p)[1].lower() in qr_core.IMAGE_EXTS]
            if not files:
                self._set_status("剪贴板里没有图片：先截图或复制一张图片")
                return
            self._submit(files, os.path.basename(files[0]))
            return
        self._submit(obj, "剪贴板")

    def decode_files(self, files):
        self._set_status("正在识别…")
        self._submit(files, os.path.basename(files[0]) if len(files) == 1 else "%d 个文件" % len(files))

    # ---------------- 剪贴板自动监听 ----------------
    def _poll(self):
        try:
            if self.auto_var.get() and not self.busy:
                self._poll_clip_once()
        except Exception:
            pass
        try:
            self.root.after(self.POLL_MS, self._poll)
        except Exception:
            pass

    def _poll_clip_once(self):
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
        if key is None:
            return
        if key == self.last_key and not self.force_next:
            return
        self.last_key = key
        if self.force_next:
            self.force_next = False
        src = "剪贴板" if not isinstance(obj, list) else os.path.basename(obj[0])
        self._submit(obj, src)

    # ---------------- 识别线程 ----------------
    def _submit(self, obj, source):
        if self.busy:
            return
        self.busy = True
        t = threading.Thread(target=self._worker, args=(obj, source), daemon=True)
        t.start()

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
        self.res_q.put((uniq, source))

    def _tick(self):
        while True:
            try:
                texts, source = self.res_q.get_nowait()
            except queue.Empty:
                break
            try:
                self._on_result(texts, source)
            except Exception:
                pass
        try:
            self.root.after(120, self._tick)
        except Exception:
            pass

    def _on_result(self, texts, source):
        if not texts:
            self._set_status("没识别到二维码（来源：%s）" % source)
            return
        out = "\n".join(texts)
        self._show_result(out)
        self._copy_to_clip(out)
        self.count += 1
        try:
            self.count_lbl.configure(text="累计识别 %d 次" % self.count)
        except Exception:
            pass
        self._add_history(out, source)
        self._set_status("✔ 已识别并复制到剪贴板（来源：%s）" % source, ok=True)

    # ---------------- 结果操作 ----------------
    def copy_result(self):
        t = self._get_result()
        if not t:
            self._set_status("没有可复制的内容")
            return
        if self._copy_to_clip(t):
            self._set_status("已复制到剪贴板", ok=True)

    def open_link(self):
        t = self._get_result()
        if not t:
            return
        first = t.splitlines()[0].strip()
        if first.lower().startswith(("http://", "https://")):
            try:
                webbrowser.open(first)
                self._set_status("已在浏览器打开")
            except Exception:
                self._set_status("打开失败")
        else:
            self._set_status("结果不是网址，无法打开")

    def clear_result(self):
        self._show_result("")
        self._set_status("就绪")

    # ---------------- 历史 ----------------
    def _add_history(self, text, source):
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
        self._hist_insert_top(rec)

    def _hist_insert_top(self, rec):
        one = rec.get("text", "").replace("\n", "  ")
        if len(one) > 110:
            one = one[:110] + " …"
        ts = rec.get("time", "")
        short = ts[5:16] if len(ts) >= 16 else ts
        self.hist.insert(0, "%s   %s" % (short, one))
        self.hist_texts.insert(0, rec.get("text", ""))

    def _load_history(self):
        recs = []
        try:
            if os.path.exists(HIST_FILE):
                with open(HIST_FILE, "r", encoding="utf-8") as f:
                    lines = [ln for ln in f if ln.strip()]
                if len(lines) > 300:
                    lines = lines[-300:]
                    with open(HIST_FILE, "w", encoding="utf-8") as f:
                        f.writelines(lines)
                for ln in lines:
                    try:
                        recs.append(json.loads(ln))
                    except Exception:
                        pass
        except Exception:
            pass
        for r in reversed(recs[-80:]):
            self._hist_insert_top(r)

    def _copy_history(self, _e=None):
        sel = self.hist.curselection()
        if not sel:
            return
        i = sel[0]
        if i >= len(self.hist_texts):
            return
        t = self.hist_texts[i]
        self._show_result(t)
        if self._copy_to_clip(t):
            self._set_status("已复制历史记录到剪贴板", ok=True)

    def clear_history(self):
        try:
            open(HIST_FILE, "w", encoding="utf-8").close()
        except Exception:
            pass
        self.hist.delete(0, "end")
        self.hist_texts.clear()
        self._set_status("历史已清空")


def main():
    if HAS_DND:
        root = TkinterDnD.Tk()
    else:
        root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
