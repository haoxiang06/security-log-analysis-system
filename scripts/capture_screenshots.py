"""启动真实界面并逐页截图，保存到 results/screenshots/。

用法：python scripts/capture_screenshots.py

截图来自实际运行的 Tk 窗口（不是绘图软件伪造），窗口大小固定为 1360×840，
与报告中的界面图一一对应。运行前请确保桌面分辨率至少 1440×900。
"""

import ctypes
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import tkinter as tk  # noqa: E402
from tkinter import messagebox  # noqa: E402

from PIL import ImageGrab  # noqa: E402

from app import App  # noqa: E402
from core.config import DEMO_DATA_DIR, SCREENSHOT_DIR  # noqa: E402
from core.dataset import ip_frequency_table  # noqa: E402
from core.logindex import LogIndex  # noqa: E402
from core.logmodel import load_logs_csv  # noqa: E402
from core.logstore import LogStore  # noqa: E402
from core.sorting import top_n  # noqa: E402

MANIFEST = []


def enable_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def pump(app, timeout=120.0):
    started = time.time()
    while getattr(app.task, "busy", False):
        app.update()
        time.sleep(0.02)
        if time.time() - started > timeout:
            raise TimeoutError("界面任务超时")
    app.update()


def capture_window_image(window):
    """用 Win32 PrintWindow 抓取窗口客户区，避免被其他窗口遮挡。"""
    import win32gui
    import win32ui
    from PIL import Image

    hwnd = window.winfo_id()
    parent = win32gui.GetParent(hwnd)
    target = parent if parent else hwnd
    window_rect = win32gui.GetWindowRect(target)
    width = window_rect[2] - window_rect[0]
    height = window_rect[3] - window_rect[1]
    if width <= 0 or height <= 0:
        raise RuntimeError("窗口尺寸无效")

    hwnd_dc = win32gui.GetWindowDC(target)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
    save_dc.SelectObject(bitmap)
    try:
        ctypes.windll.user32.PrintWindow(target, save_dc.GetSafeHdc(), 2)
        info = bitmap.GetInfo()
        bits = bitmap.GetBitmapBits(True)
        image = Image.frombuffer(
            "RGB", (info["bmWidth"], info["bmHeight"]), bits, "raw", "BGRX", 0, 1
        )
        # 只保留客户区（去掉标题栏和边框）
        client_left, client_top = win32gui.ClientToScreen(target, (0, 0))
        client_width, client_height = win32gui.GetClientRect(target)[2:]
        box = (
            client_left - window_rect[0],
            client_top - window_rect[1],
            client_left - window_rect[0] + client_width,
            client_top - window_rect[1] + client_height,
        )
        return image.crop(box)
    finally:
        win32gui.DeleteObject(bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(target, hwnd_dc)


def grab_window(window, name, description):
    window.update()
    window.lift()
    try:
        window.attributes("-topmost", True)
    except tk.TclError:
        pass
    window.update()
    time.sleep(0.45)
    try:
        image = capture_window_image(window)
    except Exception as error:  # pragma: no cover - 兜底
        print("PrintWindow 失败（%s），改用屏幕截图" % error)
        x = window.winfo_rootx()
        y = window.winfo_rooty()
        width = window.winfo_width()
        height = window.winfo_height()
        image = ImageGrab.grab(bbox=(x, y, x + width, y + height), all_screens=True)
    path = SCREENSHOT_DIR / name
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    MANIFEST.append(
        {"file": name, "description": description, "size": [image.width, image.height]}
    )
    print("已截图 %s（%dx%d）" % (path, image.width, image.height))
    try:
        window.attributes("-topmost", False)
    except tk.TclError:
        pass


def find_toplevels(widget):
    """递归查找 Toplevel：对话框的父窗口可能是页面 Frame，而不是根窗口。"""
    found = []
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel):
            found.append(child)
        found.extend(find_toplevels(child))
    return found


def capture_dialog(app, name, description):
    """截取当前打开的子窗口（例如三算法对比对话框）。"""
    dialogs = find_toplevels(app)
    if not dialogs:
        print("没有找到子窗口，跳过 %s" % name)
        return
    dialog = dialogs[-1]
    dialog.update()
    time.sleep(0.3)
    grab_window(dialog, name, description)
    dialog.destroy()


def main():
    enable_dpi_awareness()
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    app = App()
    try:
        app.state("zoomed")
    except tk.TclError:
        app.geometry("1360x840+10+10")
    app.deiconify()
    app.update()
    time.sleep(0.5)

    demo_path = DEMO_DATA_DIR / "demo_logs.csv"
    if not demo_path.exists():
        messagebox.showerror("演示数据缺失", "请先运行 python scripts/generate_data.py --demo")
        return 1
    records, report = load_logs_csv(demo_path)
    store = LogStore(index_kind="chained", auto_resize=True)
    store.add_records(records)
    app.store = store
    app.notify_data_changed()
    pump(app)
    app.notebook.select(0)
    pump(app)
    grab_window(app, "01_日志管理.png", "日志管理页：演示数据、分页列表与选中记录详情")

    # 索引查询：换成线性探测，查询访问次数最多的 IP
    app.notebook.select(1)
    index = LogIndex(kind="linear", capacity=None, auto_resize=True, enable_user_index=True)
    index.build(store.records)
    store.index = index
    index_page = app.pages[1]
    index_page.kind_var.set("linear")
    index_page.refresh_index_status()
    app.refresh_info_bar()
    table = ip_frequency_table(store.records)
    hottest_ip = top_n(table.items(), 1)[0][0]
    index_page.query_type.current(0)
    index_page.key_var.set(hottest_ip)
    index_page.do_query()
    pump(app)
    grab_window(app, "02_索引查询.png", "索引查询页：线性探测索引状态与按 IP 查询历史日志")

    # 关键词检索：AC 自动机多关键词
    app.notebook.select(2)
    search_page = app.pages[2]
    search_page.keywords_text.delete("1.0", "end")
    search_page.keywords_text.insert("1.0", "登录失败\nunion select\nadmin\n../")
    search_page.algorithm_var.set("AC 自动机（多关键词一次扫描）")
    search_page.do_search()
    pump(app)
    grab_window(app, "03_关键词检索.png", "关键词检索页：AC 自动机一次扫描多个关键词的结果")

    # 三算法对比对话框
    search_page.compare()
    pump(app, timeout=180)
    time.sleep(0.4)
    capture_dialog(app, "04_三算法对比.png", "三算法对比：BF/KMP/AC 的匹配数、比较次数与耗时")
    app.update()

    # 统计分析
    app.notebook.select(3)
    stats_page = app.pages[3]
    stats_page.run_statistics()
    pump(app)
    grab_window(app, "05_统计分析.png", "统计分析页：频次排名、待核查记录与事件分布")

    # 实验对比：载入完整实验矩阵的汇总 CSV 并显示对比图
    app.notebook.select(4)
    experiment_page = app.pages[4]
    experiment_page.load_saved_results()
    pump(app)
    grab_window(app, "06_实验对比.png", "实验对比页：载入完整实验汇总结果并绘制平均查找长度对比")

    with open(SCREENSHOT_DIR / "manifest.json", "w", encoding="utf-8") as handle:
        json.dump(MANIFEST, handle, ensure_ascii=False, indent=2)
    print("共生成 %d 张截图，清单：%s" % (len(MANIFEST), SCREENSHOT_DIR / "manifest.json"))
    app.destroy()
    return 0


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
