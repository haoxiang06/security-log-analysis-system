"""页面二：索引查询（切换两种散列表、重建索引、按 IP/用户查历史日志）。"""

import time
import tkinter as tk
from tkinter import messagebox, ttk

from core.config import event_display_name
from core.logindex import LogIndex
from core.stats import KeyStat
from ui.common import scaled_px, make_treeview, set_tree_rows, show_text_dialog


class IndexPage(ttk.Frame):
    """索引查询页面。"""

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self._status_pairs = []
        self._build()
        self.refresh_index_status()

    # ---------- 布局 ----------
    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1, minsize=scaled_px(self, 220))

        settings = ttk.LabelFrame(self, text="索引设置", padding=6)
        settings.grid(row=0, column=0, sticky="ew")
        first = ttk.Frame(settings)
        first.pack(fill="x")

        ttk.Label(first, text="冲突处理方式：").pack(side="left")
        self.kind_var = tk.StringVar(value="chained")
        ttk.Radiobutton(first, text="链地址法", value="chained", variable=self.kind_var).pack(side="left")
        ttk.Radiobutton(first, text="线性探测法", value="linear", variable=self.kind_var).pack(side="left", padx=(4, 12))

        ttk.Label(first, text="容量策略：").pack(side="left")
        self.resize_var = tk.StringVar(value="auto")
        ttk.Radiobutton(first, text="自动扩容", value="auto", variable=self.resize_var).pack(side="left")
        ttk.Radiobutton(first, text="固定容量", value="fixed", variable=self.resize_var).pack(side="left", padx=(4, 4))
        self.capacity_var = tk.StringVar(value="1024")
        self.capacity_entry = ttk.Entry(first, width=8, textvariable=self.capacity_var, state="disabled")
        self.capacity_entry.pack(side="left")
        self.resize_var.trace_add("write", lambda *_args: self._sync_capacity_state())

        ttk.Button(first, text="重建索引", command=self.rebuild_index).pack(side="left", padx=(12, 4))
        ttk.Button(first, text="索引详情", command=self.show_details).pack(side="left")

        self.status_var = tk.StringVar(value="尚未建立索引")
        ttk.Label(settings, textvariable=self.status_var, style="Info.TLabel").pack(anchor="w", pady=(4, 0))

        query = ttk.LabelFrame(self, text="按关键字查询历史日志", padding=6)
        query.grid(row=1, column=0, sticky="ew", pady=(6, 4))
        row = ttk.Frame(query)
        row.pack(fill="x")
        ttk.Label(row, text="查询类型").pack(side="left")
        self.query_type = ttk.Combobox(row, values=["IP 地址", "用户标识"], width=9, state="readonly")
        self.query_type.current(0)
        self.query_type.pack(side="left", padx=(4, 8))
        ttk.Label(row, text="关键字").pack(side="left")
        self.key_var = tk.StringVar()
        self.key_entry = ttk.Entry(row, width=24, textvariable=self.key_var)
        self.key_entry.pack(side="left", padx=(4, 6))
        self.key_entry.bind("<Return>", lambda _event: self.do_query())
        ttk.Button(row, text="查询", command=self.do_query).pack(side="left")
        ttk.Separator(row, orient="vertical").pack(side="left", fill="y", padx=12)
        ttk.Label(row, text="按编号删除").pack(side="left")
        self.delete_var = tk.StringVar()
        ttk.Entry(row, width=10, textvariable=self.delete_var).pack(side="left", padx=(4, 4))
        ttk.Button(row, text="删除", command=self.delete_by_id).pack(side="left")

        self.query_summary = ttk.Label(
            query, text="尚未查询；删除日志后 IP 与用户索引会同步更新。", style="Info.TLabel"
        )
        self.query_summary.pack(anchor="w", pady=(4, 0))

        columns = (
            ("id", "编号", 80, "center"),
            ("time", "时间", 175, "center"),
            ("ip", "IP 地址", 130, "center"),
            ("user", "用户标识", 110, "center"),
            ("event", "事件类型", 100, "center"),
            ("message", "事件内容", 620, "w"),
        )
        container, self.result_tree = make_treeview(self, columns, height=14)
        container.grid(row=2, column=0, sticky="nsew")

    def _sync_capacity_state(self):
        if self.resize_var.get() == "fixed":
            self.capacity_entry.configure(state="normal")
        else:
            self.capacity_entry.configure(state="disabled")

    # ---------- 索引操作 ----------
    def rebuild_index(self):
        kind = self.kind_var.get()
        auto_resize = self.resize_var.get() == "auto"
        capacity = None
        if not auto_resize:
            try:
                capacity = int(self.capacity_var.get())
            except ValueError:
                messagebox.showerror("参数错误", "固定容量必须是正整数。")
                return
            if capacity <= 0:
                messagebox.showerror("参数错误", "固定容量必须大于 0。")
                return
        records = list(self.app.store.records)
        if not records:
            messagebox.showinfo("没有数据", "请先在【日志管理】页载入或生成日志。")
            return

        def work(progress, should_stop):
            progress("正在用%s重建索引（%d 条日志）…" % ("线性探测" if kind == "linear" else "链地址", len(records)))
            index = LogIndex(
                kind=kind,
                capacity=capacity,
                auto_resize=auto_resize,
                enable_user_index=True,
            )
            started = time.perf_counter()
            index.build(records)
            elapsed = time.perf_counter() - started
            return index, elapsed

        self.app.start_task("重建索引", work, self._finish_rebuild)

    def _finish_rebuild(self, payload):
        index, elapsed = payload
        self.app.store.index = index
        self.app.refresh_info_bar()
        self.refresh_index_status()
        self.app.set_status(
            "索引重建完成：%s，用时 %.3f 秒"
            % ("线性探测" if index.kind == "linear" else "链地址", elapsed)
        )
        self.query_summary.configure(text="索引已重建，请重新查询")

    def refresh_index_status(self):
        index = self.app.store.index
        metrics = index.ip_table.metrics
        pairs = list(index.table_pairs())
        pairs.extend(
            [
                ("新键插入次数", metrics.new_key_inserts),
                ("冲突插入次数", metrics.collision_inserts),
                ("冲突关键字比较", metrics.collision_key_compares),
                ("最大插入探查长度", metrics.max_insert_probes),
                ("扩容次数", metrics.resizes),
                ("清理重建次数", metrics.cleanup_rebuilds),
                ("搬迁键数量", metrics.rehash_moves),
            ]
        )
        if index.kind == "chained":
            longest, used, average = index.ip_table.chain_statistics()
            pairs.append(("最长链 / 非空桶", "%d / %d" % (longest, used)))
            pairs.append(("非空桶平均链长", "%.3f" % average))
        else:
            longest, clusters = index.ip_table.cluster_statistics()
            pairs.append(("最长占用簇 / 簇数", "%d / %d" % (longest, clusters)))
            pairs.append(("墓碑槽位数", index.ip_table.tombstone_count()))
        self._status_pairs = pairs
        summary = (
            "%s ｜ 不同键 %d ｜ 容量 %d ｜ 装填因子 %.4f ｜ 冲突插入 %d 次 ｜ 扩容 %d 次"
            % (
                "线性探测" if index.kind == "linear" else "链地址",
                index.distinct_ips,
                index.ip_capacity,
                index.ip_load_factor(),
                metrics.collision_inserts,
                metrics.resizes,
            )
        )
        self.status_var.set(summary)

    def show_details(self):
        lines = ["当前索引全部指标：", ""]
        for name, value in self._status_pairs:
            lines.append("%-18s %s" % (name, value))
        lines.append("")
        lines.append("说明：冲突插入次数指“新键插入时至少比较过一个不相等关键字”的次数；")
        lines.append("      重复键更新不计入冲突。")
        show_text_dialog(self, "索引详情", "\n".join(lines), width=64, height=22)

    # ---------- 查询 ----------
    def do_query(self):
        key = self.key_var.get().strip()
        if not key:
            messagebox.showinfo("请输入关键字", "请输入要查询的 IP 地址或用户标识。")
            return
        store = self.app.store
        if len(store) == 0:
            messagebox.showinfo("没有数据", "请先载入日志。")
            return
        if self.query_type.get() == "IP 地址":
            records = store.records_for_ip(key)
            found_label = "IP"
        else:
            records = store.records_for_user(key)
            found_label = "用户"

        rows = []
        stat = KeyStat(key)
        for record in records:
            stat.add(record.event_type)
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
        shown = set_tree_rows(self.result_tree, rows, limit=1000)
        self.query_summary.configure(
            text="%s“%s”：%d 条历史日志（显示 %d 条）；访问次数 %d ｜ 登录失败 %d ｜ 访问拒绝 %d ｜ 异常事件 %d"
            % (
                found_label,
                key,
                len(records),
                shown,
                stat.access_total,
                stat.login_failure,
                stat.access_denied,
                stat.abnormal,
            )
        )
        self.app.set_status("查询 %s=%s，命中 %d 条" % (found_label, key, len(records)))

    def delete_by_id(self):
        if self.app.task.busy:
            messagebox.showinfo("请稍候", "后台任务进行中，完成或停止后再修改数据。")
            return
        text = self.delete_var.get().strip()
        if not text:
            messagebox.showinfo("请输入编号", "请输入要删除的日志编号。")
            return
        try:
            log_id = int(text)
        except ValueError:
            messagebox.showerror("参数错误", "日志编号必须是整数。")
            return
        if not messagebox.askyesno("确认删除", "删除日志 #%d？IP 与用户索引会同步更新。" % log_id):
            return
        if self.app.delete_record(log_id):
            self.delete_var.set("")
            set_tree_rows(self.result_tree, [], limit=1)
            self.query_summary.configure(text="日志 #%d 已删除，两个索引已同步" % log_id)
            self.app.set_status("已删除日志 #%d" % log_id)
        else:
            messagebox.showerror("删除失败", "编号 %d 的日志不存在。" % log_id)

    # ---------- 刷新 ----------
    def on_data_changed(self):
        self.refresh_index_status()
        set_tree_rows(self.result_tree, [], limit=1)
        self.query_summary.configure(text="数据已更新，请重新查询")
