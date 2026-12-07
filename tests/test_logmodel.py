"""日志模型与 CSV 读写测试：字段校验、错误行号、空文件、往返一致。"""

import pytest

from core.config import CSV_HEADER
from core.logmodel import (
    LogRecord,
    is_valid_ipv4,
    is_valid_timestamp,
    is_valid_user_id,
    load_logs_csv,
    rows_to_csv_text,
    save_logs_csv,
)


def write_text(path, text, encoding="utf-8"):
    with open(path, "w", encoding=encoding, newline="") as handle:
        handle.write(text)
    return path


def make_record(log_id=1, message="用户 admin 登录成功"):
    return LogRecord(
        log_id=log_id,
        timestamp="2026-12-01 00:00:00",
        ip="10.0.0.1",
        user_id="admin",
        event_type="LOGIN_SUCCESS",
        message=message,
    )


# ---------------- 字段校验 ----------------

@pytest.mark.parametrize(
    "ip",
    ["10.0.0.1", "0.0.0.0", "255.255.255.255", "192.168.1.254"],
)
def test_valid_ipv4(ip):
    assert is_valid_ipv4(ip) is True


@pytest.mark.parametrize(
    "ip",
    ["", "10.0.0", "10.0.0.1.2", "10.0.0.256", "10.0.0.-1", "10.0.0.a", "10..0.1", "010.0.0.1"],
)
def test_invalid_ipv4(ip):
    assert is_valid_ipv4(ip) is False


def test_timestamp_validation():
    assert is_valid_timestamp("2026-12-01 00:00:00")
    assert not is_valid_timestamp("2026-13-01 00:00:00")
    assert not is_valid_timestamp("2026-02-30 00:00:00")
    assert not is_valid_timestamp("2026/12/01 00:00:00")
    assert not is_valid_timestamp("2026-12-01")


def test_user_validation():
    assert is_valid_user_id("admin")
    assert is_valid_user_id("用户_001")
    assert not is_valid_user_id("")
    assert not is_valid_user_id("a b")
    assert not is_valid_user_id("x" * 65)


# ---------------- CSV 导入 ----------------

def test_load_valid_file(tmp_path):
    path = tmp_path / "ok.csv"
    write_text(
        path,
        "timestamp,ip,user_id,event_type,message\n"
        "2026-12-01 00:00:00,10.0.0.1,admin,LOGIN_SUCCESS,登录成功\n"
        "2026-12-01 00:00:05,10.0.0.2,guest,ACCESS_DENIED,访问被拒绝\n",
    )
    records, report = load_logs_csv(path)
    assert report.imported == 2
    assert report.skipped == 0
    assert report.header_ok is True
    assert [record.log_id for record in records] == [1, 2]
    assert records[1].event_type == "ACCESS_DENIED"
    assert "导入 2 条" in report.summary()


def test_load_empty_file(tmp_path):
    path = write_text(tmp_path / "empty.csv", "")
    records, report = load_logs_csv(path)
    assert records == []
    assert report.file_empty is True
    assert report.imported == 0


def test_load_header_only(tmp_path):
    path = write_text(tmp_path / "header.csv", ",".join(CSV_HEADER) + "\n")
    records, report = load_logs_csv(path)
    assert records == []
    assert report.file_empty is False
    assert report.header_ok is True
    assert report.total_rows == 0


def test_wrong_header_is_fatal(tmp_path):
    path = write_text(tmp_path / "bad.csv", "time,ip,user,type,msg\n2026-12-01 00:00:00,1.1.1.1,a,b,c\n")
    records, report = load_logs_csv(path)
    assert records == []
    assert report.header_ok is False
    assert report.fatal is not None
    assert "表头" in report.fatal


def test_invalid_rows_reported_with_line_numbers(tmp_path):
    path = write_text(
        tmp_path / "mixed.csv",
        "timestamp,ip,user_id,event_type,message\n"
        "2026-12-01 00:00:00,10.0.0.1,admin,LOGIN_SUCCESS,ok\n"
        "bad-time,10.0.0.2,admin,LOGIN_SUCCESS,bad\n"
        "2026-12-01 00:00:03,10.0.0.999,admin,LOGIN_SUCCESS,bad-ip\n"
        "2026-12-01 00:00:04,10.0.0.4,admin,UNKNOWN_EVENT,bad-event\n"
        "2026-12-01 00:00:05,10.0.0.5,,LOGIN_SUCCESS,no-user\n"
        "2026-12-01 00:00:06,10.0.0.6,admin,LOGIN_SUCCESS,ok-too\n",
    )
    records, report = load_logs_csv(path)
    assert report.total_rows == 6
    assert report.imported == 2
    assert report.skipped == 4
    assert len(report.errors) == 4
    assert [error.line_number for error in report.errors] == [3, 4, 5, 6]
    assert "时间格式" in report.errors[0].reason
    assert "IP 地址" in report.errors[1].reason
    assert "事件类型" in report.errors[2].reason
    assert "用户标识" in report.errors[3].reason


def test_wrong_field_count(tmp_path):
    path = write_text(
        tmp_path / "short.csv",
        "timestamp,ip,user_id,event_type,message\n"
        "2026-12-01 00:00:00,10.0.0.1,admin,LOGIN_SUCCESS\n",
    )
    records, report = load_logs_csv(path)
    assert records == []
    assert report.skipped == 1
    assert "字段数" in report.errors[0].reason


def test_bom_header_is_accepted(tmp_path):
    path = tmp_path / "bom.csv"
    write_text(
        path,
        "timestamp,ip,user_id,event_type,message\n"
        "2026-12-01 00:00:00,10.0.0.1,admin,LOGIN_SUCCESS,ok\n",
        encoding="utf-8-sig",
    )
    records, report = load_logs_csv(path)
    assert report.header_ok is True
    assert len(records) == 1


def test_start_id_continues_numbering(tmp_path):
    path = write_text(
        tmp_path / "one.csv",
        "timestamp,ip,user_id,event_type,message\n"
        "2026-12-01 00:00:00,10.0.0.1,admin,LOGIN_SUCCESS,ok\n",
    )
    records, _ = load_logs_csv(path, start_id=100)
    assert records[0].log_id == 100


# ---------------- CSV 导出与往返 ----------------

def test_roundtrip_with_commas_quotes_and_newlines(tmp_path):
    messages = [
        'GET /a?x=1,y=2 200 "quoted"',
        "多行内容第一行\n第二行",
        "包含,逗号,和\"引号\"",
    ]
    records = [make_record(index + 1, message) for index, message in enumerate(messages)]
    path = tmp_path / "roundtrip.csv"
    saved = save_logs_csv(path, records)
    assert saved == 3

    loaded, report = load_logs_csv(path)
    assert report.imported == 3
    assert [record.message for record in loaded] == messages
    assert [record.ip for record in loaded] == [record.ip for record in records]


def test_header_order_matches_spec(tmp_path):
    path = tmp_path / "header_check.csv"
    save_logs_csv(path, [make_record()])
    with open(path, "r", encoding="utf-8") as handle:
        first_line = handle.readline().strip()
    assert first_line == "timestamp,ip,user_id,event_type,message"


def test_rows_to_csv_text():
    text = rows_to_csv_text([make_record(message="a,b")])
    assert text.startswith("timestamp,ip,user_id,event_type,message")
    assert '"a,b"' in text


def test_empty_export_and_reimport(tmp_path):
    path = tmp_path / "empty_out.csv"
    assert save_logs_csv(path, []) == 0
    records, report = load_logs_csv(path)
    assert records == []
    assert report.imported == 0
    assert report.header_ok is True
