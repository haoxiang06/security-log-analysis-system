"""统计与筛查测试：阈值临界、并列排名、原因合并、导出可读。"""

import pytest

from core.dataset import generate_logs
from core.logmodel import LogRecord, load_logs_csv
from core.logstore import LogStore
from core.stats import (
    Thresholds,
    collect_stats,
    export_screen_csv,
    rank_stats,
    screen_records,
    summarize,
)


def make_store(records):
    store = LogStore(index_kind="chained")
    store.add_records(records)
    return store


def record(log_id, ip, user, event_type, message="m", timestamp="2026-12-01 00:00:00"):
    return LogRecord(log_id, timestamp, ip, user, event_type, message)


def test_collect_stats_counts():
    records = [
        record(1, "10.0.0.1", "admin", "LOGIN_SUCCESS"),
        record(2, "10.0.0.1", "admin", "LOGIN_FAILURE"),
        record(3, "10.0.0.1", "admin", "LOGIN_FAILURE"),
        record(4, "10.0.0.1", "root", "ACCESS_SUCCESS"),
        record(5, "10.0.0.1", "root", "ACCESS_DENIED"),
    ]
    store = make_store(records)
    stats = collect_stats(store, "ip")
    assert len(stats) == 1
    stat = stats[0]
    assert stat.key == "10.0.0.1"
    assert stat.login_success == 1
    assert stat.login_failure == 2
    assert stat.access_success == 1
    assert stat.access_denied == 1
    assert stat.total == 5
    assert stat.access_total == 2
    assert stat.abnormal == 3


def test_rank_ties_use_lexicographic_order():
    records = []
    log_id = 1
    for ip in ("10.0.0.3", "10.0.0.1", "10.0.0.2"):
        for _ in range(2):
            records.append(record(log_id, ip, "user", "ACCESS_SUCCESS"))
            log_id += 1
    store = make_store(records)
    ranked = rank_stats(collect_stats(store, "ip"))
    assert ranked == [("10.0.0.1", 2), ("10.0.0.2", 2), ("10.0.0.3", 2)]


def test_rank_by_abnormal_field():
    records = [
        record(1, "10.0.0.1", "u", "LOGIN_FAILURE"),
        record(2, "10.0.0.1", "u", "LOGIN_FAILURE"),
        record(3, "10.0.0.2", "u", "ACCESS_SUCCESS"),
    ]
    store = make_store(records)
    ranked = rank_stats(collect_stats(store, "ip"), "abnormal")
    assert ranked[0] == ("10.0.0.1", 2)


def test_threshold_boundary_triggers_at_equality():
    """阈值 3 时，第 3 次登录失败必须命中；只有 2 次时不命中。"""
    records = [
        record(1, "10.0.0.1", "u1", "LOGIN_FAILURE"),
        record(2, "10.0.0.1", "u1", "LOGIN_FAILURE"),
        record(3, "10.0.0.1", "u1", "LOGIN_FAILURE"),
        record(4, "10.0.0.2", "u2", "LOGIN_FAILURE"),
        record(5, "10.0.0.2", "u2", "LOGIN_FAILURE"),
    ]
    store = make_store(records)
    thresholds = Thresholds(
        failed_login=3,
        access_total=999,
        access_denied=999,
        abnormal=999,
        keyword_hits=999,
    )
    result = screen_records(store, thresholds)
    assert result.matched == 3
    assert all(item.record.ip == "10.0.0.1" for item in result.items)


def test_threshold_one_below_does_not_trigger():
    records = [
        record(1, "10.0.0.1", "u1", "LOGIN_FAILURE"),
        record(2, "10.0.0.1", "u1", "LOGIN_FAILURE"),
    ]
    store = make_store(records)
    thresholds = Thresholds(failed_login=3)
    assert screen_records(store, thresholds).matched == 0


def test_screening_deduplicates_and_merges_reasons():
    """同一记录命中多条规则时只出现一次，原因合并。"""
    records = [
        record(1, "10.0.0.1", "u1", "LOGIN_FAILURE", "union select from users"),
        record(2, "10.0.0.1", "u1", "LOGIN_FAILURE"),
        record(3, "10.0.0.1", "u1", "ACCESS_DENIED"),
        record(4, "10.0.0.1", "u1", "ACCESS_DENIED"),
        record(5, "10.0.0.1", "u1", "ACCESS_DENIED"),
    ]
    store = make_store(records)
    thresholds = Thresholds(
        failed_login=2, access_total=999, access_denied=2, abnormal=999, keyword_hits=1
    )
    result = screen_records(store, thresholds, keywords=["union select"])
    ids = [item.record.log_id for item in result.items]
    assert ids == sorted(ids)
    assert len(ids) == len(set(ids))
    first = [item for item in result.items if item.record.log_id == 1][0]
    assert len(first.reasons) >= 2  # 关键词 + 登录失败规则


def test_screening_output_is_sorted_by_log_id():
    records = generate_logs(300, 5, distinct_ips=30)
    store = make_store(records)
    result = screen_records(
        store,
        Thresholds(failed_login=1, access_total=5, access_denied=1, abnormal=1, keyword_hits=1),
        keywords=["union select"],
    )
    ids = [item.record.log_id for item in result.items]
    assert ids == sorted(ids)
    assert result.examined == 300


def test_empty_store_screening():
    store = LogStore()
    result = screen_records(store, Thresholds())
    assert result.matched == 0
    assert result.examined == 0


def test_export_and_reload_screen_csv(tmp_path):
    records = generate_logs(200, 9, distinct_ips=20)
    store = make_store(records)
    result = screen_records(
        store,
        Thresholds(failed_login=1, access_total=3, access_denied=1, abnormal=1, keyword_hits=1),
        keywords=["union select"],
    )
    assert result.matched > 0
    path = tmp_path / "screen.csv"
    count = export_screen_csv(path, result)
    assert count == result.matched
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        import csv as csv_module

        rows = list(csv_module.reader(handle))
    assert tuple(rows[0]) == ("log_id", "timestamp", "ip", "user_id", "event_type", "reasons")
    assert len(rows) - 1 == result.matched
    assert all("；" in row[5] or row[5] for row in rows[1:])


def test_summarize_pairs():
    records = generate_logs(50, 13, distinct_ips=9)
    store = make_store(records)
    pairs = dict(summarize(store))
    assert pairs["日志总数"] == 50
    assert pairs["不同 IP 数"] == 9
    assert sum(pairs[name] for name in ("登录成功", "登录失败", "访问成功", "访问拒绝")) == 50
