"""模拟安全日志生成器，以及实验用的查询集合生成。

生成器的目标是"可复现"：同一个种子、同一组参数，永远得到同一批日志。
场景：
    uniform    IP 均匀分布：每个 IP 的访问次数大致相同
    hotspot    少量 IP 高频：约 80% 记录来自 20 个热点 IP，其余来自长尾
    collision  受控碰撞：日志分布与 uniform 相同，碰撞由实验时的"弱散列模式"造成

注意：collision 场景本身不改数据，只配合 HashSpec 的 weak_fnv_low8 模式使用，
报告中必须写明"弱散列只用于压力对照，正常功能仍用完整 FNV-1a"。
"""

import random
from datetime import datetime, timedelta

from .logmodel import LogRecord, save_logs_csv
from .config import (
    EVENT_LOGIN_SUCCESS,
    EVENT_LOGIN_FAILURE,
    EVENT_ACCESS_SUCCESS,
    EVENT_ACCESS_DENIED,
    TIMESTAMP_FORMAT,
)
from .hashtable import ChainedHashTable

HOTSPOT_IP_COUNT = 20
HOTSPOT_RECORD_SHARE = 0.80

# 事件类型 -> 可用的消息模板。模板与事件语义一致，避免"登录成功"配"密码错误"。
_MESSAGE_TEMPLATES = (
    (EVENT_LOGIN_SUCCESS, "用户 {user} 从 {ip} 登录成功"),
    (EVENT_LOGIN_SUCCESS, "登录成功，来源 {ip}，客户端 Windows/Chrome，用户 {user}"),
    (EVENT_LOGIN_FAILURE, "用户 {user} 登录失败：密码错误"),
    (EVENT_LOGIN_FAILURE, "用户 {user} 登录失败：账号不存在"),
    (EVENT_ACCESS_SUCCESS, "GET /index.html 200 用户 {user}"),
    (EVENT_ACCESS_SUCCESS, "POST /api/query 200 用户 {user}"),
    (EVENT_ACCESS_SUCCESS, "用户 {user} 查询订单列表"),
    (EVENT_ACCESS_SUCCESS, "GET /static/app.js 200 用户 {user}"),
    (EVENT_ACCESS_DENIED, "GET /admin/console 403 用户 {user} 访问被拒绝"),
    (EVENT_ACCESS_DENIED, "PUT /api/user/12 401 用户 {user}"),
    (EVENT_ACCESS_DENIED, "DELETE /api/order/88 403 用户 {user} 无权限"),
    (EVENT_ACCESS_DENIED, "检测到请求参数包含 union select，来源 {ip}"),
    (EVENT_ACCESS_DENIED, "请求路径包含 ../ 疑似目录遍历，来源 {ip}"),
    (EVENT_ACCESS_DENIED, "拦截命令执行 cmd.exe /c whoami，来源 {ip}"),
)

# 各事件类型的抽样权重
_EVENT_WEIGHTS = (
    (EVENT_LOGIN_SUCCESS, 0.42),
    (EVENT_ACCESS_SUCCESS, 0.38),
    (EVENT_LOGIN_FAILURE, 0.12),
    (EVENT_ACCESS_DENIED, 0.08),
)

_SPECIAL_USERS = ("admin", "root", "guest", "test")


