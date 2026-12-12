"""日志仓库：保存日志列表、编号索引，并同步维护 IP/用户散列索引。

界面里"新增、删除、导入、切换索引实现"都作用在 LogStore 上，
保证列表和两个散列索引始终一致。
"""

from .hashtable import ChainedHashTable
from .logindex import LogIndex
from .config import EVENT_TYPE_NAMES


class LogStore:
    """日志与索引的统一入口。"""

    def __init__(
        self,
        index_kind="chained",
        index_capacity=None,
        auto_resize=True,
        hash_mode="fnv1a64",
    ):
        self._records = []
        # 编号 -> 记录 的小索引，用于按编号取记录（查询结果、删除同步都依赖它）
        self._by_id = ChainedHashTable(capacity=64, auto_resize=True)
        self.index = LogIndex(
            kind=index_kind,
            capacity=index_capacity,
            auto_resize=auto_resize,
            hash_mode=hash_mode,
        )
        self._next_id = 1

    # ---------- 基本信息 ----------
    @property
    def records(self):
        return self._records

    def __len__(self):
        return len(self._records)

    def __iter__(self):
        return iter(self._records)

    @property
    def next_id(self):
        return self._next_id

    def index_info(self):
        return self.index.table_pairs()

    # ---------- 增删改 ----------
    def add_record(self, record):
        """新增一条已带编号的记录。"""
        self._records.append(record)
        self._by_id.put(str(record.log_id), record)
        self.index.add(record)
        if record.log_id >= self._next_id:
            self._next_id = record.log_id + 1
        return record

    def add_records(self, records):
        for record in records:
            self.add_record(record)
        return len(records)

    def assign_id(self):
        log_id = self._next_id
        self._next_id += 1
        return log_id

    def get(self, log_id):
        return self._by_id.get(str(log_id))

    def remove_record(self, log_id):
        """按编号删除：列表、编号索引、IP/用户索引三处同步。"""
        record = self._by_id.get(str(log_id))
        if record is None:
            return False
        for position in range(len(self._records)):
            if self._records[position].log_id == log_id:
                del self._records[position]
                break
        # log_id 是稳定标识，不随列表删除后的下标变化而重新编号。
        self._by_id.remove(str(log_id))
        self.index.remove(record)
        return True

    def clear(self):
        self._records = []
        self._by_id.clear()
        self.index.clear()

    def rebuild_index(
        self,
        kind=None,
        capacity=None,
        auto_resize=None,
        hash_mode=None,
    ):
        """切换索引实现或容量后重建。返回构建耗时（秒）。"""
        import time

        if kind is None:
            kind = self.index.kind
        if auto_resize is None:
            auto_resize = self.index.auto_resize
        if hash_mode is None:
            hash_mode = self.index.hash_spec.mode
        self.index = LogIndex(
            kind=kind,
            capacity=capacity,
            auto_resize=auto_resize,
            hash_mode=hash_mode,
        )
        start = time.perf_counter()
        self.index.build(self._records)
        return time.perf_counter() - start

    # ---------- 查询 ----------
    def records_for_ip(self, ip):
        """该 IP 的全部日志，按日志编号升序。"""
        records = []
        for log_id in self.index.ids_for_ip(ip):
            record = self._by_id.get(str(log_id))
            if record is not None:
                records.append(record)
        return records

    def records_for_user(self, user_id):
        records = []
        for log_id in self.index.ids_for_user(user_id):
            record = self._by_id.get(str(log_id))
            if record is not None:
                records.append(record)
        return records

    # ---------- 简单统计 ----------
    def event_type_counts(self):
        """返回 [(事件类型, 条数), ...]，顺序固定为 config 中的顺序。"""
        counts = [0] * len(EVENT_TYPE_NAMES)
        for record in self._records:
            for index in range(len(EVENT_TYPE_NAMES)):
                if EVENT_TYPE_NAMES[index] == record.event_type:
                    counts[index] += 1
                    break
        return list(zip(EVENT_TYPE_NAMES, counts))

    def distinct_ip_count(self):
        return self.index.distinct_ips

    def distinct_user_count(self):
        return self.index.distinct_users

    def time_range(self):
        """返回最早/最晚时间字符串；空库返回 (None, None)。"""
        if not self._records:
            return None, None
        earliest = self._records[0].timestamp
        latest = self._records[0].timestamp
        for record in self._records:
            if record.timestamp < earliest:
                earliest = record.timestamp
            if record.timestamp > latest:
                latest = record.timestamp
        return earliest, latest
