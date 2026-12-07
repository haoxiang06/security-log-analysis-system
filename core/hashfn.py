"""64 位 FNV-1a 散列函数（自行实现，不调用内置 hash()）。

设计说明
--------
1. FNV-1a 对"字节"运算：先把字符串按 UTF-8 编码成字节串，再逐字节执行
       h = (h XOR byte) * FNV_PRIME  (mod 2^64)
   初值与质数都是 FNV 规范中的固定常量，因此同一个字符串在任何进程、任何一次
   运行中都得到完全相同的 64 位结果，不受 Python 的哈希随机化影响。

2. 散列值到桶下标的映射单独抽出来（bucket_index）：
   默认模式先做一次固定的整数混淆（splitmix64 finalizer），再对容量取模。
   原因是实验中的容量由 ceil(U/装填因子) 算出，往往不是质数，直接取模会让
   结果的低位起决定作用；混淆步骤是纯整数运算、没有随机性，仍属"自行实现"。

3. 弱散列实验模式（weak_fnv_low8）只保留 FNV-1a 结果的低 8 位，再按比例映射
   到 [0, capacity)。这样最多只有 256 个不同的散列值，用来构造"大量不同键发生
   碰撞"的对照场景。它只用于实验，正常功能一律使用完整 64 位。

注意：本模块不做缓存，也不使用 dict/set，保证散列计算本身可被审计。
"""

MASK64 = 0xFFFFFFFFFFFFFFFF

# FNV-1a 64 位规范常量
FNV_OFFSET_BASIS_64 = 0xCBF29CE484222325
FNV_PRIME_64 = 0x100000001B3

HASH_MODE_FNV1A64 = "fnv1a64"
HASH_MODE_WEAK_LOW8 = "weak_fnv_low8"


class HashModeError(ValueError):
    """散列模式名称非法。"""


def fnv1a_64(data):
    """对 bytes 计算 64 位 FNV-1a。

    参数 data 必须是 bytes 或 bytearray（UTF-8 编码后的结果）。
    """
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("fnv1a_64 只接受 bytes/bytearray，请先做 UTF-8 编码")
    h = FNV_OFFSET_BASIS_64
    for byte in data:
        h ^= byte
        h = (h * FNV_PRIME_64) & MASK64
    return h


def fnv1a_64_text(text):
    """对字符串计算 64 位 FNV-1a：内部先按 UTF-8 编码。

    中文一个汉字在 UTF-8 下占 3 个字节，所以中文键的散列过程比 ASCII 稍慢，
    但结果稳定。
    """
    if not isinstance(text, str):
        raise TypeError("fnv1a_64_text 只接受 str")
    return fnv1a_64(text.encode("utf-8"))


def avalanche_64(value):
    """splitmix64 的收尾混淆函数。

    输入输出都是 64 位无符号整数，作用是让 64 个比特都充分参与运算，
    这样对非质数容量取模时分布依然均匀。
    """
    x = value & MASK64
    x ^= x >> 30
    x = (x * 0xBF58476D1CE4E5B9) & MASK64
    x ^= x >> 27
    x = (x * 0x94D049BB133111EB) & MASK64
    x ^= x >> 31
    return x


class HashSpec:
    """散列函数 + 桶下标映射的组合。

    两种散列表都持有同一个 HashSpec，从而保证"同一份数据、同一种模式"下
    两种实现的键分布完全可比。
    """

    __slots__ = ("mode",)

    def __init__(self, mode=HASH_MODE_FNV1A64):
        if mode != HASH_MODE_FNV1A64 and mode != HASH_MODE_WEAK_LOW8:
            raise HashModeError("未知散列模式: %r" % (mode,))
        self.mode = mode

    # ---- 散列值 ----
    def hash_value(self, key):
        """返回该键的散列值（整数）。

        默认模式返回完整 64 位 FNV-1a；弱散列模式返回截断后的低 8 位。
        """
        if not isinstance(key, str):
            raise TypeError("散列表的键必须是 str，收到 %r" % (type(key).__name__,))
        raw = fnv1a_64_text(key)
        if self.mode == HASH_MODE_WEAK_LOW8:
            return raw & 0xFF
        return raw

    # ---- 桶下标 ----
    def bucket_index(self, key, capacity):
        """把键映射到 [0, capacity) 范围内的桶下标。"""
        if capacity <= 0:
            raise ValueError("容量必须为正整数")
        if self.mode == HASH_MODE_WEAK_LOW8:
            low = self.hash_value(key)  # 0..255
            # 把 256 个可能的散列值按比例铺到整张表上，保持"只有 256 个桶入口"
            # 这一碰撞特性，同时避免全部挤在表头造成无法运行的长度。
            return (low * capacity) // 256
        return avalanche_64(self.hash_value(key)) % capacity

    def describe(self):
        """用于写进实验结果的说明文字。"""
        if self.mode == HASH_MODE_WEAK_LOW8:
            return "weak_fnv_low8: FNV-1a 截断低 8 位后按比例映射桶（仅实验对照）"
        return "fnv1a64: 64 位 FNV-1a(UTF-8) + 收尾混淆后取模"
