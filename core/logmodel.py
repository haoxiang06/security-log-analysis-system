"""日志数据模型与 CSV 读写。

统一字段（顺序固定，导入时严格校验表头）：
    timestamp, ip, user_id, event_type, message

另有一个不写进 CSV 的稳定编号 log_id，用来关联散列索引、匹配结果和统计记录。
"""

import csv
from datetime import datetime

from .config import (
    CSV_HEADER,
    TIMESTAMP_FORMAT,
    EVENT_TYPE_NAMES,
    is_known_event,
)


class LogFormatError(Exception):
    """日志文本格式不合法。"""


class LogRecord:
    """一条日志。

    使用 __slots__ 是为了在 10 万条规模下少占内存（每条记录少一个 __dict__）。
    """

    __slots__ = ("log_id", "timestamp", "ip", "user_id", "event_type", "message")

    def __init__(self, log_id, timestamp, ip, user_id, event_type, message):
        self.log_id = log_id
        self.timestamp = timestamp
        self.ip = ip
        self.user_id = user_id
        self.event_type = event_type
        self.message = message

    def csv_row(self):
        return (
            self.timestamp,
            self.ip,
            self.user_id,
            self.event_type,
            self.message,
        )

    def __repr__(self):
        return "LogRecord(#%d %s %s %s %s)" % (
            self.log_id,
            self.timestamp,
            self.ip,
            self.user_id,
            self.event_type,
        )


def is_valid_ipv4(ip):
    """严格校验点分十进制 IPv4（四段、每段 0~255、不允许空段）。"""
    if not isinstance(ip, str) or not ip:
        return False
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    for part in parts:
        if not part or len(part) > 3:
            return False
        for char in part:
            if char < "0" or char > "9":
                return False
        if len(part) > 1 and part[0] == "0":
            return False
        if int(part) > 255:
            return False
    return True


def is_valid_timestamp(text):
    """校验 'YYYY-MM-DD HH:MM:SS'，并排除 2026-02-30 这类不存在的日期。"""
    if not isinstance(text, str) or len(text) != 19:
        return False
    try:
        datetime.strptime(text, TIMESTAMP_FORMAT)
    except ValueError:
        return False
    return True


def is_valid_user_id(text):
    if not isinstance(text, str):
        return False
    if not text or len(text) > 64:
        return False
    for char in text:
        if char.isspace():
            return False
    return True


class RowError:
    """单行导入错误，记录原始行号与原因。"""

    __slots__ = ("line_number", "reason")

    def __init__(self, line_number, reason):
        self.line_number = line_number
        self.reason = reason

    def __repr__(self):
        return "第 %d 行：%s" % (self.line_number, self.reason)


class ImportReport:
    """一次导入的完整结果，界面据此显示"导入多少、跳过多少、为什么"。"""

    __slots__ = (
        "path",
        "file_empty",
        "header_ok",
        "total_rows",
        "imported",
        "skipped",
        "errors",
        "fatal",
    )

    def __init__(self, path=""):
        self.path = path
        self.file_empty = False
        self.header_ok = True
        self.total_rows = 0
        self.imported = 0
        self.skipped = 0
        self.errors = []
        self.fatal = None

    def add_error(self, line_number, reason):
        self.errors.append(RowError(line_number, reason))
        self.skipped += 1

    def summary(self):
        if self.fatal:
            return "导入失败：%s" % self.fatal
        if self.file_empty:
            return "文件为空，没有导入任何记录"
        if not self.header_ok:
            return "表头不符合要求，未导入任何记录"
        text = "共 %d 行数据，导入 %d 条，跳过 %d 条" % (
            self.total_rows,
            self.imported,
            self.skipped,
        )
        if self.errors:
            text += "；首条错误：%s" % (self.errors[0],)
        return text


def _validate_row(fields):
    """返回该行的错误原因；合法时返回 None。"""
    timestamp, ip, user_id, event_type, message = fields
    if not is_valid_timestamp(timestamp):
        return "时间格式应为 YYYY-MM-DD HH:MM:SS，实际为 %r" % (timestamp,)
    if not is_valid_ipv4(ip):
        return "IP 地址不合法：%r" % (ip,)
    if not is_valid_user_id(user_id):
        return "用户标识为空、含空白或超过 64 字符：%r" % (user_id,)
    if not is_known_event(event_type):
        return "未知事件类型：%r（允许：%s）" % (event_type, "/".join(EVENT_TYPE_NAMES))
    if "\r" in message:
        return "事件内容含回车符"
    return None


def load_logs_csv(path, start_id=1):
    """读取日志 CSV。

    返回 (records, report)。空文件返回空列表并把 report.file_empty 置为 True；
    表头不符时 report.fatal 写清原因。单行不合法只跳过该行，不静默丢行。
    """
    report = ImportReport(str(path))
    records = []
    next_id = start_id

    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            report.file_empty = True
            return records, report

        header = tuple(cell.strip() for cell in header)
        if header != CSV_HEADER:
            report.header_ok = False
            report.fatal = "表头应为 %s，实际为 %s" % (
                ",".join(CSV_HEADER),
                ",".join(header) if header else "（空）",
            )
            return records, report

        # reader 的 line_num 是物理行号（含表头），错误提示直接使用它
        for fields in reader:
            report.total_rows += 1
            line_number = reader.line_num
            if len(fields) != 5:
                report.add_error(line_number, "字段数应为 5，实际为 %d" % len(fields))
                continue
            reason = _validate_row(fields)
            if reason is not None:
                report.add_error(line_number, reason)
                continue
            records.append(
                LogRecord(
                    log_id=next_id,
                    timestamp=fields[0],
                    ip=fields[1],
                    user_id=fields[2],
                    event_type=fields[3],
                    message=fields[4],
                )
            )
            next_id += 1
            report.imported += 1

    return records, report


def save_logs_csv(path, records):
    """写出日志 CSV：用标准 csv 写入器正确处理逗号、引号和换行。"""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_HEADER)
        for record in records:
            writer.writerow(record.csv_row())
    return len(records)


def rows_to_csv_text(records):
    """把记录渲染成 CSV 文本，界面预览或测试用。"""
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADER)
    for record in records:
        writer.writerow(record.csv_row())
    return buffer.getvalue()
