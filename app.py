"""基于散列表与字符串匹配的安全日志分析系统 —— 图形界面入口。

运行：
    python app.py

界面分五个页面：日志管理、索引查询、关键词检索、统计分析、实验对比。
所有按钮都调用 core 里的真实实现；批量操作与实验在后台线程执行，
Tk 控件只在主线程更新。
"""

import ctypes
import queue
import sys
import threading
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import ensure_directories  # noqa: E402
from core.logstore import LogStore  # noqa: E402
from core.stats import Thresholds  # noqa: E402
from ui.common import scaled_px, setup_matplotlib_chinese  # noqa: E402
from ui.page_logs import LogsPage  # noqa: E402
from ui.page_index import IndexPage  # noqa: E402
from ui.page_search import SearchPage  # noqa: E402
from ui.page_stats import StatsPage  # noqa: E402
from ui.page_experiment import ExperimentPage  # noqa: E402

APP_TITLE = "安全日志分析系统 · 基于散列表与字符串匹配"


class TaskRunner:
    """后台任务：worker 线程只做计算，通过队列把进度交回主线程。"""

    def __init__(self, app):
        self.app = app
        self.queue = queue.Queue()
        self.thread = None
        self.stop_event = threading.Event()
        self.busy = False
        self._on_done = None
        self._label = ""

    def start(self, label, work, on_done=None):
        if self.busy:
            messagebox.showinfo("请稍候", "已有后台任务在运行，请等待完成或先停止。")
            return False
        self.busy = True
        self.stop_event.clear()
        self._on_done = on_done
        self._label = label
        self.app.set_busy_state(True, "%s：准备中…" % label)
        self.thread = threading.Thread(target=self._run, args=(work,), daemon=True)
        self.thread.start()
        self.app.after(80, self._poll)
        return True

    def stop(self):
        if self.busy:
            self.stop_event.set()
            self.app.set_status("正在请求停止…已完成的阶段会保留")

    def _run(self, work):
        try:
            result = work(self.post, self.stop_event.is_set)
            self.queue.put(("done", result))
        except Exception as error:  # noqa: BLE001 - 后台异常必须带回主线程
            self.queue.put(("error", (error, traceback.format_exc())))

    def post(self, message):
        self.queue.put(("progress", message))

    def _poll(self):
        while True:
            try:
                kind, payload = self.queue.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                self.app.set_status(str(payload))
            elif kind == "done":
                self.busy = False
                self.app.set_busy_state(False, "%s：完成" % self._label)
                callback = self._on_done
                self._on_done = None
                if callback is not None:
                    try:
                        callback(payload)
                    except Exception as error:  # noqa: BLE001
                        messagebox.showerror("处理结果时出错", "%s\n\n%s" % (error, traceback.format_exc()))
            elif kind == "error":
                self.busy = False
                self.app.set_busy_state(False, "%s：失败" % self._label)
                error, detail = payload
                self.app.set_status("任务失败：%s" % error)
                messagebox.showerror("后台任务失败", "%s\n\n%s" % (error, detail))
        if self.busy:
            self.app.after(80, self._poll)


class App(tk.Tk):
    """主窗口。"""

    def __init__(self):
        super().__init__()
        ensure_directories()
        setup_matplotlib_chinese()
        self.title(APP_TITLE)
        self.geometry("1360x840")
        self.minsize(1120, 700)
        if sys.platform == "win32":
            # 高分屏下界面元素会放大，最大化能保证表格有足够行数
            try:
                self.state("zoomed")
            except tk.TclError:
                pass

        # 共享状态：所有页面都通过 app.store 操作同一份数据
        self.store = LogStore(index_kind="chained", auto_resize=True)
        self.thresholds = Thresholds()
        self.task = TaskRunner(self)

        self._configure_style()
        self._build_layout()
        self.notebook.select(0)
        self.after(300, self._startup)

    # ---------- 外观 ----------
    def _configure_style(self):
        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure(".", font=("Microsoft YaHei", 9))
        style.configure("Title.TLabel", font=("Microsoft YaHei", 13, "bold"))
        style.configure("Info.TLabel", font=("Microsoft YaHei", 9), foreground="#1F4E79")
        style.configure("Section.TLabel", font=("Microsoft YaHei", 10, "bold"))
        style.configure("Treeview", font=("Microsoft YaHei", 9), rowheight=scaled_px(self, 24))
        style.configure("Treeview.Heading", font=("Microsoft YaHei", 9, "bold"))
        style.configure("TNotebook.Tab", padding=(14, 6))

    def _build_layout(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = ttk.Frame(self, padding=(12, 8, 12, 4))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        ttk.Label(header, text=APP_TITLE, style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self.info_var = tk.StringVar(value="尚未载入日志")
        ttk.Label(header, textvariable=self.info_var, style="Info.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(4, 0)
        )

        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=1, column=0, sticky="nsew", padx=10, pady=4)

        self.pages = []
        page_specs = (
            ("日志管理", LogsPage),
            ("索引查询", IndexPage),
            ("关键词检索", SearchPage),
            ("统计分析", StatsPage),
            ("实验对比", ExperimentPage),
        )
        for title, page_class in page_specs:
            page = page_class(self.notebook, self)
            self.notebook.add(page, text=title)
            self.pages.append(page)

        status_bar = ttk.Frame(self, padding=(10, 4, 10, 6))
        status_bar.grid(row=2, column=0, sticky="ew")
        status_bar.columnconfigure(0, weight=1)
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(status_bar, textvariable=self.status_var).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(status_bar, mode="indeterminate", length=180)
        self.progress.grid(row=0, column=1, padx=8, sticky="e")
        self.stop_button = ttk.Button(status_bar, text="停止后台任务", command=self.stop_task, state="disabled")
        self.stop_button.grid(row=0, column=2, sticky="e")

    # ---------- 状态 ----------
    def _startup(self):
        self.refresh_info_bar()
        self.set_status("就绪。可先点击【载入演示数据】，或生成 / 导入日志。")

    def set_status(self, text):
        self.status_var.set(text)

    def set_busy_state(self, busy, text=None):
        if text:
            self.set_status(text)
        if busy:
            self.progress.start(12)
            self.stop_button.configure(state="normal")
            self.configure(cursor="watch")
        else:
            self.progress.stop()
            self.stop_button.configure(state="disabled")
            self.configure(cursor="")

    def start_task(self, label, work, on_done=None):
        return self.task.start(label, work, on_done)

    def stop_task(self):
        self.task.stop()

    # ---------- 数据变化 ----------
    def refresh_info_bar(self):
        store = self.store
        index = store.index
        if len(store) == 0:
            self.info_var.set("尚未载入日志")
            return
        text = (
            "数据量 %d 条 ｜ 不同 IP %d ｜ 不同用户 %d ｜ 索引 %s ｜ 容量 %d ｜ 实际装填因子 %.4f"
            % (
                len(store),
                store.distinct_ip_count(),
                store.distinct_user_count(),
                "线性探测" if index.kind == "linear" else "链地址",
                index.ip_capacity,
                index.ip_load_factor(),
            )
        )
        self.info_var.set(text)

    def notify_data_changed(self):
        self.refresh_info_bar()
        for page in self.pages:
            try:
                page.on_data_changed()
            except Exception:  # noqa: BLE001 - 单页刷新失败不应影响其他页面
                traceback.print_exc()

    def delete_record(self, log_id):
        """删除一条日志并同步两个索引，返回是否成功。"""
        if self.store.remove_record(log_id):
            self.notify_data_changed()
            return True
        return False


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # pragma: no cover - 老系统没有该接口
            pass
    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