def _make_ip_pool(count):
    """生成 count 个互不相同的 IPv4 地址（10.0.0.0/8 内部段）。"""
    pool = []
    for index in range(count):
        second = (index // 65536) % 256
        third = (index // 256) % 256
        fourth = index % 256
        pool.append("%d.%d.%d.%d" % (10, second, third, fourth))
    return pool


def _make_user_pool(count):
    """生成用户标识池，额外混入几个常见的高权限账号名。"""
    pool = list(_SPECIAL_USERS)
    index = 0
    while len(pool) < count:
        pool.append("u%04d" % index)
        index += 1
    return pool


def _weighted_choice(rng, pairs):
    """按权重从 (取值, 权重) 列表中抽一个。"""
    total = 0.0
    for _, weight in pairs:
        total += weight
    point = rng.random() * total
    cumulative = 0.0
    for value, weight in pairs:
        cumulative += weight
        if point < cumulative:
            return value
    return pairs[-1][0]


def _templates_for(event_type):
    selected = []
    for template_event, template in _MESSAGE_TEMPLATES:
        if template_event == event_type:
            selected.append(template)
    return selected


def _build_ip_sequence(rng, count, distinct_ips, scenario):
    """构造长度为 count 的 IP 序列，并保证 distinct_ips 个 IP 真的都出现。"""
    pool = _make_ip_pool(distinct_ips)
    if scenario == "uniform" or scenario == "collision":
        sequence = list(pool)
        while len(sequence) < count:
            sequence.append(pool[rng.randrange(distinct_ips)])
        rng.shuffle(sequence)
        return sequence[:count]

    if scenario != "hotspot":
        raise ValueError("未知场景: %r" % (scenario,))

    hotspot_count = min(HOTSPOT_IP_COUNT, distinct_ips)
    hotspots = pool[:hotspot_count]
    long_tail = pool[hotspot_count:]

    sequence = list(pool)  # 先保证每个 IP 至少出现一次
    remaining = count - len(sequence)
    if remaining < 0:
        # 记录数比不同 IP 数还少：只能从池子里不重复地取 count 个
        rng.shuffle(sequence)
        return sequence[:count]

    hot_target = int(count * HOTSPOT_RECORD_SHARE)
    extra_hot = hot_target - hotspot_count
    if extra_hot < 0:
        extra_hot = 0
    if extra_hot > remaining:
        extra_hot = remaining

    for _ in range(extra_hot):
        sequence.append(hotspots[rng.randrange(hotspot_count)])
    rest_extra = remaining - extra_hot
    for _ in range(rest_extra):
        if long_tail:
            sequence.append(long_tail[rng.randrange(len(long_tail))])
        else:
            sequence.append(hotspots[rng.randrange(hotspot_count)])
    rng.shuffle(sequence)
    return sequence[:count]


def generate_logs(
    count,
    seed,
    scenario="uniform",
    distinct_ips=None,
    start_id=1,
    start_time="2026-12-01 00:00:00",
    step_seconds=9,
    distinct_users=None,
):
    """生成 count 条模拟日志，返回 LogRecord 列表。

    distinct_ips 默认取 count/10（与交接文档的实验矩阵一致），生成后可以
    用 actual_distinct_ip_count 校验。
    """
    if count <= 0:
        return []
    if distinct_ips is None:
        distinct_ips = max(1, count // 10)
    if distinct_ips > count:
        distinct_ips = count
    if distinct_users is None:
        distinct_users = max(8, distinct_ips // 4)

    rng = random.Random(seed)
    ip_sequence = _build_ip_sequence(rng, count, distinct_ips, scenario)
    user_pool = _make_user_pool(max(distinct_users, len(_SPECIAL_USERS)))

    time_cursor = datetime.strptime(start_time, TIMESTAMP_FORMAT)
    records = []
    for index in range(count):
        ip = ip_sequence[index]
        event_type = _weighted_choice(rng, _EVENT_WEIGHTS)
        templates = _templates_for(event_type)
        template = templates[rng.randrange(len(templates))]
        # 失败/拒绝场景更偏向高权限账号名，贴近真实审计日志
        if event_type in (EVENT_LOGIN_FAILURE, EVENT_ACCESS_DENIED) and rng.random() < 0.35:
            user = _SPECIAL_USERS[rng.randrange(len(_SPECIAL_USERS))]
        else:
            user = user_pool[rng.randrange(len(user_pool))]
        message = template.format(user=user, ip=ip)
        records.append(
            LogRecord(
                log_id=start_id + index,
                timestamp=time_cursor.strftime(TIMESTAMP_FORMAT),
                ip=ip,
                user_id=user,
                event_type=event_type,
                message=message,
            )
        )
        time_cursor += timedelta(seconds=rng.randint(0, step_seconds))
    return records


def actual_distinct_ip_count(records):
    """用自行实现的散列表统计实际不同 IP 数（不使用 set）。"""
    table = ChainedHashTable(capacity=64, auto_resize=True)
    for record in records:
        table.put(record.ip, True)
    return len(table)


def hotspot_share(records, hotspot_ips):
    """热点 IP 记录占比，用于校验生成结果。"""
    if not records:
        return 0.0
    hotspot_table = ChainedHashTable(capacity=32, auto_resize=True)
    for ip in hotspot_ips:
        hotspot_table.put(ip, True)
    hits = 0
    for record in records:
        if hotspot_table.contains(record.ip):
            hits += 1
    return hits / len(records)


def ip_frequency_table(records):
    """返回 IP 频次散列表（值为次数），实验中用来核对分布与生成查询集合。"""
    table = ChainedHashTable(capacity=max(16, len(records) // 8), auto_resize=True)
    for record in records:
        found, count = table.find(record.ip)
        if found:
            table.put(record.ip, count + 1)
        else:
            table.put(record.ip, 1)
    return table


def generate_and_save(path, count, seed, scenario="uniform", distinct_ips=None):
    """生成并写成 CSV，返回 (records, 实际不同 IP 数)。"""
    records = generate_logs(count, seed, scenario=scenario, distinct_ips=distinct_ips)
    save_logs_csv(path, records)
    return records, actual_distinct_ip_count(records)


# ---------------- 实验查询集合 ----------------

# 文档/测试专用网段（RFC 5737），保证不会与生成器使用的 10.0.0.0/8 重名
_FAILED_IP_PREFIXES = ("198.51.100", "198.51.101", "203.0.113")


def make_ip_query_set(records, success_count, fail_count, seed):
    """生成成功查询与失败查询的关键字列表。

    成功查询按"当前场景的访问分布"抽取：随机取一条日志再取它的 IP，
    访问次数多的 IP 自然被抽中的概率大。
    失败查询从文档网段里生成，并用自行实现的散列表确认确实不在数据集中。
    """
    rng = random.Random(seed)
    success = []
    for _ in range(success_count):
        success.append(records[rng.randrange(len(records))].ip)

    existing = ChainedHashTable(capacity=max(16, len(records) // 8), auto_resize=True)
    for record in records:
        existing.put(record.ip, True)

    failed = []
    attempts = 0
    while len(failed) < fail_count and attempts < fail_count * 200:
        attempts += 1
        prefix = _FAILED_IP_PREFIXES[rng.randrange(len(_FAILED_IP_PREFIXES))]
        ip = prefix + ".%d" % rng.randrange(256)
        if not existing.contains(ip):
            failed.append(ip)
    return success, failed


def make_user_query_set(records, success_count, fail_count, seed):
    """用户维度的查询集合，用于两个索引的功能一致性测试。"""
    rng = random.Random(seed)
    success = []
    for _ in range(success_count):
        success.append(records[rng.randrange(len(records))].user_id)
    existing = ChainedHashTable(capacity=64, auto_resize=True)
    for record in records:
        existing.put(record.user_id, True)
    failed = []
    while len(failed) < fail_count:
        candidate = "ghost_%05d" % rng.randrange(100000)
        if not existing.contains(candidate):
            failed.append(candidate)
    return success, failed
