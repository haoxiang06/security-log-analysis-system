# -*- coding: utf-8 -*-
"""实验次数必须由原始 CSV 的 repeat 列推导，不能把预热/正式/算法条件混为一谈。"""

from pathlib import Path

from core.experiments import (
    count_repeats,
    hash_scale_facts,
    read_rows_csv,
    string_experiment_facts,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HASH_DIR = PROJECT_ROOT / "results" / "hash"
STRING_DIR = PROJECT_ROOT / "results" / "string"


def test_hash_raw_counts_match_formula():
    rows = read_rows_csv(HASH_DIR / "hash_raw.csv")
    counts = count_repeats(rows)
    assert counts == {"total": 288, "warmup": 72, "formal": 216}
    groups = len(read_rows_csv(HASH_DIR / "hash_summary.csv"))
    assert counts["warmup"] == groups  # 每组恰好 1 次预热


def test_string_counts_separate_inputs_and_algorithm_conditions():
    raw = read_rows_csv(STRING_DIR / "string_raw.csv")
    summary = read_rows_csv(STRING_DIR / "string_summary.csv")
    facts = string_experiment_facts(raw, summary)
    assert facts["total"] == 504
    assert facts["warmup"] == 126
    assert facts["formal"] == 378
    assert facts["input_combos"] == 63
    assert facts["algorithms"] == 2
    assert facts["algorithm_conditions"] == 126
    # 63 个输入条件 × 2 种算法；不是“63 组、378 次正式运行”混用
    assert facts["input_combos"] * facts["algorithms"] == facts["algorithm_conditions"]


def test_ac_and_log_search_counts():
    ac = count_repeats(read_rows_csv(STRING_DIR / "ac_raw.csv"))
    log = count_repeats(read_rows_csv(STRING_DIR / "log_search_raw.csv"))
    assert ac == {"total": 12, "warmup": 3, "formal": 9}
    assert log == {"total": 8, "warmup": 2, "formal": 6}


def test_scale_facts_are_logs_and_distinct_ips_not_same_number():
    summary = read_rows_csv(HASH_DIR / "hash_summary.csv")
    facts = hash_scale_facts(summary)
    assert facts["max_logs"] == 100000
    assert facts["max_distinct"] == 10000
    assert facts["max_logs"] != facts["max_distinct"]
    assert max(facts["capacities"]) > facts["max_distinct"]  # 容量不是“不同 IP 数”


def test_synthetic_counts_helper():
    rows = [
        {"repeat": "0", "text_kind": "low", "text_length": "128",
         "keyword_length": "2", "case": "present", "algorithm": "BF"},
        {"repeat": "1", "text_kind": "low", "text_length": "128",
         "keyword_length": "2", "case": "present", "algorithm": "BF"},
        {"repeat": "0", "text_kind": "low", "text_length": "128",
         "keyword_length": "2", "case": "present", "algorithm": "KMP"},
    ]
    counts = count_repeats(rows)
    assert counts == {"total": 3, "warmup": 2, "formal": 1}
