"""AC 自动机测试：去重、前后缀、失配传播、中文、与逐关键词 KMP 对照。"""

import random

import pytest

from core.ac import ACAutomaton, compare_ac_with_kmp
from core.stringmatch import bf_search
from core.sorting import match_pair_compare, merge_sort


def normalise_expected(text, keywords):
    """独立参考：对每个关键词用朴素扫描求所有起点。"""
    pairs = []
    for index in range(len(keywords)):
        positions, _ = bf_search(text, keywords[index])
        for start in positions:
            pairs.append((index, start))
    return merge_sort(pairs, match_pair_compare)


def test_duplicate_patterns_are_removed():
    automaton = ACAutomaton()
    kept, duplicates = automaton.add_patterns(["ab", "bc", "ab", "ab"])
    automaton.build()
    assert kept == ["ab", "bc"]
    assert duplicates == 2
    assert automaton.patterns == ["ab", "bc"]


def test_empty_pattern_rejected():
    automaton = ACAutomaton()
    with pytest.raises(ValueError):
        automaton.add_pattern("")


def test_single_pattern_basic():
    automaton = ACAutomaton()
    automaton.add_patterns(["登录"])
    automaton.build()
    assert automaton.match("用户登录失败，再次登录") == [(0, 2), (0, 9)]


def test_prefix_suffix_relationships():
    """一个模式是另一个模式的前缀/后缀时，同一位置可能同时命中多个模式。"""
    automaton = ACAutomaton()
    automaton.add_patterns(["he", "she", "hers"])
    automaton.build()
    matches = automaton.match("ushers")
    pairs = merge_sort(matches, match_pair_compare)
    assert pairs == [(1, 1), (0, 2), (2, 2)]


def test_classic_multi_pattern_case():
    keywords = ["he", "she", "his", "hers"]
    automaton = ACAutomaton()
    automaton.add_patterns(keywords)
    automaton.build()
    text = "ushersheishis"
    pairs = merge_sort(automaton.match(text), match_pair_compare)
    assert pairs == normalise_expected(text, keywords)


def test_chinese_patterns():
    keywords = ["登录失败", "访问拒绝", "登录"]
    automaton = ACAutomaton()
    automaton.add_patterns(keywords)
    automaton.build()
    text = "用户登录失败，多次登录失败后访问拒绝"
    pairs = merge_sort(automaton.match(text), match_pair_compare)
    assert pairs == normalise_expected(text, keywords)


def test_overlapping_and_adjacent_hits():
    """连续重复出现的关键词必须逐位置命中（题目要求的边界测试）。"""
    automaton = ACAutomaton()
    automaton.add_patterns(["aa", "aaa"])
    automaton.build()
    pairs = merge_sort(automaton.match("aaaaa"), match_pair_compare)
    assert pairs == normalise_expected("aaaaa", ["aa", "aaa"])


def test_no_match_returns_empty():
    automaton = ACAutomaton()
    automaton.add_patterns(["xyz"])
    automaton.build()
    assert automaton.match("abcdef") == []


def test_match_empty_text():
    automaton = ACAutomaton()
    automaton.add_patterns(["a"])
    automaton.build()
    assert automaton.match("") == []


def test_add_pattern_after_build_invalidates_cache():
    automaton = ACAutomaton()
    automaton.add_patterns(["ab"])
    automaton.build()
    assert automaton.match("xab") == [(0, 1)]
    automaton.add_pattern("bab")
    automaton.build()
    pairs = merge_sort(automaton.match("xbaby"), match_pair_compare)
    assert pairs == [(1, 1), (0, 2)]


def test_build_twice_does_not_duplicate_outputs():
    """重复 build 不能把 fail 输出重复累加（he/she 是典型前后缀）。"""
    automaton = ACAutomaton()
    automaton.add_patterns(["he", "she"])
    automaton.build()
    first = merge_sort(automaton.match("she"), match_pair_compare)
    automaton.build()
    second = merge_sort(automaton.match("she"), match_pair_compare)
    assert first == second == [(1, 0), (0, 1)]


def test_random_equivalence_with_kmp():
    rng = random.Random(20261207)
    alphabet = "abc中"
    for _ in range(120):
        text = "".join(alphabet[rng.randrange(len(alphabet))] for _ in range(rng.randrange(0, 40)))
        keyword_count = rng.randrange(1, 5)
        keywords = []
        for _ in range(keyword_count):
            length = rng.randrange(1, 5)
            keywords.append(
                "".join(alphabet[rng.randrange(len(alphabet))] for _ in range(length))
            )
        ac_matches, kmp_matches, automaton = compare_ac_with_kmp(text, keywords)
        assert ac_matches == kmp_matches, (text, keywords)
        assert len(ac_matches) == len(normalise_expected(text, automaton.patterns))


def test_stats_counted():
    automaton = ACAutomaton()
    automaton.add_patterns(["ab", "bc"])
    automaton.build()
    automaton.reset_stats()
    automaton.match("abcabc")
    assert automaton.stats["chars"] == 6
    assert automaton.stats["outputs"] == 4


def test_match_texts_returns_text_id():
    automaton = ACAutomaton()
    automaton.add_patterns(["error"])
    automaton.build()
    results = automaton.match_texts([(10, "an error"), (20, "no hit"), (30, "error twice error")])
    assert (0, 3, 10) in results
    assert (0, 0, 30) in results
    assert (0, 12, 30) in results
    assert all(text_id != 20 for _, _, text_id in results)
