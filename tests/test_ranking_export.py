# -*- coding: utf-8 -*-
"""统计排名导出与 IP/用户维度切换的测试。"""

import csv
from pathlib import Path

from core.logmodel import LogRecord
from core.logstore import LogStore
from core.stats import collect_stats, export_ranking_csv, rank_stats


def make_store(records):
    store = LogStore(index_kind="chained")
    store.add_records(records)
    return store


def record(log_id, ip, user, event_type):
    return LogRecord(log_id, "2026-12-01 00:00:00", ip, user, event_type, "msg")


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def test_export_ip_ranking_all_rows_and_order(tmp_path):
    records = []
    log_id = 1
    # 10.0.0.3 三条；10.0.0.1 两条；10.0.0.2 两条；10.0.0.4 一条
    for ip, count in (("10.0.0.3", 3), ("10.0.0.1", 2), ("10.0.0.2", 2), ("10.0.0.4", 1)):
        for _ in range(count):
            records.append(record(log_id, ip, "u1", "ACCESS_SUCCESS"))
            log_id += 1
    store = make_store(records)
    stats = collect_stats(store, "ip")
    path = tmp_path / "ranking_ip.csv"
    written = export_ranking_csv(path, stats, "total", "ip")
    assert written == 4
    rows = read_csv(path)
    assert tuple(rows[0]) == (
        "rank", "dimension", "key", "rank_field", "total", "access_total",
        "login_success", "login_failure", "access_success", "access_denied", "abnormal",
    )
    assert [row[2] for row in rows[1:]] == ["10.0.0.3", "10.0.0.1", "10.0.0.2", "10.0.0.4"]
    assert [row[0] for row in rows[1:]] == ["1", "2", "3", "4"]
    assert rows[1][4] == "3" and rows[2][4] == "2"


def test_export_by_access_total_field(tmp_path):
    records = [
        record(1, "10.0.0.1", "u1", "LOGIN_FAILURE"),
        record(2, "10.0.0.1", "u1", "ACCESS_SUCCESS"),
        record(3, "10.0.0.2", "u2", "ACCESS_SUCCESS"),
        record(4, "10.0.0.2", "u2", "ACCESS_DENIED"),
    ]
    stats = collect_stats(make_store(records), "ip")
    path = tmp_path / "ranking_access.csv"
    export_ranking_csv(path, stats, "access_total", "ip")
    rows = read_csv(path)
    # 10.0.0.2 访问 2 次，10.0.0.1 访问 1 次
    assert rows[1][2] == "10.0.0.2"
    assert rows[1][5] == "2"
    assert rows[1][3] == "access_total"


def test_export_user_ranking(tmp_path):
    records = [
        record(1, "10.0.0.1", "admin", "LOGIN_FAILURE"),
        record(2, "10.0.0.2", "admin", "LOGIN_FAILURE"),
        record(3, "10.0.0.3", "guest", "ACCESS_SUCCESS"),
    ]
    stats = collect_stats(make_store(records), "user")
    path = tmp_path / "ranking_user.csv"
    written = export_ranking_csv(path, stats, "abnormal", "user")
    assert written == 2
    rows = read_csv(path)
    assert rows[1][1] == "user"
    assert rows[1][2] == "admin"
    assert rows[1][10] == "2"  # abnormal


def test_export_empty_ranking_writes_header_only(tmp_path):
    path = tmp_path / "empty.csv"
    written = export_ranking_csv(path, [], "total", "ip")
    assert written == 0
    rows = read_csv(path)
    assert len(rows) == 1
    assert rows[0][0] == "rank"


def test_ranking_matches_merge_sort_order():
    records = []
    log_id = 1
    for ip, count in (("b", 2), ("a", 2), ("c", 3)):
        for _ in range(count):
            records.append(record(log_id, ip, "u", "ACCESS_SUCCESS"))
            log_id += 1
    stats = collect_stats(make_store(records), "ip")
    ranked = rank_stats(stats, "total")
    assert ranked == [("c", 3), ("a", 2), ("b", 2)]
