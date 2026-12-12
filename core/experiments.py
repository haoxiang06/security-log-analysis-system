"""可复现实验：散列表性能矩阵、字符串匹配矩阵、多关键词对比、动态扩容演示。

命令行脚本和图形界面都调用这里的函数，保证"一键复现"与界面里的快速实验
使用同一套逻辑、同一套口径。

计时口径
--------
* 用 time.perf_counter_ns() 单调高精度计时。
* 数据生成、查询集合生成、CSV 写入都在计时之外完成。
* 每次正式实验前预热一次（repeat=0），不计入汇总。
* 每个组合独立运行 repeats 次，汇总取中位数，并保留最小/最大值用于画误差条。
* 内存单独测量：tracemalloc 只包住"建索引"这一步，日志记录本身已在外面加载，
  所以测到的是"索引新增的峰值内存"，不是整个进程内存。
* 关键字比较次数与计时分开统计：计时那一轮不打印、不做额外字符串格式化。
"""

import gc
import json
import math
import os
import platform
import random
import sys
import time
import tracemalloc
from datetime import datetime
from pathlib import Path

from .config import BASE_SEED, PROJECT_ROOT
from .dataset import (
    actual_distinct_ip_count,
    generate_logs,
    make_ip_query_set,
)
from .hashfn import HASH_MODE_FNV1A64, HASH_MODE_WEAK_LOW8
from .logindex import LogIndex
from .sorting import merge_sort
from .stringmatch import KMPMatcher, bf_search, kmp_search, kmp_search_all_pairs
from .ac import ACAutomaton


# ---------------- 默认实验参数 ----------------

DEFAULT_HASH_CONFIG = {
    "sizes": [10000, 50000, 100000],
    "distinct_ratio": 10,          # 不同 IP 数 = N / 10
    "scenarios": ["uniform", "hotspot", "collision"],
    "table_kinds": ["linear", "chained"],
    "target_loads": [0.25, 0.5, 0.75, 0.9],
    "success_queries": 2000,
    "failed_queries": 2000,
    "repeats": 3,
    "warmup": 1,
    "measure_memory": True,
    "base_seed": BASE_SEED,
}

DEFAULT_STRING_CONFIG = {
    "text_lengths": [128, 1024, 8192],
    "keyword_lengths": [2, 8, 32],
    "text_kinds": ["low_repeat", "high_repeat", "stress"],
    "cases": ["present", "absent"],
    "repeats": 3,
    "warmup": 1,
    "inner_repeats": 20,           # 短文本单次太快，循环多次取平均
    "base_seed": BASE_SEED,
}

DEFAULT_AC_CONFIG = {
    "pattern_counts": [5, 20, 50],
    "text_length": 8192,
    "pattern_length": 8,
    "repeats": 3,
    "warmup": 1,
    "log_count": 10000,
    "log_pattern_count": 20,
    "base_seed": BASE_SEED,
}

# 模拟日志端到端检索用的关键词（与演示数据同源）
LOG_KEYWORDS = [
    "登录失败",
    "union select",
    "admin",
    "../",
    "cmd.exe",
    "访问拒绝",
    "root",
    "DELETE",
    "403",
    "401",
    "密码错误",
    "目录遍历",
    "whoami",
    "订单",
    "guest",
    "GET /admin",
    "POST /api",
    "账号不存在",
    "token",
    "SQL",
]


def environment_summary():
    """记录到结果里的环境摘要。"""
    return "Python %s | %s | %s" % (
        platform.python_version(),
        platform.system(),
        platform.processor() or platform.machine(),
    )


def _now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _num_compare(a, b):
    if a == b:
        return 0
    return -1 if a < b else 1


def median(values):
    """手写中位数：先用自己的归并排序，奇数取中间，偶数取两数平均。"""
    if not values:
        return 0.0
    ordered = merge_sort(list(values), _num_compare)
    count = len(ordered)
    middle = count // 2
    if count % 2 == 1:
        return float(ordered[middle])
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def load_experiment_config(path=None):
    """读取可选 JSON 配置并与默认值合并。

    修改 config/experiments.json 后重新运行，就能让数据、CSV 和图表同步更新；
    配置文件路径与最终使用的参数也会写入结果目录。
    """
    config = {
        "hash": dict(DEFAULT_HASH_CONFIG),
        "string": dict(DEFAULT_STRING_CONFIG),
        "ac": dict(DEFAULT_AC_CONFIG),
        "base_seed": BASE_SEED,
    }
    if path is None:
        candidate = PROJECT_ROOT / "config" / "experiments.json"
        if not candidate.exists():
            return config
        path = candidate
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError("实验配置文件不存在：%s" % path)
    with open(path, "r", encoding="utf-8") as handle:
        user_config = json.load(handle)
    for section in ("hash", "string", "ac"):
        if section in user_config:
            for key, value in user_config[section].items():
                config[section][key] = value
    if "base_seed" in user_config:
        config["base_seed"] = int(user_config["base_seed"])
    config["config_path"] = str(path)
    return config


def count_repeats(rows, repeat_key="repeat"):
    """按原始 CSV 的 repeat 列统计总行数、预热行数和正式运行行数。

    预热行是 repeat == 0 的那一次；正式行是 repeat >= 1 的重复。汇总行
    （repeat == "median"）不应传入本函数。所有次数从实际数据推导，不在文档里手写。
    """
    total = len(rows)
    warmup = 0
    for row in rows:
        value = row.get(repeat_key)
        try:
            if int(value) == 0:
                warmup += 1
        except (TypeError, ValueError):
            continue
    return {"total": total, "warmup": warmup, "formal": total - warmup}


