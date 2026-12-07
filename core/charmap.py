"""自行实现的链地址字符映射（单字符 -> 整数/对象）。

AC 自动机的孩子表和转移缓存都用它。这里不用 dict：
每个桶是一条单向链表，结点是普通对象，冲突时沿链比较字符。
容量小（默认 8），装填因子超过 0.75 时按 2 倍扩容并重新散列。
散列函数是 ord(字符) * 常量，只用于这个小映射，与日志索引的 FNV-1a 分开。
"""


class _Entry:
    __slots__ = ("key", "value", "next")

    def __init__(self, key, value, next_entry=None):
        self.key = key
        self.value = value
        self.next = next_entry


class CharMap:
    """字符键的链地址散列映射。"""

    __slots__ = ("_buckets", "_size", "_capacity")

    def __init__(self, capacity=8):
        if capacity < 1:
            capacity = 1
        self._capacity = capacity
        self._buckets = [None] * capacity
        self._size = 0

    def __len__(self):
        return self._size

    @property
    def capacity(self):
        return self._capacity

    def _index(self, key):
        # ord(key) 对单个字符有效；* 2654435761 让相邻字符落到不同桶
        return ((ord(key) * 2654435761) & 0xFFFFFFFF) % self._capacity

    def get(self, key, default=None):
        node = self._buckets[self._index(key)]
        while node is not None:
            if node.key == key:
                return node.value
            node = node.next
        return default

    def put(self, key, value):
        """插入或更新；返回 True 表示新增。"""
        index = self._index(key)
        node = self._buckets[index]
        while node is not None:
            if node.key == key:
                node.value = value
                return False
            node = node.next
        self._buckets[index] = _Entry(key, value, self._buckets[index])
        self._size += 1
        if self._size > self._capacity * 3 // 4:
            self._rebuild(self._capacity * 2)
        return True

    def _rebuild(self, new_capacity):
        old_entries = self.items()
        self._capacity = new_capacity
        self._buckets = [None] * new_capacity
        self._size = 0
        for key, value in old_entries:
            index = self._index(key)
            self._buckets[index] = _Entry(key, value, self._buckets[index])
            self._size += 1

    def items(self):
        result = []
        for index in range(self._capacity):
            node = self._buckets[index]
            while node is not None:
                result.append((node.key, node.value))
                node = node.next
        return result

    def keys(self):
        return [key for key, _value in self.items()]

    def contains(self, key):
        sentinel = object()
        return self.get(key, sentinel) is not sentinel
