"""两种散列表的独立测试。

对照模型使用测试里临时构造的 dict（仅作为"独立参照"，不参与被测实现），
并逐项核对插入、删除、查找、统计与结构不变量。
"""

import random

import pytest

from core.hashtable import (
    CapacityExhausted,
    ChainedHashTable,
    LinearProbingHashTable,
    create_table,
    is_prime,
    next_prime,
)
from core.hashfn import HashSpec, HASH_MODE_WEAK_LOW8

KINDS = ("linear", "chained")


def make_table(kind, **kwargs):
    defaults = dict(capacity=16, auto_resize=False)
    defaults.update(kwargs)
    return create_table(kind, **defaults)


# ---------------- 基础行为 ----------------

@pytest.mark.parametrize("kind", KINDS)
def test_empty_table(kind):
    table = make_table(kind, capacity=8)
    assert len(table) == 0
    assert table.capacity == 8
    assert table.load_factor() == 0.0
    assert table.find("missing") == (False, None)
    assert table.get("missing", "default") == "default"
    assert table.remove("missing") is False
    assert table.keys() == []
    assert table.items() == []
    assert table.check_invariants()


@pytest.mark.parametrize("kind", KINDS)
def test_insert_and_update(kind):
    table = make_table(kind)
    assert table.put("ip", 1) is True
    assert table.put("ip", 2) is False
    assert len(table) == 1
    assert table.find("ip") == (True, 2)
    assert table.metrics.new_key_inserts == 1
    assert table.metrics.update_inserts == 1
    # 重复键更新不能算作"新键冲突"
    assert table.metrics.collision_inserts == 0
    assert table.check_invariants()


@pytest.mark.parametrize("kind", KINDS)
def test_append_bucket_semantics(kind):
    table = make_table(kind)
    table.put("10.0.0.1", 7, append=True)
    table.put("10.0.0.1", 9, append=True)
    found, bucket = table.find("10.0.0.1")
    assert found and bucket == [7, 9]
    assert table.remove_bucket_item("10.0.0.1", 7) is True
    assert table.find("10.0.0.1") == (True, [9])
    assert table.remove_bucket_item("10.0.0.1", 9) is True
    assert table.find("10.0.0.1")[0] is False
    assert len(table) == 0
    assert table.check_invariants()


@pytest.mark.parametrize("kind", KINDS)
def test_delete_all_then_reuse(kind):
    table = make_table(kind, capacity=8)
    keys = ["k%d" % index for index in range(6)]
    for key in keys:
        table.put(key, key.upper())
    for key in keys:
        assert table.remove(key) is True
    assert len(table) == 0
    for key in keys:
        assert table.find(key)[0] is False
    for key in keys:
        assert table.put(key, key) is True
        assert table.find(key) == (True, key)
    assert table.check_invariants()


@pytest.mark.parametrize("kind", KINDS)
def test_chinese_keys(kind):
    table = make_table(kind)
    keys = ["张三", "李四", "王五", "用户-中文"]
    for index, key in enumerate(keys):
        assert table.put(key, index) is True
    for index, key in enumerate(keys):
        assert table.find(key) == (True, index)
    assert table.remove("李四") is True
    assert table.find("李四")[0] is False
    assert len(table) == 3
    assert table.check_invariants()


@pytest.mark.parametrize("kind", KINDS)
def test_non_string_key_rejected(kind):
    table = make_table(kind)
    with pytest.raises(TypeError):
        table.put(123, "value")


# ---------------- 冲突与探查 ----------------

def test_linear_collision_comparisons_counted():
    """弱散列把很多键压到少数桶，线性探测必然产生冲突比较。"""
    spec = HashSpec(HASH_MODE_WEAK_LOW8)
    table = LinearProbingHashTable(capacity=4096, hash_spec=spec, auto_resize=False)
    for index in range(500):
        table.put("ip-%d" % index, index)
    assert table.metrics.new_key_inserts == 500
    assert table.metrics.collision_inserts > 0
    assert table.metrics.collision_key_compares >= table.metrics.collision_inserts
    assert table.metrics.max_insert_probes > 1
    assert table.check_invariants()


def test_chained_collision_comparisons_counted():
    spec = HashSpec(HASH_MODE_WEAK_LOW8)
    table = ChainedHashTable(capacity=4096, hash_spec=spec, auto_resize=False)
    for index in range(500):
        table.put("ip-%d" % index, index)
    assert table.metrics.new_key_inserts == 500
    assert table.metrics.collision_inserts > 0
    longest, used, average = table.chain_statistics()
    assert longest >= 2
    assert used <= 256
    assert average > 0


