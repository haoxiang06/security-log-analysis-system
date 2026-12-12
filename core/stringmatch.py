"""手写字符串匹配：BF（朴素）与 KMP。

约定
----
* 文本与关键词都按 Python 的字符（code point）处理，中文、英文、混合文本等价，
  返回的匹配起点是从 0 开始的字符下标，不是字节下标。
* 返回所有匹配起点，允许重叠。例如 text="aaaa"、pattern="aa" 返回 [0, 1, 2]。
* 空关键词抛 ValueError，避免没有实际检索意义的匹配；空文本返回空列表。
* 字符比较次数只统计"文本字符与关键词字符的相等/不等比较"，预处理与搜索分开计数。
  KMP 建立前缀表时比较的是关键词内部的字符，单独返回，不混进搜索阶段的计数。
"""


class EmptyPatternError(ValueError):
    """关键词为空。"""


def bf_search(text, pattern, count_compares=True):
    """BF（Brute Force）：每个起点逐字符比较。

    返回 (positions, compare_count)。
    最坏 O(n*m) 次比较：文本与关键词都是重复前缀时最吃亏。
    """
    if not isinstance(text, str) or not isinstance(pattern, str):
        raise TypeError("text 与 pattern 必须是 str")
    if pattern == "":
        raise EmptyPatternError("关键词不能为空")

    n = len(text)
    m = len(pattern)
    positions = []
    compares = 0
    if m > n:
        return positions, compares

    for start in range(n - m + 1):
        offset = 0
        while offset < m:
            if count_compares:
                compares += 1
            if text[start + offset] != pattern[offset]:
                break
            offset += 1
        if offset == m:
            positions.append(start)
    return positions, compares


def build_prefix_table(pattern, count_compares=True):
    """构造 KMP 的前缀表（最长相等前后缀长度）。

    table[i] 表示 pattern[0..i] 的最长相等真前缀与真后缀的长度。
    例如 ababa 的前缀 aba 与后缀 aba 相同，对应长度为 3。
    返回 (table, compare_count)。预处理是 O(m)。
    """
    if not isinstance(pattern, str):
        raise TypeError("pattern 必须是 str")
    if pattern == "":
        raise EmptyPatternError("关键词不能为空")

    m = len(pattern)
    table = [0] * m
    compares = 0
    length = 0  # 当前已匹配的前缀长度
    index = 1
    while index < m:
        if count_compares:
            compares += 1
        if pattern[index] == pattern[length]:
            length += 1
            table[index] = length
            index += 1
        elif length > 0:
            # 换一个更短的相等前后缀，再与当前字符比较，index 不动。
            length = table[length - 1]
        else:
            table[index] = 0
            index += 1
    return table, compares


def kmp_search(text, pattern, prefix_table=None, count_compares=True):
    """KMP：利用前缀表，匹配失败时只回退关键词指针。

    返回 (positions, compare_count)。预处理耗时另计，不包含在这里。
    """
    if not isinstance(text, str) or not isinstance(pattern, str):
        raise TypeError("text 与 pattern 必须是 str")
    if pattern == "":
        raise EmptyPatternError("关键词不能为空")

    m = len(pattern)
    if prefix_table is None:
        prefix_table, _ = build_prefix_table(pattern)

    n = len(text)
    positions = []
    compares = 0
    matched = 0
    index = 0
    while index < n:
        if count_compares:
            compares += 1
        if text[index] == pattern[matched]:
            index += 1
            matched += 1
            if matched == m:
                positions.append(index - m)
                # 保留末尾能复用的前缀，继续找重叠匹配，如 aaaa 中的 aa。
                matched = prefix_table[matched - 1]
        elif matched > 0:
            # 复用已匹配部分的后缀；index 保持不动，再比较当前文本字符。
            matched = prefix_table[matched - 1]
        else:
            index += 1
    return positions, compares


class KMPMatcher:
    """把关键词的前缀表缓存起来，便于对同一关键词反复扫描多段文本。

    多关键词实验中，"逐关键词 KMP"就是构造若干个 KMPMatcher，
    每个关键词都把自己的预处理开销算一遍，再分别扫描同一段文本。
    """

    __slots__ = ("pattern", "table", "preprocess_compares", "length")

    def __init__(self, pattern, count_compares=True):
        self.pattern = pattern
        self.table, self.preprocess_compares = build_prefix_table(
            pattern, count_compares=count_compares
        )
        self.length = len(pattern)

    def search(self, text, count_compares=True):
        return kmp_search(text, self.pattern, self.table, count_compares=count_compares)


def bf_search_all_pairs(text, keywords):
    """BF 版多关键词：每个关键词单独扫一遍（与 KMP 逐关键词对照）。

    返回 (matches, compares)，matches 为 [(关键词下标, 起点), ...]，
    按关键词下标、再按起点排序的原始顺序。
    """
    matches = []
    compares = 0
    for index in range(len(keywords)):
        positions, cost = bf_search(text, keywords[index])
        compares += cost
        for start in positions:
            matches.append((index, start))
    return matches, compares


def kmp_search_all_pairs(text, keywords, matchers=None):
    """逐关键词 KMP。matchers 可传入已构建好的 KMPMatcher 列表以复用预处理。"""
    if matchers is None:
        matchers = [KMPMatcher(keyword) for keyword in keywords]
    matches = []
    compares = 0
    for index in range(len(matchers)):
        positions, cost = matchers[index].search(text)
        compares += cost
        for start in positions:
            matches.append((index, start))
    return matches, compares
