"""手写 AC 自动机（Aho-Corasick）：一次扫描匹配多个关键词。

结构
----
* Trie：把关键词逐字符挂成一棵前缀树。每个结点的孩子表用**自行实现的链地址
  字符映射**（core.charmap.CharMap），不使用 dict。
* 失配指针 fail：结点 s 的 fail 指向"s 的最长真后缀，且该后缀是某个关键词
  前缀"对应的结点。构造时按层 BFS，队列用"列表 + 头下标"实现。
* 输出传播：若结点 u 的 fail 链上某个结点对应一个完整关键词，匹配到 u 时那个
  关键词也算命中。构建时把 fail 结点的 outputs 直接接到自己身上，匹配时不必
  再沿 fail 链回溯。
* 转移表：构建完成后，若"状态数 × 模式字母表大小"在可控范围内，就按需生成
  一张完整的 go 表（列表的列表，用整数下标访问）；不在字母表里的字符一律回到
  根结点。表太大时退回"沿 fail 链上溯 + 缓存"的方式，两种方式语义相同。

复杂度
------
预处理：O(总模式长度) 建 Trie，O(状态数 × 字母表) 生成转移表（可选）。
匹配：每个字符一次字母表查表 + 一次数组访问，O(文本长度 + 命中数)。
与逐关键词 KMP 相比，模式越多，AC 只扫一遍文本的优势越明显。
"""

from .charmap import CharMap
from .stringmatch import KMPMatcher, kmp_search_all_pairs

_MISSING = object()

# 转移表最多允许的单元格数，超过就退回链式转移，避免内存失控
_MAX_TABLE_CELLS = 4_000_000


class ACNode:
    """Trie 结点：孩子表 + 失配指针 + 命中模式编号列表。"""

    __slots__ = ("index", "children", "fail", "outputs", "own_outputs", "go_cache")

    def __init__(self, index):
        self.index = index
        self.children = CharMap(capacity=4)
        self.fail = 0
        # own_outputs 只存“以本结点结尾”的模式编号；outputs 是传播后的结果。
        # 分开保存后，重复 build 可以先重置 outputs，不会把 fail 输出重复累加。
        self.own_outputs = []
        self.outputs = []
        self.go_cache = None


