"""界面公共组件：中文字体、表格、图片面板、弹窗。"""

import tkinter as tk
from tkinter import ttk

import matplotlib

matplotlib.use("TkAgg")
from matplotlib import font_manager  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # noqa: E402


BASE_SCALING = 4.0 / 3.0


def scale_factor(widget):
    """当前 Tk 缩放相对 96 DPI 的倍数（高分屏下大于 1）。"""
    try:
        return float(widget.tk.call("tk", "scaling")) / BASE_SCALING
    except Exception:
        return 1.0


def scaled_px(widget, value):
    """把按 96 DPI 设计的像素值换算成当前缩放下的像素值。"""
    return max(1, int(round(value * scale_factor(widget))))


def setup_matplotlib_chinese():
    """让 Matplotlib 能找到中文字体，避免图上出现方块。"""
    candidates = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
    available = set()
    for font in font_manager.fontManager.ttflist:
        available.add(font.name)
    chosen = [name for name in candidates if name in available] or ["DejaVu Sans"]
    matplotlib.rcParams["font.sans-serif"] = chosen
    matplotlib.rcParams["axes.unicode_minus"] = False


def make_treeview(parent, columns, height=12, selectmode="browse"):
    """创建带双向滚动条的表格。

    columns 是 (列名, 标题, 宽度, 对齐) 的序列。
    返回 (容器 Frame, Treeview)。
    """
    container = ttk.Frame(parent)
    keys = [column[0] for column in columns]
    tree = ttk.Treeview(container, columns=keys, show="headings", height=height, selectmode=selectmode)
    factor = scale_factor(parent)
    for key, title, width, anchor in columns:
        tree.heading(key, text=title)
        tree.column(key, width=max(1, int(width * factor)), minwidth=max(1, int(width * factor)), anchor=anchor, stretch=False)
    vertical = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
    horizontal = ttk.Scrollbar(container, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    container.rowconfigure(0, weight=1)
    container.columnconfigure(0, weight=1)
    return container, tree


def clear_tree(tree):
    children = tree.get_children()
    if children:
        tree.delete(*children)


def set_tree_rows(tree, rows, limit=2000):
    """批量写入表格行，超过 limit 时只显示前面部分。"""
    clear_tree(tree)
    count = 0
    for values in rows:
        if count >= limit:
            break
        tree.insert("", "end", values=values)
        count += 1
    return count


def show_text_dialog(parent, title, text, width=100, height=30):
    """只读文本窗口，用于显示导入报告、算法对比等长文本。"""
    window = tk.Toplevel(parent)
    window.title(title)
    window.geometry(
        "%dx%d" % (scaled_px(parent, width * 8), scaled_px(parent, height * 18))
    )
    frame = ttk.Frame(window, padding=8)
    frame.pack(fill="both", expand=True)
    text_widget = tk.Text(frame, wrap="word", font=("Microsoft YaHei", 9))
    scrollbar = ttk.Scrollbar(frame, orient="vertical", command=text_widget.yview)
    text_widget.configure(yscrollcommand=scrollbar.set)
    text_widget.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    text_widget.insert("1.0", text)
    text_widget.configure(state="disabled")
    ttk.Button(window, text="关闭", command=window.destroy).pack(pady=6)
    window.transient(parent)
    window.grab_set()
    return window


def show_table_dialog(parent, title, columns, rows, height=12, width=760):
    """用表格展示对比结果（比纯文本对齐得更好）。"""
    window = tk.Toplevel(parent)
    window.title(title)
    frame = ttk.Frame(window, padding=8)
    frame.pack(fill="both", expand=True)
    container, tree = make_treeview(frame, columns, height=height)
    container.pack(fill="both", expand=True)
    for values in rows:
        tree.insert("", "end", values=values)
    ttk.Button(window, text="关闭", command=window.destroy).pack(pady=6)
    window.transient(parent)
    return window


class ImagePanel(ttk.Frame):
    """固定尺寸的图片面板：先用 Matplotlib 把图渲染成 PNG，再显示出来。

    这样做避免了 Tk + Matplotlib 画布被网格反复拉伸导致的裁剪问题，
    图片大小固定，界面布局稳定。
    """

    def __init__(self, parent, width=800, height=170):
        super().__init__(parent)
        self.pixel_width = scaled_px(parent, width)
        self.pixel_height = scaled_px(parent, height)
        self.configure(width=self.pixel_width, height=self.pixel_height)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self.label = ttk.Label(self, anchor="center")
        self.label.pack(fill="both", expand=True)
        self._photo = None
        self._path = None

    def show_message(self, text):
        self._photo = None
        self.label.configure(image="", text=text)

    def show_image(self, path, message=""):
        from PIL import Image, ImageTk

        image = Image.open(path)
        image = image.resize((self.pixel_width, self.pixel_height), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(image)
        self._path = path
        self.label.configure(image=self._photo, text=message)
