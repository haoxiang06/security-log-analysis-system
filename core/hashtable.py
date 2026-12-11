"""两种散列表：开地址法（线性探测）与闭地址法（链地址法）。

两种实现提供一致的接口：
    put(key, value, append=False) -> bool      插入/更新，返回是否为新键
    find(key) -> (found, value)                 查找，找不到时 value 为 None
    get(key, default=None)                      简化版查找
    remove(key) -> bool                         按键删除
    remove_bucket_item(key, item) -> bool       从"键 -> 列表"的桶里移除一个元素
    contains(key)                               是否存在
    keys() / items()                            遍历
    __len__                                     不同键数量
    capacity / load_factor()                    容量与当前装填因子

统计口径（写进实验 CSV 的就是这些字段）：
    new_key_inserts            新键插入次数（重复键更新不计入）
    update_inserts             重复键更新次数
    collision_inserts          新键插入过程中至少比较过一个"不等键"的次数，即冲突次数
    collision_key_compares     新键插入过程中"不相等关键字比较"的总次数
    insert_probes              新键插入的探查槽位/链节点总数
    successful_key_compares    成功查询累计的相等比较次数
    failed_key_compares        失败查询累计的相等比较次数
    平均查找长度 ASL 定义为"一次查询中关键字相等比较的平均次数"，成功与失败分开统计。

约定：只有"新键插入"才可能产生冲突比较；同一个键再次 put 属于更新，
它的探查计入 update_inserts，不计入冲突次数，避免把重复键更新误当成冲突。
"""

from .hashfn import HashSpec, HASH_MODE_FNV1A64

# 线性探测的槽位状态
STATE_EMPTY = 0
STATE_OCCUPIED = 1
STATE_TOMBSTONE = 2


class HashTableError(Exception):
    """散列表相关错误的基类。"""


class CapacityExhausted(HashTableError):
    """固定容量模式下，表已没有可用槽位（线性探测整圈无空位/可复用墓碑）。"""


def is_prime(number):
    """朴素试除法判断质数，只用于挑选扩容后的容量。"""
    if number < 2:
        return False
    if number % 2 == 0:
        return number == 2
    divisor = 3
    while divisor * divisor <= number:
        if number % divisor == 0:
            return False
        divisor += 2
    return True


def next_prime(number):
    """返回不小于 number 的最小质数。"""
    candidate = max(2, int(number))
    if candidate <= 2:
        return 2
    if candidate % 2 == 0:
        candidate += 1
    while not is_prime(candidate):
        candidate += 2
    return candidate


class HashMetrics:
    """散列表运行统计，单位都是"次"或"个"。"""

    __slots__ = (
        "new_key_inserts",
        "update_inserts",
        "collision_inserts",
        "collision_key_compares",
        "insert_probes",
        "max_insert_probes",
        "successful_queries",
        "successful_key_compares",
        "successful_probes",
        "failed_queries",
        "failed_key_compares",
        "failed_probes",
        "removals",
        "failed_removals",
        "remove_probes",
        "resizes",
        "cleanup_rebuilds",
        "rehash_moves",
    )

    # 导出 CSV 时的字段顺序
    FIELDS = (
        "new_key_inserts",
        "update_inserts",
        "collision_inserts",
        "collision_key_compares",
        "insert_probes",
        "max_insert_probes",
        "successful_queries",
        "successful_key_compares",
        "successful_probes",
        "failed_queries",
        "failed_key_compares",
        "failed_probes",
        "removals",
        "failed_removals",
        "remove_probes",
        "resizes",
        "cleanup_rebuilds",
        "rehash_moves",
    )

    def __init__(self):
        self.reset()

    def reset(self):
        for name in self.FIELDS:
            setattr(self, name, 0)

    def as_pairs(self):
        """按固定顺序返回 (字段名, 值) 列表，便于写 CSV。"""
        return [(name, getattr(self, name)) for name in self.FIELDS]


