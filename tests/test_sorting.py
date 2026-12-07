"""归并排序测试：稳定性、并列次序、与标准库结果对照（仅测试中使用 sorted）。"""

import random

import pytest

from core.sorting import (
    descending_count_compare,
    match_pair_compare,
    merge_sort,
    rank,
    rank_compare,
    top_n,
)


def test_empty_and_single():
    assert merge_sort([], rank_compare) == []
    assert merge_sort([("a", 1)], rank_compare) == [("a", 1)]


def test_rank_descending_with_lexicographic_tiebreak():
    items = [("b", 2), ("a", 2), ("c", 5), ("a", 1), ("d", 5)]
    assert merge_sort(items, rank_compare) == [
        ("c", 5),
        ("d", 5),
        ("a", 2),
        ("b", 2),
        ("a", 1),
    ]


def test_rank_compare_three_way():
    assert rank_compare(("a", 3), ("b", 1)) == -1
    assert rank_compare(("b", 1), ("a", 3)) == 1
    assert rank_compare(("a", 3), ("b", 3)) == -1
    assert rank_compare(("b", 3), ("a", 3)) == 1
    assert rank_compare(("a", 3), ("a", 3)) == 0


def test_stability():
    items = [("x", 1, 0), ("y", 1, 1), ("z", 1, 2), ("w", 2, 3)]

    def compare(a, b):
        if a[1] == b[1]:
            return 0
        return -1 if a[1] > b[1] else 1

    result = merge_sort(items, compare)
    assert [item[0] for item in result] == ["w", "x", "y", "z"]


def test_does_not_modify_input():
    items = [3, 1, 2]
    original = list(items)
    merge_sort(items, lambda a, b: (a > b) - (a < b))
    assert items == original


def test_matches_builtin_sorted_on_random_data():
    rng = random.Random(20261207)
    for _ in range(30):
        size = rng.randrange(0, 60)
        items = []
        for index in range(size):
            items.append(("key%02d" % rng.randrange(20), rng.randrange(10)))
        expected = sorted(items, key=lambda item: (-item[1], item[0]))
        assert merge_sort(items, rank_compare) == expected


def test_large_input_is_sorted():
    rng = random.Random(7)
    items = [("k%05d" % index, rng.randrange(1000)) for index in range(5000)]
    result = merge_sort(items, rank_compare)
    for index in range(1, len(result)):
        assert result[index - 1][1] >= result[index][1]
        if result[index - 1][1] == result[index][1]:
            assert result[index - 1][0] < result[index][0]


def test_top_n():
    items = [("a", 5), ("b", 9), ("c", 1), ("d", 9)]
    assert top_n(items, 2) == [("b", 9), ("d", 9)]
    assert top_n(items, 0) == []
    assert top_n(items, 100) == merge_sort(items, rank_compare)


def test_rank_helper():
    assert rank([("a", 1), ("b", 2)]) == [("b", 2), ("a", 1)]


def test_descending_count_compare_is_stable_for_ties():
    items = [("first", 3), ("second", 3), ("third", 5)]
    result = merge_sort(items, descending_count_compare)
    assert result == [("third", 5), ("first", 3), ("second", 3)]


def test_match_pair_compare():
    pairs = [(1, 5), (0, 5), (2, 1)]
    assert merge_sort(pairs, match_pair_compare) == [(2, 1), (0, 5), (1, 5)]
