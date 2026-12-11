"""页面四：统计分析（频次排名、异常统计、阈值筛查、导出与图表）。"""

import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.config import DEMO_OUTPUT_DIR, event_display_name
from core.hashtable import ChainedHashTable
from core.stats import (
    Thresholds,
    collect_stats,
    export_ranking_csv,
    export_screen_csv,
    rank_stats,
    screen_records,
    summarize,
)
from ui.common import ImagePanel, make_treeview, scaled_px, set_tree_rows, show_text_dialog

DIMENSIONS = (("ip", "IP 地址"), ("user", "用户标识"))

RANK_FIELDS = (
    ("total", "总记录数"),
    ("access_total", "访问次数"),
    ("login_failure", "登录失败次数"),
    ("abnormal", "异常事件数"),
)


class StatsPage(ttk.Frame):
    """统计分析页面。"""

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self._stats = {"ip": [], "user": []}
        self._dimension = "ip"
        self._screening = None
        self._summary_pairs = []
        self._build()

    # ---------- 布局 ----------
    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1, minsize=scaled_px(self, 210))

        thresholds = ttk.LabelFrame(self, text="筛查阈值（可修改后重新统计）", padding=6)
        thresholds.grid(row=0, column=0, sticky="ew")
        self.threshold_vars = []
        labels = (
            "IP 登录失败次数",
            "IP 访问次数",
            "IP 访问拒绝次数",
            "IP/用户 异常事件",
            "单条日志关键词命中种数",
        )
        defaults = (5, 50, 3, 8, 1)
        for index in range(5):
            position = index if index < 3 else index - 3
            row_index = 0 if index < 3 else 1
            ttk.Label(thresholds, text=labels[index]).grid(
                row=row_index, column=position * 2, padx=(0, 4), pady=2, sticky="w"
            )
            variable = tk.StringVar(value=str(defaults[index]))
            ttk.Entry(thresholds, width=6, textvariable=variable).grid(
                row=row_index, column=position * 2 + 1, padx=(0, 16), pady=2
            )
            self.threshold_vars.append(variable)

        buttons = ttk.Frame(self)
        buttons.grid(row=1, column=0, sticky="ew", pady=(6, 4))
        ttk.Button(buttons, text="开始统计与筛查", command=self.run_statistics).pack(side="left")
        ttk.Button(buttons, text="导出待核查记录", command=self.export_screening).pack(side="left", padx=8)
        ttk.Button(buttons, text="导出完整排名", command=self.export_ranking).pack(side="left")
        ttk.Label(buttons, text="统计维度").pack(side="left", padx=(12, 4))
        self.dimension_var = tk.StringVar(value=DIMENSIONS[0][1])
        dimension_box = ttk.Combobox(
            buttons,
            values=[label for _value, label in DIMENSIONS],
            width=10,
            state="readonly",
            textvariable=self.dimension_var,
        )
        dimension_box.pack(side="left")
        dimension_box.bind("<<ComboboxSelected>>", lambda _event: self._change_dimension())
        ttk.Label(buttons, text="排名依据").pack(side="left", padx=(12, 4))
        self.rank_var = tk.StringVar(value=RANK_FIELDS[0][1])
        rank_box = ttk.Combobox(
            buttons,
            values=[label for _value, label in RANK_FIELDS],
            width=14,
            state="readonly",
            textvariable=self.rank_var,
        )
        rank_box.pack(side="left")
        rank_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh_ranking())
        self.summary_label = ttk.Label(buttons, text="尚未统计")
        self.summary_label.pack(side="right")

        middle = ttk.Frame(self)
        middle.grid(row=2, column=0, sticky="nsew")
        middle.columnconfigure(0, weight=1)
        middle.columnconfigure(1, weight=1)
        middle.rowconfigure(0, weight=1)

        rank_frame = ttk.LabelFrame(middle, text="访问频次 / 异常事件排名（前 20 名）", padding=4)
        rank_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        columns = (
            ("rank", "名次", 50, "center"),
            ("key", "IP 地址", 120, "center"),
            ("total", "总记录", 70, "center"),
            ("access", "访问次数", 70, "center"),
            ("fail", "登录失败", 70, "center"),
            ("denied", "访问拒绝", 70, "center"),
            ("abnormal", "异常事件", 70, "center"),
        )
        container, self.rank_tree = make_treeview(rank_frame, columns, height=9)
        container.pack(fill="both", expand=True)

        screen_frame = ttk.LabelFrame(middle, text="待核查记录（双击查看完整原因）", padding=4)
        screen_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        columns = (
            ("id", "编号", 60, "center"),
            ("ip", "IP 地址", 115, "center"),
            ("event", "事件类型", 85, "center"),
            ("reason", "触发原因", 420, "w"),
        )
        container, self.screen_tree = make_treeview(screen_frame, columns, height=9)
        container.pack(fill="both", expand=True)
        self.screen_tree.bind("<Double-1>", self._show_reason)

        self.figure_panel = ImagePanel(self, width=1320, height=240)
        self.figure_panel.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        self.figure_panel.show_message("统计后在这里显示访问频次分布与事件类型占比")

    # ---------- 统计 ----------
    def _read_thresholds(self):
        try:
            values = [int(variable.get()) for variable in self.threshold_vars]
        except ValueError:
            messagebox.showerror("参数错误", "阈值必须是整数。")
            return None
        for value in values:
            if value < 1:
                messagebox.showerror("参数错误", "阈值必须大于等于 1。")
                return None
        return Thresholds(
            failed_login=values[0],
            access_total=values[1],
            access_denied=values[2],
            abnormal=values[3],
            keyword_hits=values[4],
        )

    def run_statistics(self):
        thresholds = self._read_thresholds()
        if thresholds is None:
            return
        if len(self.app.store) == 0:
            messagebox.showinfo("没有数据", "请先在【日志管理】页载入或生成日志。")
            return
        records = list(self.app.store.records)
        keywords = ["union select", "../", "cmd.exe", "eval", "exec"]

        def work(progress, should_stop):
            started = time.perf_counter()
            progress("正在按 IP 与用户统计访问次数与异常事件…")
            ip_stats = collect_stats(self.app.store, "ip")
            user_stats = collect_stats(self.app.store, "user")
            progress("正在按阈值筛查待核查记录…")
            screening = screen_records(self.app.store, thresholds, keywords)
            elapsed = time.perf_counter() - started
            return {
                "ip_stats": ip_stats,
                "user_stats": user_stats,
                "screening": screening,
                "summary": summarize(self.app.store),
                "elapsed": elapsed,
                "records": len(records),
                "keywords": keywords,
            }

        self.app.start_task("统计分析", work, self._finish_statistics)

    def _finish_statistics(self, payload):
        self._stats = {"ip": payload["ip_stats"], "user": payload["user_stats"]}
        self._screening = payload["screening"]
        self._summary_pairs = payload["summary"]
        self.refresh_ranking()
        self._fill_screening()
        self._draw_figure()
        self.summary_label.configure(
            text="统计 %d 条日志，待核查 %d 条，用时 %.2f 秒"
            % (payload["records"], payload["screening"].matched, payload["elapsed"])
        )
        self.app.set_status(
            "统计完成：待核查 %d 条（阈值命中只表示规则命中，不代表真实攻击）"
            % payload["screening"].matched
        )

    def refresh_ranking(self):
        field = "total"
        for value, label in RANK_FIELDS:
            if label == self.rank_var.get():
                field = value
        stats = self._stats[self._dimension]
        self.rank_tree.heading("key", text="IP 地址" if self._dimension == "ip" else "用户标识")
        if not stats:
            set_tree_rows(self.rank_tree, [], limit=1)
            return
        ranked = rank_stats(stats, field)[:20]
        table = ChainedHashTable(capacity=max(16, len(stats) * 2), auto_resize=True)
        for stat in stats:
            table.put(stat.key, stat)
        rows = []
        for position, (key, count) in enumerate(ranked, start=1):
            stat = table.get(key)
            rows.append(
                (
                    position,
                    key,
                    stat.total,
                    stat.access_total,
                    stat.login_failure,
                    stat.access_denied,
                    stat.abnormal,
                )
            )
        set_tree_rows(self.rank_tree, rows, limit=20)

    def _fill_screening(self):
        if self._screening is None:
            return
        rows = []
        for item in self._screening.items[:500]:
            record = item.record
            reason = item.reason_text()
            if len(reason) > 80:
                reason = reason[:80] + "…"
            rows.append((record.log_id, record.ip, event_display_name(record.event_type), reason))
        set_tree_rows(self.screen_tree, rows, limit=500)

    def _show_reason(self, _event=None):
        selection = self.screen_tree.selection()
        if not selection:
            return
        values = self.screen_tree.item(selection[0], "values")
        log_id = int(values[0])
        if self._screening is None:
            return
        for item in self._screening.items:
            if item.record.log_id == log_id:
                record = item.record
                text = (
                    "日志编号：%d\n时间：%s\nIP：%s\n用户：%s\n事件：%s\n内容：%s\n\n触发原因：\n  %s"
                    % (
                        record.log_id,
                        record.timestamp,
                        record.ip,
                        record.user_id,
                        event_display_name(record.event_type),
                        record.message,
                        "\n  ".join(item.reasons),
                    )
                )
                show_text_dialog(self, "待核查记录 #%d" % log_id, text, width=70, height=16)
                return

    def export_screening(self):
        if self._screening is None or not self._screening.items:
            messagebox.showinfo("没有结果", "请先统计，且当前没有待核查记录。")
            return
        path = filedialog.asksaveasfilename(
            title="导出待核查记录",
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv")],
            initialfile="screening_result.csv",
            initialdir=str(DEMO_OUTPUT_DIR),
        )
        if not path:
            return
        count = export_screen_csv(path, self._screening)
        self.app.set_status("已导出 %d 条待核查记录到 %s" % (count, path))
        messagebox.showinfo("导出完成", "已导出 %d 条待核查记录：\n%s" % (count, path))

    def _change_dimension(self):
        for value, label in DIMENSIONS:
            if label == self.dimension_var.get():
                self._dimension = value
        self.refresh_ranking()
        self._draw_figure()

    def export_ranking(self):
        stats = self._stats.get(self._dimension, [])
        if not stats:
            messagebox.showinfo("没有结果", "请先统计，且当前维度没有数据。")
            return
        field = "total"
        for value, label in RANK_FIELDS:
            if label == self.rank_var.get():
                field = value
        dimension_label = "IP" if self._dimension == "ip" else "用户"
        path = filedialog.asksaveasfilename(
            title="导出完整排名",
            defaultextension=".csv",
            filetypes=[("CSV 文件", "*.csv")],
            initialfile="ranking_%s.csv" % self._dimension,
            initialdir=str(DEMO_OUTPUT_DIR),
        )
        if not path:
            return
        count = export_ranking_csv(path, stats, field, self._dimension)
        self.app.set_status(
            "已导出 %d 条%s排名（依据：%s）到 %s" % (count, dimension_label, self.rank_var.get(), path)
        )
        messagebox.showinfo(
            "导出完成",
            "已导出 %d 条%s排名（全部名次，依据：%s）：\n%s"
            % (count, dimension_label, self.rank_var.get(), path),
        )

    def _draw_figure(self):
        from matplotlib.figure import Figure

        from core.config import RESULTS_DIR

        figure = Figure(figsize=(11.0, 2.0), dpi=200)
        figure.clear()

        axis_left = figure.add_subplot(1, 2, 1)
        top = self._stats.get(self._dimension, [])
        dimension_label = "IP" if self._dimension == "ip" else "用户"
        if top:
            ranked = rank_stats(top, "access_total")[:10]
            keys = [key for key, _count in ranked]
            values = [count for _key, count in ranked]
            positions = list(range(len(keys)))
            axis_left.bar(positions, values, color="#2471A3")
            axis_left.set_xticks(positions)
            axis_left.set_xticklabels(keys, rotation=35, ha="right", fontsize=7)
            axis_left.set_ylabel("访问次数")
            axis_left.set_title("访问次数前 10 的%s" % dimension_label, fontsize=9)
        else:
            axis_left.text(0.5, 0.5, "暂无数据", ha="center", va="center")
            axis_left.axis("off")

        axis_right = figure.add_subplot(1, 2, 2)
        counts = []
        labels = []
        for label, value in self._summary_pairs:
            if label in ("登录成功", "登录失败", "访问成功", "访问拒绝"):
                labels.append(label)
                counts.append(value)
        if sum(counts) > 0:
            axis_right.pie(
                counts,
                labels=labels,
                autopct="%1.1f%%",
                textprops={"fontsize": 8},
                colors=["#5DADE2", "#E74C3C", "#58D68D", "#F5B041"],
            )
            axis_right.set_title("事件类型占比", fontsize=9)
        else:
            axis_right.text(0.5, 0.5, "暂无数据", ha="center", va="center")
            axis_right.axis("off")
        figure.tight_layout()
        tmp_dir = RESULTS_DIR / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        path = tmp_dir / "stats_chart.png"
        figure.savefig(path, dpi=200)
        self.figure_panel.show_image(path)

    def on_data_changed(self):
        self._stats = {"ip": [], "user": []}
        self._screening = None
        self.summary_label.configure(text="数据已更新，请重新统计")
        self.rank_tree.heading("key", text="IP 地址" if self._dimension == "ip" else "用户标识")
        set_tree_rows(self.rank_tree, [], limit=1)
        set_tree_rows(self.screen_tree, [], limit=1)
        self.figure_panel.show_message("数据已更新，请点击【开始统计与筛查】")
