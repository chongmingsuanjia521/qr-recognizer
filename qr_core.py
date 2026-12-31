# -*- coding: utf-8 -*-
"""二维码/条码解码核心 (CLI 与托盘工具共用)。

用法:
  python qr_core.py                 # 识别剪贴板里的图片
  python qr_core.py 图片路径...      # 识别指定图片文件
  python qr_core.py --no-copy ...   # 只打印，不写剪贴板
"""
import hashlib
import os
import sys

from PIL import Image, ImageOps

try:
    import zxingcpp
except Exception:  # pragma: no cover
    zxingcpp = None

try:
    import cv2  # 仅作兜底
except Exception:  # pragma: no cover
    cv2 = None

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif", ".tif", ".tiff"}


def _zxing(img):
    out = []
    if zxingcpp is None:
        return out
    try:
        res = zxingcpp.read_barcodes(img, try_rotate=True, try_downscale=True, try_invert=True)
    except TypeError:
        try:
            res = zxingcpp.read_barcodes(img)
        except Exception:
            return out
    except Exception:
        return out
    for r in res:
        t = (r.text or "").strip()
        if t and t not in out:
            out.append(t)
    return out


def _cv2_fallback(img):
    out = []
    if cv2 is None:
        return out
    try:
        import numpy as np
        arr = cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)
        det = cv2.QRCodeDetector()
        ok, texts, _, _ = det.detectAndDecodeMulti(arr)
        if ok:
            for t in texts:
                t = (t or "").strip()
                if t and t not in out:
                    out.append(t)
        if not out:
            t, _, _ = det.detectAndDecode(arr)
            t = (t or "").strip()
            if t:
                out.append(t)
    except Exception:
        pass
    return out


def decode_image(img):
    """img: PIL.Image。返回去重后的文本列表（可能多个码）。"""
    if img is None:
        return []
    if img.mode not in ("RGB", "L"):
        try:
            img = img.convert("RGB")
        except Exception:
            return []
    found = _zxing(img)

    # 兜底：多种预处理后再试
    if not found:
        variants = []
        try:
            w, h = img.size
            g = img.convert("L")
            if max(w, h) < 1000:
                variants.append(g.resize((w * 2, h * 2), Image.LANCZOS))
            variants.append(ImageOps.expand(g, border=24, fill=255))
            variants.append(ImageOps.invert(g))
            variants.append(ImageOps.invert(g.resize((w * 2, h * 2), Image.LANCZOS)))
        except Exception:
            pass
        for v in variants:
            found = _zxing(v)
            if found:
                break

    if not found:
        found = _cv2_fallback(img)
    return found


def decode_file(path):
    try:
        with Image.open(path) as im:
            im.load()
            return decode_image(im)
    except Exception:
        return []


def clipboard_image():
    """取剪贴板里的图片或图片文件列表。返回 (PIL.Image | 路径列表 | None)。"""
    try:
        from PIL import ImageGrab
        obj = ImageGrab.grabclipboard()
    except Exception:
        return None
    if obj is None:
        return None
    if isinstance(obj, list):
        files = [p for p in obj if isinstance(p, str) and os.path.splitext(p)[1].lower() in IMAGE_EXTS]
        return files or None
    return obj


def copy_text(text):
    """把文本放进剪贴板（tkinter 实现，不依赖 Win32 剪贴板链）。"""
    try:
        import tkinter as tk
        r = tk.Tk()
        r.withdraw()
        r.clipboard_clear()
        r.clipboard_append(text)
        r.update()
        r.destroy()
        return True
    except Exception:
        return False


def digest(obj):
    try:
        if isinstance(obj, list):
            return "files:" + hashlib.blake2b(("|".join(obj)).encode("utf-8", "ignore"), digest_size=12).hexdigest()
        return "img:%dx%d:%s" % (obj.size[0], obj.size[1], hashlib.blake2b(obj.tobytes(), digest_size=12).hexdigest())
    except Exception:
        return None


def main(argv):
    no_copy = "--no-copy" in argv
    args = [a for a in argv if a != "--no-copy"]
    targets = []
    img = None
    if args:
        targets = args
    else:
        img = clipboard_image()

    texts = []
    if img is not None:
        if isinstance(img, list):
            for p in img:
                texts += decode_file(p)
        else:
            texts += decode_image(img)
    else:
        for p in targets:
            texts += decode_file(p)

    # 去重并保持顺序
    seen, uniq = set(), []
    for t in texts:
        if t not in seen:
            seen.add(t)
            uniq.append(t)

    if not uniq:
        print("未识别到二维码/条码")
        return 1

    out = "\n".join(uniq)
    print(out)
    if not no_copy:
        copy_text(out)
        print("\n[已复制到剪贴板]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