@pytest.mark.parametrize("kind", KINDS)
def test_forced_single_bucket(kind):
    """容量 1 时全部键挤进同一个桶，覆盖最极端的冲突情况。"""
    if kind == "linear":
        # 开地址表容量 1 只能放一个键，第二个键必须明确报容量不足
        table = make_table(kind, capacity=1)
        assert table.put("key0", 0) is True
        assert table.find("key0") == (True, 0)
        with pytest.raises(CapacityExhausted):
            table.put("key1", 1)
        assert table.check_invariants()
        return

    table = make_table(kind, capacity=1)
    for index in range(4):
        assert table.put("key%d" % index, index) is True
    for index in range(4):
        assert table.find("key%d" % index) == (True, index)
    longest, _, _ = table.chain_statistics()
    assert longest == 4
    assert table.check_invariants()


def test_delete_middle_of_chain():
    table = ChainedHashTable(capacity=1, auto_resize=False)
    for index in range(5):
        table.put("k%d" % index, index)
    # 链表中部与头部分别删除
    assert table.remove("k2") is True
    assert table.remove("k4") is True
    assert table.find("k0") == (True, 0)
    assert table.find("k1") == (True, 1)
    assert table.find("k3") == (True, 3)
    assert table.find("k2")[0] is False
    assert table.find("k4")[0] is False
    assert len(table) == 3
    assert table.check_invariants()


def test_linear_tombstone_lookup_and_reuse():
    """删除后留墓碑：查找必须穿过墓碑继续向后，新键优先复用墓碑。"""
    table = LinearProbingHashTable(capacity=8, auto_resize=False)
    for index in range(6):
        table.put("k%d" % index, index)
    table.remove("k1")
    assert table.remove("k1") is False
    assert table.find("k1")[0] is False
    assert table.find("k2") == (True, 2)
    assert table.tombstone_count() == 1
    table.put("newkey", 99)
    assert table.tombstone_count() == 0
    assert table.find("newkey") == (True, 99)
    assert table.find("k5") == (True, 5)
    assert table.check_invariants()


def test_linear_tombstone_cleanup_rebuild():
    """墓碑比例超过阈值时自动清理重建，避免表变成"假满"。"""
    table = LinearProbingHashTable(
        capacity=16, auto_resize=True, tombstone_limit=0.1, max_load_factor=0.75
    )
    for index in range(12):
        table.put("k%d" % index, index)
    for index in range(6):
        table.remove("k%d" % index)
    assert table.tombstone_count() == 6
    table.put("fresh", 1)
    assert table.tombstone_count() == 0  # 触发了清理重建
    assert table.metrics.cleanup_rebuilds >= 1
    for index in range(6, 12):
        assert table.find("k%d" % index) == (True, index)
    assert table.find("fresh") == (True, 1)
    assert table.check_invariants()


def test_linear_wraparound():
    """表尾插入、表头继续探查的回绕路径。"""
    table = LinearProbingHashTable(capacity=5, auto_resize=False)
    keys = ["a", "b", "c", "d", "e"]
    for index, key in enumerate(keys):
        table.put(key, index)
    assert len(table) == 5
    for index, key in enumerate(keys):
        assert table.find(key) == (True, index)
    # 满表时查找不存在的键要走满一圈并正常返回
    assert table.find("zzz") == (False, None)
    assert table.metrics.max_insert_probes >= 1
    assert table.check_invariants()


@pytest.mark.parametrize("kind", KINDS)
def test_capacity_exhausted(kind):
    table = make_table(kind, capacity=2)
    table.put("a", 1)
    table.put("b", 2)
    if kind == "linear":
        with pytest.raises(CapacityExhausted):
            table.put("c", 3)
        # 耗尽后已有关键字仍然可查
        assert table.find("a") == (True, 1)
        assert table.find("b") == (True, 2)
    else:
        # 链地址法没有"容量耗尽"，它会继续挂链，只是平均查找变长
        assert table.put("c", 3) is True
        assert table.find("c") == (True, 3)
        longest, _, _ = table.chain_statistics()
        assert longest >= 2


@pytest.mark.parametrize("kind", KINDS)
def test_capacity_exhausted_linear_message(kind):
    if kind != "linear":
        pytest.skip("只有线性探测有容量耗尽")
    table = LinearProbingHashTable(capacity=1, auto_resize=False)
    table.put("only", 1)
    with pytest.raises(CapacityExhausted):
        table.put("another", 2)