class HashTableBase:
    """两种散列表的公共部分。子类必须实现 _locate / put / remove 等。"""

    kind = "base"

    def __init__(
        self,
        capacity=16,
        hash_spec=None,
        auto_resize=True,
        max_load_factor=0.75,
        min_capacity=8,
    ):
        if capacity < 1:
            raise ValueError("容量至少为 1")
        if not (0.0 < max_load_factor <= 1.0):
            raise ValueError("装填因子上限必须在 (0, 1] 之间")
        self._capacity = int(capacity)
        self.hash_spec = hash_spec if hash_spec is not None else HashSpec(HASH_MODE_FNV1A64)
        self.auto_resize = bool(auto_resize)
        self.max_load_factor = float(max_load_factor)
        self.min_capacity = int(min_capacity)
        self.metrics = HashMetrics()

    # ---------- 基本属性 ----------
    @property
    def capacity(self):
        return self._capacity

    @property
    def size(self):
        """不同键的数量。"""
        return self._size

    def __len__(self):
        return self._size

    def load_factor(self):
        """装填因子 = 不同键数 / 容量。"""
        return self._size / self._capacity

    def reset_metrics(self):
        self.metrics.reset()

    # ---------- 子类实现的接口 ----------
    def put(self, key, value, append=False):
        raise NotImplementedError

    def find(self, key):
        raise NotImplementedError

    def remove(self, key):
        raise NotImplementedError

    def keys(self):
        raise NotImplementedError

    def items(self):
        raise NotImplementedError

    def clear(self):
        raise NotImplementedError

    def check_invariants(self):
        """结构自检，供测试使用；返回 True 或抛出 AssertionError。"""
        raise NotImplementedError

    # ---------- 公共辅助 ----------
    def contains(self, key):
        found, _ = self.find(key)
        return found

    def get(self, key, default=None):
        found, value = self.find(key)
        return value if found else default

    def remove_bucket_item(self, key, item):
        """把列表桶里的某个元素删掉；桶空了就一起删键。

        日志索引的"删除一条日志"用它来同步 IP/用户两个索引。
        """
        found, bucket = self.find(key)
        if not found:
            return False
        for position in range(len(bucket)):
            if bucket[position] == item:
                del bucket[position]
                if not bucket:
                    self.remove(key)
                return True
        return False

    def _grow_capacity(self, needed):
        """扩容后的容量：至少是需要的两倍，并取质数。"""
        target = max(self.min_capacity, self._capacity * 2, int(needed))
        return next_prime(target)


