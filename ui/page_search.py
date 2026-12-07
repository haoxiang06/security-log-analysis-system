"""页面三：关键词检索（BF / KMP / AC 自动机，单关键词与多关键词）。"""

import time
import tkinter as tk
from tkinter import messagebox, ttk

from core.ac import ACAutomaton
from core.config import event_display_name
from core.stringmatch import KMPMatcher, bf_search
from core.sorting import merge_sort
from ui.common import make_treeview, set_tree_rows, show_table_dialog

MAX_DISPLAY_MATCHES = 3000
ALGORITHMS = (
    ("BF", "BF（朴素匹配）"),
    ("KMP", "KMP"),
    ("AC", "AC 自动机（多关键词一次扫描）"),
)
SCOPES = (
    ("message", "事件内容"),
    ("record", "整条记录（时间 IP 用户 事件 内容）"),
)


def parse_keywords(text):
    """按换行、逗号、顿号、分号拆分关键词，去重并保持输入顺序。"""
    separators = "\n\r,，、;；"
    raw = []
    current = []
    for char in text:
        if char in separators:
            raw.append("".join(current))
            current = []
        else:
            current.append(char)
    raw.append("".join(current))

    result = []
    for item in raw:
        keyword = item.strip()
        if not keyword:
            continue
        duplicated = False
        for existing in result:
            if existing == keyword:
                duplicated = True
                break
        if not duplicated:
            result.append(keyword)
    return result


def record_text(record, scope):
    """把一条日志拼成待检索文本，位置单位统一为字符下标。"""
    if scope == "message":
        return record.message
    return "%s %s %s %s %s" % (
        record.timestamp,
        record.ip,
        record.user_id,
        record.event_type,
        record.message,
    )


