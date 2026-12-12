"""统计、排名与阈值筛查。

* 访问次数、登录失败次数、异常事件次数都以 IP / 用户为维度统计，数据来自散列索引。
* 排名一律用 core.sorting 的归并排序；次数相同时按关键字字典序，次序由比较器决定。
* 阈值筛选输出"待核查记录 + 触发原因"，只说明规则命中，不断言是真实攻击
  （日志是模拟数据）。
"""

from .hashtable import ChainedHashTable
from .sorting import merge_sort, rank_compare, log_id_compare
from .config import (
    EVENT_LOGIN_SUCCESS,
    EVENT_LOGIN_FAILURE,
    EVENT_ACCESS_SUCCESS,
    EVENT_ACCESS_DENIED,
    event_display_name,
)


class KeyStat:
    """某个 IP / 用户的事件计数。"""

    __slots__ = (
        "key",
        "login_success",
        "login_failure",
        "access_success",
        "access_denied",
    )

    def __init__(self, key):
        self.key = key
        self.login_success = 0
        self.login_failure = 0
        self.access_success = 0
        self.access_denied = 0

    def add(self, event_type):
        if event_type == EVENT_LOGIN_SUCCESS:
            self.login_success += 1
        elif event_type == EVENT_LOGIN_FAILURE:
            self.login_failure += 1
        elif event_type == EVENT_ACCESS_SUCCESS:
            self.access_success += 1
        elif event_type == EVENT_ACCESS_DENIED:
            self.access_denied += 1
        else:
            raise ValueError("未知事件类型：%r" % (event_type,))

    @property
    def total(self):
        return (
            self.login_success
            + self.login_failure
            + self.access_success
            + self.access_denied
        )

    @property
    def access_total(self):
        """访问次数：访问成功 + 访问拒绝。"""
        return self.access_success + self.access_denied

    @property
    def abnormal(self):
        """异常事件：登录失败 + 访问拒绝。"""
        return self.login_failure + self.access_denied

    def as_pairs(self):
        return [
            ("IP/用户", self.key),
            ("登录成功", self.login_success),
            ("登录失败", self.login_failure),
            ("访问成功", self.access_success),
            ("访问拒绝", self.access_denied),
            ("总记录数", self.total),
            ("访问次数", self.access_total),
            ("异常事件", self.abnormal),
        ]


def collect_stats(store, kind="ip"):
    """遍历散列索引统计每个键的事件数量。kind 取 'ip' 或 'user'。"""
    if kind == "ip":
        items = store.index.ip_table.items()
    elif kind == "user":
        items = store.index.user_table.items()
    else:
        raise ValueError("kind 只能是 'ip' 或 'user'")

    result = []
    for key, log_ids in items:
        stat = KeyStat(key)
        for log_id in log_ids:
            record = store.get(log_id)
            if record is not None:
                stat.add(record.event_type)
        result.append(stat)
    return result


def rank_stats(stats, count_field="total"):
    """按指定计数字段降序排名，返回 [(关键字, 次数), ...]。"""
    entries = [(stat.key, getattr(stat, count_field)) for stat in stats]
    return merge_sort(entries, rank_compare)


class Thresholds:
    """待核查记录的触发阈值，可在界面上修改。"""

    __slots__ = (
        "failed_login",
        "access_total",
        "access_denied",
        "abnormal",
        "keyword_hits",
    )

    def __init__(
        self,
        failed_login=5,
        access_total=50,
        access_denied=3,
        abnormal=8,
        keyword_hits=1,
    ):
        self.failed_login = int(failed_login)
        self.access_total = int(access_total)
        self.access_denied = int(access_denied)
        self.abnormal = int(abnormal)
        self.keyword_hits = int(keyword_hits)

    def as_pairs(self):
        return [
            ("IP 登录失败次数阈值", self.failed_login),
            ("IP 访问次数阈值", self.access_total),
            ("IP 访问拒绝次数阈值", self.access_denied),
            ("IP/用户 异常事件阈值", self.abnormal),
            ("单条日志敏感词命中阈值", self.keyword_hits),
        ]


class Suspicion:
    """一条待核查记录及其触发原因。"""

    __slots__ = ("record", "reasons")

    def __init__(self, record, reasons):
        self.record = record
        self.reasons = reasons

    def reason_text(self):
        return "；".join(self.reasons)


class ScreeningResult:
    __slots__ = ("thresholds", "items", "examined", "keyword_used")

    def __init__(self, thresholds, items, examined, keyword_used):
        self.thresholds = thresholds
        self.items = items
        self.examined = examined
        self.keyword_used = keyword_used

    @property
    def matched(self):
        return len(self.items)


def _stats_table(stats):
    """把统计列表放进一张散列表，便于按关键字查到 KeyStat，平均查找为 O(1)。"""
    table = ChainedHashTable(capacity=max(16, len(stats) * 2), auto_resize=True)
    for stat in stats:
        table.put(stat.key, stat)
    return table


RANKING_FIELDS = (
    "rank",
    "dimension",
    "key",
    "rank_field",
    "total",
    "access_total",
    "login_success",
    "login_failure",
    "access_success",
    "access_denied",
    "abnormal",
)