def string_experiment_facts(raw_rows, summary_rows):
    """字符串实验的输入组合数、算法条件数和预热/正式行数（从 CSV 实际推导）。

    同一个输入组合会分别跑 BF 与 KMP 两种算法，因此“输入组合数 × 算法数”等于
    汇总条件数；讲实验次数时必须区分这两层，不能把 378 行都当成 378 组实验。
    """
    combos = set()
    for row in raw_rows:
        combos.add((row.get("text_kind"), row.get("text_length"),
                    row.get("keyword_length"), row.get("case")))
    counts = count_repeats(raw_rows)
    counts["input_combos"] = len(combos)
    counts["algorithm_conditions"] = len(summary_rows)
    counts["algorithms"] = len({row.get("algorithm") for row in raw_rows if row.get("algorithm")})
    return counts


def hash_scale_facts(summary_rows):
    """从散列汇总行取最大规模事实（日志条数、不同 IP 数、容量范围）。"""
    rows = [row for row in summary_rows if row.get("n_logs") and row.get("distinct_keys")]
    if not rows:
        return {"max_logs": 0, "max_distinct": 0, "capacities": []}
    biggest = max(rows, key=lambda row: int(row["n_logs"]))
    return {
        "max_logs": int(biggest["n_logs"]),
        "max_distinct": int(biggest["distinct_keys"]),
        "capacities": sorted({int(row["capacity"]) for row in rows if row.get("capacity")}),
    }


class ExperimentResult:
    """一次实验的输出：原始行、汇总行、完成/未完成组合、是否被停止。"""

    __slots__ = (
        "name",
        "rows",
        "summary",
        "completed",
        "missing",
        "stopped",
        "config",
        "started_at",
        "finished_at",
    )

    def __init__(self, name, config):
        self.name = name
        self.rows = []
        self.summary = []
        self.completed = []
        self.missing = []
        self.stopped = False
        self.config = config
        self.started_at = _now_text()
        self.finished_at = ""

    def finish(self):
        self.finished_at = _now_text()
        return self


def _call_progress(progress, message):
    if progress is not None:
        try:
            progress(message)
        except Exception:
            pass


def _should_stop(should_stop):
    return bool(should_stop is not None and should_stop())


# ---------------- 散列表实验 ----------------

HASH_ROW_FIELDS = (
    "experiment",
    "scenario",
    "table_kind",
    "n_logs",
    "distinct_keys",
    "target_load",
    "capacity",
    "actual_load",
    "hash_mode",
    "timing_mode",
    "metrics_mode",
    "repeat",
    "build_seconds",
    "success_queries",
    "failed_queries",
    "success_asl",
    "failed_asl",
    "success_probe_avg",
    "failed_probe_avg",
    "success_avg_us",
    "failed_avg_us",
    "collision_inserts",
    "collision_key_compares",
    "insert_probes",
    "max_insert_probes",
    "index_peak_bytes",
    "seed",
    "query_seed",
    "started_at",
    "env",
)


def measure_index_peak_bytes(records, kind, capacity, hash_mode):
    """在"日志已加载"的前提下，测建索引新增的峰值内存（字节）。"""
    gc.collect()
    tracemalloc.start()
    base_current, _base_peak = tracemalloc.get_traced_memory()
    index = LogIndex(
        kind=kind,
        capacity=capacity,
        auto_resize=False,
        hash_mode=hash_mode,
        enable_user_index=False,
    )
    index.build(records, count_metrics=False)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    # 防止优化器提前释放；同时确认索引确实建立
    assert len(index.ip_table) > 0
    del index
    gc.collect()
    return max(0, peak - base_current)


def _time_build(records, kind, capacity, hash_mode):
    index = LogIndex(
        kind=kind,
        capacity=capacity,
        auto_resize=False,
        hash_mode=hash_mode,
        enable_user_index=False,
    )
    started = time.perf_counter_ns()
    index.build(records, count_metrics=False)
    elapsed = time.perf_counter_ns() - started
    return index, elapsed


def _time_queries(index, keys):
    """逐键查找并累计耗时；返回总纳秒数（不更新任何统计字段）。"""
    started = time.perf_counter_ns()
    for key in keys:
        index.ids_for_ip_no_stats(key)
    return time.perf_counter_ns() - started


