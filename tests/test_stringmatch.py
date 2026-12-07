"""BF / KMP 测试：显式预期结果、重叠匹配、中文、随机对照。"""

import random

import pytest

from core.stringmatch import (
    EmptyPatternError,
    KMPMatcher,
    bf_search,
    build_prefix_table,
    kmp_search,
    kmp_search_all_pairs,
)


def reference_positions(text, pattern):
    """独立参考实现：直接两层循环，不用任何字符串查找函数。"""
    positions = []
    if pattern == "":
        return positions
    for start in range(0, len(text) - len(pattern) + 1):
        matched = True
        for offset in range(len(pattern)):
            if text[start + offset] != pattern[offset]:
                matched = False
                break
        if matched:
            positions.append(start)
    return positions


# ---------------- 边界 ----------------

def test_empty_pattern_rejected():
    with pytest.raises(EmptyPatternError):
        bf_search("abc", "")
    with pytest.raises(EmptyPatternError):
        kmp_search("abc", "")
    with pytest.raises(EmptyPatternError):
        build_prefix_table("")


def test_empty_text():
    assert bf_search("", "a") == ([], 0)
    assert kmp_search("", "a") == ([], 0)


def test_pattern_longer_than_text():
    assert bf_search("ab", "abc")[0] == []
    assert kmp_search("ab", "abc")[0] == []


def test_single_character():
    assert bf_search("a", "a") == ([0], 1)
    assert bf_search("aaa", "a")[0] == [0, 1, 2]
    assert kmp_search("aaa", "a")[0] == [0, 1, 2]


def test_first_and_last_positions():
    text = "xxneedleyy"
    assert bf_search(text, "needle")[0] == [2]
    assert kmp_search(text, "needle")[0] == [2]
    assert bf_search("needlexx", "needle")[0] == [0]
    assert kmp_search("xxneedle", "needle")[0] == [2]


def test_not_found():
    assert bf_search("abcdef", "gh")[0] == []
    assert kmp_search("abcdef", "gh")[0] == []


def test_overlapping_matches_required():
    """题目明确要求 aaaa 与 aa 的起点是 0、1、2。"""
    assert bf_search("aaaa", "aa")[0] == [0, 1, 2]
    assert kmp_search("aaaa", "aa")[0] == [0, 1, 2]
    assert bf_search("abababa", "aba")[0] == [0, 2, 4]
    assert kmp_search("abababa", "aba")[0] == [0, 2, 4]


def test_chinese_and_mixed_text():
    text = "用户admin登录失败，用户guest登录成功"
    assert bf_search(text, "登录")[0] == [7, 19]
    assert kmp_search(text, "登录")[0] == [7, 19]
    assert bf_search(text, "admin")[0] == [2]
    assert kmp_search(text, "admin")[0] == [2]
    assert bf_search("中文English混合", "English")[0] == [2]
    assert kmp_search("中文English混合", "English")[0] == [2]


def test_repeated_prefix_stress():
    """BF 最容易反复比较的重复前缀情形，两者结果必须一致。"""
    text = "a" * 40 + "b"
    pattern = "a" * 20 + "b"
    bf_positions, bf_compares = bf_search(text, pattern)
    kmp_positions, kmp_compares = kmp_search(text, pattern)
    assert bf_positions == [20]
    assert kmp_positions == [20]
    # 这一组 BF 的回退比较明显更多
    assert bf_compares > kmp_compares


# ---------------- 前缀表 ----------------

@pytest.mark.parametrize(
    "pattern,expected",
    [
        ("ababaca", [0, 0, 1, 2, 3, 0, 1]),
        ("aaaa", [0, 1, 2, 3]),
        ("abcde", [0, 0, 0, 0, 0]),
        ("a", [0]),
        ("ababab", [0, 0, 1, 2, 3, 4]),
        ("中国中国", [0, 0, 1, 2]),
    ],
)
def test_prefix_table(pattern, expected):
    table, compares = build_prefix_table(pattern)
    assert table == expected
    assert compares >= 0


def test_kmp_matcher_reuses_table():
    matcher = KMPMatcher("abab")
    assert matcher.preprocess_compares > 0
    positions_a, _ = matcher.search("abababab")
    positions_b, _ = matcher.search("abab")
    assert positions_a == [0, 2, 4]
    assert positions_b == [0]


# ---------------- 随机对照 ----------------

def test_random_equivalence_with_reference():
    rng = random.Random(20261207)
    alphabet = "ab中"
    for _ in range(300):
        text_length = rng.randrange(0, 30)
        text = "".join(alphabet[rng.randrange(len(alphabet))] for _ in range(text_length))
        pattern_length = rng.randrange(1, 6)
        pattern = "".join(alphabet[rng.randrange(len(alphabet))] for _ in range(pattern_length))
        expected = reference_positions(text, pattern)
        bf_positions, _ = bf_search(text, pattern)
        kmp_positions, _ = kmp_search(text, pattern)
        assert bf_positions == expected, (text, pattern)
        assert kmp_positions == expected, (text, pattern)


def test_compare_counts_are_positive_and_kmp_saves_on_repetitive_text():
    text = "ab" * 200 + "x"
    pattern = "ab" * 20 + "x"
    _, bf_compares = bf_search(text, pattern)
    _, kmp_compares = kmp_search(text, pattern)
    assert bf_compares > 0 and kmp_compares > 0
    assert kmp_compares < bf_compares


def test_both_scan_all_keywords_independently():
    text = "登录失败 union select 登录失败"
    keywords = ["登录失败", "union select"]
    matches, _ = kmp_search_all_pairs(text, keywords)
    assert (0, 0) in [(index, start) for index, start in matches]
    assert (0, 18) in [(index, start) for index, start in matches]
    assert (1, 5) in [(index, start) for index, start in matches]
