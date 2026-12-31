# QR 识别器 (QR Recognizer)

一个 Windows 桌面小工具：**截图或复制图片后自动识别其中的二维码，结果直接写入剪贴板**，再也不用为了扫个码去打开微信。

![界面截图](docs/screenshot.png)

## 功能

- **自动监听剪贴板**：微信截图、QQ 截图、浏览器右键「复制图片」、系统截图工具……只要是图片进入剪贴板，0.6 秒内自动识别
- **Ctrl+V 直接粘贴**：窗口内按 `Ctrl+V` 或点「粘贴图片」，立刻识别并显示缩略图
- **拖拽 / 选择图片文件**：支持 png / jpg / bmp / webp / gif / tif
- **结果自动进剪贴板**：识别成功即写入剪贴板，直接 `Ctrl+V` 使用；网址可一键用默认浏览器打开
- **历史记录**：自动保存最近记录（`history.jsonl`），点击选中、双击复制，可一键清空
- **本地离线**：纯本地解码，不联网、不上传任何图片或结果
- **两种形态**：
  - 图形界面版 `qr_gui.py`（主推，暗色风格）
  - 托盘驻留版 `qrclip.py`（无窗口，常驻系统托盘，支持开机自启）

## 环境要求

- Windows 10 / 11
- Python 3.10+（含 tkinter，官方安装包默认自带）
- 解码依赖：`zxing-cpp`（主解码器）、`opencv-python-headless`（兜底）、`Pillow`（图像处理）
- 可选依赖：`tkinterdnd2`（拖拽文件）、`pystray`（托盘版）、`pywin32`（创建桌面快捷方式）

## 安装

```powershell
git clone https://github.com/chongmingsuanjia521/qr-recognizer.git
cd qr-recognizer
pip install -r requirements.txt
```

或者直接双击 `install_deps.cmd` 自动安装依赖。

## 使用

### 图形界面（推荐）

双击 `run_gui.cmd`，或命令行运行：

```powershell
pythonw qr_gui.py
```

窗口打开后：

1. **截图或复制一张带二维码的图片** → 自动识别，结果直接进剪贴板
2. 或在窗口内按 **Ctrl+V** 粘贴剪贴板里的图片
3. 或把图片文件**拖进窗口** / 点「选择图片…」

识别成功后，中间结果框会显示内容，右下状态栏提示「已识别并复制到剪贴板」。网址可以点「打开链接」直接打开。

> 右上角「自动监听剪贴板」可以关闭，改为只在点按钮或按 Ctrl+V 时识别。

### 命令行

```powershell
# 识别剪贴板中的图片
python qr_core.py

# 识别指定图片文件（可多个）
python qr_core.py qr.png

# 只打印结果，不写入剪贴板
python qr_core.py --no-copy qr.png
```

`qr.cmd` 是同一功能的双击版封装：`qr.cmd 图片路径`，不带参数则读剪贴板。

### 托盘版（可选）

```powershell
pythonw qrclip.py
```

常驻系统托盘，复制图片后自动识别并在右下角弹出提示，托盘右键菜单支持「历史记录 / 暂停监听 / 开机自启 / 退出」。

### 桌面快捷方式（可选）

```powershell
python make_shortcut.py
```

会在桌面创建「QR识别器」快捷方式，图标使用 `qr_icon.ico`。

## 项目结构

```
qr-recognizer/
├── qr_core.py           # 解码核心：zxing-cpp 为主，OpenCV 兜底，支持多种预处理
├── qr_gui.py            # 图形界面版（tkinter，主程序）
├── qrclip.py            # 托盘驻留版（可选）
├── make_shortcut.py     # 创建桌面快捷方式
├── run_gui.cmd          # 双击启动图形界面（无控制台窗口）
├── qr.cmd               # 命令行识别
├── install_deps.cmd     # 一键安装依赖
├── requirements.txt
├── qr_icon.ico / qr_icon.png
└── docs/
    └── screenshot.png
```

## 常见问题

**截图识别不出来？**
尽量截清晰、完整的二维码，保留四周空白（静区）；太小或模糊的图，可以先把图片放大再复制。解码器会自动尝试放大、二值化、反色、加白边等多种预处理。

**为什么结果会覆盖剪贴板？**
这是设计如此：识别成功后就把结果写回剪贴板，你直接 `Ctrl+V` 就是链接/文本。如果不想这样，用命令行 `--no-copy`，或在识别后从历史记录里重新复制。

**拖拽没反应？**
安装 `tkinterdnd2`：`pip install tkinterdnd2`。

**历史记录保存在哪？**
程序目录下的 `history.jsonl`（已加入 `.gitignore`，不会提交到仓库），每行一条 JSON：时间、内容、来源。

## License

[MIT](LICENSE)
