"""日志索引：同时维护 IP 与用户两个散列索引。

设计要点
--------
* 一个 IP（或一个用户）可以对应很多条日志，所以散列表里存的值是"日志编号列表"，
  同一个键再次出现时是往列表里追加，而不是覆盖。
* IP 索引和用户索引使用同一种实现（线性探测或链地址），所以两边的行为一致；
  界面上切换实现后重新构建，查询结果必须完全相同。
* 两个表共享同一个 HashSpec，保证两张表使用相同的散列规则。
"""

from .hashtable import create_table
from .hashfn import HashSpec, HASH_MODE_FNV1A64


class LogIndex:
    """IP/用户双关键字索引。"""

    def __init__(
        self,
        kind="chained",
        capacity=None,
        auto_resize=True,
        hash_mode=HASH_MODE_FNV1A64,
        max_load_factor=0.75,
        enable_user_index=True,
    ):
        if capacity is None:
            capacity = 16 if auto_resize else 1024
        self.kind = kind
        self.hash_spec = HashSpec(hash_mode)
        self.auto_resize = bool(auto_resize)
        self.max_load_factor = max_load_factor
        self.initial_capacity = int(capacity)
        self.enable_user_index = bool(enable_user_index)
        self.ip_table = create_table(
            kind,
            capacity=self.initial_capacity,
            hash_spec=self.hash_spec,
            auto_resize=auto_resize,
            max_load_factor=max_load_factor,
        )
        self.user_table = (
            create_table(
                kind,
                capacity=self.initial_capacity,
                hash_spec=self.hash_spec,
                auto_resize=auto_resize,
                max_load_factor=max_load_factor,
            )
            if self.enable_user_index
            else None
        )
        self.built_records = 0

    # ---------- 构建与维护 ----------
    def build(self, records, count_metrics=True):
        """从日志序列一次性重建两个索引，返回构建的日志条数。

        count_metrics=False 时走 put_no_stats 路径，不更新任何统计字段，
        供"关闭计数"的计时实验使用；两种路径写入的索引内容完全相同。
        """
        self.ip_table.clear()
        if count_metrics:
            self.ip_table.reset_metrics()
        if self.user_table is not None:
            self.user_table.clear()
            if count_metrics:
                self.user_table.reset_metrics()
        count = 0
        for record in records:
            self.add(record, count_metrics=count_metrics)
            count += 1
        self.built_records = count
        return count

    def add(self, record, count_metrics=True):
        """新增一条日志：两个索引都把编号追加到对应键的桶里。"""
        if count_metrics:
            self.ip_table.put(record.ip, record.log_id, append=True)
            if self.user_table is not None:
                self.user_table.put(record.user_id, record.log_id, append=True)
            return
        self.ip_table.put_no_stats(record.ip, record.log_id, append=True)
        if self.user_table is not None:
            self.user_table.put_no_stats(record.user_id, record.log_id, append=True)

    def remove(self, record):
        """删除一条日志：两个索引同步移除该编号。"""
        # 移除一个编号；同键仍有其他记录时，保留该键和剩余编号。
        removed_ip = self.ip_table.remove_bucket_item(record.ip, record.log_id)
        removed_user = True
        if self.user_table is not None:
            removed_user = self.user_table.remove_bucket_item(record.user_id, record.log_id)
        return removed_ip and removed_user

    def clear(self):
        self.ip_table.clear()
        if self.user_table is not None:
            self.user_table.clear()
        self.built_records = 0

    # ---------- 查询 ----------
    def ids_for_ip(self, ip):
        """返回该 IP 的日志编号列表（内部列表，只读）；不存在时返回空列表。"""
        found, bucket = self.ip_table.find(ip)
        if not found:
            return []
        return bucket

    def ids_for_ip_no_stats(self, ip):
        """与 ids_for_ip 相同，但不更新查询统计（计时路径使用）。"""
        found, bucket = self.ip_table.find_no_stats(ip)
        if not found:
            return []
        return bucket

    def ids_for_user(self, user_id):
        if self.user_table is None:
            return []
        found, bucket = self.user_table.find(user_id)
        if not found:
            return []
        return bucket

    def count_for_ip(self, ip):
        return len(self.ids_for_ip(ip))

    def count_for_user(self, user_id):
        return len(self.ids_for_user(user_id))

    # ---------- 状态 ----------
    @property
    def ip_capacity(self):
        return self.ip_table.capacity

    @property
    def user_capacity(self):
        return self.user_table.capacity if self.user_table is not None else 0

    @property
    def distinct_ips(self):
        return len(self.ip_table)

    @property
    def distinct_users(self):
        return len(self.user_table) if self.user_table is not None else 0

    def ip_load_factor(self):
        return self.ip_table.load_factor()

    def describe(self):
        if self.kind == "linear":
            label = "线性探测"
        else:
            label = "链地址"
        mode = "自动扩容" if self.auto_resize else "固定容量"
        return "%s / %s / 容量%d" % (label, mode, self.ip_capacity)

    def table_pairs(self):
        """把两张表的关键指标整理成 (名称, 值) 列表，界面与报告共用。"""
        pairs = [
            ("索引实现", "线性探测" if self.kind == "linear" else "链地址"),
            ("IP 不同键数", self.distinct_ips),
            ("IP 表容量", self.ip_capacity),
            ("IP 表装填因子", "%.4f" % self.ip_load_factor()),
        ]
        if self.user_table is not None:
            pairs.extend(
                [
                    ("用户不同键数", self.distinct_users),
                    ("用户表容量", self.user_capacity),
                    ("用户表装填因子", "%.4f" % self.user_table.load_factor()),
                ]
            )
        else:
            pairs.append(("用户索引", "未启用（实验模式只建 IP 索引）"))
        pairs.append(("已索引日志数", self.built_records))
        return pairs