def run_hash_experiments(
    config=None,
    progress=None,
    should_stop=None,
    repeat_hook=None,
):
    """跑完整散列表矩阵，返回 ExperimentResult。

    repeat_hook(row) 在每产生一行原始结果时被调用（命令行用它即时写 CSV）。
    """
    cfg = dict(DEFAULT_HASH_CONFIG)
    if config:
        cfg.update(config)
    result = ExperimentResult("hash", cfg)

    repeats = int(cfg["repeats"])
    warmup = int(cfg["warmup"])
    success_count = int(cfg["success_queries"])
    failed_count = int(cfg["failed_queries"])
    env = environment_summary()

    total_groups = (
        len(cfg["sizes"])
        * len(cfg["scenarios"])
        * len(cfg["table_kinds"])
        * len(cfg["target_loads"])
    )
    group_index = 0

    for size in cfg["sizes"]:
        distinct = max(1, int(size) // int(cfg["distinct_ratio"]))
        seed = int(cfg["base_seed"]) + int(size)
        for scenario in cfg["scenarios"]:
            records = generate_logs(int(size), seed, scenario=scenario, distinct_ips=distinct)
            actual_distinct = actual_distinct_ip_count(records)
            query_seed = seed + 7
            success_keys, failed_keys = make_ip_query_set(
                records, success_count, failed_count, query_seed
            )
            hash_mode = (
                HASH_MODE_WEAK_LOW8 if scenario == "collision" else HASH_MODE_FNV1A64
            )

            for kind in cfg["table_kinds"]:
                for load in cfg["target_loads"]:
                    group_index += 1
                    if _should_stop(should_stop):
                        result.stopped = True
                        result.missing.append(
                            _group_key(size, scenario, kind, load)
                        )
                        continue
                    capacity = max(1, int(math.ceil(actual_distinct / float(load))))
                    label = "N=%d %s %s 装填=%.2f" % (size, scenario, kind, load)
                    _call_progress(
                        progress,
                        "散列表实验 %d/%d：%s" % (group_index, total_groups, label),
                    )

                    peak_bytes = 0
                    if cfg.get("measure_memory"):
                        peak_bytes = measure_index_peak_bytes(
                            records, kind, capacity, hash_mode
                        )

                    # 计数路径：只跑一次，用于 ASL/冲突统计，不计时。
                    counted_index = LogIndex(
                        kind=kind,
                        capacity=capacity,
                        auto_resize=False,
                        hash_mode=hash_mode,
                        enable_user_index=False,
                    )
                    counted_index.build(records)
                    for key in success_keys:
                        counted_index.ids_for_ip(key)
                    for key in failed_keys:
                        counted_index.ids_for_ip(key)
                    metrics = counted_index.ip_table.metrics

                    success_asl = (
                        metrics.successful_key_compares / success_count if success_count else 0.0
                    )
                    failed_asl = (
                        metrics.failed_key_compares / failed_count if failed_count else 0.0
                    )
                    success_probe_avg = (
                        metrics.successful_probes / success_count if success_count else 0.0
                    )
                    failed_probe_avg = (
                        metrics.failed_probes / failed_count if failed_count else 0.0
                    )
                    collision_inserts = metrics.collision_inserts
                    collision_key_compares = metrics.collision_key_compares
                    insert_probes = metrics.insert_probes
                    max_insert_probes = metrics.max_insert_probes

                    # 两条路径都应检索到相同条数，用总命中数检查计时路径。
                    expected_success_len = 0
                    for key in success_keys:
                        expected_success_len += len(counted_index.ids_for_ip_no_stats(key))
                    expected_failed_len = 0
                    for key in failed_keys:
                        expected_failed_len += len(counted_index.ids_for_ip_no_stats(key))

                    group_rows = []
                    last_index = None
                    for repeat in range(warmup + repeats):
                        index, build_ns = _time_build(records, kind, capacity, hash_mode)
                        success_ns = _time_queries(index, success_keys)
                        failed_ns = _time_queries(index, failed_keys)
                        last_index = index

                        row = {
                            "experiment": "hash",
                            "scenario": scenario,
                            "table_kind": kind,
                            "n_logs": int(size),
                            "distinct_keys": actual_distinct,
                            "target_load": float(load),
                            "capacity": capacity,
                            "actual_load": actual_distinct / capacity,
                            "hash_mode": hash_mode,
                            "timing_mode": "no_counters",
                            "metrics_mode": "counted",
                            "repeat": repeat,
                            "build_seconds": build_ns / 1e9,
                            "success_queries": success_count,
                            "failed_queries": failed_count,
                            "success_asl": success_asl,
                            "failed_asl": failed_asl,
                            "success_probe_avg": success_probe_avg,
                            "failed_probe_avg": failed_probe_avg,
                            "success_avg_us": success_ns / success_count / 1000.0,
                            "failed_avg_us": failed_ns / failed_count / 1000.0,
                            "collision_inserts": collision_inserts,
                            "collision_key_compares": collision_key_compares,
                            "insert_probes": insert_probes,
                            "max_insert_probes": max_insert_probes,
                            "index_peak_bytes": peak_bytes if repeat == 1 else 0,
                            "seed": seed,
                            "query_seed": query_seed,
                            "started_at": result.started_at,
                            "env": env,
                        }
                        result.rows.append(row)
                        if repeat >= 1:
                            group_rows.append(row)
                        if repeat_hook is not None:
                            repeat_hook(row)

                    timed_success_len = 0
                    for key in success_keys:
                        timed_success_len += len(last_index.ids_for_ip_no_stats(key))
                    timed_failed_len = 0
                    for key in failed_keys:
                        timed_failed_len += len(last_index.ids_for_ip_no_stats(key))
                    if timed_success_len != expected_success_len:
                        raise AssertionError(
                            "计时路径与计数路径的成功查询结果不一致：%s" % label
                        )
                    if timed_failed_len != expected_failed_len:
                        raise AssertionError(
                            "计时路径与计数路径的失败查询结果不一致：%s" % label
                        )

                    summary = _summarize_hash_group(group_rows)
                    result.summary.append(summary)
                    result.completed.append(_group_key(size, scenario, kind, load))

    return result.finish()


def _group_key(size, scenario, kind, load):
    return "N=%d|%s|%s|%.2f" % (size, scenario, kind, load)


def _summarize_hash_group(rows):
    """对一个组合的 repeats 次结果取中位数，并保留极值。"""
    first = rows[0]
    summary = {
        "experiment": "hash",
        "scenario": first["scenario"],
        "table_kind": first["table_kind"],
        "n_logs": first["n_logs"],
        "distinct_keys": first["distinct_keys"],
        "target_load": first["target_load"],
        "capacity": first["capacity"],
        "actual_load": first["actual_load"],
        "hash_mode": first["hash_mode"],
        "timing_mode": first.get("timing_mode", "no_counters"),
        "metrics_mode": first.get("metrics_mode", "counted"),
        "repeat": "median",
        "build_seconds": median([row["build_seconds"] for row in rows]),
        "success_queries": first["success_queries"],
        "failed_queries": first["failed_queries"],
        "success_asl": median([row["success_asl"] for row in rows]),
        "failed_asl": median([row["failed_asl"] for row in rows]),
        "success_probe_avg": median([row["success_probe_avg"] for row in rows]),
        "failed_probe_avg": median([row["failed_probe_avg"] for row in rows]),
        "success_avg_us": median([row["success_avg_us"] for row in rows]),
        "failed_avg_us": median([row["failed_avg_us"] for row in rows]),
        "collision_inserts": first["collision_inserts"],
        "collision_key_compares": first["collision_key_compares"],
        "insert_probes": first["insert_probes"],
        "max_insert_probes": first["max_insert_probes"],
        "index_peak_bytes": max(row["index_peak_bytes"] for row in rows),
        "seed": first["seed"],
        "query_seed": first["query_seed"],
        "started_at": first["started_at"],
        "env": first["env"],
        "build_seconds_min": min(row["build_seconds"] for row in rows),
        "build_seconds_max": max(row["build_seconds"] for row in rows),
        "success_avg_us_min": min(row["success_avg_us"] for row in rows),
        "success_avg_us_max": max(row["success_avg_us"] for row in rows),
        "failed_avg_us_min": min(row["failed_avg_us"] for row in rows),
        "failed_avg_us_max": max(row["failed_avg_us"] for row in rows),
        "repeats": len(rows),
    }
    return summary


HASH_SUMMARY_FIELDS = HASH_ROW_FIELDS + (
    "build_seconds_min",
    "build_seconds_max",
    "success_avg_us_min",
    "success_avg_us_max",
    "failed_avg_us_min",
    "failed_avg_us_max",
    "repeats",
)


# ---------------- 字符串匹配实验 ----------------

STRING_ROW_FIELDS = (
    "experiment",
    "text_kind",
    "text_length",
    "keyword_length",
    "case",
    "algorithm",
    "timing_mode",
    "repeat",
    "preprocess_us",
    "search_us",
    "total_us",
    "char_compares",
    "matches",
    "seed",
    "started_at",
    "env",
)

_ALPHABET_LOW = "abcdefghijklmnopqrstuvwxyz"
_ALPHABET_HIGH = "ab"


def make_text(length, kind, seed):
    """按重复程度生成文本。stress 用全 a 文本配合重复前缀关键词。"""
    rng = random.Random(seed)
    if kind == "stress":
        return "a" * length
    alphabet = _ALPHABET_HIGH if kind == "high_repeat" else _ALPHABET_LOW
    characters = []
    for _ in range(length):
        characters.append(alphabet[rng.randrange(len(alphabet))])
    return "".join(characters)


def make_keyword_for_case(text, keyword_length, case, kind, seed):
    """构造存在 / 不存在 / 重复前缀三类关键词，返回 (关键词, 文本)。

    present：把关键词直接写进文本的确定位置，保证一定存在；
    absent ：关键词含 '#'，当前字母表里没有，保证不存在；
    stress ：文本全 a，关键词为 a...ab，BF 会反复比较前缀。
    """
    rng = random.Random(seed)
    alphabet = _ALPHABET_HIGH if kind == "high_repeat" else _ALPHABET_LOW
    if case == "present":
        characters = []
        for _ in range(keyword_length):
            characters.append(alphabet[rng.randrange(len(alphabet))])
        keyword = "".join(characters)
        if len(text) < keyword_length:
            return keyword, text
        start = rng.randrange(0, len(text) - keyword_length + 1)
        text = text[:start] + keyword + text[start + keyword_length:]
        return keyword, text
    if case == "absent":
        return "#" * keyword_length, text
    if case == "stress":
        return "a" * max(1, keyword_length - 1) + "b", text
    raise ValueError("未知用例: %r" % (case,))


def run_string_experiments(config=None, progress=None, should_stop=None):
    cfg = dict(DEFAULT_STRING_CONFIG)
    if config:
        cfg.update(config)
    result = ExperimentResult("string", cfg)
    repeats = int(cfg["repeats"])
    warmup = int(cfg["warmup"])
    inner = int(cfg["inner_repeats"])
    env = environment_summary()

    groups = []
    for text_length in cfg["text_lengths"]:
        for keyword_length in cfg["keyword_lengths"]:
            for kind in cfg["text_kinds"]:
                cases = list(cfg["cases"])
                if kind == "stress" and "stress" not in cases:
                    cases = cases + ["stress"]
                for case in cases:
                    groups.append((int(text_length), int(keyword_length), kind, case))

    for position, (text_length, keyword_length, kind, case) in enumerate(groups, start=1):
        if _should_stop(should_stop):
            result.stopped = True
            result.missing.append("text=%d|kw=%d|%s|%s" % (text_length, keyword_length, kind, case))
            continue
        seed = int(cfg.get("base_seed", BASE_SEED)) + text_length * 31 + keyword_length * 7
        text = make_text(text_length, kind, seed)
        keyword, text = make_keyword_for_case(text, keyword_length, case, kind, seed + 1)
        _call_progress(
            progress,
            "字符串实验 %d/%d：文本 %d，关键词 %d，%s/%s"
            % (position, len(groups), text_length, keyword_length, kind, case),
        )

        # 计数路径：只跑一次，用于字符比较次数与正确性核对，不计时。
        bf_counted_positions, bf_compares_counted = bf_search(text, keyword)
        counted_matcher = KMPMatcher(keyword)
        kmp_counted_positions, kmp_compares_counted = counted_matcher.search(text)
        if bf_counted_positions != kmp_counted_positions:
            raise AssertionError("BF 与 KMP 结果不一致，停止实验")
        matches_counted = len(bf_counted_positions)

        for repeat in range(warmup + repeats):
            rounds = inner if text_length <= 1024 else max(1, inner // 4)

            # BF 计时路径：关闭比较计数
            started = time.perf_counter_ns()
            bf_positions = []
            for _ in range(rounds):
                bf_positions, _compares = bf_search(text, keyword, count_compares=False)
            bf_search_ns = time.perf_counter_ns() - started
            if bf_positions != bf_counted_positions:
                raise AssertionError("BF 计时路径与计数路径结果不一致")
            bf_row = {
                "experiment": "string",
                "text_kind": kind,
                "text_length": text_length,
                "keyword_length": keyword_length,
                "case": case,
                "algorithm": "BF",
                "timing_mode": "no_counters",
                "repeat": repeat,
                "preprocess_us": 0.0,
                "search_us": bf_search_ns / rounds / 1000.0,
                "total_us": bf_search_ns / rounds / 1000.0,
                "char_compares": bf_compares_counted,
                "matches": matches_counted,
                "seed": seed,
                "started_at": result.started_at,
                "env": env,
            }

            # KMP：预处理和搜索都关闭计数后计时
            started = time.perf_counter_ns()
            matcher = KMPMatcher(keyword, count_compares=False)
            preprocess_ns = time.perf_counter_ns() - started
            started = time.perf_counter_ns()
            kmp_positions = []
            for _ in range(rounds):
                kmp_positions, _compares = matcher.search(text, count_compares=False)
            kmp_search_ns = time.perf_counter_ns() - started
            if kmp_positions != kmp_counted_positions:
                raise AssertionError("KMP 计时路径与计数路径结果不一致")
            kmp_row = {
                "experiment": "string",
                "text_kind": kind,
                "text_length": text_length,
                "keyword_length": keyword_length,
                "case": case,
                "algorithm": "KMP",
                "timing_mode": "no_counters",
                "repeat": repeat,
                "preprocess_us": preprocess_ns / 1000.0,
                "search_us": kmp_search_ns / rounds / 1000.0,
                "total_us": (preprocess_ns + kmp_search_ns / rounds) / 1000.0,
                "char_compares": kmp_compares_counted,
                "matches": matches_counted,
                "seed": seed,
                "started_at": result.started_at,
                "env": env,
            }

            for row in (bf_row, kmp_row):
                result.rows.append(row)
        if position % 5 == 0:
            _call_progress(progress, "字符串实验已完成 %d/%d 组" % (position, len(groups)))

    result.summary = _summarize_string(result.rows)
    for key in ("text=%d|kw=%d|%s|%s" % (g[0], g[1], g[2], g[3]) for g in groups):
        result.completed.append(key)
    return result.finish()


def _summarize_string(rows):
    grouped = []
    for row in rows:
        if row["repeat"] < 1:
            continue
        key = (row["text_length"], row["text_kind"], row["keyword_length"], row["case"], row["algorithm"])
        grouped.append((key, row))

    buckets = []
    seen = []
    for key, row in grouped:
        if key not in seen:
            seen.append(key)
            buckets.append((key, [row]))
        else:
            for item_key, bucket in buckets:
                if item_key == key:
                    bucket.append(row)
                    break

    summary = []
    for key, bucket in buckets:
        text_length, text_kind, keyword_length, case, algorithm = key
        summary.append(
            {
                "text_length": text_length,
                "text_kind": text_kind,
                "keyword_length": keyword_length,
                "case": case,
                "algorithm": algorithm,
                "timing_mode": bucket[0].get("timing_mode", "no_counters"),
                "preprocess_us": median([row["preprocess_us"] for row in bucket]),
                "search_us": median([row["search_us"] for row in bucket]),
                "total_us": median([row["total_us"] for row in bucket]),
                "char_compares": median([row["char_compares"] for row in bucket]),
                "matches": bucket[0]["matches"],
                "repeats": len(bucket),
                "search_us_min": min(row["search_us"] for row in bucket),
                "search_us_max": max(row["search_us"] for row in bucket),
            }
        )
    return merge_sort(
        summary,
        lambda a, b: _num_compare(
            (a["text_length"], a["text_kind"], a["keyword_length"], a["case"], a["algorithm"]),
            (b["text_length"], b["text_kind"], b["keyword_length"], b["case"], b["algorithm"]),
        ),
    )


# ---------------- 多关键词（AC）实验 ----------------

AC_ROW_FIELDS = (
    "experiment",
    "pattern_count",
    "text_length",
    "timing_mode",
    "repeat",
    "ac_build_us",
    "ac_match_us",
    "ac_total_us",
    "ac_chars",
    "ac_cache_hits",
    "kmp_preprocess_us",
    "kmp_match_us",
    "kmp_total_us",
    "kmp_char_compares",
    "matches",
    "correct",
    "seed",
    "started_at",
    "env",
)


def _make_patterns(count, length, seed):
    rng = random.Random(seed)
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    patterns = []
    while len(patterns) < count:
        characters = []
        for _ in range(length):
            characters.append(alphabet[rng.randrange(len(alphabet))])
        candidate = "".join(characters)
        if candidate not in patterns:
            patterns.append(candidate)
    return patterns


def run_ac_experiments(config=None, progress=None, should_stop=None):
    """对比 AC 一次扫描与逐关键词 KMP。

    先核对两边匹配结果一致（正确性优先），再比较耗时。
    """
    cfg = dict(DEFAULT_AC_CONFIG)
    if config:
        cfg.update(config)
    result = ExperimentResult("ac", cfg)
    repeats = int(cfg["repeats"])
    warmup = int(cfg["warmup"])
    env = environment_summary()

    text_length = int(cfg["text_length"])
    seed = int(cfg.get("base_seed", BASE_SEED)) + 101
    text = make_text(text_length, "low_repeat", seed)

    for position, pattern_count in enumerate(cfg["pattern_counts"], start=1):
        if _should_stop(should_stop):
            result.stopped = True
            result.missing.append("patterns=%d" % pattern_count)
            continue
        _call_progress(
            progress,
            "多关键词实验 %d/%d：%d 个模式，文本 %d 字符"
            % (position, len(cfg["pattern_counts"]), pattern_count, text_length),
        )
        patterns = _make_patterns(int(pattern_count), int(cfg["pattern_length"]), seed + pattern_count)
        # 把前 3 个模式写进文本，保证确实有命中
        working_text = text
        for index in range(min(3, len(patterns))):
            start = (index + 1) * 97 % max(1, text_length - len(patterns[index]))
            working_text = (
                working_text[:start]
                + patterns[index]
                + working_text[start + len(patterns[index]):]
            )

        # 计数路径：只跑一次，用于字符比较/统计与正确性核对，不计时。
        counted_automaton = ACAutomaton(track_stats=True)
        counted_automaton.add_patterns(patterns)
        counted_automaton.build()
        counted_ac_matches = counted_automaton.match(working_text)
        counted_ac_sorted = merge_sort(counted_ac_matches, lambda a, b: _num_compare(a, b))
        counted_matchers = [KMPMatcher(pattern) for pattern in counted_automaton.patterns]
        counted_kmp_matches, kmp_compares = kmp_search_all_pairs(
            working_text, counted_automaton.patterns, counted_matchers
        )
        counted_kmp_sorted = merge_sort(counted_kmp_matches, lambda a, b: _num_compare(a, b))
        if counted_ac_sorted != counted_kmp_sorted:
            raise AssertionError("计数路径下 AC 与逐关键词 KMP 结果不一致")

        for repeat in range(warmup + repeats):
            started = time.perf_counter_ns()
            automaton = ACAutomaton(track_stats=False)
            automaton.add_patterns(patterns)
            automaton.build()
            ac_build_ns = time.perf_counter_ns() - started

            started = time.perf_counter_ns()
            ac_matches = automaton.match(working_text, collect_stats=False)
            ac_match_ns = time.perf_counter_ns() - started
            ac_matches_sorted = merge_sort(
                ac_matches, lambda a, b: _num_compare(a, b)
            )

            started = time.perf_counter_ns()
            matchers = [KMPMatcher(pattern, count_compares=False) for pattern in automaton.patterns]
            kmp_preprocess_ns = time.perf_counter_ns() - started

            started = time.perf_counter_ns()
            kmp_matches = []
            for pattern_id, matcher in enumerate(matchers):
                positions, _compares = matcher.search(working_text, count_compares=False)
                for start in positions:
                    kmp_matches.append((pattern_id, start))
            kmp_match_ns = time.perf_counter_ns() - started
            kmp_matches_sorted = merge_sort(kmp_matches, lambda a, b: _num_compare(a, b))

            correct = ac_matches_sorted == kmp_matches_sorted
            if not correct or ac_matches_sorted != counted_ac_sorted:
                raise AssertionError("AC 计时路径与计数路径结果不一致")

            row = {
                "experiment": "ac",
                "pattern_count": int(pattern_count),
                "text_length": text_length,
                "timing_mode": "no_counters",
                "repeat": repeat,
                "ac_build_us": ac_build_ns / 1000.0,
                "ac_match_us": ac_match_ns / 1000.0,
                "ac_total_us": (ac_build_ns + ac_match_ns) / 1000.0,
                "ac_chars": counted_automaton.stats["chars"],
                "ac_cache_hits": counted_automaton.stats["cache_hits"],
                "kmp_preprocess_us": kmp_preprocess_ns / 1000.0,
                "kmp_match_us": kmp_match_ns / 1000.0,
                "kmp_total_us": (kmp_preprocess_ns + kmp_match_ns) / 1000.0,
                "kmp_char_compares": kmp_compares,
                "matches": len(ac_matches_sorted),
                "correct": int(correct),
                "seed": seed,
                "started_at": result.started_at,
                "env": env,
            }
            result.rows.append(row)

        result.completed.append("patterns=%d" % pattern_count)

    result.summary = _summarize_ac(result.rows)
    return result.finish()


def _summarize_ac(rows):
    summary = []
    seen = []
    buckets = []
    for row in rows:
        if row["repeat"] < 1:
            continue
        count = row["pattern_count"]
        if count not in seen:
            seen.append(count)
            buckets.append((count, [row]))
        else:
            for key, bucket in buckets:
                if key == count:
                    bucket.append(row)
                    break
    for count, bucket in buckets:
        summary.append(
            {
                "pattern_count": count,
                "text_length": bucket[0]["text_length"],
                "timing_mode": bucket[0].get("timing_mode", "no_counters"),
                "ac_build_us": median([row["ac_build_us"] for row in bucket]),
                "ac_match_us": median([row["ac_match_us"] for row in bucket]),
                "ac_total_us": median([row["ac_total_us"] for row in bucket]),
                "kmp_preprocess_us": median([row["kmp_preprocess_us"] for row in bucket]),
                "kmp_match_us": median([row["kmp_match_us"] for row in bucket]),
                "kmp_total_us": median([row["kmp_total_us"] for row in bucket]),
                "kmp_char_compares": median([row["kmp_char_compares"] for row in bucket]),
                "ac_chars": bucket[0]["ac_chars"],
                "matches": bucket[0]["matches"],
                "correct": all(row["correct"] == 1 for row in bucket),
                "repeats": len(bucket),
            }
        )
    return merge_sort(summary, lambda a, b: _num_compare(a["pattern_count"], b["pattern_count"]))


# ---------------- 模拟日志端到端检索 ----------------

LOG_SEARCH_FIELDS = (
    "experiment",
    "n_logs",
    "pattern_count",
    "approach",
    "timing_mode",
    "repeat",
    "build_us",
    "match_us",
    "total_us",
    "matched_logs",
    "matches",
    "char_compares",
    "correct",
    "seed",
    "started_at",
    "env",
)


def run_log_search_experiments(config=None, progress=None, should_stop=None):
    """在生成的日志文本上做 20 个关键词的端到端检索，AC 与逐关键词 KMP 对比。"""
    cfg = dict(DEFAULT_AC_CONFIG)
    if config:
        cfg.update(config)
    result = ExperimentResult("log_search", cfg)
    repeats = int(cfg["repeats"])
    warmup = int(cfg["warmup"])
    env = environment_summary()

    log_count = int(cfg["log_count"])
    keywords = LOG_KEYWORDS[: int(cfg["log_pattern_count"])]
    records = generate_logs(
        log_count,
        int(cfg.get("base_seed", BASE_SEED)) + 3,
        scenario="hotspot",
        distinct_ips=max(1, log_count // 10),
    )
    messages = [record.message for record in records]

    if _should_stop(should_stop):
        result.stopped = True
        result.missing.append("logs=%d" % log_count)
        return result.finish()

    _call_progress(progress, "端到端检索：%d 条日志，%d 个关键词" % (log_count, len(keywords)))

    # 计数路径：只跑一次，用于比较次数与正确性核对，不计时。
    counted_automaton = ACAutomaton(track_stats=False)
    counted_automaton.add_patterns(keywords)
    counted_automaton.build()
    counted_ac_matches = counted_automaton.match_texts(
        list(enumerate(messages)), collect_stats=False
    )
    counted_ac_sorted = merge_sort(counted_ac_matches, lambda a, b: _num_compare(a, b))
    counted_matchers = [KMPMatcher(keyword) for keyword in counted_automaton.patterns]
    counted_kmp_matches = []
    kmp_compares = 0
    for log_index in range(len(messages)):
        text = messages[log_index]
        for pattern_id in range(len(counted_matchers)):
            positions, compares = counted_matchers[pattern_id].search(text)
            kmp_compares += compares
            for start in positions:
                counted_kmp_matches.append((pattern_id, start, log_index))
    counted_kmp_sorted = merge_sort(counted_kmp_matches, lambda a, b: _num_compare(a, b))
    if counted_ac_sorted != counted_kmp_sorted:
        raise AssertionError("计数路径下端到端 AC 与 KMP 结果不一致")
    expected_matched_logs = len(_distinct_log_ids(counted_kmp_matches, 2))

    for repeat in range(warmup + repeats):
        started = time.perf_counter_ns()
        automaton = ACAutomaton(track_stats=False)
        automaton.add_patterns(keywords)
        automaton.build()
        ac_build_ns = time.perf_counter_ns() - started

        started = time.perf_counter_ns()
        ac_matches = automaton.match_texts(list(enumerate(messages)), collect_stats=False)
        ac_match_ns = time.perf_counter_ns() - started
        ac_sorted = merge_sort(ac_matches, lambda a, b: _num_compare(a, b))
        if ac_sorted != counted_ac_sorted:
            raise AssertionError("AC 计时路径与计数路径结果不一致")

        started = time.perf_counter_ns()
        matchers = [KMPMatcher(keyword, count_compares=False) for keyword in automaton.patterns]
        kmp_build_ns = time.perf_counter_ns() - started

        started = time.perf_counter_ns()
        kmp_matches = []
        for log_index in range(len(messages)):
            text = messages[log_index]
            for pattern_id in range(len(matchers)):
                positions, _compares = matchers[pattern_id].search(
                    text, count_compares=False
                )
                for start in positions:
                    kmp_matches.append((pattern_id, start, log_index))
        kmp_match_ns = time.perf_counter_ns() - started
        kmp_sorted = merge_sort(kmp_matches, lambda a, b: _num_compare(a, b))
        correct = ac_sorted == kmp_sorted
        if not correct:
            raise AssertionError("端到端检索中 AC 与 KMP 结果不一致")

        for approach, build_ns, match_ns, matches, matched_logs, compares in (
            ("AC", ac_build_ns, ac_match_ns, ac_matches, expected_matched_logs, 0),
            (
                "KMP",
                kmp_build_ns,
                kmp_match_ns,
                kmp_matches,
                expected_matched_logs,
                kmp_compares,
            ),
        ):
            result.rows.append(
                {
                    "experiment": "log_search",
                    "n_logs": log_count,
                    "pattern_count": len(keywords),
                    "approach": approach,
                    "timing_mode": "no_counters",
                    "repeat": repeat,
                    "build_us": build_ns / 1000.0,
                    "match_us": match_ns / 1000.0,
                    "total_us": (build_ns + match_ns) / 1000.0,
                    "matched_logs": matched_logs,
                    "matches": len(matches),
                    "char_compares": compares,
                    "correct": int(correct),
                    "seed": int(cfg.get("base_seed", BASE_SEED)) + 3,
                    "started_at": result.started_at,
                    "env": env,
                }
            )
        assert correct, "端到端检索中 AC 与 KMP 结果不一致"

    result.completed.append("logs=%d|patterns=%d" % (log_count, len(keywords)))
    result.summary = _summarize_log_search(result.rows)
    return result.finish()


def _distinct_log_ids(matches, position):
    """统计匹配结果里出现过多少个不同的日志编号（用自行实现的散列表，不用 set）。"""
    from .hashtable import ChainedHashTable

    table = ChainedHashTable(capacity=64, auto_resize=True)
    for item in matches:
        table.put(str(item[position]), True)
    return table.keys()


def _summarize_log_search(rows):
    summary = []
    for approach in ("AC", "KMP"):
        values = [
            row
            for row in rows
            if row["repeat"] >= 1 and row["approach"] == approach
        ]
        if not values:
            continue
        summary.append(
            {
                "approach": approach,
                "n_logs": values[0]["n_logs"],
                "timing_mode": values[0].get("timing_mode", "no_counters"),
                "pattern_count": values[0]["pattern_count"],
                "build_us": median([row["build_us"] for row in values]),
                "match_us": median([row["match_us"] for row in values]),
                "total_us": median([row["total_us"] for row in values]),
                "matched_logs": values[0]["matched_logs"],
                "matches": values[0]["matches"],
                "char_compares": median([row["char_compares"] for row in values]),
                "repeats": len(values),
            }
        )
    return summary


# ---------------- 动态扩容演示 ----------------

RESIZE_FIELDS = (
    "step",
    "keys",
    "capacity",
    "load_factor",
    "resizes",
    "rehash_moves",
    "avg_success_asl",
    "max_insert_probes",
)


def run_resize_demo(config=None, progress=None):
    """从小容量开始插入，记录每次扩容，并核对扩容前后的查询与删除。

    返回 (result, verification)。verification 里保存核对结论。
    """
    from .hashtable import LinearProbingHashTable

    cfg = {"insert_keys": 300, "start_capacity": 8, "max_load_factor": 0.75}
    if config:
        cfg.update(config)

    result = ExperimentResult("resize", cfg)
    table = LinearProbingHashTable(
        capacity=int(cfg["start_capacity"]),
        auto_resize=True,
        max_load_factor=float(cfg["max_load_factor"]),
        min_capacity=int(cfg["start_capacity"]),
    )
    keys = []
    for index in range(int(cfg["insert_keys"])):
        key = "10.%d.%d.%d" % (index // 256, index % 256, (index * 7) % 256)
        keys.append(key)
        table.put(key, index)
        if index % 10 == 0 or index == int(cfg["insert_keys"]) - 1:
            # 只在统计 ASL 时读取计数器的差值，不调用 reset_metrics，
            # 否则会把扩容次数、插入探查长度等累计指标一起清掉。
            compares_before = table.metrics.successful_key_compares
            queries_before = table.metrics.successful_queries
            for existing in keys:
                table.find(existing)
            compares_delta = table.metrics.successful_key_compares - compares_before
            queries_delta = table.metrics.successful_queries - queries_before
            asl = compares_delta / queries_delta if queries_delta else 0.0
            result.rows.append(
                {
                    "step": index + 1,
                    "keys": len(keys),
                    "capacity": table.capacity,
                    "load_factor": table.load_factor(),
                    "resizes": table.metrics.resizes,
                    "rehash_moves": table.metrics.rehash_moves,
                    "avg_success_asl": asl,
                    "max_insert_probes": table.metrics.max_insert_probes,
                }
            )
        if progress is not None and index % 50 == 0:
            progress("扩容演示：已插入 %d/%d" % (index + 1, cfg["insert_keys"]))

    before = all(table.find(key)[0] for key in keys)
    half = len(keys) // 2
    removed = 0
    for key in keys[:half]:
        if table.remove(key):
            removed += 1
    after_remove = all(not table.find(key)[0] for key in keys[:half])
    after_keep = all(table.find(key)[0] for key in keys[half:])
    reinsert = True
    for key in keys[:half]:
        if not table.put(key, -1):
            reinsert = False
    after_reinsert = all(table.find(key)[0] for key in keys)

    verification = {
        "query_before_resize_ok": before,
        "removed_count": removed,
        "deleted_absent_ok": after_remove,
        "remaining_present_ok": after_keep,
        "reinsert_ok": reinsert,
        "all_present_after_reinsert": after_reinsert,
        "resize_count": table.metrics.resizes,
        "cleanup_rebuilds": table.metrics.cleanup_rebuilds,
        "final_capacity": table.capacity,
        "final_keys": len(table),
    }
    return result.finish(), verification


# ---------------- CSV 写出 ----------------

def write_csv(path, rows, fields):
    """按给定字段顺序写 CSV；行是 dict。"""
    import csv

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        for row in rows:
            writer.writerow([row.get(field, "") for field in fields])
    return len(rows)


READ_TEXT_FIELDS = (
    "scenario",
    "table_kind",
    "hash_mode",
    "algorithm",
    "text_kind",
    "case",
    "repeat",
    "approach",
    "env",
    "started_at",
    "experiment",
)


def read_rows_csv(path):
    """读取实验 CSV，数字列自动转 float，文本列保持字符串。"""
    import csv

    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            row = {}
            for key, value in raw.items():
                if key is None:
                    continue
                if key in READ_TEXT_FIELDS:
                    row[key] = value
                else:
                    try:
                        row[key] = float(value)
                    except (TypeError, ValueError):
                        row[key] = value
            rows.append(row)
    return rows


def write_config(path, config):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)
    return path
