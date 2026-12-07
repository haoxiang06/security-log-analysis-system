"""散列函数测试：标准测试向量、编码一致性、固定性与桶下标范围。"""

import pytest

from core.hashfn import (
    FNV_OFFSET_BASIS_64,
    HashSpec,
    HashModeError,
    avalanche_64,
    fnv1a_64,
    fnv1a_64_text,
    HASH_MODE_FNV1A64,
    HASH_MODE_WEAK_LOW8,
)


def test_fnv_standard_vectors():
    """FNV-1a 64 位官方测试向量，确保实现与规范一致。"""
    assert fnv1a_64(b"") == 0xCBF29CE484222325
    assert fnv1a_64(b"a") == 0xAF63DC4C8601EC8C
    assert fnv1a_64(b"foobar") == 0x85944171F73967E8


def test_offset_basis_constant_matches_empty_hash():
    assert fnv1a_64(b"") == FNV_OFFSET_BASIS_64


def test_utf8_encoding_consistency():
    assert fnv1a_64_text("中国") == fnv1a_64("中国".encode("utf-8"))
    assert fnv1a_64_text("a中b") == fnv1a_64("a中b".encode("utf-8"))


def test_hash_is_stable_and_repeatable():
    first = fnv1a_64_text("LOGIN_FAILURE: admin@10.0.0.1")
    second = fnv1a_64_text("LOGIN_FAILURE: admin@10.0.0.1")
    assert first == second
    assert 0 <= first <= 0xFFFFFFFFFFFFFFFF


def test_different_texts_give_different_hashes():
    assert fnv1a_64_text("10.0.0.1") != fnv1a_64_text("10.0.0.2")
    assert fnv1a_64_text("user") != fnv1a_64_text("User")


def test_type_errors():
    with pytest.raises(TypeError):
        fnv1a_64("字符串没有编码")
    with pytest.raises(TypeError):
        fnv1a_64_text(123)


def test_avalanche_is_deterministic_and_in_range():
    value = fnv1a_64_text("hello")
    mixed = avalanche_64(value)
    assert mixed == avalanche_64(value)
    assert 0 <= mixed <= 0xFFFFFFFFFFFFFFFF


def test_bucket_index_in_range_for_many_capacities():
    spec = HashSpec(HASH_MODE_FNV1A64)
    keys = ["10.0.%d.%d" % (index // 256, index % 256) for index in range(500)]
    for capacity in (1, 7, 16, 79, 997, 1024, 65536):
        for key in keys:
            index = spec.bucket_index(key, capacity)
            assert 0 <= index < capacity


def test_weak_mode_has_at_most_256_buckets():
    spec = HashSpec(HASH_MODE_WEAK_LOW8)
    buckets = set()
    for index in range(2000):
        buckets.add(spec.bucket_index("host-%d" % index, 100003))
    assert len(buckets) <= 256
    # 正常模式下同样的键分布要分散得多
    normal = HashSpec(HASH_MODE_FNV1A64)
    normal_buckets = set()
    for index in range(2000):
        normal_buckets.add(normal.bucket_index("host-%d" % index, 100003))
    assert len(normal_buckets) > 1000


def test_unknown_mode_rejected():
    with pytest.raises(HashModeError):
        HashSpec("md5")


def test_zero_capacity_rejected():
    spec = HashSpec()
    with pytest.raises(ValueError):
        spec.bucket_index("a", 0)
