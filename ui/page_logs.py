"""页面一：日志管理（导入、生成、导出、分页浏览、删除）。"""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.config import DEMO_DATA_DIR, DEMO_OUTPUT_DIR, event_display_name
from core.dataset import generate_logs
from core.logmodel import load_logs_csv, save_logs_csv
from core.logstore import LogStore
from ui.common import scaled_px, make_treeview, set_tree_rows, show_text_dialog

PAGE_SIZES = ("50", "100", "200")
SCENARIOS = (
    ("uniform", "均匀访问"),
    ("hotspot", "热点访问（少量 IP 高频）"),
    ("collision", "受控碰撞（弱散列实验）"),
)


class LogsPage(ttk.Frame):
    """日志管理页面。"""

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self.page_index = 0
        self.page_size = 50
        self._scenario_labels = [label for _value, label in SCENARIOS]
        self._build()

    # ---------- 布局 ----------
    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1, minsize=scaled_px(self, 300))

        toolbar = ttk.Frame(self)
        toolbar.grid(row=0, column=0, sticky="ew")
        ttk.Button(toolbar, text="载入演示数据", command=self.load_demo).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="导入 CSV", command=self.import_csv).pack(side="left", padx=6)
        ttk.Button(toolbar, text="导出 CSV", command=self.export_csv).pack(side="left", padx=6)
        ttk.Button(toolbar, text="删除选中日志", command=self.delete_selected).pack(side="left", padx=6)
        ttk.Button(toolbar, text="清空数据", command=self.clear_all).pack(side="left", padx=6)
        self.summary_label = ttk.Label(toolbar, text="当前 0 条日志")
        self.summary_label.pack(side="right")

        generator = ttk.LabelFrame(self, text="生成模拟日志（后台执行，完成后替换当前数据）", padding=8)
        generator.grid(row=1, column=0, sticky="ew", pady=(8, 4))
        ttk.Label(generator, text="条数").pack(side="left")
        self.count_var = tk.StringVar(value="5000")
        ttk.Spinbox(generator, from_=100, to=200000, increment=1000, width=9, textvariable=self.count_var).pack(
            side="left", padx=(4, 12)
        )
        ttk.Label(generator, text="场景").pack(side="left")
        self.scenario_var = tk.StringVar(value=self._scenario_labels[0])
        ttk.Combobox(
            generator, values=self._scenario_labels, width=22, state="readonly", textvariable=self.scenario_var
        ).pack(side="left", padx=(4, 12))
        ttk.Label(generator, text="种子").pack(side="left")
        self.seed_var = tk.StringVar(value="20261207")
        ttk.Entry(generator, width=12, textvariable=self.seed_var).pack(side="left", padx=(4, 12))
        ttk.Button(generator, text="生成并建索引", command=self.generate).pack(side="left")

        columns = (
            ("id", "编号", 75, "center"),
            ("time", "时间", 180, "center"),
            ("ip", "IP 地址", 135, "center"),
            ("user", "用户标识", 115, "center"),
            ("event", "事件类型", 105, "center"),
            ("message", "事件内容", 620, "w"),
        )
        container, self.tree = make_treeview(self, columns, height=13)
        container.grid(row=2, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        pager = ttk.Frame(self)
        pager.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(pager, text="首页", width=6, command=lambda: self.goto_page(0)).pack(side="left")
        ttk.Button(pager, text="上一页", width=7, command=lambda: self.goto_page(self.page_index - 1)).pack(
            side="left", padx=4
        )
        ttk.Button(pager, text="下一页", width=7, command=lambda: self.goto_page(self.page_index + 1)).pack(
            side="left", padx=4
        )
        ttk.Button(pager, text="末页", width=6, command=self.goto_last).pack(side="left", padx=4)
        ttk.Label(pager, text="每页").pack(side="left", padx=(16, 4))
        self.page_size_var = tk.StringVar(value=PAGE_SIZES[0])
        ttk.Combobox(
            pager,
            values=list(PAGE_SIZES),
            width=5,
            state="readonly",
            textvariable=self.page_size_var,
        ).pack(side="left")
        self.page_size_var.trace_add("write", lambda *_args: self._change_page_size())
        self.page_label = ttk.Label(pager, text="第 1 / 1 页")
        self.page_label.pack(side="left", padx=12)

        detail_frame = ttk.LabelFrame(self, text="选中记录的完整内容（单击表格行查看）", padding=4)
        detail_frame.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        self.detail_var = tk.StringVar(value="（未选中）")
        ttk.Label(detail_frame, textvariable=self.detail_var, wraplength=1180).pack(anchor="w")

    # ---------- 数据操作 ----------
    def load_demo(self):
        path = DEMO_DATA_DIR / "demo_logs.csv"
        if not path.exists():
            messagebox.showwarning(
                "演示数据缺失",
                "未找到 %s。\n请先运行：python scripts/generate_data.py --demo" % path,
            )
            return
        self.app.start_task(
            "载入演示数据",
            lambda progress, should_stop: self._load_worker(path, progress),
            self._apply_store_result,
        )

    def _load_worker(self, path, progress):
        progress("正在解析演示数据…")
        records, report = load_logs_csv(path)
        progress("解析完成：%d 条，正在建立索引…" % len(records))
        store = LogStore(index_kind="chained", auto_resize=True)
        store.add_records(records)
        return store, report

    def _apply_store_result(self, payload):
        store, report = payload
        self.app.store = store
        self.page_index = 0
        self.app.notify_data_changed()
        self.app.set_status("演示数据已载入：%s" % report.summary())

    def import_csv(self):
        path = filedialog.askopenfilename(
            title="选择日志 CSV 文件",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
            initialdir=str(DEMO_DATA_DIR),
        )
        if not path:
            return
        self.app.start_task(
            "导入 CSV",
            lambda progress, should_stop: self._import_worker(path, progress),
            lambda payload: self._finish_import(path, payload),
        )

    def _import_worker(self, path, progress):
        progress("正在读取并校验 %s …" % path)
        records, report = load_logs_csv(path)
        progress("校验完成：导入 %d 条、跳过 %d 条，正在建立索引…" % (report.imported, report.skipped))
        store = LogStore(index_kind="chained", auto_resize=True)
        store.add_records(records)
        return store, report

    def _finish_import(self, path, payload):
        store, report = payload
        if report.fatal:
            messagebox.showerror("导入失败", report.fatal)
            self.app.set_status("导入失败：%s" % report.fatal)
            return
        details = [report.summary()]
        if report.errors:
            details.append("")
            details.append("错误明细（最多显示 200 条）：")
            for error in report.errors[:200]:
                details.append("  %s" % error)
        text = "\n".join(details)
        if report.skipped and report.imported:
            answer = messagebox.askyesno(
                "部分行无效",
                "共 %d 行数据，%d 行存在问题，是否只导入有效记录并替换当前数据？\n\n%s"
                % (report.total_rows, report.skipped, text),
            )
            if not answer:
                self.app.set_status("已取消导入，当前数据未改变")
                return
        elif report.imported == 0 and report.total_rows > 0:
            show_text_dialog(self, "导入报告", text)
            self.app.set_status("没有可导入的有效记录，当前数据未改变")
            return

        self.app.store = store
        self.page_index = 0
        self.app.notify_data_changed()
        self.app.set_status("导入完成：%s" % report.summary())
        if report.errors:
            show_text_dialog(self, "导入报告与错误明细", text)

    def export_csv(self):
        if len(self.app.store) == 0:
            messagebox.showinfo("没有数据", "当前没有可导出的日志。")
            return
        path = filedialog.asksaveasfilename(
            title="导出日志 CSV",
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv")],
            initialfile="logs_export.csv",
            initialdir=str(DEMO_OUTPUT_DIR),
        )
        if not path:
            return
        try:
            count = save_logs_csv(path, self.app.store.records)
        except OSError as error:
            messagebox.showerror("导出失败", str(error))
            return
        self.app.set_status("已导出 %d 条日志到 %s" % (count, path))
        messagebox.showinfo("导出完成", "已导出 %d 条日志：\n%s" % (count, path))

    def clear_all(self):
        if self.app.task.busy:
            messagebox.showinfo("请稍候", "后台任务进行中，完成或停止后再修改数据。")
            return
        if len(self.app.store) == 0:
            return
        if not messagebox.askyesno("确认清空", "将清空当前 %d 条日志及其索引，确定吗？" % len(self.app.store)):
            return
        self.app.store.clear()
        self.page_index = 0
        self.app.notify_data_changed()
        self.app.set_status("已清空全部日志")

    def delete_selected(self):
        if self.app.task.busy:
            messagebox.showinfo("请稍候", "后台任务进行中，完成或停止后再修改数据。")
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("未选择", "请先在表格中选择一条日志。")
            return
        log_id = int(selection[0])
        record = self.app.store.get(log_id)
        if record is None:
            messagebox.showwarning("记录不存在", "编号 %d 的日志已不存在。" % log_id)
            return
        if not messagebox.askyesno(
            "确认删除",
            "删除日志 #%d？\n%s %s %s\n删除后 IP 与用户两个索引会同步更新。" % (
                log_id,
                record.timestamp,
                record.ip,
                record.user_id,
            ),
        ):
            return
        if self.app.delete_record(log_id):
            self.app.set_status("已删除日志 #%d，索引已同步" % log_id)
        else:
            messagebox.showerror("删除失败", "未找到编号 %d 的日志。" % log_id)

    def generate(self):
        try:
            count = int(self.count_var.get())
            seed = int(self.seed_var.get())
        except ValueError:
            messagebox.showerror("参数错误", "条数和种子必须是整数。")
            return
        if count <= 0 or count > 200000:
            messagebox.showerror("参数错误", "条数请在 1 到 200000 之间。")
            return
        label = self.scenario_var.get()
        scenario = "uniform"
        for value, display in SCENARIOS:
            if display == label:
                scenario = value
        if len(self.app.store) and not messagebox.askyesno(
            "替换当前数据", "生成新日志会替换当前的 %d 条日志，继续吗？" % len(self.app.store)
        ):
            return

        def work(progress, should_stop):
            progress("正在生成 %d 条模拟日志（场景 %s，种子 %d）…" % (count, scenario, seed))
            records = generate_logs(
                count, seed, scenario=scenario, distinct_ips=max(1, count // 10)
            )
            if should_stop():
                return None
            progress("生成完成，正在建立 IP/用户索引…")
            store = LogStore(index_kind="chained", auto_resize=True)
            store.add_records(records)
            return store

        self.app.start_task("生成日志", work, self._finish_generate)

    def _finish_generate(self, store):
        if store is None:
            self.app.set_status("生成任务已停止")
            return
        self.app.store = store
        self.page_index = 0
        self.app.notify_data_changed()
        self.app.set_status("已生成 %d 条日志并建立索引" % len(store))

    # ---------- 显示 ----------
    def on_data_changed(self):
        self.page_index = 0
        self.refresh_page()
        self.detail_var.set("（未选中）")

    def _change_page_size(self):
        try:
            self.page_size = int(self.page_size_var.get())
        except ValueError:
            return
        self.page_index = 0
        self.refresh_page()

    def goto_page(self, index):
        total_pages = self.total_pages()
        if index < 0:
            index = 0
        if index >= total_pages:
            index = total_pages - 1
        self.page_index = index
        self.refresh_page()

    def goto_last(self):
        self.goto_page(self.total_pages() - 1)

    def total_pages(self):
        count = len(self.app.store)
        if count == 0:
            return 1
        return (count + self.page_size - 1) // self.page_size

    def refresh_page(self):
        records = self.app.store.records
        total = len(records)
        pages = self.total_pages()
        if self.page_index >= pages:
            self.page_index = pages - 1
        start = self.page_index * self.page_size
        end = min(start + self.page_size, total)
        rows = []
        for record in records[start:end]:
            rows.append(
                (
                    record.log_id,
                    record.timestamp,
                    record.ip,
                    record.user_id,
                    event_display_name(record.event_type),
                    record.message,
                )
            )
        set_tree_rows(self.tree, rows, limit=self.page_size + 1)
        self.page_label.configure(text="第 %d / %d 页" % (self.page_index + 1, pages))
        self.summary_label.configure(
            text="当前 %d 条日志，本页显示 %d 条" % (total, max(0, end - start))
        )

    def _on_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            self.detail_var.set("（未选中）")
            return
        log_id = int(selection[0])
        record = self.app.store.get(log_id)
        if record is None:
            self.detail_var.set("（记录不存在）")
            return
        self.detail_var.set(
            "#%d ｜ %s ｜ %s ｜ %s ｜ %s ｜ %s"
            % (
                record.log_id,
                record.timestamp,
                record.ip,
                record.user_id,
                event_display_name(record.event_type),
                record.message,
            )
        )
