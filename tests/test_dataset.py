"""数据生成器测试：规模、不同 IP 数、场景分布、可复现、查询集合。"""

import pytest

from core.dataset import (
    actual_distinct_ip_count,
    generate_logs,
    hotspot_share,
    ip_frequency_table,
    make_ip_query_set,
    make_user_query_set,
)
from core.config import EVENT_TYPE_NAMES
from core.logmodel import is_valid_ipv4, is_valid_timestamp


def test_count_and_fields():
    records = generate_logs(200, 20261207, distinct_ips=20)
    assert len(records) == 200
    for record in records:
        assert is_valid_ipv4(record.ip)
        assert is_valid_timestamp(record.timestamp)
        assert record.event_type in EVENT_TYPE_NAMES
        assert record.user_id
        assert record.message


def test_distinct_ip_count_matches_request():
    records = generate_logs(500, 1, distinct_ips=50)
    assert actual_distinct_ip_count(records) == 50


def test_same_seed_same_data():
    first = generate_logs(100, 42, distinct_ips=10)
    second = generate_logs(100, 42, distinct_ips=10)
    assert [record.ip for record in first] == [record.ip for record in second]
    assert [record.message for record in first] == [record.message for record in second]


def test_different_seed_different_data():
    first = generate_logs(100, 42, distinct_ips=10)
    second = generate_logs(100, 43, distinct_ips=10)
    assert [record.ip for record in first] != [record.ip for record in second]


def test_uniform_scenario_is_roughly_balanced():
    records = generate_logs(2000, 7, scenario="uniform", distinct_ips=200)
    table = ip_frequency_table(records)
    counts = [value for _, value in table.items()]
    assert len(counts) == 200
    assert max(counts) <= 40  # 均匀场景不应出现极端热点
    assert min(counts) >= 1


def test_hotspot_scenario_share():
    records = generate_logs(2000, 7, scenario="hotspot", distinct_ips=200)
    assert actual_distinct_ip_count(records) == 200
    table = ip_frequency_table(records)
    ranked = []
    for ip, count in table.items():
        ranked.append((count, ip))
    ranked.sort(reverse=True)
    hotspot_ips = [ip for _, ip in ranked[:20]]
    share = hotspot_share(records, hotspot_ips)
    assert 0.72 <= share <= 0.88


def test_collision_scenario_uses_uniform_distribution():
    uniform = generate_logs(300, 5, scenario="uniform", distinct_ips=30)
    collision = generate_logs(300, 5, scenario="collision", distinct_ips=30)
    assert [record.ip for record in uniform] == [record.ip for record in collision]


def test_timestamps_are_non_decreasing():
    records = generate_logs(300, 3, distinct_ips=30)
    for index in range(1, len(records)):
        assert records[index].timestamp >= records[index - 1].timestamp


def test_zero_and_negative_count():
    assert generate_logs(0, 1) == []
    assert generate_logs(-5, 1) == []


def test_distinct_ips_larger_than_count_is_clamped():
    records = generate_logs(10, 1, distinct_ips=100)
    assert len(records) == 10
    assert actual_distinct_ip_count(records) == 10


def test_success_queries_exist_and_failed_queries_absent():
    records = generate_logs(500, 11, distinct_ips=50)
    success, failed = make_ip_query_set(records, 100, 100, seed=99)
    assert len(success) == 100
    assert len(failed) == 100

    existing = set(record.ip for record in records)
    for ip in success:
        assert ip in existing
    for ip in failed:
        assert ip not in existing
        assert is_valid_ipv4(ip)


def test_query_sets_are_seed_reproducible():
    records = generate_logs(300, 12, distinct_ips=30)
    first = make_ip_query_set(records, 20, 20, seed=5)
    second = make_ip_query_set(records, 20, 20, seed=5)
    assert first == second


def test_user_queries():
    records = generate_logs(200, 13, distinct_ips=20)
    success, failed = make_user_query_set(records, 30, 30, seed=1)
    existing = set(record.user_id for record in records)
    for user in success:
        assert user in existing
    for user in failed:
        assert user not in existing