def export_ranking_csv(path, stats, count_field="total", dimension="ip"):
    """导出完整排名（全部键，不只前 20 名），并附带各事件计数。

    排名使用与界面相同的归并排序比较器；次数相同按关键字字典序，
    因此导出的名次与界面显示一致。
    """
    import csv

    entries = rank_stats(stats, count_field)
    table = _stats_table(stats)
    written = 0
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(RANKING_FIELDS)
        for position, (key, _count) in enumerate(entries, start=1):
            stat = table.get(key)
            writer.writerow(
                (
                    position,
                    dimension,
                    key,
                    count_field,
                    stat.total,
                    stat.access_total,
                    stat.login_success,
                    stat.login_failure,
                    stat.access_success,
                    stat.access_denied,
                    stat.abnormal,
                )
            )
            written += 1
    return written


def screen_records(store, thresholds, keywords=None):
    """按阈值筛出待核查日志。

    规则（全部基于模拟日志，不代表真实攻击判定）：
    1. 某 IP 登录失败次数达到阈值 -> 该 IP 的登录失败记录；
    2. 某 IP 访问拒绝次数达到阈值 -> 该 IP 的访问拒绝记录；
    3. 某 IP 访问次数达到阈值 -> 该 IP 的访问成功/拒绝记录；
    4. 某用户异常事件次数达到阈值 -> 该用户的异常记录；
    5. 日志内容命中敏感关键词 -> 该条记录。
    同一条记录命中多条规则时合并原因，只出现一次。
    """
    ip_stats = _stats_table(collect_stats(store, "ip"))
    user_stats = _stats_table(collect_stats(store, "user"))

    keyword_list = []
    automaton = None
    if keywords:
        from .ac import ACAutomaton

        automaton = ACAutomaton(track_stats=False)
        for keyword in keywords:
            if keyword:
                automaton.add_pattern(keyword)
        automaton.build()
        keyword_list = automaton.patterns

    # 累计次数决定是否触发规则，输出的仍是该规则对应的具体日志。
    collected = []  # 按首次命中顺序
    position_table = ChainedHashTable(capacity=64, auto_resize=True)

    for record in store.records:
        reasons = []

        ip_stat = ip_stats.get(record.ip)
        if ip_stat is not None:
            if (
                record.event_type == EVENT_LOGIN_FAILURE
                and ip_stat.login_failure >= thresholds.failed_login
            ):
                reasons.append(
                    "该 IP 登录失败 %d 次（阈值 %d）"
                    % (ip_stat.login_failure, thresholds.failed_login)
                )
            if (
                record.event_type == EVENT_ACCESS_DENIED
                and ip_stat.access_denied >= thresholds.access_denied
            ):
                reasons.append(
                    "该 IP 访问拒绝 %d 次（阈值 %d）"
                    % (ip_stat.access_denied, thresholds.access_denied)
                )
            if (
                record.event_type in (EVENT_ACCESS_SUCCESS, EVENT_ACCESS_DENIED)
                and ip_stat.access_total >= thresholds.access_total
            ):
                reasons.append(
                    "该 IP 访问次数 %d 次（阈值 %d）"
                    % (ip_stat.access_total, thresholds.access_total)
                )

        user_stat = user_stats.get(record.user_id)
        if (
            user_stat is not None
            and user_stat.abnormal >= thresholds.abnormal
            and record.event_type in (EVENT_LOGIN_FAILURE, EVENT_ACCESS_DENIED)
        ):
            reasons.append(
                "该用户异常事件 %d 次（阈值 %d）"
                % (user_stat.abnormal, thresholds.abnormal)
            )

        if automaton is not None and keyword_list:
            hits = automaton.match(record.message)
            if hits:
                # 同一关键词在同一段文本可能命中多次，按关键词去重后计"命中种数"
                hit_patterns = []
                for pattern_id, _start in hits:
                    if pattern_id not in hit_patterns:
                        hit_patterns.append(pattern_id)
                if len(hit_patterns) >= thresholds.keyword_hits:
                    names = [keyword_list[index] for index in hit_patterns]
                    reasons.append("命中敏感关键词：" + "、".join(names))

        if not reasons:
            continue

        key = str(record.log_id)
        position = position_table.get(key)
        if position is None:
            position_table.put(key, len(collected))
            collected.append(Suspicion(record, reasons))
        else:
            collected[position].reasons.extend(reasons)

    ordered = merge_sort(collected, lambda a, b: log_id_compare(a.record, b.record))
    return ScreeningResult(thresholds, ordered, len(store.records), bool(keyword_list))


def export_screen_csv(path, result):
    """导出待核查记录，表头含触发原因。"""
    import csv

    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ("log_id", "timestamp", "ip", "user_id", "event_type", "reasons")
        )
        for item in result.items:
            record = item.record
            writer.writerow(
                (
                    record.log_id,
                    record.timestamp,
                    record.ip,
                    record.user_id,
                    record.event_type,
                    item.reason_text(),
                )
            )
    return len(result.items)


def summarize(store):
    """给界面用的总体摘要：[(标签, 数值), ...]。"""
    counts = store.event_type_counts()
    earliest, latest = store.time_range()
    pairs = [("日志总数", len(store))]
    for event_type, count in counts:
        pairs.append((event_display_name(event_type), count))
    pairs.append(("不同 IP 数", store.distinct_ip_count()))
    pairs.append(("不同用户数", store.distinct_user_count()))
    pairs.append(("时间范围", "%s ~ %s" % (earliest, latest) if earliest else "（空）"))
    return pairs