class ACAutomaton:
    """多关键词匹配器。模式编号即 add_pattern 的返回顺序，从 0 开始。"""

    def __init__(self, track_stats=True):
        self.nodes = [ACNode(0)]
        self.patterns = []
        self.track_stats = track_stats
        self.stats = {
            "chars": 0,
            "cache_hits": 0,
            "fail_walks": 0,
            "outputs": 0,
        }
        self._built = False
        # 完整转移表相关的字段
        self._go_table = None
        self._char_index = None

    # ---------- 构建 ----------
    def add_pattern(self, pattern):
        """加入一个关键词，返回模式编号；重复关键词返回 -1 表示被去重。"""
        if not isinstance(pattern, str):
            raise TypeError("关键词必须是 str")
        if pattern == "":
            raise ValueError("关键词不能为空")
        for existing in self.patterns:
            if existing == pattern:
                return -1
        if self._built:
            # 新模式会让已有缓存与转移表失效
            for node in self.nodes:
                node.go_cache = None
            self._go_table = None
            self._char_index = None
        pattern_id = len(self.patterns)
        self.patterns.append(pattern)
        state = 0
        for char in pattern:
            children = self.nodes[state].children
            child = children.get(char, _MISSING)
            if child is _MISSING:
                child = len(self.nodes)
                children.put(char, child)
                self.nodes.append(ACNode(child))
            state = child
        self.nodes[state].own_outputs.append(pattern_id)
        self._built = False
        return pattern_id

    def add_patterns(self, patterns):
        """批量加入，返回 (保留的关键词列表, 被去重个数)。空关键词抛 ValueError。"""
        kept = []
        duplicates = 0
        for pattern in patterns:
            pattern_id = self.add_pattern(pattern)
            if pattern_id < 0:
                duplicates += 1
            else:
                kept.append(pattern)
        return kept, duplicates

    def build(self):
        """构建失配指针、输出传播，并按需生成转移表。"""
        # 每次从本结点的输出重新传播，避免重复 build 时累加同一个命中。
        for node in self.nodes:
            node.outputs = list(node.own_outputs)
        # 按层处理，较短后缀的 fail 和输出会先准备好。
        queue = [0]
        head = 0
        self.nodes[0].fail = 0
        while head < len(queue):
            state = queue[head]
            head += 1
            node = self.nodes[state]
            for char, child in node.children.items():
                if state == 0:
                    self.nodes[child].fail = 0
                else:
                    self.nodes[child].fail = self._goto(node.fail, char)
                fail_outputs = self.nodes[self.nodes[child].fail].outputs
                if fail_outputs:
                    # 例如 she 的 fail 指向 he，匹配 she 时也要报告 he。
                    self.nodes[child].outputs = self.nodes[child].outputs + fail_outputs
                queue.append(child)
        self._built = True
        self._materialize_table()
        return len(self.nodes)

    def _materialize_table(self):
        """生成完整转移表：states × 字母表。字符到列号的映射也用 CharMap。"""
        chars = []
        char_index = CharMap(capacity=16)
        for node in self.nodes:
            for char, _child in node.children.items():
                if not char_index.contains(char):
                    char_index.put(char, len(chars))
                    chars.append(char)
        alphabet_size = len(chars)
        state_count = len(self.nodes)
        if alphabet_size == 0 or state_count * alphabet_size > _MAX_TABLE_CELLS:
            self._go_table = None
            self._char_index = None
            return

        table = []
        for _state in range(state_count):
            table.append([0] * alphabet_size)

        # BFS：父结点与 fail 结点都比当前结点先算好
        queue = [0]
        head = 0
        while head < len(queue):
            state = queue[head]
            head += 1
            node = self.nodes[state]
            row = table[state]
            for char, column in char_index.items():
                child = node.children.get(char, _MISSING)
                if child is not _MISSING:
                    row[column] = child
                elif state == 0:
                    row[column] = 0
                else:
                    # 当前状态没有这条边，就沿用 fail 状态已算好的转移。
                    row[column] = table[node.fail][column]
            for _char, child in node.children.items():
                queue.append(child)

        self._go_table = table
        self._char_index = char_index

    # ---------- 转移（链式回退，构建期使用） ----------
    def _goto(self, state, char):
        """从 state 读入 char 后到达的状态；必要时沿 fail 链上溯并缓存结果。"""
        path = []
        current = state
        while True:
            node = self.nodes[current]
            child = node.children.get(char, _MISSING)
            if child is not _MISSING:
                result = child
                break
            if current == 0:
                result = 0
                break
            path.append(current)
            if self.track_stats:
                self.stats["fail_walks"] += 1
            current = node.fail
        for state_index in path:
            node = self.nodes[state_index]
            if node.go_cache is None:
                node.go_cache = CharMap(capacity=4)
            node.go_cache.put(char, result)
        return result

    # ---------- 匹配 ----------
    def match(self, text, collect_stats=True):
        """返回 [(模式编号, 起点), ...]，顺序为扫描顺序（按结束位置、模式编号）。

        起点是字符下标，从 0 开始；允许重叠。
        """
        if not isinstance(text, str):
            raise TypeError("text 必须是 str")
        if not self._built:
            self.build()

        results = []
        patterns = self.patterns
        nodes = self.nodes
        table = self._go_table
        state = 0

        if table is not None:
            char_index = self._char_index
            get_index = char_index.get
            for position in range(len(text)):
                column = get_index(text[position], -1)
                if column < 0:
                    state = 0
                else:
                    state = table[state][column]
                outputs = nodes[state].outputs
                if outputs:
                    for pattern_id in outputs:
                        results.append((pattern_id, position - len(patterns[pattern_id]) + 1))
                        if collect_stats:
                            self.stats["outputs"] += 1
        else:
            # 转移表过大时退回链式转移（带缓存）
            for position in range(len(text)):
                state = self._goto_cached(state, text[position])
                outputs = nodes[state].outputs
                if outputs:
                    for pattern_id in outputs:
                        results.append((pattern_id, position - len(patterns[pattern_id]) + 1))
                        if collect_stats:
                            self.stats["outputs"] += 1
        if collect_stats:
            self.stats["chars"] += len(text)
        return results

    def _goto_cached(self, state, char):
        cache = self.nodes[state].go_cache
        if cache is not None:
            cached = cache.get(char, _MISSING)
            if cached is not _MISSING:
                if self.track_stats:
                    self.stats["cache_hits"] += 1
                return cached
        return self._goto(state, char)

    def match_texts(self, texts_with_ids, collect_stats=True):
        """对多段文本连续匹配，返回 [(模式编号, 起点, 文本编号), ...]。

        状态机在文本之间重置为根结点（每段文本互相独立）。
        """
        results = []
        for text_id, text in texts_with_ids:
            for pattern_id, start in self.match(text, collect_stats=collect_stats):
                results.append((pattern_id, start, text_id))
        return results

    def pattern_text(self, pattern_id):
        return self.patterns[pattern_id]

    def state_count(self):
        return len(self.nodes)

    def transition_table_cells(self):
        if self._go_table is None:
            return 0
        return len(self.nodes) * len(self._go_table[0])

    def reset_stats(self):
        for key in self.stats:
            self.stats[key] = 0


def compare_ac_with_kmp(text, keywords):
    """用逐关键词 KMP 作为参照，返回 (AC 结果, KMP 结果, AC 对象)。

    两边结果都整理成 [(关键词下标, 起点)] 并按 (起点, 下标) 排序后比较，
    这样即使内部扫描顺序不同也能逐项核对。
    """
    from .sorting import merge_sort, match_pair_compare

    automaton = ACAutomaton()
    automaton.add_patterns(keywords)
    automaton.build()
    ac_matches = automaton.match(text)
    kmp_matches, _ = kmp_search_all_pairs(text, automaton.patterns)
    return (
        merge_sort(ac_matches, match_pair_compare),
        merge_sort(kmp_matches, match_pair_compare),
        automaton,
    )


def build_matchers(keywords):
    """构造逐关键词 KMP 的匹配器列表，供多关键词实验复用预处理。"""
    return [KMPMatcher(keyword) for keyword in keywords]
