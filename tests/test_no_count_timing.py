# -*- coding: utf-8 -*-
"""计时路径（关闭计数）与计数路径必须给出完全相同的算法结果。"""

import random

from core.ac import ACAutomaton
from core.dataset import generate_logs
from core.experiments import run_hash_experiments
from core.hashtable import ChainedHashTable, LinearProbingHashTable
from core.logindex import LogIndex
from core.stringmatch import KMPMatcher, bf_search, kmp_search


def _exercise(table_factory):
    """对两种表分别执行同一组操作，比较计数路径与无计数路径的结果。"""
    counted = table_factory()
    timed = table_factory()
    rng = random.Random(20261209)
    keys = ["key-%03d" % index for index in range(60)]
    for step in range(300):
        key = keys[rng.randrange(len(keys))]
        value = step
        same_new = counted.put(key, value) == timed.put_no_stats(key, value)
        assert same_new
        found_a, value_a = counted.find(key)
        found_b, value_b = timed.find_no_stats(key)
        assert (found_a, value_a) == (found_b, value_b)
    missing = "not-exist-key"
    assert counted.find(missing) == timed.find_no_stats(missing)
    # 无计数表只有 put_no_stats/find_no_stats 不写统计；这里只要求内容一致
    assert counted.keys() == timed.keys()


def test_linear_probing_no_stats_matches_counted():
    _exercise(lambda: LinearProbingHashTable(capacity=128, auto_resize=False))


def test_chained_no_stats_matches_counted():
    _exercise(lambda: ChainedHashTable(capacity=64, auto_resize=False))


def test_log_index_build_without_metrics_keeps_same_buckets():
    records = generate_logs(400, 20261209, distinct_ips=40)
    counted = LogIndex(kind="linear", capacity=128, auto_resize=False)
    counted.build(records)
    timed = LogIndex(kind="linear", capacity=128, auto_resize=False)
    timed.build(records, count_metrics=False)

    for record in records:
        assert timed.ids_for_ip_no_stats(record.ip) == counted.ids_for_ip(record.ip)

    # 无计数构建不应写入任何插入/冲突统计
    assert timed.ip_table.metrics.new_key_inserts == 0
    assert timed.ip_table.metrics.collision_inserts == 0
    assert timed.ip_table.metrics.successful_queries == 0


def test_bf_and_kmp_no_count_paths_return_same_positions():
    rng = random.Random(20261209)
    alphabet = "ab中"
    for _ in range(60):
        text = "".join(alphabet[rng.randrange(len(alphabet))] for _ in range(rng.randrange(0, 30)))
        pattern = "".join(alphabet[rng.randrange(len(alphabet))] for _ in range(rng.randrange(1, 5)))
        positions_a, compares_a = bf_search(text, pattern)
        positions_b, compares_b = bf_search(text, pattern, count_compares=False)
        assert positions_a == positions_b
        assert compares_a >= 0 and compares_b == 0

        positions_c, compares_c = kmp_search(text, pattern)
        positions_d, compares_d = kmp_search(text, pattern, count_compares=False)
        assert positions_c == positions_d
        assert compares_c >= 0 and compares_d == 0

        matcher = KMPMatcher(pattern, count_compares=False)
        assert matcher.preprocess_compares == 0
        positions_e, compares_e = matcher.search(text, count_compares=False)
        assert positions_e == positions_c
        assert compares_e == 0


def test_ac_collect_stats_false_keeps_results_and_zero_stats():
    automaton = ACAutomaton(track_stats=True)
    automaton.add_patterns(["ab", "bc", "中国"])
    automaton.build()
    baseline = automaton.match("abc 中国", collect_stats=True)
    before = dict(automaton.stats)
    quiet = automaton.match("abc 中国", collect_stats=False)
    assert quiet == baseline
    assert automaton.stats == before  # collect_stats=False 不改变统计


def test_hash_experiment_uses_no_counter_timing_and_reports_metrics():
    config = {
        "sizes": [1000],
        "scenarios": ["uniform"],
        "table_kinds": ["linear", "chained"],
        "target_loads": [0.5],
        "success_queries": 20,
        "failed_queries": 20,
        "repeats": 1,
        "warmup": 1,
        "measure_memory": False,
        "base_seed": 20261209,
    }
    result = run_hash_experiments(config)
    assert len(result.summary) == 2
    for row in result.summary:
        assert row["timing_mode"] == "no_counters"
        assert row["metrics_mode"] == "counted"
        assert row["success_asl"] >= 1.0
        assert row["success_avg_us"] > 0