class LinearProbingHashTable(HashTableBase):
    """开地址法：线性探测 + 墓碑删除。

    槽位状态：EMPTY 从未使用，OCCUPIED 有效，TOMBSTONE 删除后留下的墓碑。
    查找遇到 EMPTY 才能判定"不存在"，墓碑不能中断查找，否则会把同一聚集
    后面的键漏掉。
    """

    kind = "linear"

    def __init__(
        self,
        capacity=16,
        hash_spec=None,
        auto_resize=True,
        max_load_factor=0.75,
        min_capacity=8,
        tombstone_limit=0.15,
    ):
        super().__init__(capacity, hash_spec, auto_resize, max_load_factor, min_capacity)
        self.tombstone_limit = float(tombstone_limit)
        self._keys = [None] * self._capacity
        self._values = [None] * self._capacity
        self._state = [STATE_EMPTY] * self._capacity
        self._size = 0
        self._used = 0  # OCCUPIED + TOMBSTONE，用于判断"整表是否还有位置"

    # ---------- 内部探查 ----------
    def _locate(self, key):
        """线性探查 key。

        返回 (found_index, insert_index, key_compares, probes)：
            found_index >= 0  找到，值在 values[found_index]
            insert_index >= 0 没找到时，新键应放的位置（优先复用第一个墓碑）
            insert_index == -1 整圈既没有空位也没有墓碑，容量耗尽
        探查最多走满一整圈（capacity 步），必然终止，不会死循环。
        """
        capacity = self._capacity
        index = self.hash_spec.bucket_index(key, capacity)
        first_tombstone = -1
        compares = 0
        probes = 0
        for _ in range(capacity):
            probes += 1
            state = self._state[index]
            if state == STATE_OCCUPIED:
                compares += 1
                if self._keys[index] == key:
                    return index, index, compares, probes
            elif state == STATE_TOMBSTONE:
                # 先记下可复用的位置；后面可能还有同名键，不能在墓碑处停下。
                if first_tombstone < 0:
                    first_tombstone = index
            else:  # STATE_EMPTY
                return -1, (first_tombstone if first_tombstone >= 0 else index), compares, probes
            index += 1
            if index == capacity:
                # 到数组末尾后从头继续，外层循环保证最多查一圈。
                index = 0
        # 走满一圈：没有空位。若有墓碑可以复用，否则真的放不下。
        return -1, first_tombstone, compares, probes

    def _locate_no_stats(self, key):
        """与 _locate 相同的探查逻辑，但不累加任何计数（供计时路径使用）。

        返回 (found_index, insert_index)，语义同 _locate 的前两项。
        """
        capacity = self._capacity
        index = self.hash_spec.bucket_index(key, capacity)
        first_tombstone = -1
        for _ in range(capacity):
            state = self._state[index]
            if state == STATE_OCCUPIED:
                if self._keys[index] == key:
                    return index, index
            elif state == STATE_TOMBSTONE:
                if first_tombstone < 0:
                    first_tombstone = index
            else:  # STATE_EMPTY
                return -1, (first_tombstone if first_tombstone >= 0 else index)
            index += 1
            if index == capacity:
                index = 0
        return -1, first_tombstone

    def find_no_stats(self, key):
        """查找，但不更新任何统计字段，也不累加比较/探查计数。"""
        found_index, _ = self._locate_no_stats(key)
        if found_index >= 0:
            return True, self._values[found_index]
        return False, None

    def put_no_stats(self, key, value, append=False):
        """插入/更新，但不更新统计字段（build 计时路径使用）。"""
        found_index, insert_index = self._locate_no_stats(key)
        if found_index >= 0:
            if append:
                bucket = self._values[found_index]
                if not isinstance(bucket, list):
                    raise TypeError("append=True 要求该键原来的值就是 list")
                bucket.append(value)
            else:
                self._values[found_index] = value
            return False

        if insert_index < 0:
            if not self.auto_resize:
                raise CapacityExhausted(
                    "线性探测表容量耗尽：容量=%d，已有键=%d" % (self._capacity, self._size)
                )
            self._rebuild(self._grow_capacity(self._size + 1), count_metrics=False)
            found_index, insert_index = self._locate_no_stats(key)
            if insert_index < 0:
                raise CapacityExhausted("线性探测表扩容后仍无空位")

        if self.auto_resize:
            tombs = self._used - self._size
            need_grow = (self._size + 1) > self._capacity * self.max_load_factor
            need_clean = tombs > self._capacity * self.tombstone_limit
            if need_grow or need_clean:
                new_capacity = self._grow_capacity(self._size + 1) if need_grow else self._capacity
                self._rebuild(new_capacity, count_metrics=False)
                found_index, insert_index = self._locate_no_stats(key)
                if found_index >= 0:
                    self._values[found_index] = value
                    return False
                if insert_index < 0:
                    raise CapacityExhausted("线性探测表重建后仍无空位")

        slot_was_tombstone = self._state[insert_index] == STATE_TOMBSTONE
        self._keys[insert_index] = key
        self._values[insert_index] = [value] if append else value
        self._state[insert_index] = STATE_OCCUPIED
        self._size += 1
        if not slot_was_tombstone:
            self._used += 1
        return True

    # ---------- 写入 ----------
    def put(self, key, value, append=False):
        found_index, insert_index, compares, probes = self._locate(key)

        if found_index >= 0:
            if append:
                bucket = self._values[found_index]
                if not isinstance(bucket, list):
                    raise TypeError("append=True 要求该键原来的值就是 list")
                bucket.append(value)
            else:
                self._values[found_index] = value
            self.metrics.update_inserts += 1
            self.metrics.insert_probes += probes
            return False

        if insert_index < 0:
            # 整圈既没有空位也没有墓碑。日常模式先扩容，固定容量模式明确报错。
            if not self.auto_resize:
                raise CapacityExhausted(
                    "线性探测表容量耗尽：容量=%d，已有键=%d" % (self._capacity, self._size)
                )
            self._rebuild(self._grow_capacity(self._size + 1))
            found_index, insert_index, compares, probes = self._locate(key)
            if insert_index < 0:
                raise CapacityExhausted("线性探测表扩容后仍无空位")

        if self.auto_resize:
            tombs = self._used - self._size
            need_grow = (self._size + 1) > self._capacity * self.max_load_factor
            need_clean = tombs > self._capacity * self.tombstone_limit
            if need_grow or need_clean:
                # 墓碑过多时至少恢复成原来的容量，避免删除-插入循环后表变"假满"。
                new_capacity = self._grow_capacity(self._size + 1) if need_grow else self._capacity
                self._rebuild(new_capacity)
                found_index, insert_index, compares, probes = self._locate(key)
                if found_index >= 0:  # 理论上不会发生，防御性处理
                    self._values[found_index] = value
                    self.metrics.update_inserts += 1
                    return False
                if insert_index < 0:
                    raise CapacityExhausted("线性探测表重建后仍无空位")

        slot_was_tombstone = self._state[insert_index] == STATE_TOMBSTONE
        self._keys[insert_index] = key
        self._values[insert_index] = [value] if append else value
        self._state[insert_index] = STATE_OCCUPIED
        self._size += 1
        if not slot_was_tombstone:
            self._used += 1

        self.metrics.new_key_inserts += 1
        self.metrics.insert_probes += probes
        if compares > 0:
            self.metrics.collision_inserts += 1
            self.metrics.collision_key_compares += compares
        if probes > self.metrics.max_insert_probes:
            self.metrics.max_insert_probes = probes
        return True

    # ---------- 查询 ----------
    def find(self, key):
        found_index, _, compares, probes = self._locate(key)
        if found_index >= 0:
            self.metrics.successful_queries += 1
            self.metrics.successful_key_compares += compares
            self.metrics.successful_probes += probes
            return True, self._values[found_index]
        self.metrics.failed_queries += 1
        self.metrics.failed_key_compares += compares
        self.metrics.failed_probes += probes
        return False, None

    # ---------- 删除 ----------
    def remove(self, key):
        found_index, _, _, probes = self._locate(key)
        self.metrics.remove_probes += probes
        if found_index < 0:
            self.metrics.failed_removals += 1
            return False
        self._state[found_index] = STATE_TOMBSTONE
        self._keys[found_index] = None
        self._values[found_index] = None
        self._size -= 1
        self.metrics.removals += 1
        return True

    # ---------- 遍历与维护 ----------
    def keys(self):
        result = []
        for index in range(self._capacity):
            if self._state[index] == STATE_OCCUPIED:
                result.append(self._keys[index])
        return result

    def items(self):
        result = []
        for index in range(self._capacity):
            if self._state[index] == STATE_OCCUPIED:
                result.append((self._keys[index], self._values[index]))
        return result

    def clear(self):
        self._keys = [None] * self._capacity
        self._values = [None] * self._capacity
        self._state = [STATE_EMPTY] * self._capacity
        self._size = 0
        self._used = 0

    def force_resize(self, new_capacity):
        """外部指定容量重建（实验里用来构造固定装填因子）。"""
        if new_capacity < 1:
            raise ValueError("容量至少为 1")
        self._rebuild(int(new_capacity))

    def _rebuild(self, new_capacity, count_metrics=True):
        """扩容/清理重建：把现有 OCCUPIED 键重新散列到新数组。"""
        old_items = self.items()
        old_capacity = self._capacity
        self._capacity = int(new_capacity)
        self._keys = [None] * self._capacity
        self._values = [None] * self._capacity
        self._state = [STATE_EMPTY] * self._capacity
        self._size = 0
        self._used = 0
        for key, value in old_items:
            self._insert_without_metrics(key, value)
        if count_metrics:
            if int(new_capacity) == old_capacity:
                self.metrics.cleanup_rebuilds += 1
            else:
                self.metrics.resizes += 1
            self.metrics.rehash_moves += len(old_items)

    def _insert_without_metrics(self, key, value):
        """重建内部使用：不修改插入统计，避免把搬运算成用户插入。"""
        capacity = self._capacity
        index = self.hash_spec.bucket_index(key, capacity)
        for _ in range(capacity):
            if self._state[index] != STATE_OCCUPIED:
                self._keys[index] = key
                self._values[index] = value
                self._state[index] = STATE_OCCUPIED
                self._size += 1
                self._used += 1
                return
            index += 1
            if index == capacity:
                index = 0
        raise CapacityExhausted("重建时容量不足")

    # ---------- 诊断 ----------
    def tombstone_count(self):
        return self._used - self._size

    def occupied_slots(self):
        return self._size

    def cluster_statistics(self):
        """返回 (最长连续占用簇长度, 簇个数)，用于报告分析聚集现象。"""
        capacity = self._capacity
        if self._size == 0:
            return 0, 0
        # 找到一个 EMPTY 槽位作为起点，避免把首尾相连的簇算成两段
        start = -1
        for index in range(capacity):
            if self._state[index] != STATE_OCCUPIED:
                start = index
                break
        if start < 0:  # 整表占满
            return capacity, 1
        longest = 0
        run = 0
        clusters = 0
        for step in range(1, capacity + 1):
            index = (start + step) % capacity
            if self._state[index] == STATE_OCCUPIED:
                run += 1
                if run > longest:
                    longest = run
            else:
                if run > 0:
                    clusters += 1
                    run = 0
        if run > 0:
            clusters += 1
            if run > longest:
                longest = run
        return longest, clusters

    def check_invariants(self):
        occupied = 0
        tombstones = 0
        for index in range(self._capacity):
            state = self._state[index]
            if state == STATE_OCCUPIED:
                occupied += 1
                assert self._keys[index] is not None, "占用的槽位必须有键"
            elif state == STATE_TOMBSTONE:
                tombstones += 1
                assert self._keys[index] is None, "墓碑槽位不应保留键"
                assert self._values[index] is None, "墓碑槽位不应保留值"
            else:
                assert self._keys[index] is None, "空槽位不应有键"
        assert occupied == self._size, "size 与实际占用不一致"
        assert tombstones + occupied == self._used, "used 统计不一致"
        assert self._used <= self._capacity, "used 不能超过容量"
        return True


