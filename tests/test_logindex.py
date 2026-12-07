"""日志索引与日志仓库测试：多日志同键、双索引同步、实现切换一致。"""

import random

import pytest

from core.dataset import generate_logs
from core.hashtable import CapacityExhausted
from core.logindex import LogIndex
from core.logmodel import LogRecord
from core.logstore import LogStore


def build_store(kind="chained", capacity=None, auto_resize=True, count=200, seed=1):
    records = generate_logs(count, seed, scenario="uniform", distinct_ips=max(1, count // 10))
    store = LogStore(
        index_kind=kind, index_capacity=capacity, auto_resize=auto_resize
    )
    store.add_records(records)
    return store, records


def reference_counts(records, field):
    counts = {}
    for record in records:
        key = getattr(record, field)
        counts[key] = counts.get(key, 0) + 1
    return counts


@pytest.mark.parametrize("kind", ("linear", "chained"))
def test_same_ip_keeps_all_logs(kind):
    store, records = build_store(kind)
    expected = reference_counts(records, "ip")
    for ip, count in expected.items():
        assert store.index.count_for_ip(ip) == count
        assert len(store.records_for_ip(ip)) == count
    assert store.distinct_ip_count() == len(expected)


@pytest.mark.parametrize("kind", ("linear", "chained"))
def test_same_user_across_ips(kind):
    store, records = build_store(kind)
    expected = reference_counts(records, "user_id")
    for user, count in expected.items():
        assert store.index.count_for_user(user) == count
        assert len(store.records_for_user(user)) == count


def test_no_match_returns_empty():
    store, _ = build_store()
    assert store.index.ids_for_ip("203.0.113.9") == []
    assert store.records_for_ip("203.0.113.9") == []
    assert store.index.count_for_user("ghost_user") == 0


def test_delete_syncs_both_indices():
    store, records = build_store("linear")
    target = records[10]
    ip_before = store.index.count_for_ip(target.ip)
    user_before = store.index.count_for_user(target.user_id)

    assert store.remove_record(target.log_id) is True

    assert store.index.count_for_ip(target.ip) == ip_before - 1
    assert store.index.count_for_user(target.user_id) == user_before - 1
    assert store.get(target.log_id) is None
    assert len(store) == len(records) - 1
    assert store.index.ip_table.check_invariants()
    assert target.log_id not in store.index.ids_for_ip(target.ip)


def test_delete_all_records_leaves_empty_indices():
    store, records = build_store("linear", count=60)
    for record in records:
        assert store.remove_record(record.log_id) is True
    assert len(store) == 0
    assert store.distinct_ip_count() == 0
    assert store.distinct_user_count() == 0
    assert store.index.ip_table.check_invariants()
    assert store.event_type_counts() == [
        ("LOGIN_SUCCESS", 0),
        ("LOGIN_FAILURE", 0),
        ("ACCESS_SUCCESS", 0),
        ("ACCESS_DENIED", 0),
    ]


def test_delete_missing_record_returns_false():
    store, _ = build_store()
    assert store.remove_record(999999) is False


@pytest.mark.parametrize("kind", ("linear", "chained"))
def test_index_rebuild_matches_after_switch(kind):
    store, records = build_store("chained")
    sample_ips = [record.ip for record in records[:20]]
    before = [(ip, store.index.ids_for_ip(ip)) for ip in sample_ips]

    store.rebuild_index(kind=kind, capacity=256, auto_resize=False)
    assert store.index.kind == kind

    for index, ip in enumerate(sample_ips):
        assert store.index.ids_for_ip(ip) == before[index][1]
    assert store.distinct_ip_count() == len(reference_counts(records, "ip"))


def test_index_build_matches_incremental_add():
    records = generate_logs(300, 7, distinct_ips=30)
    index = LogIndex(kind="chained", capacity=64, auto_resize=False)
    index.build(records)
    reference = reference_counts(records, "ip")
    for ip, count in reference.items():
        assert index.count_for_ip(ip) == count

    # 增量添加：重新建一个空索引，逐条插入，结果必须一致
    incremental = LogIndex(kind="chained", capacity=64, auto_resize=False)
    for record in records:
        incremental.add(record)
    for ip, count in reference.items():
        assert incremental.count_for_ip(ip) == count == index.count_for_ip(ip)


def test_linear_fixed_capacity_can_exhaust():
    records = generate_logs(60, 3, distinct_ips=50)
    index = LogIndex(kind="linear", capacity=8, auto_resize=False)
    with pytest.raises(CapacityExhausted):
        index.build(records)


def test_auto_resize_keeps_load_factor_bounded():
    store, _ = build_store("linear", auto_resize=True, count=500)
    assert store.index.ip_load_factor() <= 0.75 + 1e-9
    assert store.index.ip_capacity >= 64


def test_table_info_pairs():
    store, _ = build_store("chained")
    pairs = store.index.table_pairs()
    labels = [label for label, _ in pairs]
    assert "索引实现" in labels
    assert "IP 表装填因子" in labels
    assert "已索引日志数" in labels


def test_event_type_counts_match_reference():
    records = generate_logs(400, 11, distinct_ips=40)
    store = LogStore()
    store.add_records(records)
    counts = dict(store.event_type_counts())
    for event_type in counts:
        expected = 0
        for record in records:
            if record.event_type == event_type:
                expected += 1
        assert counts[event_type] == expected
    assert sum(counts.values()) == len(records)


def test_time_range():
    records = [
        LogRecord(1, "2026-12-01 00:00:10", "10.0.0.1", "a", "LOGIN_SUCCESS", "x"),
        LogRecord(2, "2026-12-01 00:00:05", "10.0.0.2", "b", "LOGIN_SUCCESS", "y"),
        LogRecord(3, "2026-12-01 00:00:30", "10.0.0.3", "c", "LOGIN_SUCCESS", "z"),
    ]
    store = LogStore()
    store.add_records(records)
    assert store.time_range() == ("2026-12-01 00:00:05", "2026-12-01 00:00:30")


def test_random_add_delete_consistency():
    """固定种子随机增删，与独立 dict 参照模型逐键核对。"""
    rng = random.Random(20261207)
    store = LogStore(index_kind="linear", auto_resize=True)
    reference = []  # [(log_id, ip, user)]
    next_id = 1
    for step in range(400):
        if rng.random() < 0.7 or not reference:
            record = LogRecord(
                next_id,
                "2026-12-01 00:00:00",
                "10.0.%d.%d" % (rng.randrange(4), rng.randrange(20)),
                "user%d" % rng.randrange(8),
                "ACCESS_SUCCESS",
                "msg",
            )
            next_id += 1
            store.add_record(record)
            reference.append((record.log_id, record.ip, record.user_id))
        else:
            position = rng.randrange(len(reference))
            log_id, ip, user = reference.pop(position)
            assert store.remove_record(log_id) is True
        if step % 40 == 0:
            assert store.index.ip_table.check_invariants()
            assert store.index.user_table.check_invariants()

    for ip in set(item[1] for item in reference):
        expected = [item[0] for item in reference if item[1] == ip]
        assert store.index.ids_for_ip(ip) == expected
    for user in set(item[2] for item in reference):
        expected = [item[0] for item in reference if item[2] == user]
        assert store.index.ids_for_user(user) == expected