# ---------------- 扩容 ----------------

@pytest.mark.parametrize("kind", KINDS)
def test_auto_resize_grows_and_keeps_all_keys(kind):
    table = make_table(kind, capacity=8, auto_resize=True)
    insert_count = 300
    for index in range(insert_count):
        table.put("key-%04d" % index, index)
    assert len(table) == insert_count
    assert table.capacity > 8
    assert table.metrics.resizes >= 1
    for index in range(0, insert_count, 7):
        assert table.find("key-%04d" % index) == (True, index)
    assert table.load_factor() <= 0.75 + 1e-9
    assert table.check_invariants()


def test_repeated_resize_does_not_lose_tombstones():
    table = LinearProbingHashTable(capacity=4, auto_resize=True, min_capacity=4)
    for index in range(200):
        table.put("k%d" % index, index)
        if index % 3 == 0:
            table.remove("k%d" % (index // 2))
    assert table.check_invariants()
    keys = table.keys()
    assert len(keys) == len(table)
    for key in keys:
        assert table.find(key)[0] is True


def test_force_resize_fixed_capacity():
    table = ChainedHashTable(capacity=8, auto_resize=False)
    for index in range(20):
        table.put("k%d" % index, index)
    table.force_resize(128)
    assert table.capacity == 128
    for index in range(20):
        assert table.find("k%d" % index) == (True, index)
    assert table.check_invariants()


# ---------------- 统计口径 ----------------

@pytest.mark.parametrize("kind", KINDS)
def test_success_and_failure_asl_counts(kind):
    table = make_table(kind, capacity=64)
    for index in range(10):
        table.put("k%d" % index, index)
    table.reset_metrics()
    for index in range(10):
        table.find("k%d" % index)
    assert table.metrics.successful_queries == 10
    assert table.metrics.successful_key_compares >= 10
    for index in range(10):
        table.find("absent%d" % index)
    assert table.metrics.failed_queries == 10
    assert table.metrics.failed_key_compares >= 0


def test_weak_hash_increases_failed_search_cost():
    normal = ChainedHashTable(capacity=1009, auto_resize=False)
    weak = ChainedHashTable(
        capacity=1009, hash_spec=HashSpec(HASH_MODE_WEAK_LOW8), auto_resize=False
    )
    for index in range(800):
        normal.put("host-%d" % index, index)
        weak.put("host-%d" % index, index)
    normal.reset_metrics()
    weak.reset_metrics()
    for index in range(800):
        normal.find("absent-%d" % index)
        weak.find("absent-%d" % index)
    assert weak.metrics.failed_key_compares > normal.metrics.failed_key_compares


# ---------------- 随机对照 ----------------

@pytest.mark.parametrize("kind", KINDS)
def test_random_operations_match_reference_model(kind):
    rng = random.Random(20261207)
    table = make_table(kind, capacity=32, auto_resize=True)
    reference = {}
    for step in range(600):
        key = "key-%03d" % rng.randrange(150)
        action = rng.random()
        if action < 0.55:
            value = step
            expected_new = key not in reference
            assert table.put(key, value) is expected_new
            reference[key] = value
        elif action < 0.8:
            expected_removed = key in reference
            assert table.remove(key) is expected_removed
            if expected_removed:
                del reference[key]
        else:
            found, value = table.find(key)
            assert found == (key in reference)
            if found:
                assert value == reference[key]
        if step % 50 == 0:
            assert table.check_invariants()
    assert dict(table.items()) == reference
    assert len(table) == len(reference)
    assert table.check_invariants()


@pytest.mark.parametrize("kind", KINDS)
def test_two_tables_share_visible_behaviour(kind):
    """同一种实现内部，功能接口返回一致；与另一种实现也应对同一数据给出一致结果。"""
    keys = ["10.0.0.%d" % index for index in range(40)]
    tables = [make_table("linear", capacity=64), make_table("chained", capacity=64)]
    for table in tables:
        for index, key in enumerate(keys):
            table.put(key, [index])
    for table in tables:
        for index, key in enumerate(keys):
            assert table.find(key) == (True, [index])
        assert table.remove(keys[5]) is True
        assert table.find(keys[5])[0] is False
        assert len(table) == len(keys) - 1
        assert table.check_invariants()


# ---------------- 小工具 ----------------

def test_prime_helpers():
    assert is_prime(2) and is_prime(97) and not is_prime(1) and not is_prime(100)
    assert next_prime(0) == 2
    assert next_prime(8) == 11
    assert next_prime(97) == 97
    assert next_prime(100) == 101