class HashNode:
    """链地址法的链表结点。"""

    __slots__ = ("key", "value", "next")

    def __init__(self, key, value, next_node=None):
        self.key = key
        self.value = value
        self.next = next_node


class ChainedHashTable(HashTableBase):
    """闭地址法：每个桶挂一条链表。

    删除直接摘链，不需要墓碑；代价是结点对象额外占用内存，
    以及查找时要沿链表逐个比较关键字。
    """

    kind = "chained"

    def __init__(
        self,
        capacity=16,
        hash_spec=None,
        auto_resize=True,
        max_load_factor=0.75,
        min_capacity=8,
    ):
        super().__init__(capacity, hash_spec, auto_resize, max_load_factor, min_capacity)
        self._buckets = [None] * self._capacity
        self._size = 0

    # ---------- 内部 ----------
    def _bucket_of(self, key):
        return self.hash_spec.bucket_index(key, self._capacity)

    def _walk(self, key):
        """沿桶链表查找，返回 (前驱结点, 当前结点, 比较次数, 探查节点数)。"""
        index = self._bucket_of(key)
        previous = None
        node = self._buckets[index]
        compares = 0
        probes = 0
        while node is not None:
            probes += 1
            compares += 1
            if node.key == key:
                return previous, node, compares, probes
            previous = node
            node = node.next
        return previous, None, compares, probes

    # ---------- 写入 ----------
    def put(self, key, value, append=False):
        if not isinstance(key, str):
            raise TypeError("散列表的键必须是 str")
        index = self._bucket_of(key)
        node = self._buckets[index]
        compares = 0
        probes = 0
        while node is not None:
            probes += 1
            compares += 1
            if node.key == key:
                if append:
                    if not isinstance(node.value, list):
                        raise TypeError("append=True 要求该键原来的值就是 list")
                    node.value.append(value)
                else:
                    node.value = value
                self.metrics.update_inserts += 1
                self.metrics.insert_probes += probes
                return False
            node = node.next

        if self.auto_resize and (self._size + 1) > self._capacity * self.max_load_factor:
            self._rebuild(self._grow_capacity(self._size + 1))
            # 重建后桶下标改变，需要重新定位
            index = self._bucket_of(key)
            node = self._buckets[index]
            compares = 0
            probes = 0
            while node is not None:
                probes += 1
                compares += 1
                if node.key == key:
                    if append:
                        node.value.append(value)
                    else:
                        node.value = value
                    self.metrics.update_inserts += 1
                    self.metrics.insert_probes += probes
                    return False
                node = node.next

        self._buckets[index] = HashNode(key, [value] if append else value, self._buckets[index])
        self._size += 1
        self.metrics.new_key_inserts += 1
        self.metrics.insert_probes += probes
        if compares > 0:
            self.metrics.collision_inserts += 1
            self.metrics.collision_key_compares += compares
        if probes > self.metrics.max_insert_probes:
            self.metrics.max_insert_probes = probes
        return True

    # ---------- 查询 ----------
    def find(self, key):
        _, node, compares, probes = self._walk(key)
        if node is not None:
            self.metrics.successful_queries += 1
            self.metrics.successful_key_compares += compares
            self.metrics.successful_probes += probes
            return True, node.value
        self.metrics.failed_queries += 1
        self.metrics.failed_key_compares += compares
        self.metrics.failed_probes += probes
        return False, None

    def find_no_stats(self, key):
        """查找，但不更新统计字段、不累加比较计数。"""
        node = self._buckets[self._bucket_of(key)]
        while node is not None:
            if node.key == key:
                return True, node.value
            node = node.next
        return False, None

    def put_no_stats(self, key, value, append=False):
        """插入/更新，但不更新统计字段（build 计时路径使用）。"""
        if not isinstance(key, str):
            raise TypeError("散列表的键必须是 str")
        index = self._bucket_of(key)
        node = self._buckets[index]
        while node is not None:
            if node.key == key:
                if append:
                    if not isinstance(node.value, list):
                        raise TypeError("append=True 要求该键原来的值就是 list")
                    node.value.append(value)
                else:
                    node.value = value
                return False
            node = node.next

        if self.auto_resize and (self._size + 1) > self._capacity * self.max_load_factor:
            self._rebuild(self._grow_capacity(self._size + 1), count_metrics=False)
            index = self._bucket_of(key)
            node = self._buckets[index]
            while node is not None:
                if node.key == key:
                    if append:
                        node.value.append(value)
                    else:
                        node.value = value
                    return False
                node = node.next

        self._buckets[index] = HashNode(key, [value] if append else value, self._buckets[index])
        self._size += 1
        return True

    # ---------- 删除 ----------
    def remove(self, key):
        previous, node, _, probes = self._walk(key)
        self.metrics.remove_probes += probes
        if node is None:
            self.metrics.failed_removals += 1
            return False
        index = self._bucket_of(key)
        if previous is None:
            self._buckets[index] = node.next
        else:
            previous.next = node.next
        node.next = None
        self._size -= 1
        self.metrics.removals += 1
        return True

    # ---------- 遍历与维护 ----------
    def keys(self):
        result = []
        for index in range(self._capacity):
            node = self._buckets[index]
            while node is not None:
                result.append(node.key)
                node = node.next
        return result

    def items(self):
        result = []
        for index in range(self._capacity):
            node = self._buckets[index]
            while node is not None:
                result.append((node.key, node.value))
                node = node.next
        return result

    def clear(self):
        self._buckets = [None] * self._capacity
        self._size = 0

    def force_resize(self, new_capacity):
        if new_capacity < 1:
            raise ValueError("容量至少为 1")
        self._rebuild(int(new_capacity))

    def _rebuild(self, new_capacity, count_metrics=True):
        old_items = self.items()
        old_capacity = self._capacity
        self._capacity = int(new_capacity)
        self._buckets = [None] * self._capacity
        self._size = 0
        for key, value in old_items:
            index = self.hash_spec.bucket_index(key, self._capacity)
            self._buckets[index] = HashNode(key, value, self._buckets[index])
            self._size += 1
        if count_metrics:
            if int(new_capacity) == old_capacity:
                self.metrics.cleanup_rebuilds += 1
            else:
                self.metrics.resizes += 1
            self.metrics.rehash_moves += len(old_items)

    # ---------- 诊断 ----------
    def used_buckets(self):
        used = 0
        for index in range(self._capacity):
            if self._buckets[index] is not None:
                used += 1
        return used

    def chain_statistics(self):
        """返回 (最长链长度, 非空桶数, 非空桶平均链长)。"""
        longest = 0
        used = 0
        for index in range(self._capacity):
            length = 0
            node = self._buckets[index]
            while node is not None:
                length += 1
                node = node.next
            if length:
                used += 1
                if length > longest:
                    longest = length
        average = (self._size / used) if used else 0.0
        return longest, used, average

    def check_invariants(self):
        counted = 0
        for index in range(self._capacity):
            node = self._buckets[index]
            while node is not None:
                counted += 1
                assert node.key is not None
                node = node.next
        assert counted == self._size, "size 与链表结点总数不一致"
        return True


def create_table(kind, capacity=16, hash_spec=None, auto_resize=True, max_load_factor=0.75):
    """按名称创建散列表，界面和实验共用。"""
    if kind == "linear":
        return LinearProbingHashTable(
            capacity=capacity,
            hash_spec=hash_spec,
            auto_resize=auto_resize,
            max_load_factor=max_load_factor,
        )
    if kind == "chained":
        return ChainedHashTable(
            capacity=capacity,
            hash_spec=hash_spec,
            auto_resize=auto_resize,
            max_load_factor=max_load_factor,
        )
    raise ValueError("未知散列表类型: %r" % (kind,))


TABLE_KIND_TABLE = (("linear", "线性探测（开地址）"), ("chained", "链地址（闭地址）"))


def table_kind_display(kind):
    for name, display in TABLE_KIND_TABLE:
        if name == kind:
            return display
    return kind