class SearchPage(ttk.Frame):
    """关键词检索页面。"""

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self._build()

    # ---------- 布局 ----------
    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        controls = ttk.LabelFrame(self, text="检索条件", padding=8)
        controls.grid(row=0, column=0, sticky="ew")

        keywords_frame = ttk.Frame(controls)
        keywords_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        ttk.Label(keywords_frame, text="关键词（每行一个，也可用逗号/顿号分隔；重复项自动去重）").pack(anchor="w")
        self.keywords_text = tk.Text(keywords_frame, height=3, width=46, font=("Microsoft YaHei", 9))
        self.keywords_text.pack(anchor="w", pady=(2, 0))
        self.keywords_text.insert("1.0", "登录失败\nunion select\nadmin\n../")

        options = ttk.Frame(controls)
        options.grid(row=0, column=1, sticky="n", padx=(0, 12))
        ttk.Label(options, text="匹配算法").pack(anchor="w")
        self.algorithm_var = tk.StringVar(value=ALGORITHMS[2][1])
        ttk.Combobox(
            options,
            values=[label for _value, label in ALGORITHMS],
            width=26,
            state="readonly",
            textvariable=self.algorithm_var,
        ).pack(anchor="w", pady=(2, 6))
        ttk.Label(options, text="检索范围").pack(anchor="w")
        self.scope_var = tk.StringVar(value=SCOPES[0][1])
        ttk.Combobox(
            options,
            values=[label for _value, label in SCOPES],
            width=26,
            state="readonly",
            textvariable=self.scope_var,
        ).pack(anchor="w", pady=(2, 0))

        buttons = ttk.Frame(controls)
        buttons.grid(row=0, column=2, sticky="ns")
        ttk.Button(buttons, text="开始检索", width=16, command=self.do_search).pack(pady=(18, 6))
        ttk.Button(buttons, text="三种算法对比", width=16, command=self.compare).pack()

        self.summary_var = tk.StringVar(value="尚未检索")
        ttk.Label(self, textvariable=self.summary_var, style="Info.TLabel").grid(
            row=1, column=0, sticky="w", pady=(6, 4)
        )

        columns = (
            ("id", "日志编号", 95, "center"),
            ("keyword", "关键词", 170, "w"),
            ("position", "匹配起点", 100, "center"),
            ("event", "事件类型", 105, "center"),
            ("message", "命中文本", 620, "w"),
        )
        container, self.result_tree = make_treeview(self, columns, height=18)
        container.grid(row=2, column=0, sticky="nsew")

    # ---------- 参数 ----------
    def _selected_keywords(self):
        keywords = parse_keywords(self.keywords_text.get("1.0", "end"))
        if not keywords:
            messagebox.showinfo("缺少关键词", "请至少输入一个非空关键词。")
            return None, None
        algorithm = "AC"
        for value, label in ALGORITHMS:
            if label == self.algorithm_var.get():
                algorithm = value
        scope = "message"
        for value, label in SCOPES:
            if label == self.scope_var.get():
                scope = value
        return keywords, (algorithm, scope)

    # ---------- 检索 ----------
    def do_search(self):
        keywords, selection = self._selected_keywords()
        if keywords is None:
            return
        if len(self.app.store) == 0:
            messagebox.showinfo("没有数据", "请先在【日志管理】页载入或生成日志。")
            return
        algorithm, scope = selection
        records = list(self.app.store.records)
        self.app.start_task(
            "关键词检索",
            lambda progress, should_stop: self._search_worker(
                records, keywords, algorithm, scope, progress, should_stop
            ),
            self._finish_search,
        )

    def _search_worker(self, records, keywords, algorithm, scope, progress, should_stop):
        matches = []
        total_found = 0
        matched_logs = 0
        truncated = False
        compares = 0
        stopped = False
        preprocess_seconds = 0.0

        progress("正在检索 %d 条日志，关键词 %d 个（%s）…" % (len(records), len(keywords), algorithm))
        started = time.perf_counter()

        if algorithm == "AC":
            automaton = ACAutomaton(track_stats=False)
            automaton.add_patterns(keywords)
            build_started = time.perf_counter()
            automaton.build()
            preprocess_seconds = time.perf_counter() - build_started
            for index, record in enumerate(records):
                if should_stop():
                    stopped = True
                    break
                text = record_text(record, scope)
                hits = automaton.match(text)
                if hits:
                    matched_logs += 1
                    total_found += len(hits)
                    for pattern_id, start in hits:
                        if len(matches) < MAX_DISPLAY_MATCHES:
                            matches.append((record.log_id, pattern_id, start))
                        else:
                            truncated = True
                if index and index % 20000 == 0:
                    progress("已扫描 %d / %d 条…" % (index, len(records)))
        else:
            matchers = None
            if algorithm == "KMP":
                build_started = time.perf_counter()
                matchers = [KMPMatcher(keyword) for keyword in keywords]
                preprocess_seconds = time.perf_counter() - build_started
            for index, record in enumerate(records):
                if should_stop():
                    stopped = True
                    break
                text = record_text(record, scope)
                hit_this_record = False
                for keyword_index in range(len(keywords)):
                    if algorithm == "BF":
                        positions, cost = bf_search(text, keywords[keyword_index])
                    else:
                        positions, cost = matchers[keyword_index].search(text)
                    compares += cost
                    if positions:
                        hit_this_record = True
                        total_found += len(positions)
                        for start in positions:
                            if len(matches) < MAX_DISPLAY_MATCHES:
                                matches.append((record.log_id, keyword_index, start))
                            else:
                                truncated = True
                if hit_this_record:
                    matched_logs += 1
                if index and index % 5000 == 0:
                    progress("已扫描 %d / %d 条…" % (index, len(records)))

        elapsed = time.perf_counter() - started
        return {
            "algorithm": algorithm,
            "scope": scope,
            "keywords": keywords,
            "matches": matches,
            "total_found": total_found,
            "matched_logs": matched_logs,
            "compares": compares,
            "preprocess_ms": preprocess_seconds * 1000.0,
            "elapsed_ms": elapsed * 1000.0,
            "truncated": truncated,
            "stopped": stopped,
            "scanned": len(records),
        }

    def _finish_search(self, result):
        keywords = result["keywords"]
        rows = []
        for log_id, keyword_index, start in result["matches"]:
            record = self.app.store.get(log_id)
            if record is None:
                continue
            text = record_text(record, result["scope"])
            snippet = text
            if len(snippet) > 120:
                snippet = snippet[:120] + "…"
            rows.append(
                (
                    log_id,
                    keywords[keyword_index],
                    start,
                    event_display_name(record.event_type),
                    snippet,
                )
            )
        set_tree_rows(self.result_tree, rows, limit=MAX_DISPLAY_MATCHES)

        extra = ""
        if result["algorithm"] == "AC":
            extra = "预处理 %.3f ms ｜ " % result["preprocess_ms"]
        elif result["algorithm"] == "KMP":
            extra = "预处理 %.3f ms ｜ 字符比较 %d 次 ｜ " % (result["preprocess_ms"], result["compares"])
        else:
            extra = "字符比较 %d 次 ｜ " % result["compares"]
        summary = (
            "%s：扫描 %d 条日志，命中 %d 条，共 %d 处匹配 ｜ %s总用时 %.2f ms"
            % (
                result["algorithm"],
                result["scanned"],
                result["matched_logs"],
                result["total_found"],
                extra,
                result["elapsed_ms"],
            )
        )
        summary += "（匹配起点为字符下标）"
        if result["truncated"]:
            summary += " ｜ 表格只显示前 %d 处" % MAX_DISPLAY_MATCHES
        if result["stopped"]:
            summary += " ｜ 已按请求停止（结果为已完成部分）"
        self.summary_var.set(summary)
        self.app.set_status("检索完成：命中 %d 条日志" % result["matched_logs"])

    # ---------- 三算法对比 ----------
    def compare(self):
        keywords, selection = self._selected_keywords()
        if keywords is None:
            return
        if len(self.app.store) == 0:
            messagebox.showinfo("没有数据", "请先载入日志。")
            return
        scope = selection[1]
        records = list(self.app.store.records)
        self.app.start_task(
            "三算法对比",
            lambda progress, should_stop: self._compare_worker(
                records, keywords, scope, progress, should_stop
            ),
            self._show_comparison,
        )

    def _compare_worker(self, records, keywords, scope, progress, should_stop):
        progress("对比开始：%d 条日志，%d 个关键词，范围=%s" % (len(records), len(keywords), scope))

        # BF
        progress("正在运行 BF…")
        bf_started = time.perf_counter()
        bf_matches = []
        bf_compares = 0
        for record in records:
            if should_stop():
                break
            text = record_text(record, scope)
            for keyword_index in range(len(keywords)):
                positions, cost = bf_search(text, keywords[keyword_index])
                bf_compares += cost
                for start in positions:
                    bf_matches.append((record.log_id, keyword_index, start))
        bf_ms = (time.perf_counter() - bf_started) * 1000.0

        # KMP
        progress("正在运行 KMP…")
        kmp_started = time.perf_counter()
        matchers = [KMPMatcher(keyword) for keyword in keywords]
        kmp_preprocess_ms = (time.perf_counter() - kmp_started) * 1000.0
        kmp_matches = []
        kmp_compares = 0
        for record in records:
            if should_stop():
                break
            text = record_text(record, scope)
            for keyword_index in range(len(keywords)):
                positions, cost = matchers[keyword_index].search(text)
                kmp_compares += cost
                for start in positions:
                    kmp_matches.append((record.log_id, keyword_index, start))
        kmp_ms = (time.perf_counter() - kmp_started) * 1000.0

        # AC
        progress("正在运行 AC 自动机…")
        ac_started = time.perf_counter()
        automaton = ACAutomaton(track_stats=False)
        automaton.add_patterns(keywords)
        automaton.build()
        ac_preprocess_ms = (time.perf_counter() - ac_started) * 1000.0
        ac_matches = []
        for record in records:
            if should_stop():
                break
            text = record_text(record, scope)
            for pattern_id, start in automaton.match(text):
                ac_matches.append((record.log_id, pattern_id, start))
        ac_ms = (time.perf_counter() - ac_started) * 1000.0

        def ordering(item):
            return (item[0], item[2], item[1])

        compare_started = time.perf_counter()
        bf_sorted = merge_sort(bf_matches, lambda a, b: _cmp(ordering(a), ordering(b)))
        kmp_sorted = merge_sort(kmp_matches, lambda a, b: _cmp(ordering(a), ordering(b)))
        ac_sorted = merge_sort(ac_matches, lambda a, b: _cmp(ordering(a), ordering(b)))
        compare_ms = (time.perf_counter() - compare_started) * 1000.0

        return {
            "keywords": keywords,
            "records": len(records),
            "scope": scope,
            "bf": {"count": len(bf_sorted), "compares": bf_compares, "ms": bf_ms, "preprocess": 0.0},
            "kmp": {
                "count": len(kmp_sorted),
                "compares": kmp_compares,
                "ms": kmp_ms,
                "preprocess": kmp_preprocess_ms,
            },
            "ac": {"count": len(ac_sorted), "ms": ac_ms, "preprocess": ac_preprocess_ms},
            "same_bf_kmp": bf_sorted == kmp_sorted,
            "same_ac_kmp": ac_sorted == kmp_sorted,
            "stopped": should_stop(),
        }

    def _show_comparison(self, data):
        if data["stopped"]:
            self.app.set_status("对比已停止，结果不完整")
        rows = []
        for name, key in (("BF", "bf"), ("KMP", "kmp"), ("AC", "ac")):
            item = data[key]
            compares = item.get("compares")
            rows.append(
                (
                    name,
                    item["count"],
                    "—" if compares is None else "%d" % compares,
                    "%.3f" % item["preprocess"],
                    "%.3f" % item["ms"],
                )
            )
        rows.append(("一致性", "BF=KMP: %s" % data["same_bf_kmp"], "AC=KMP: %s" % data["same_ac_kmp"], "", ""))
        columns = (
            ("algorithm", "算法", 90, "center"),
            ("matches", "匹配总数", 110, "center"),
            ("compares", "字符比较次数", 140, "center"),
            ("preprocess", "预处理 ms", 120, "center"),
            ("total", "总用时 ms", 120, "center"),
        )
        self.app.set_status("三算法对比完成，一致性：BF/KMP=%s，AC/KMP=%s"
                            % (data["same_bf_kmp"], data["same_ac_kmp"]))
        show_table_dialog(
            self,
            "BF / KMP / AC 对比结果（%d 条日志，%d 个关键词）"
            % (data["records"], len(data["keywords"])),
            columns,
            rows,
            height=6,
        )

    def on_data_changed(self):
        self.summary_var.set("数据已更新，请重新检索")
        set_tree_rows(self.result_tree, [], limit=1)


def _cmp(left, right):
    if left == right:
        return 0
    return -1 if left < right else 1
