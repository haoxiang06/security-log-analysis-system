"""手写归并排序：用于访问频次、异常数量等排名。

约束：核心排名不使用 sorted / list.sort，排序过程完全由本模块完成。
比较规则由调用方传入的 compare(a, b) 决定，返回负数表示 a 应排在 b 前面。
"""


def merge_sort(items, compare):
    """自底向上归并排序，返回新列表，不修改入参。

    时间复杂度 O(n log n)，额外空间 O(n)。稳定：相等元素保持原有相对次序。
    """
    count = len(items)
    if count <= 1:
        return list(items)

    source = list(items)
    buffer = [None] * count
    width = 1
    while width < count:
        start = 0
        while start < count:
            middle = min(start + width, count)
            end = min(start + 2 * width, count)
            left = start
            right = middle
            write = start
            while left < middle and right < end:
                # <= 0 时先取左段，保证稳定
                if compare(source[left], source[right]) <= 0:
                    buffer[write] = source[left]
                    left += 1
                else:
                    buffer[write] = source[right]
                    right += 1
                write += 1
            while left < middle:
                buffer[write] = source[left]
                left += 1
                write += 1
            while right < end:
                buffer[write] = source[right]
                right += 1
                write += 1
            start += 2 * width
        # 本轮结果作为下一轮输入，两块数组交换使用。
        source, buffer = buffer, source
        # 有序段长度依次变为 2、4、8……，直到覆盖整个数组。
        width *= 2
    return source


def rank_compare(item_a, item_b):
    """排名比较器，item 形如 (关键字, 次数)。

    次数多的在前；次数相同时按关键字字典序升序（这是题目要求的并列次序规则）。
    两种规则的组合都写在这一个比较函数里，排序本身只认这一个结果。
    """
    count_a = item_a[1]
    count_b = item_b[1]
    if count_a != count_b:
        return -1 if count_a > count_b else 1
    key_a = item_a[0]
    key_b = item_b[0]
    if key_a < key_b:
        return -1
    if key_a > key_b:
        return 1
    return 0


def descending_count_compare(item_a, item_b):
    """只按次数降序，次数相同视为相等（稳定排序会保留输入顺序）。"""
    if item_a[1] == item_b[1]:
        return 0
    return -1 if item_a[1] > item_b[1] else 1


def match_pair_compare(pair_a, pair_b):
    """匹配结果 (关键词下标, 起点) 的比较器：先按起点，再按下标。"""
    if pair_a[1] != pair_b[1]:
        return -1 if pair_a[1] < pair_b[1] else 1
    if pair_a[0] != pair_b[0]:
        return -1 if pair_a[0] < pair_b[0] else 1
    return 0


def log_id_compare(record_a, record_b):
    """按日志编号升序，用于整理筛查结果。"""
    if record_a.log_id == record_b.log_id:
        return 0
    return -1 if record_a.log_id < record_b.log_id else 1


def rank(items, compare=rank_compare):
    """排名的简短封装。"""
    return merge_sort(items, compare)


def top_n(items, n, compare=rank_compare):
    """先排序再取前 n 个；n 为 0 或负数时返回空列表。"""
    if n <= 0:
        return []
    ordered = merge_sort(items, compare)
    if len(ordered) > n:
        return ordered[:n]
    return ordered
