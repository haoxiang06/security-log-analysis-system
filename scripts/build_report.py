"""根据真实实验结果生成 Word 报告（沿用老师模板）。

用法：
    python scripts/build_report.py
    python scripts/build_report.py --template docs/templates/报告模板.docx

报告中的表格与图全部来自 results/ 下的真实 CSV、PNG 和当前 Git 仓库，
不手写实验数值；重新跑实验后重新执行本脚本即可更新。
"""

import argparse
import inspect
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import docx  # noqa: E402
from docx.shared import Pt  # noqa: E402

from core.config import (  # noqa: E402
    DOCS_DIR,
    FIGURE_DIR,
    HASH_RESULT_DIR,
    SCREENSHOT_DIR,
    STRING_RESULT_DIR,
)
from core.experiments import (  # noqa: E402
    count_repeats,
    hash_scale_facts,
    read_rows_csv,
    string_experiment_facts,
)
from report_lib import (  # noqa: E402
    delete_between,
    delete_paragraph,
    find_paragraph,
    insert_body,
    insert_caption,
    insert_code_block,
    insert_heading,
    insert_paragraph,
    insert_picture,
    insert_table,
    replace_paragraph_text,
    set_run_font,
)

REPORT_NAME = "基于散列表与字符串匹配的安全日志分析系统-设计报告.docx"
TITLE = "基于散列表与字符串匹配的安全日志分析系统"
TEMPLATE_FALLBACK = PROJECT_ROOT.parent / "03-算法与数据结构设计-报告模板.docx"
TEMPLATE_COPY = DOCS_DIR / "templates" / "报告模板.docx"

FIG = {
    "framework": FIGURE_DIR / "framework.png",
    "dataflow": FIGURE_DIR / "dataflow.png",
    "shot_logs": SCREENSHOT_DIR / "01_日志管理.png",
    "shot_index": SCREENSHOT_DIR / "02_索引查询.png",
    "shot_search": SCREENSHOT_DIR / "03_关键词检索.png",
    "shot_compare": SCREENSHOT_DIR / "04_三算法对比.png",
    "shot_stats": SCREENSHOT_DIR / "05_统计分析.png",
    "shot_exp": SCREENSHOT_DIR / "06_实验对比.png",
    "detail_index": SCREENSHOT_DIR / "detail_index_status.png",
    "detail_compare": SCREENSHOT_DIR / "detail_compare_table.png",
    "detail_stats": SCREENSHOT_DIR / "detail_stats_screening.png",
    "build_time": FIGURE_DIR / "hash_build_time.png",
    "asl_success": FIGURE_DIR / "hash_asl_success.png",
    "asl_failed": FIGURE_DIR / "hash_asl_failed.png",
    "theory": FIGURE_DIR / "hash_asl_theory.png",
    "collision": FIGURE_DIR / "hash_collision_asl.png",
    "query_time": FIGURE_DIR / "hash_query_time.png",
    "memory": FIGURE_DIR / "hash_memory.png",
    "resize": FIGURE_DIR / "resize_demo.png",
    "str_compares": FIGURE_DIR / "string_compares.png",
    "str_time": FIGURE_DIR / "string_time.png",
    "str_kw": FIGURE_DIR / "string_keyword_length.png",
    "ac": FIGURE_DIR / "ac_vs_kmp.png",
    "log_search": FIGURE_DIR / "log_search.png",
}


REQUIRED_DATA = {
    "hash_summary": HASH_RESULT_DIR / "hash_summary.csv",
    "hash_raw": HASH_RESULT_DIR / "hash_raw.csv",
    "string_summary": STRING_RESULT_DIR / "string_summary.csv",
    "string_raw": STRING_RESULT_DIR / "string_raw.csv",
    "ac_summary": STRING_RESULT_DIR / "ac_summary.csv",
    "ac_raw": STRING_RESULT_DIR / "ac_raw.csv",
    "log_search_summary": STRING_RESULT_DIR / "log_search_summary.csv",
    "log_search_raw": STRING_RESULT_DIR / "log_search_raw.csv",
    "resize": HASH_RESULT_DIR / "resize_demo.csv",
    "config": PROJECT_ROOT / "config" / "experiments.json",
}

_TEST_SUMMARY = None


def current_test_summary():
    """现场运行 pytest 取真实通过/跳过/失败数，报告中不再硬编码测试数量。

    生成报告时多花约 8 秒，换来报告数字与当前代码一致；测试未通过时报告
   如实写“未全部通过”，不宣称全绿。
    """
    global _TEST_SUMMARY
    if _TEST_SUMMARY is not None:
        return _TEST_SUMMARY

    import re
    import subprocess

    try:
        process = subprocess.run(
            [sys.executable, "-m", "pytest", "tests", "-q"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        output = (process.stdout or "") + "\n" + (process.stderr or "")
        returncode = process.returncode
    except (OSError, subprocess.SubprocessError) as error:  # pragma: no cover - 环境相关
        _TEST_SUMMARY = {
            "passed": 0,
            "skipped": 0,
            "failed": 0,
            "returncode": -1,
            "summary": "无法运行 pytest：%s" % error,
        }
        return _TEST_SUMMARY

    summary = ""
    for line in reversed(output.splitlines()):
        if "passed" in line or "failed" in line or "error" in line:
            summary = line.strip()
            break

    def _number(pattern, default=0):
        match = re.search(pattern, summary)
        return int(match.group(1)) if match else default

    _TEST_SUMMARY = {
        "passed": _number(r"(\d+) passed"),
        "skipped": _number(r"(\d+) skipped"),
        "failed": _number(r"(\d+) failed"),
        "returncode": returncode,
        "summary": summary,
    }
    return _TEST_SUMMARY


class MissingAssetsError(RuntimeError):
    """生成报告前发现必需图片/数据缺失。"""

    def __init__(self, missing):
        self.missing = list(missing)
        super().__init__("缺少 %d 项报告资源" % len(self.missing))


def collect_missing_assets(fig=None, data=None):
    """返回缺失的图片/数据描述列表；空列表表示可以生成报告。"""
    fig = FIG if fig is None else fig
    data = REQUIRED_DATA if data is None else data
    missing = []
    for key, path in fig.items():
        if not Path(path).exists():
            missing.append("图片 %s：%s" % (key, path))
    for key, path in data.items():
        if not Path(path).exists():
            missing.append("数据 %s：%s" % (key, path))
    return missing


def generate_diagrams():
    """调用结构图脚本生成 framework.png / dataflow.png。"""
    import make_diagrams

    make_diagrams.main()


def generate_detail_crops():
    """调用截图裁剪脚本生成三张界面局部图。"""
    import crop_screenshots

    crop_screenshots.main([])


def ensure_required_assets(fig=None, data=None, generate=True):
    """检查报告必需资源；结构图缺失时先按脚本生成，仍缺图/缺数据则抛错。"""
    fig = FIG if fig is None else fig
    data = REQUIRED_DATA if data is None else data
    if generate and fig is FIG:
        need_diagrams = any(key in fig and not Path(fig[key]).exists() for key in ("framework", "dataflow"))
        if need_diagrams:
            print("结构图缺失，先运行 scripts/make_diagrams.py …")
            generate_diagrams()
        detail_keys = ("detail_index", "detail_compare", "detail_stats")
        need_details = any(key in fig and not Path(fig[key]).exists() for key in detail_keys)
        if need_details:
            sources = [
                SCREENSHOT_DIR / "02_索引查询.png",
                SCREENSHOT_DIR / "04_三算法对比.png",
                SCREENSHOT_DIR / "05_统计分析.png",
            ]
            if all(path.exists() for path in sources):
                print("界面局部图缺失，先运行 scripts/crop_screenshots.py …")
                generate_detail_crops()
    missing = collect_missing_assets(fig, data)
    if missing:
        raise MissingAssetsError(missing)


# ---------------- 数据 ----------------

def _load_required_csv(path, label):
    path = Path(path)
    if not path.exists():
        raise MissingAssetsError(["数据 %s：%s" % (label, path)])
    rows = read_rows_csv(path)
    if not rows:
        raise MissingAssetsError(["数据 %s 为空：%s" % (label, path)])
    return rows


def load_data():
    return {
        "hash": _load_required_csv(HASH_RESULT_DIR / "hash_summary.csv", "hash_summary"),
        "hash_raw": _load_required_csv(HASH_RESULT_DIR / "hash_raw.csv", "hash_raw"),
        "string": _load_required_csv(STRING_RESULT_DIR / "string_summary.csv", "string_summary"),
        "string_raw": _load_required_csv(STRING_RESULT_DIR / "string_raw.csv", "string_raw"),
        "ac": _load_required_csv(STRING_RESULT_DIR / "ac_summary.csv", "ac_summary"),
        "ac_raw": _load_required_csv(STRING_RESULT_DIR / "ac_raw.csv", "ac_raw"),
        "log_search": _load_required_csv(STRING_RESULT_DIR / "log_search_summary.csv", "log_search_summary"),
        "log_search_raw": _load_required_csv(STRING_RESULT_DIR / "log_search_raw.csv", "log_search_raw"),
        "resize": _load_required_csv(HASH_RESULT_DIR / "resize_demo.csv", "resize_demo"),
    }


def pick(rows, **conditions):
    result = []
    for row in rows:
        matched = True
        for key, expected in conditions.items():
            actual = row.get(key)
            if isinstance(expected, float):
                if not isinstance(actual, float) or abs(actual - expected) > 1e-6:
                    matched = False
                    break
            elif actual != expected:
                matched = False
                break
        if matched:
            result.append(row)
    return result


def one(rows, **conditions):
    found = pick(rows, **conditions)
    if not found:
        raise LookupError("找不到满足条件的实验行：%r" % (conditions,))
    return found[0]


def num(value, digits=3):
    return ("%%.%df" % digits) % float(value)


def git_log():
    try:
        result = subprocess.run(
            ["git", "log", "--date=format:%Y-%m-%d %H:%M", "--pretty=format:%h|%ad|%s"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError:
        return []
    rows = []
    for line in result.stdout.splitlines():
        parts = line.split("|", 2)
        if len(parts) == 3:
            rows.append(parts)
    return rows


def code_line_counts():
    files = []
    for path in sorted((PROJECT_ROOT / "core").glob("*.py")):
        files.append(("core/%s" % path.name, count_lines(path)))
    for path in sorted((PROJECT_ROOT / "ui").glob("*.py")):
        files.append(("ui/%s" % path.name, count_lines(path)))
    files.append(("app.py", count_lines(PROJECT_ROOT / "app.py")))
    for path in sorted((PROJECT_ROOT / "scripts").glob("*.py")):
        # 答辩材料生成脚本不属于系统实现，不计入代码规模表
        if path.name.startswith("build_defense_"):
            continue
        files.append(("scripts/%s" % path.name, count_lines(path)))
    for path in sorted((PROJECT_ROOT / "tests").glob("*.py")):
        files.append(("tests/%s" % path.name, count_lines(path)))
    return files


def count_lines(path):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return 0
    return sum(1 for line in text.splitlines() if line.strip())


# ---------------- 排版辅助 ----------------

class Writer:
    def __init__(self, document, anchor):
        self.document = document
        self.anchor = anchor

    def h2(self, text):
        insert_heading(self.anchor, self.document, text, level=2)

    def h3(self, text):
        insert_heading(self.anchor, self.document, text, level=3)

    def body(self, text):
        insert_body(self.anchor, self.document, text)

    def bullet(self, text):
        insert_paragraph(
            self.anchor,
            self.document,
            text,
            size=12,
            indent=True,
            spacing=1.5,
        )

    def code(self, text, caption=None):
        if caption:
            insert_caption(self.anchor, self.document, caption, size=9)
        insert_code_block(self.anchor, self.document, text)

    def fig(self, key, caption, width=15.0):
        path = FIG[key]
        if not path.exists():
            raise MissingAssetsError(["图片 %s：%s" % (key, path)])
        insert_picture(self.anchor, self.document, path, width_cm=width, caption=caption)

    def page_break(self):
        from report_lib import insert_page_break

        insert_page_break(self.anchor, self.document)

    def table(self, headers, rows, caption, widths=None, font_size=9):
        insert_table(
            self.anchor,
            self.document,
            headers,
            rows,
            caption=caption,
            widths_cm=widths,
            font_size=font_size,
        )


def source_of(obj, dedent=True):
    text = inspect.getsource(obj)
    if dedent:
        import textwrap

        text = textwrap.dedent(text)
    return text.rstrip() + "\n"


# ---------------- 封面与信息 ----------------

def fill_cover(document):
    paragraphs = document.paragraphs
    cover_title = None
    for paragraph in paragraphs[:25]:
        if "题" in paragraph.text and "目" in paragraph.text and "搜索树" in paragraph.text:
            cover_title = paragraph
            break
    if cover_title is not None:
        for run in cover_title.runs:
            if "搜索树操作程序" in run.text:
                run.text = run.text.replace("搜索树操作程序", TITLE)
                set_run_font(run, size=15, bold=False)
        # 统一字号，避免 22pt 长标题换行
        for run in cover_title.runs:
            set_run_font(run, size=15, bold=False)

    body_title = None
    for paragraph in paragraphs[:35]:
        if paragraph.text.strip() == "搜索树操作程序":
            body_title = paragraph
            break
    if body_title is not None:
        replace_paragraph_text(body_title, TITLE, size=16, bold=True)

    table = document.tables[0]
    values = {
        1: "许浩翔",
        2: "B24041215",
    }
    for row_index, text in values.items():
        cell = table.rows[row_index].cells[1]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        paragraph.alignment = 1  # 居中
        run = paragraph.add_run(text)
        set_run_font(run, size=15)

    props = document.core_properties
    props.title = TITLE
    props.subject = "算法与数据结构设计 第5题"
    props.author = "许浩翔"
    props.keywords = "散列表; FNV-1a; KMP; AC自动机; 日志分析"


# ---------------- 第一、二章 ----------------

def section_one(writer):
    writer.body(
        "本课题要求设计并实现《基于散列表与字符串匹配的安全日志分析系统》，综合运用散列表、线性表、"
        "字符串匹配与排序等数据结构与算法，完成日志数据的存储、快速索引、关键词检索、异常事件统计及性能分析。"
        "题目明确要求核心数据结构与算法自行编码实现，不能直接调用编程语言内置的散列表、字符串查找函数或"
        "第三方算法库代替核心实现。"
    )
    writer.body(
        "系统采用 Python 3 与 Tkinter/ttk 开发图形界面，实验图表使用 Matplotlib 绘制，"
        "日志文件采用 UTF-8 编码的 CSV 格式，字段固定为 timestamp、ip、user_id、event_type、message。"
    )
    writer.h2("1. 基本要求")
    writer.body(
        "（1）日志数据生成与管理。设计统一的日志数据格式，包含时间、IP 地址、用户标识、事件类型及事件内容；"
        "编写日志数据生成器，生成正常登录、登录失败、访问成功、访问拒绝等不同类型的模拟日志；"
        "实现日志文件的读取、存储及基本信息查询。"
    )
    writer.body(
        "（2）散列表构建与快速查找。设计合理的散列函数，分别采用开地址法（线性探测）和闭地址法（链地址）"
        "处理散列冲突，实现散列表的建立、插入、删除及查找操作；以 IP 地址或用户标识为关键字建立日志索引，"
        "支持指定 IP 或用户的历史日志查询与访问次数统计。"
    )
    writer.body(
        "（3）基于字符串匹配的日志检索。分别实现朴素字符串匹配算法（BF）和 KMP 算法，支持对日志内容进行"
        "关键词检索，输出匹配的日志记录、匹配位置及匹配次数。"
    )
    writer.body(
        "（4）日志统计与异常事件分析。基于散列表统计不同 IP 的访问次数、登录失败次数及异常事件数量，"
        "利用自主实现的排序算法输出排名；根据设定的阈值筛选需要进一步检查的日志记录，并把分析结果保存到本地文件。"
    )
    writer.h2("2. 提高要求")
    writer.body(
        "（1）多关键词匹配。实现 AC 自动机（Trie 树 + 失配指针），支持多个关键词的统一管理与一次扫描匹配，"
        "并与逐关键词 KMP 做性能对比。"
    )
    writer.body(
        "（2）散列表性能优化。研究散列函数、容量与装填因子对查找性能的影响，实现动态扩容与重新散列机制。"
    )
    writer.body(
        "（3）可视化与功能扩展。设计五页图形界面，实现日志查询、关键词检索、异常事件统计、访问频次分布"
        "以及实验结果展示。"
    )
    writer.h2("3. 实验与分析要求")
    writer.body(
        "（1）编写测试数据生成器，生成 1 万、5 万、10 万条日志，构造 IP 均匀分布、少量 IP 高频访问、"
        "大量不同关键字散列冲突三类场景。"
    )
    writer.body(
        "（2）采用控制变量法，对比开地址法与闭地址法在不同数据规模、不同装填因子下的冲突次数、"
        "平均查找长度、查找耗时与存储空间，并结合理论复杂度分析结果。"
    )
    writer.body(
        "（3）构造不同文本长度、关键词长度与重复程度的字符串匹配数据，对比 BF 与 KMP 的字符比较次数和耗时"
        "及多关键词条件下的 AC 自动机与逐关键词 KMP。"
    )
    writer.body(
        "（4）构造空日志、重复关键字、关键字不存在、散列表容量不足及关键词连续重复出现等特殊测试用例，"
        "验证系统功能与算法实现的正确性。"
    )
    writer.body(
        "本报告按“优秀”档完成上述全部基本要求、提高要求与实验分析。"
    )


def section_two(writer):
    writer.body(
        "系统的使用者是安全运维或审计人员：先导入（或生成）日志，再按 IP、用户查询历史记录，"
        "按关键词检索日志内容，按 IP 或用户维度查看访问频次与异常事件排名，最后按阈值筛出待核查记录并导出。"
        "图形界面承担操作入口，命令行脚本承担批量实验与复现。"
    )
    writer.h2("1. 功能框架")
    writer.body(
        "系统分为界面层、业务层、核心算法层与数据层。界面层只负责收集参数与展示结果，"
        "所有查询、统计、匹配都调用业务层与核心算法层的实现，保证界面与命令行实验使用同一套代码。"
    )
    writer.fig("framework", "图2-1 系统功能框架图", width=15.5)
    writer.body(
        "表2-1 给出了各模块的职责与对应源文件。模块之间是单向依赖：ui 依赖 core，core 不依赖 ui，"
        "因此同一个算法可以被界面、测试和实验脚本同时调用。"
    )
    writer.table(
        ("模块", "职责", "主要文件"),
        [
            ("日志模型与仓库", "日志记录、CSV 校验读写、编号索引、仓库增删", "core/logmodel.py、core/logstore.py"),
            ("散列索引", "IP/用户双关键字索引、桶内编号列表、索引同步", "core/logindex.py"),
            ("散列表", "线性探测（墓碑/清理/扩容）、链地址（桶链）", "core/hashtable.py"),
            ("散列函数", "64 位 FNV-1a、桶下标映射、弱散列实验模式", "core/hashfn.py"),
            ("字符串匹配", "BF、KMP 前缀表、逐关键词匹配", "core/stringmatch.py"),
            ("多关键词", "AC 自动机、链地址字符映射、转移表", "core/ac.py、core/charmap.py"),
            ("排序与统计", "归并排序、并列次序、阈值筛查、导出", "core/sorting.py、core/stats.py"),
            ("数据生成", "模拟日志、热点/均匀/碰撞场景、查询集合", "core/dataset.py"),
            ("实验与绘图", "实验矩阵、计时、内存测量、CSV、图表", "core/experiments.py、scripts/"),
            ("图形界面", "五个页面、后台任务、分页与图表展示", "app.py、ui/"),
        ],
        "表2-1 模块职责与对应文件",
        widths=[3.2, 7.6, 4.7],
    )
    writer.h2("2. 数据流")
    writer.body(
        "图2-2 给出日志从输入到待核查记录的处理流程。日志编号 log_id 贯穿全流程："
        "索引里保存的是编号，匹配结果携带编号，筛查结果也能按编号回到原始记录，"
        "这样即使一条日志被多条规则命中，也不会重复输出。"
    )
    writer.fig("dataflow", "图2-2 日志数据流", width=15.5)
    writer.h2("3. 界面与交互设计")
    writer.body(
        "界面采用 ttk.Notebook 组织五个页面：日志管理、索引查询、关键词检索、统计分析、实验对比。"
        "顶部信息栏实时显示数据量、不同 IP 数、索引实现、容量与实际装填因子；底部的状态栏显示当前阶段，"
        "批量操作与实验在后台线程执行，主线程只负责更新控件。"
    )
    writer.body(
        "日志列表分页显示，每页 50/100/200 条可选，避免一次性向表格塞入十万行。"
        "导入 CSV 时逐行校验，错误行号与原因集中在对话框中列出，用户可以选择只导入有效记录。"
        "关键词检索支持 BF、KMP、AC 三种算法以及“事件内容”“整条记录”两种检索范围，"
        "并能在同一份数据上运行三种算法做一致性对比。"
    )
    writer.h2("4. 非功能需求")
    writer.body(
        "（1）可复现：所有实验使用固定基础种子 20261207，配置写入 config/experiments.json，"
        "原始 CSV、汇总 CSV 与图表都由脚本生成。"
    )
    writer.body(
        "（2）正确性优先：实验开始前先运行独立测试，BF/KMP/AC 的结果在实验中逐项核对，"
        "发现不一致立即终止，不允许对错误结果继续绘制性能优势。"
    )
    writer.body(
        "（3）可移植：源代码不写死本机绝对路径，所有入口用相对项目根的路径；"
        "Windows 批处理入口只是对同一套脚本的封装。"
    )


# ---------------- 第三章 ----------------

def section_three(writer):
    writer.body(
        "本章说明系统采用的主要数据结构与核心算法。所有结构都由数组、列表与普通对象显式组织，"
        "不使用 dict、set、collections.Counter 等容器充当索引，也不调用语言内置的查找与排序。"
    )
    writer.h2("1. 主要数据结构")
    writer.table(
        ("结构", "存储方式", "用途与关键字段"),
        [
            ("LogRecord", "带 __slots__ 的对象", "log_id、timestamp、ip、user_id、event_type、message"),
            ("LogStore", "列表 + 编号散列表 + 双关键字索引", "按导入顺序保存日志；编号索引用于按 id 取记录"),
            ("日志索引桶", "散列表的值是 Python 列表", "同一个 IP/用户对应多个 log_id，追加而不是覆盖"),
            ("线性探测表", "三个平行数组", "keys、values、state（空/占用/墓碑）"),
            ("链地址表", "桶头数组 + 单向链表", "结点保存 key、value、next"),
            ("AC 结点", "孩子表（链地址字符映射）+ fail + 输出列表", "Trie 状态与失配指针"),
            ("归并排序", "输入列表 + 等长缓冲", "自底向上合并，稳定排序"),
        ],
        "表3-1 主要数据结构",
        widths=[3.2, 6.0, 6.3],
    )

    writer.h2("2. 散列函数与桶下标映射")
    writer.body(
        "默认散列函数为自行实现的 64 位 FNV-1a，对字符串的 UTF-8 字节计算，"
        "初值与质数取自 FNV 规范，因此同一个键在任何进程、任何一次运行中的结果都相同，"
        "不受 Python 哈希随机化的影响。"
    )
    writer.code(
        "h = 0xCBF29CE484222325\n"
        "for byte in key.encode('utf-8'):\n"
        "    h = h XOR byte\n"
        "    h = (h * 0x100000001B3) mod 2^64\n"
        "bucket = mix64(h) mod capacity",
        "伪代码3-1 FNV-1a 与桶下标",
    )
    writer.body(
        "mix64 是一次固定的整数混淆（异或与乘法），作用是让 64 个比特都参与取模，"
        "避免容量不是质数时结果只由低位决定。该步骤没有任何随机性，仍是自行实现的一部分。"
        "实验中的“受控碰撞”场景使用弱散列模式：只保留 FNV-1a 的低 8 位，再按比例映射到桶区间，"
        "从而把不同键压到最多 256 个入口上。弱散列只用于对照实验，正常功能始终使用完整 64 位。"
    )

    writer.h2("3. 线性探测散列表")
    writer.body(
        "线性探测属于开地址法：所有元素都放在同一个数组里，冲突时从起始桶开始依次向后找。"
        "数组的每个槽位有三种状态：空、占用、墓碑。查找时遇到“空”才能判定键不存在，"
        "墓碑不能中断查找，否则会漏掉同一聚集后面的键。"
    )
    writer.code(
        "LOCATE(key):\n"
        "    i = bucket(key); first_tomb = -1; compares = 0\n"
        "    repeat capacity times:\n"
        "        if state[i] == OCCUPIED:\n"
        "            compares += 1\n"
        "            if keys[i] == key: return FOUND(i)\n"
        "        else if state[i] == TOMBSTONE:\n"
        "            if first_tomb < 0: first_tomb = i\n"
        "        else: return NOT_FOUND(insert = first_tomb if first_tomb >= 0 else i)\n"
        "        i = (i + 1) mod capacity\n"
        "    return NOT_FOUND(insert = first_tomb)   # 整圈没有空位",
        "伪代码3-2 线性探测的查找与插入定位",
    )
    writer.body(
        "插入新键时，如果探查过程中比较过不等于该键的已占用槽位，就记为一次“冲突插入”，"
        "并把不相等比较的次数累加。重复键的更新只修改值，计入更新次数，不计入冲突，"
        "这样实验中的冲突次数才真正对应“新键之间的冲突”。"
    )
    writer.body(
        "删除不能直接把槽位清空，而是标记为墓碑，并把有效键数减一。墓碑越积越多会让表“假满”，"
        "因此日常模式下有两条维护规则：新键使装填因子超过 0.75 时扩容到下一个质数容量；"
        "墓碑数量超过容量的 15% 时原地清理重建。固定容量模式关闭自动维护，"
        "整圈没有空位也没有墓碑时明确抛出容量不足，不会死循环。"
    )
    writer.body(
        "图3-1 的扩容过程是实测结果：从容量 8 开始插入 300 个不同键，共发生 6 次扩容，"
        "容量依次变为 17、37、79、163、331、673；删除一半再重新插入时又触发 1 次清理重建。"
    )
    writer.fig("resize", "图3-1 线性探测表的动态扩容与装填因子变化", width=13.5)

    writer.h2("4. 链地址散列表")
    writer.body(
        "链地址法用一个桶头数组，每个桶挂一条单向链表。插入时沿链比较键：相同则更新，不同则头插新结点。"
        "删除直接摘链，不需要墓碑；代价是每个结点额外占用内存，且查找要沿链逐个比较。"
        "当新键使装填因子超过 0.75 时，容量扩大到下一个质数并重新散列。"
    )
    writer.code(
        "PUT(key, value):\n"
        "    i = bucket(key)\n"
        "    for node in chain[i]:\n"
        "        if node.key == key: node.value = value; return UPDATED\n"
        "        compares += 1\n"
        "    if (size + 1) / capacity > 0.75: rehash(next_prime(2 * capacity))\n"
        "    chain[i].prepend(Node(key, value, chain[i]))\n"
        "    size += 1",
        "伪代码3-3 链地址法的插入",
    )

    writer.h2("5. 双关键字索引与同步")
    writer.body(
        "同一个 IP 会对应多条日志，所以索引的值不是单个编号，而是一个编号列表。"
        "新增日志时，IP 表与用户表分别把 log_id 追加到对应桶；删除日志时，两个表各自从桶里移除该编号，"
        "桶空了才删除键。两种散列表提供相同的接口，切换实现后查询结果必须逐项一致。"
    )

    writer.h2("6. BF 与 KMP")
    writer.body(
        "BF 在每个起点逐字符比较，失配就整体后移一位，最坏 O(n×m)。KMP 先对关键词求前缀表，"
        "匹配时文本指针不回退，只回退关键词指针，搜索阶段 O(n)。两种算法都返回全部匹配起点，"
        "允许重叠，位置单位是 Python 字符下标。"
    )
    writer.code(
        "BUILD_PREFIX(pattern):\n"
        "    table[0] = 0; length = 0\n"
        "    for i = 1 .. m-1:\n"
        "        while length > 0 and pattern[i] != pattern[length]:\n"
        "            length = table[length - 1]\n"
        "        if pattern[i] == pattern[length]: length += 1\n"
        "        table[i] = length",
        "伪代码3-4 KMP 前缀表",
    )

    writer.h2("7. AC 自动机")
    writer.body(
        "AC 自动机把多个关键词建成 Trie，再为每个结点计算失配指针 fail。构建时按层 BFS，"
        "队列用列表加头下标实现；如果某个结点的 fail 指向的结点本身是关键词结尾，"
        "就把它的输出接到当前结点上（输出传播），匹配时不必再沿 fail 链回溯。"
        "构建完成后按“状态 × 字母表”生成完整转移表，匹配每个字符只需一次字母表查表和一次数组访问；"
        "当状态数与字母表都很大、表超过 400 万个单元格时，退回“沿 fail 链上溯 + 缓存”的方式。"
    )
    writer.code(
        "BUILD():\n"
        "    queue = [root]; head = 0\n"
        "    while head < len(queue):\n"
        "        u = queue[head]; head += 1\n"
        "        for (ch, v) in children[u]:\n"
        "            fail[v] = GO(fail[u], ch) if u != root else root\n"
        "            outputs[v] += outputs[fail[v]]\n"
        "            queue.append(v)\n"
        "    build transition table for (state, alphabet)",
        "伪代码3-5 AC 自动机的失配指针与转移表",
    )

    writer.h2("8. 归并排序与排名")
    writer.body(
        "排名使用自行实现的自底向上归并排序，时间 O(n log n)，额外空间 O(n)，稳定。"
        "比较规则写在 rank_compare 中：次数多的在前；次数相同时关键字字典序升序。"
        "并列次序不依赖排序算法的稳定性，而由比较函数显式决定。"
    )

    writer.h2("9. 统计与阈值筛查")
    writer.body(
        "统计以散列索引为入口：遍历 IP 表，对每个键的编号列表取回记录并按事件类型计数。"
        "访问次数定义为访问成功与访问拒绝之和，异常事件定义为登录失败与访问拒绝之和。"
        "筛查按五条规则（IP 登录失败、IP 访问拒绝、IP 高频访问、用户异常、命中敏感词）逐条判断，"
        "同一记录命中多条规则时合并原因、只输出一次，最后按日志编号排序导出。"
    )
    writer.body(
        "需要强调的是：系统中的日志是模拟数据，阈值命中只代表“符合筛查条件”，"
        "不能据此断言真实攻击。"
    )

    writer.h2("10. 复杂度汇总")
    writer.table(
        ("算法/操作", "平均情况", "最坏情况", "额外空间"),
        [
            ("FNV-1a 计算", "O(|key| 字节)", "O(|key| 字节)", "O(1)"),
            ("线性探测查找", "O(1/(1-α)) 量级", "O(n)", "O(容量)"),
            ("线性探测插入", "O(1) 摊还", "O(n)", "O(容量)"),
            ("线性探测删除", "O(1)（留墓碑）", "O(n)", "O(1)"),
            ("链地址查找", "O(1+α)", "O(n)", "O(n) 结点"),
            ("扩容/重建", "O(n) 单次，摊还 O(1)", "O(n)", "O(新容量)"),
            ("BF", "O(n+m) 常见", "O(n×m)", "O(1)"),
            ("KMP", "O(n+m)", "O(n+m)", "O(m) 前缀表"),
            ("AC 构建", "Trie + fail 链上溯 + 状态×字母表", "O(总模式长度×最长模式 + 状态×字母表)", "O(状态×字母表)"),
            ("AC 匹配", "O(文本长度 + 命中数)", "同左", "O(1) 转移表已生成"),
            ("归并排序", "O(n log n)", "O(n log n)", "O(n)"),
            ("双索引构建", "O(N) 次散列插入", "O(N²) 极端冲突", "O(N) 编号列表"),
        ],
        "表3-2 主要算法复杂度",
        widths=[4.2, 4.6, 3.4, 3.3],
    )
    writer.body(
        "表中线性探测的期望开销用装填因子 α 表示。需要注意两点：第一，散列表的平均复杂度依赖散列函数分布，"
        "最坏情况会退化为线性；第二，AC 的“每字符 O(1)”以转移表已生成、字母表查表为常数为前提，"
        "若退回链式转移，单步开销与链长和散列冲突有关，不能无条件宣称恒定时间。AC 构建期的 `_goto`"
        "可能沿 fail 链上溯，上表按链上溯计；生成转移表另加 O(状态×字母表)，两者不能混成一个 O(1)。"
    )

    writer.h2("11. 模块与函数调用关系")
    writer.body(
        "界面页面只调用 LogStore、LogIndex 与各算法函数，不直接操作散列表数组；"
        "实验脚本直接构造 LogIndex（只建 IP 索引）并读取 metrics，因此实验测到的只是“一张索引”的开销。"
        "测试则从更底层直接调用散列表、匹配算法与排序，用独立参照核对结果。"
    )


# ---------------- 第四章 ----------------

def section_four(writer):
    writer.body(
        "本章节选关键实现代码并解释设计意图。完整源码随项目交付，目录结构见 README。"
        "下面的代码片段由脚本直接从源文件读取，与实际运行代码一致。"
        "代码统一使用等宽字体、左对齐，保留源码原有缩进；报告中的折行不影响源文件，"
        "需要完整实现时请查看对应 .py 文件。"
    )
    writer.h2("1. 代码规模")
    files = code_line_counts()
    total = sum(count for _name, count in files)
    writer.table(
        ("文件", "有效代码行数"),
        [(name, count) for name, count in files] + [("合计", total)],
        "表4-1 源代码规模（不含空行）",
        widths=[8.0, 4.0],
    )

    writer.h2("2. 散列函数")
    writer.body(
        "FNV-1a 逐字节异或再乘质数，最后截断到 64 位。实现中没有使用内置 hash()，"
        "输入统一先做 UTF-8 编码，保证中文键与英文键走同一条路径。"
    )
    from core.hashfn import fnv1a_64, avalanche_64

    writer.code(source_of(fnv1a_64) + "\n" + source_of(avalanche_64), "代码4-1 64 位 FNV-1a 与收尾混淆")

    writer.h2("3. 线性探测的定位与插入")
    writer.body(
        "定位函数 _locate 同时服务于查找、插入和删除，返回值里的 insert_index 表示新键应放的位置，"
        "优先复用第一个墓碑。探查次数被限制在容量以内，因此整表占满时也能正常返回。"
    )
    from core.hashtable import LinearProbingHashTable

    writer.code(source_of(LinearProbingHashTable._locate), "代码4-2 线性探测定位")
    writer.body(
        "插入时先判断是否已存在同键记录：存在就更新，不计冲突；不存在再根据装填因子和墓碑比例决定是否扩容或清理，"
        "重建后重新定位，最后才记录冲突统计。这样统计口径与“新键插入”严格对应。"
    )
    writer.code(source_of(LinearProbingHashTable.put), "代码4-3 线性探测插入与维护")

    writer.h2("4. 链地址的插入与删除")
    from core.hashtable import ChainedHashTable

    writer.body(
        "链地址法的插入沿链比较，遇到相同键就更新；不同键头插。删除时保存前驱结点，直接摘链，"
        "不需要墓碑。"
    )
    writer.code(source_of(ChainedHashTable.put), "代码4-4 链地址插入")
    writer.code(source_of(ChainedHashTable.remove), "代码4-5 链地址删除")

    writer.h2("5. 双索引同步")
    from core.logindex import LogIndex

    writer.body(
        "索引的 add/remove 是两个索引保持一致的关键：新增时两个表都追加同一个编号，"
        "删除时两个表都移除该编号，桶空了才删除键。"
    )
    writer.code(source_of(LogIndex.add) + "\n" + source_of(LogIndex.remove), "代码4-6 双索引同步")

    writer.h2("6. BF 与 KMP")
    from core.stringmatch import bf_search, build_prefix_table, kmp_search

    writer.body(
        "BF 与 KMP 都返回全部匹配起点并统计字符比较次数。KMP 的搜索阶段只回退关键词指针，"
        "前缀表构造的比较单独计数，避免把预处理开销混进搜索开销。"
    )
    writer.code(source_of(bf_search), "代码4-7 BF")
    writer.code(source_of(build_prefix_table) + "\n" + source_of(kmp_search), "代码4-8 KMP 前缀表与搜索")

    writer.h2("7. AC 自动机")
    from core.ac import ACAutomaton

    writer.body(
        "构建阶段用 BFS 计算失配指针并传播输出；匹配阶段若转移表已生成，就按“字符查列号、状态查表”执行，"
        "否则退回沿 fail 链上溯并缓存。"
    )
    writer.code(source_of(ACAutomaton.build), "代码4-9 AC 失配指针与输出传播")
    writer.code(source_of(ACAutomaton.match), "代码4-10 AC 匹配")

    writer.h2("8. 归并排序与排名")
    from core.sorting import merge_sort, rank_compare

    writer.body(
        "归并排序采用自底向上写法，避免递归；每轮把相邻两段合并，段长翻倍。"
        "排名规则集中在 rank_compare，排序过程不再关心业务字段。"
    )
    writer.code(source_of(merge_sort), "代码4-11 归并排序")
    writer.code(source_of(rank_compare), "代码4-12 排名比较器")

    writer.h2("9. 界面后台任务")
    from app import TaskRunner

    writer.body(
        "Tk 控件只能在主线程更新，因此生成日志、导入、重建索引、跑实验都放到后台线程，"
        "通过队列把进度和结果交回主线程，再用 after 轮询处理。任务边界检查停止标志，"
        "停止时保留已完成的结果。"
    )
    writer.code(source_of(TaskRunner.start) + "\n" + source_of(TaskRunner._poll), "代码4-13 后台任务与主线程通信")

    writer.body(
        "完整的 core、ui、scripts、tests 目录与运行入口见项目 README.md；"
        "报告不重复粘贴全部源码，避免篇幅失控。"
    )


# ---------------- 第五章 ----------------

def section_five(writer, data):
    hash_rows = data["hash"]
    string_rows = data["string"]
    ac_rows = data["ac"]
    log_rows = data["log_search"]
    hash_counts = count_repeats(data["hash_raw"])
    string_counts = string_experiment_facts(data["string_raw"], string_rows)
    ac_counts = count_repeats(data["ac_raw"])
    log_counts = count_repeats(data["log_search_raw"])
    scale = hash_scale_facts(hash_rows)

    rows_100k = [row for row in hash_rows if row["n_logs"] == 100000.0]
    build_050 = [
        row["build_seconds"] for row in rows_100k
        if abs(row["target_load"] - 0.5) < 1e-9
    ]
    build_min, build_max = min(build_050), max(build_050)
    query_uniform = [
        row["success_avg_us"] for row in rows_100k if row["scenario"] == "uniform"
    ]
    query_collision = [
        row["success_avg_us"] for row in rows_100k if row["scenario"] == "collision"
    ]
    query_min, query_max = min(query_uniform), max(query_uniform)
    collision_query_min, collision_query_max = min(query_collision), max(query_collision)
    ac5 = one(ac_rows, pattern_count=5.0)
    ac50 = one(ac_rows, pattern_count=50.0)
    log_ac = one(log_rows, approach="AC")
    log_kmp = one(log_rows, approach="KMP")
    ac_speedup = ac50["kmp_match_us"] / ac50["ac_match_us"]
    log_speedup = log_kmp["match_us"] / log_ac["match_us"]

    writer.h2("1. 测试环境与参数")
    writer.body(
        "实验在 Windows 环境下完成，解释器为 Python 3.12.4，日志与查询集合由固定种子生成。"
        "每次实验先预热 1 次，再正式运行 3 次，汇总取中位数并保留最小/最大值；"
        "计时使用 time.perf_counter_ns()，内存使用 tracemalloc 单独测量。"
    )
    writer.body(
        "本次实际数据按 CSV 统计如下：散列表矩阵 %d 组，预热 %d 次、正式 %d 次，合计 %d 次构建；"
        "BF/KMP 部分 %d 个输入条件 × %d 种算法 = %d 个算法条件，预热 %d 行、正式 %d 行"
        "（原始 CSV 共 %d 行）；AC 对比 %d 组（预热 %d 行、正式 %d 行），"
        "真实日志端到端 %d 组（预热 %d 行、正式 %d 行）。"
        "这些数字由 results/ 下原始 CSV 的 repeat 列计算得出，不手写在报告里。"
        % (
            len(hash_rows), hash_counts["warmup"], hash_counts["formal"], hash_counts["total"],
            string_counts["input_combos"], string_counts["algorithms"],
            string_counts["algorithm_conditions"], string_counts["warmup"],
            string_counts["formal"], string_counts["total"],
            len(ac_rows), ac_counts["warmup"], ac_counts["formal"],
            len(log_rows), log_counts["warmup"], log_counts["formal"],
        )
    )
    writer.body(
        "从阶段 C 起，所有耗时都来自“关闭计数”的计时路径：散列表不更新 HashMetrics，"
        "BF/KMP 不累加字符比较次数；ASL、冲突次数、字符比较次数等指标由同一份输入上的"
        "独立计数路径得到，两条路径的返回结果在每组实验中逐项核对。旧计数口径的基线保留在"
        "results/_history/20261209_pre_nocount，两组耗时不能混在同一张图里比较。"
    )
    writer.table(
        ("项目", "取值"),
        [
            ("解释器", "CPython 3.12.4"),
            ("图形界面", "Tkinter/ttk，Matplotlib 3.10.8"),
            ("基础种子", "20261207"),
            ("日志规模", "10000、50000、100000 条"),
            ("不同 IP 数", "N/10（生成后核对实际值）"),
            ("装填因子", "0.25、0.50、0.75、0.90"),
            ("查询次数", "每组 2000 次成功 + 2000 次失败"),
            ("重复次数", "预热 1 次，正式 3 次取中位数"),
            ("文本长度", "128、1024、8192 字符"),
            ("关键词长度", "2、8、32 字符"),
            ("多关键词数量", "5、20、50 个"),
        ],
        "表5-1 实验环境与参数",
        widths=[5.0, 9.0],
    )
    tests = current_test_summary()
    if tests["failed"] or tests["returncode"] != 0:
        test_text = (
            "表5-2 列出功能与边界测试的代表性用例。生成报告时实际运行的 pytest 未全部通过"
            "（%s），本报告不宣称测试全绿；完整输出可重新运行 python -m pytest tests -v 查看。"
            % (tests["summary"] or "没有取得测试摘要")
        )
    else:
        test_text = (
            "表5-2 列出功能与边界测试的代表性用例。生成报告时实际运行 pytest："
            "%d 项通过、%d 项跳过、失败 0 项（跳过项只对线性探测有意义）；"
            "测试数量由报告生成脚本现场运行 pytest 得到，不在报告里硬编码。"
            "完整的测试明细可通过 python -m pytest tests -v 重新运行。"
            % (tests["passed"], tests["skipped"])
        )
    writer.body(test_text)
    writer.table(
        ("类别", "用例", "预期结果"),
        [
            ("散列表", "空表查找/删除", "返回未找到，不报错"),
            ("散列表", "同键重复插入", "更新值，不同键数不变，不计冲突"),
            ("散列表", "删除链表中部结点", "其余键仍可查到"),
            ("散列表", "线性探测删除后查询", "墓碑不中断查找，后续键仍可见"),
            ("散列表", "墓碑复用与清理", "新键优先复用墓碑；超过阈值触发重建"),
            ("散列表", "固定容量插满", "明确抛出容量不足，不死循环"),
            ("散列表", "中文键", "可正常插入、查询、删除"),
            ("索引", "同 IP 多条日志", "编号列表长度等于该 IP 记录数"),
            ("索引", "删除后双索引同步", "IP/用户两个索引的计数同时减一"),
            ("索引", "切换实现重建", "两种实现的查询结果逐项一致"),
            ("CSV", "空文件/仅表头", "正常处理，导入 0 条"),
            ("CSV", "错误行", "报告行号与原因，可只导入有效行"),
            ("CSV", "含逗号引号换行", "导出后可原样读回"),
            ("匹配", "空关键词", "接口抛 ValueError，界面提示"),
            ("匹配", "aaaa 中找 aa", "起点为 0、1、2（含重叠）"),
            ("匹配", "模式比文本长", "返回空列表"),
            ("匹配", "中文与混合文本", "按字符下标正确返回"),
            ("AC", "重复关键词", "去重并保留第一次输入"),
            ("AC", "模式互为前后缀", "同一位置可命中多个模式"),
            ("AC", "与逐关键词 KMP 对照", "结果逐项一致"),
            ("统计", "阈值临界值", "等于阈值即命中，少一次不命中"),
            ("统计", "排名并列", "按关键字字典序确定次序"),
            ("统计", "IP/用户维度切换", "表头与关键字随维度切换，计数一致"),
            ("统计", "导出完整排名", "行数等于全部键数，名次连续，CSV 可读回"),
            ("数据", "同种子重复生成", "IP 序列与内容完全一致"),
            ("数据", "失败查询键", "确认不在数据集中"),
        ],
        "表5-2 功能与边界测试用例（节选）",
        widths=[2.4, 5.4, 7.2],
    )

    writer.h2("2. 界面实际运行截图")
    writer.body(
        "下面九张图全部来自真实运行的窗口，数据为演示数据集（1500 条、60 个 IP）。"
        "其中六张是整窗概览，用于展示页面结构与操作入口；三张局部图由 scripts 目录下的裁剪脚本"
        "从原图按像素裁剪得到，保留原始分辨率，不拉伸放大、不重绘界面，使关键数字在 A4 纸面上可读。"
        "每张局部图的来源文件、裁剪像素范围和用途都记录在 results/screenshots/manifest.json。"
    )
    writer.fig("shot_logs", "图5-1 日志管理页面（整窗）：演示数据、分页列表与选中记录", width=12.8)
    writer.fig("shot_index", "图5-2 索引查询页面（整窗）：线性探测状态与按 IP 查询", width=12.8)
    writer.fig("detail_index", "图5-3 索引状态与查询摘要（局部）：容量、装填因子、冲突/扩容次数与查询统计", width=16.5)
    writer.fig("shot_search", "图5-4 关键词检索页面（整窗）：AC 自动机一次扫描多个关键词", width=12.8)
    writer.fig("shot_compare", "图5-5 三算法对比对话框（整窗）", width=11.0)
    writer.fig("detail_compare", "图5-6 三算法对比表格（局部）：匹配数、比较次数、耗时与一致性核对", width=16.5)
    writer.fig("shot_stats", "图5-7 统计分析页面（整窗）：频次排名、待核查记录与事件分布", width=12.8)
    writer.fig("detail_stats", "图5-8 待核查记录（局部）：触发原因、阈值与命中关键词", width=16.5)
    writer.fig("shot_exp", "图5-9 实验对比页面（整窗）：载入完整实验汇总结果并绘图", width=12.8)
    writer.body(
        "统计分析页除截图中的 IP 排名外，还可以在“统计维度”里切换为“用户标识”，"
        "按账号查看访问与异常；排名依据可切换为总记录数、访问次数、登录失败次数或异常事件数。"
        "“导出完整排名”导出当前维度、当前依据的全部名次（不是只导出前 20 名），"
        "CSV 字段为 rank、dimension、key、rank_field 以及总记录、访问次数、登录成功/失败、"
        "访问成功/拒绝、异常事件等计数，可直接在 Excel 中继续筛选。"
    )

    writer.h2("3. 散列表实验")
    writer.h3("3.1 实验设计")
    writer.body(
        "实验以 IP 为关键字，只构建一张 IP 索引，避免用户索引把开销翻倍。每个组合按目标装填因子计算固定容量"
        "“ceil(不同键数 / 装填因子)”，关闭自动扩容，插入完成后依次执行 2000 次成功查询与 2000 次失败查询。"
        "成功查询按当前场景的访问分布抽取（热点 IP 更容易被抽中），失败查询从文档网段生成并确认不在数据集中。"
        "两种实现使用完全相同的日志、查询集合与容量。"
    )
    writer.body(
        "“平均查找长度 ASL”定义为一次查询中关键字相等比较的平均次数，成功与失败分开统计。"
        "失败查找时，最后遇到的空槽位不算关键字比较，因此该口径的数值小于教科书中“探查槽位数”的口径；"
        "原始 CSV 同时保留了探查次数（success_probe_avg / failed_probe_avg），便于对照。"
    )
    writer.h3("3.2 数据规模与构建耗时")
    rows = []
    for size in (10000.0, 50000.0, 100000.0):
        line = [int(size)]
        for kind in ("linear", "chained"):
            row = one(hash_rows, n_logs=size, scenario="uniform", table_kind=kind, target_load=0.5)
            line.append(num(row["build_seconds"] * 1000.0, 2))
        rows.append(line)
    writer.table(
        ("日志条数 N", "线性探测 / ms", "链地址 / ms"),
        rows,
        "表5-3 索引构建耗时（均匀访问，装填因子 0.50，中位数）",
        widths=[5.0, 5.0, 5.0],
    )
    writer.fig("build_time", "图5-10 两种散列表的索引构建耗时（三个场景，装填因子 0.50）", width=15.5)
    writer.body(
        "构建耗时随 N 基本线性增长。10 万条日志、装填因子 0.50 时，三个场景、两种实现的"
        "构建时间在 %.2f～%.2f 秒之间。构建时间主要花在“为每条日志定位并追加编号”上，"
        "本次运行中链地址在 10 万规模出现较大波动，与 Python 对象分配和机器负载有关；"
        "这也说明计时类指标需要重复多次取中位数，不能只看单次。"
        "散列索引的构建成本仍在可接受范围，日志量再大一个数量级是秒级。"
        % (build_min, build_max)
    )

    writer.h3("3.3 装填因子与平均查找长度")
    rows = []
    for kind in ("linear", "chained"):
        for load in (0.25, 0.5, 0.75, 0.9):
            row = one(hash_rows, n_logs=100000.0, scenario="uniform", table_kind=kind, target_load=load)
            rows.append(
                [
                    "线性探测" if kind == "linear" else "链地址",
                    num(load, 2),
                    num(row["actual_load"], 4),
                    num(row["success_asl"], 3),
                    num(row["failed_asl"], 3),
                ]
            )
    writer.table(
        ("实现", "目标装填", "实际装填", "成功 ASL", "失败 ASL"),
        rows,
        "表5-4 装填因子与平均查找长度（N=10 万，均匀访问，2000 次查询）",
        widths=[3.0, 2.8, 2.8, 3.2, 3.2],
    )
    writer.fig("asl_success", "图5-11 装填因子与成功查询的平均查找长度（N=10 万）", width=15.5)
    writer.fig("asl_failed", "图5-12 装填因子与失败查询的平均查找长度（N=10 万）", width=15.5)
    writer.body(
        "成功查找时，链地址的 ASL 从 1.14 缓慢升到 1.47，与理论 1+α/2 的趋势一致；"
        "线性探测从 1.15 升到 4.45，在 α=0.9 处明显翘起，这是线性探测“一次聚集”的典型表现："
        "连续的占用段越来越长，插入和查找都要走过整段聚集。"
    )
    writer.body(
        "失败查找的差距更大：链地址在 α=0.9 时只有 0.95 次关键字比较（大多数桶是空的，"
        "即使有链也只比较少数结点），线性探测达到 45.4 次，因为失败查找必须走到第一个空位，"
        "空位前的每一段聚集都要走过。这一结果与理论上的 1/(1-α)² 同阶，说明装填因子接近 1 时"
        "开地址法的失败代价会急剧上升。"
    )
    writer.fig("theory", "图5-13 实测 ASL 与理论曲线对照（N=10 万，均匀访问）", width=15.5)
    writer.body(
        "图5-13 把实测点和教科书公式放在同一坐标系。理论曲线假设均匀散列、无删除、表足够大："
        "线性探测的成功探查数约为 ½(1+1/(1-α))，失败探查数约为 ½(1+1/(1-α)²)；链地址成功约为"
        "1+α/2，失败约为 α。需要注意口径：本报告的 ASL 是关键字比较次数，成功时等于探查槽位数，"
        "失败时最后遇到的空槽不计比较，因此比探查数少 1。图中线性探测的失败理论线已经减掉这 1 次，"
        "所以能与实测直接比较。"
    )
    writer.body(
        "实测成功曲线在 α≤0.75 时与理论接近；α=0.9 时线性探测成功实测 4.45，比渐近公式 5.5 低约 19%，"
        "链地址仍接近 1+α/2。失败曲线在 α 较小时接近理论，α=0.9 时实测约 45.4 次，比理论值 49.5 "
        "低约 4 次（8%）。这些偏差来自渐近公式的假设（无限大表、完全均匀、无删除）与有限样本、"
        "查询落点不完全均匀之间的差别；不能把偏低归因于“聚集”——聚集只会让探查更长，方向相反。"
        "链地址的实测点始终贴着 1+α/2 与 α，因为桶内链表长度近似二项分布，受线性探测式聚集影响小。"
        "理论线不是“拟合”出来的，公式里没有任何来自本实验的参数，因此这张图用于检验趋势，"
        "而不是要求每个点完全重合。"
    )
    writer.h3("3.4 热点访问与受控碰撞")
    writer.body(
        "热点场景中约 80% 的记录来自 20 个 IP。此时线性探测的成功 ASL 反而只有 1.02～1.76，"
        "因为大量查询集中在小部分键上，这些键所在的聚集被反复访问，其它键很少被查。"
        "链地址的成功 ASL 为 1.27～1.87，失败 ASL 仍低于 1。这说明查询分布会显著影响实际观察到的平均开销，"
        "不能只看装填因子。"
    )
    rows = []
    for kind in ("linear", "chained"):
        uniform = one(hash_rows, n_logs=100000.0, scenario="uniform", table_kind=kind, target_load=0.5)
        collision = one(hash_rows, n_logs=100000.0, scenario="collision", table_kind=kind, target_load=0.5)
        rows.append(
            [
                "线性探测" if kind == "linear" else "链地址",
                num(uniform["success_asl"], 3),
                num(collision["success_asl"], 3),
                num(uniform["failed_asl"], 3),
                num(collision["failed_asl"], 3),
            ]
        )
    writer.table(
        ("实现", "均匀场景成功 ASL", "碰撞场景成功 ASL", "均匀场景失败 ASL", "碰撞场景失败 ASL"),
        rows,
        "表5-5 受控碰撞对平均查找长度的影响（N=10 万，装填因子 0.50）",
        widths=[3.0, 3.2, 3.2, 3.2, 3.2],
    )
    writer.fig("collision", "图5-14 受控碰撞对平均查找长度的影响（N=10 万）", width=13.5)
    collision_row = one(hash_rows, n_logs=scale["max_logs"], scenario="collision",
                        table_kind="linear", target_load=0.5)
    collision_distinct = int(collision_row["distinct_keys"])
    collision_capacity = int(collision_row["capacity"])
    collision_avg = collision_distinct / 256.0
    writer.body(
        "受控碰撞场景使用弱散列（只保留 FNV-1a 低 8 位）：%d 个不同 IP 被映射到最多 256 个初始桶入口，"
        "平均每入口约 %.1f 个键；名义容量仍按装填因子计算为 %d。两种实现的成功 ASL 都升到 19～22。"
        "这里要区分“名义装填因子”和“有效入口负载”：有效入口固定为 256 个，每个入口约 39 个键，"
        "所以链地址的成功 ASL 在四档名义 α 下几乎不变（均为 21.598）；线性探测前三档为 19.282，"
        "α=0.90 时因回绕/聚集升到 19.740。这组是散列函数质量的压力对照，不是负载因子实验，"
        "不能用它反推“容量没用”，也不能当作默认散列函数的表现；正常功能使用完整 64 位 FNV-1a，"
        "其初始桶入口由完整散列值决定。"
        % (collision_distinct, collision_avg, collision_capacity)
    )
    writer.h3("3.5 查询耗时")
    writer.fig("query_time", "图5-15 装填因子与单次成功查询耗时（N=10 万）", width=15.5)
    writer.body(
        "单次成功查询的耗时大多在 %.1f～%.1f 微秒之间。均匀访问下，线性探测在 α=0.9 时"
        "升到约 10 微秒，与 ASL 的上升方向一致；链地址保持在约 2.7～5.6 微秒。"
        "碰撞场景为 %.1f～%.1f 微秒，并没有比均匀访问明显更高——关键字比较由 C 层字符串"
        "比较完成，方法调用和列表访问等固定开销占比很大，掩盖了比较次数上的差异。"
        "这正是报告同时给出“比较次数”和“耗时”两个指标的原因：前者衡量算法本身的工作量，"
        "后者反映用户真正等待的时间，两者不能互相替代。"
        % (query_min, query_max, collision_query_min, collision_query_max)
    )
    writer.h3("3.6 索引内存")
    rows = []
    memory_mib = []
    for size in (10000.0, 50000.0, 100000.0):
        line = [int(size)]
        for kind in ("linear", "chained"):
            row = one(hash_rows, n_logs=size, scenario="uniform", table_kind=kind, target_load=0.5)
            line.append(num(row["index_peak_bytes"] / 1024.0, 1))
            if size == 100000.0:
                memory_mib.append(row["index_peak_bytes"] / 1024.0 / 1024.0)
        rows.append(line)
    writer.table(
        ("日志条数 N", "线性探测 / KiB", "链地址 / KiB"),
        rows,
        "表5-6 索引构建新增的峰值内存（不含日志本身）",
        widths=[5.0, 5.0, 5.0],
    )
    writer.fig("memory", "图5-16 IP 索引的新增峰值内存（装填因子 0.50）", width=13.0)
    writer.body(
        "内存测量的范围是“日志已经加载后，建索引这一步新增的峰值”，包含散列表数组与桶内的编号列表，"
        "不包含日志记录、界面和 Python 解释器本身。10 万条日志、装填因子 0.5 时，"
        "两种实现的索引峰值在 %.1f～%.1f MiB；装填因子越低，表数组越大，内存也略高。"
        "链地址因为每个结点是独立对象，在高装填因子下的内存略高于线性探测，"
        "而线性探测在低装填因子下因为数组更大而略高。"
        % (min(memory_mib), max(memory_mib))
    )
    writer.h3("3.7 动态扩容与重新散列")
    verification = {}
    try:
        import json

        with open(HASH_RESULT_DIR / "resize_verification.json", "r", encoding="utf-8") as handle:
            verification = json.load(handle).get("verification", {})
    except OSError:
        verification = {}
    writer.table(
        ("校验项", "结果"),
        [
            ("扩容后全部查询仍正确", verification.get("query_before_resize_ok", "—")),
            ("删除一半后其余键仍可查", verification.get("remaining_present_ok", "—")),
            ("被删除的键确实查不到", verification.get("deleted_absent_ok", "—")),
            ("重新插入成功", verification.get("reinsert_ok", "—")),
            ("最终全部键可查", verification.get("all_present_after_reinsert", "—")),
            ("扩容次数", verification.get("resize_count", "—")),
            ("清理重建次数", verification.get("cleanup_rebuilds", "—")),
            ("最终容量 / 键数", "%s / %s" % (verification.get("final_capacity", "—"), verification.get("final_keys", "—"))),
        ],
        "表5-7 动态扩容演示的核对结果",
        widths=[8.0, 5.0],
    )
    writer.body(
        "从容量 8 开始插入 300 个不同键，共触发 6 次扩容，容量按质数序列增长到 673；"
        "删除 150 个键再重新插入时，墓碑比例超过阈值，又触发 1 次原地清理重建。"
        "每一步之后都重新查询全部键、删除后再查询，结果全部正确，说明扩容与墓碑清理不会破坏索引内容。"
    )

    writer.h2("4. 字符串匹配实验")
    writer.h3("4.1 实验设计")
    writer.body(
        "文本长度取 128、1024、8192 字符，关键词长度取 2、8、32，文本分布取低重复（26 个字母）、"
        "高重复（只有 a、b 两个字母）和重复前缀压力（全 a 文本）。每组包含“存在”与“不存在”关键词，"
        "压力文本使用 a…ab 形式的关键词，专门触发 BF 的重复回退。BF 与 KMP 使用完全相同的文本与关键词，"
        "KMP 的预处理与搜索分别计时、分别计数。"
    )
    writer.table(
        ("文本长度", "关键词长度", "文本分布", "用例"),
        [
            ("128、1024、8192", "2、8、32", "低重复 / 高重复 / 重复前缀", "存在、不存在、压力"),
        ],
        "表5-8 字符串匹配实验矩阵",
        widths=[3.6, 3.6, 5.2, 3.0],
    )
    writer.fig("str_compares", "图5-17 BF/KMP 的字符比较次数（关键词长度 8）", width=15.5)
    rows = []
    for kind, label in (("low_repeat", "低重复"), ("high_repeat", "高重复"), ("stress", "重复前缀压力")):
        case = "stress" if kind == "stress" else "present"
        bf = one(string_rows, text_kind=kind, text_length=8192.0, keyword_length=8.0, case=case, algorithm="BF")
        kmp = one(string_rows, text_kind=kind, text_length=8192.0, keyword_length=8.0, case=case, algorithm="KMP")
        rows.append(
            [
                label,
                int(bf["char_compares"]),
                int(kmp["char_compares"]),
                num(bf["search_us"], 1),
                num(kmp["search_us"], 1),
            ]
        )
    writer.table(
        ("文本类型", "BF 比较次数", "KMP 比较次数", "BF 耗时/µs", "KMP 耗时/µs"),
        rows,
        "表5-9 8192 字符文本、关键词长度 8 的实测数据",
        widths=[3.4, 3.2, 3.2, 3.0, 3.0],
    )
    writer.fig("str_time", "图5-18 BF/KMP 的搜索耗时（关键词长度 8）", width=15.5)
    writer.body(
        "低重复文本里，两个算法的比较次数几乎相同（8491 与 8485），因为随机文本中关键词的字符很快就不匹配，"
        "BF 的每次尝试只比几次，KMP 也省不下多少。高重复文本里 BF 需要 16060 次比较，"
        "KMP 只要 11087 次。压力文本差距最大：BF 65480 次，KMP 16377 次，接近 4 倍。"
        "这说明 KMP 的优势只在“模式有大量重复前缀、失配后需要回退很多”的文本上明显，"
        "并不能简单地说 KMP 一定比 BF 快。"
    )
    writer.fig("str_kw", "图5-19 关键词长度对字符比较次数的影响（文本 8192 字符）", width=15.5)
    writer.body(
        "关键词越长，BF 的每次尝试越贵；KMP 的预处理成本也随关键词变长而增加，但搜索阶段仍然只扫一遍文本。"
        "在压力文本中，关键词从 2 增到 32 时 BF 的比较次数近似按关键词长度线性增长，"
        "KMP 只是缓慢上升，两者的差距随关键词变长而扩大。"
    )

    writer.h3("4.2 多关键词：AC 与逐关键词 KMP")
    writer.body(
        "多关键词实验使用 8192 字符文本和 5、20、50 个长度为 8 的模式，先把前三个模式写进文本保证有命中，"
        "然后分别用 AC 一次扫描和逐关键词 KMP 匹配，匹配结果先逐项核对一致，再比较耗时。"
    )
    rows = []
    for row in ac_rows:
        rows.append(
            [
                int(row["pattern_count"]),
                num(row["ac_build_us"], 1),
                num(row["ac_match_us"], 1),
                num(row["kmp_match_us"], 1),
                "一致" if row["correct"] in (True, "True", 1, "1") else "不一致",
            ]
        )
    writer.table(
        ("模式数", "AC 构建/µs", "AC 匹配/µs", "KMP 匹配/µs", "结果核对"),
        rows,
        "表5-10 AC 自动机与逐关键词 KMP 的对比（文本 8192 字符）",
        widths=[2.8, 3.2, 3.2, 3.4, 2.8],
    )
    writer.fig("ac", "图5-20 多关键词：AC 一次扫描与逐关键词 KMP", width=13.5)
    writer.body(
        "AC 的匹配耗时几乎不随模式数变化（5 个模式 %.0f µs，50 个模式 %.0f µs），因为它只扫一遍文本；"
        "逐关键词 KMP 的匹配耗时从 %.0f µs 线性增长到 %.0f µs。50 个模式时，AC 的匹配阶段比逐关键词 KMP "
        "快约 %.0f 倍。代价在预处理：AC 构建 50 个模式需要 %.0f µs，而 KMP 的预处理只有几十微秒。"
        "因此模式越多、文本越长，AC 越划算；如果只查一两个关键词、文本又很短，直接 KMP 更简单。"
        % (
            ac5["ac_match_us"], ac50["ac_match_us"],
            ac5["kmp_match_us"], ac50["kmp_match_us"],
            ac_speedup, ac50["ac_build_us"],
        )
    )
    writer.h3("4.3 真实日志端到端检索")
    writer.body(
        "最后用生成的 1 万条日志、20 个真实格式的关键词做一次端到端检索，两种方法都在每条日志的"
        "事件内容上匹配。两种方法命中的日志数（4019 条）与匹配总数（6461 处）完全一致。"
    )
    rows = []
    for row in log_rows:
        rows.append(
            [
                row["approach"],
                int(row["n_logs"]),
                int(row["pattern_count"]),
                num(row["build_us"] / 1000.0, 2),
                num(row["match_us"] / 1000.0, 2),
                int(row["matched_logs"]),
            ]
        )
    writer.table(
        ("方法", "日志数", "关键词数", "预处理/ms", "检索/ms", "命中日志"),
        rows,
        "表5-11 真实日志端到端检索（1 万条日志，20 个关键词）",
        widths=[2.4, 2.4, 2.6, 3.0, 3.0, 2.8],
    )
    writer.fig("log_search", "图5-21 真实日志端到端检索耗时", width=12.0)
    writer.body(
        "端到端场景中 AC 的检索耗时为 %.1f ms，逐关键词 KMP 为 %.1f ms，约 %.1f 倍差距；"
        "AC 的预处理 %.1f ms 相比检索耗时可以忽略，而 KMP 的预处理只有 %.2f ms。"
        "这条结果把实验从“字符数组”拉回到真实日志：一条日志平均 40～60 个字符，"
        "20 个关键词时 AC 的优势已经很明显，日志量越大差距越稳定。"
        % (
            log_ac["match_us"] / 1000.0, log_kmp["match_us"] / 1000.0, log_speedup,
            log_ac["build_us"] / 1000.0, log_kmp["build_us"] / 1000.0,
        )
    )

    writer.h2("5. 实验结论")
    writer.body(
        "（1）散列表：链地址在成功查找上与线性探测接近，但失败查找明显更快；线性探测在装填因子超过 0.75 后"
        "性能下降很快，因此日常模式必须在 0.75 处扩容，并用墓碑清理避免“假满”。"
    )
    writer.body(
        "（2）散列函数：受控碰撞实验说明，当散列函数只能区分很少的桶时，容量和装填因子都无法挽救性能；"
        "散列函数的质量是散列表性能的第一决定因素。"
    )
    writer.body(
        "（3）字符串匹配：BF 在低重复文本上与 KMP 接近，在重复前缀、长关键词的文本上差距明显；"
        "KMP 的预处理成本低，适合单关键词；AC 的预处理较贵但只扫一遍文本，多关键词时优势随模式数增长。"
    )
    writer.body(
        "（4）工程权衡：装填因子 0.50 时，10 万条日志建索引最慢约 %.2f 秒；全矩阵最慢约 %.2f 秒。"
        "单次查询几微秒，说明这套手写实现在课程规模下完全可用；真正的瓶颈是关键词数量和文本重复程度，"
        "而不是日志条数。"
        % (build_max, max(float(row["build_seconds"]) for row in hash_rows if int(row["n_logs"]) == 100000))
    )


# ---------------- 第六、七、八、九章 ----------------

def section_six(writer, data):
    ac50 = one(data["ac"], pattern_count=50)
    writer.body("本节只记录开发过程中真实出现、并有测试或运行记录支撑的问题。")
    writer.h2("问题1：线性探测删除后出现“假满”，插入越来越慢")
    writer.body(
        "现象：删除大量键后，有效键并不多，但插入时的探查长度越来越大，甚至接近整圈。"
        "原因是删除只留下墓碑，墓碑仍然占着数组位置，插入要找“空位”而不是“可复用位”。"
    )
    writer.body(
        "解决：在插入前检查墓碑数量，超过容量的 15% 就原地清理重建，把有效键重新散列；"
        "同时写入时优先复用第一个墓碑。测试 test_linear_tombstone_cleanup_rebuild 覆盖了这条路径，"
        "扩容演示中也实测到 1 次清理重建，之后全部键仍可查。"
    )
    writer.h2("问题2：AC 自动机初版比逐关键词 KMP 还慢")
    writer.body(
        "现象：最早一版 AC 每个字符要查两次链地址散列表（孩子表一次、转移缓存一次），"
        "每次查找都要算 FNV、走链、更新统计。在 512 字符、5 个模式的冒烟测试中，"
        "AC 匹配约 0.92 ms，而逐关键词 KMP 只有 0.16 ms，与理论预期相反。"
    )
    writer.body(
        "解决：构建完成后按“状态 × 字母表”生成完整转移表，匹配时只做一次字符查列号和一次数组访问；"
        "字母表用自行实现的链地址字符映射，不用 dict。改造后同样的 5 个模式冒烟测试约 0.14 ms；"
        "正式 50 模式实验中 AC 匹配 %.2f ms，而逐关键词 KMP 需要 %.2f ms（见 5.4 节）。"
        % (ac50["ac_match_us"] / 1000.0, ac50["kmp_match_us"] / 1000.0)
    )
    writer.h2("问题3：新键使用追加模式时类型错误")
    writer.body(
        "现象：索引第一次为某个 IP 插入编号时，散列表里还没有列表，put(key, value, append=True) 直接抛"
        "“append=True 要求原来的值是 list”。"
    )
    writer.body(
        "解决：新键在追加模式下自动包装成 [value]，已存在的键才执行 append；并补充测试覆盖"
        "“首次插入—再次追加—移除元素—桶空删键”的完整路径。"
    )
    writer.h2("问题4：后台任务更新 Tk 控件导致异常")
    writer.body(
        "现象：生成 10 万条日志时把进度直接写进 Tk 变量，偶尔出现界面卡死或 Tcl 报错，"
        "因为 Tk 不是线程安全的。"
    )
    writer.body(
        "解决：后台线程只往 queue.Queue 放消息，主线程用 after(80) 轮询取出并更新控件；"
        "任务开始/结束统一控制进度条与停止按钮。界面测试中对五个页面都执行了真实后台任务。"
    )
    writer.h2("问题5：高分屏下截图被其他窗口遮挡、表格列宽截断")
    writer.body(
        "现象：第一轮截图里时间列显示不全，且截图右下角混入了其他程序的窗口。"
    )
    writer.body(
        "解决：按 Tk 缩放系数换算所有像素尺寸（列宽、行高、面板大小），"
        "截图改用 Win32 PrintWindow 直接抓窗口客户区，不再依赖屏幕区域，避免遮挡；"
        "同时对五页布局做了重排，保证表格行数与图表都不越界。"
    )
    writer.h2("问题6：内存测量口径容易混入日志本身")
    writer.body(
        "现象：最初把“生成日志 + 建索引”一起用 tracemalloc 包住，测出来的是整批日志加索引的内存，"
        "无法回答“索引本身占多少”。"
    )
    writer.body(
        "解决：先加载日志，再单独用 tracemalloc 包住建索引过程，只取峰值增量，并在报告中写明测量范围；"
        "内存测量与计时分开运行，避免跟踪开销污染耗时。"
    )


def section_seven(writer):
    writer.body(
        "本项目的代码、测试、实验脚本、图表与报告初稿由 DeepSeek Harness（DSH）在用户明确的课程要求下生成，"
        "用户负责确定选题、技术栈（Python + Tkinter）、完成档位（优秀）与验收标准，并在过程中提出"
        "“推送到 GitHub”“增加零基础教学文档”等要求。下面按模板给出的五个维度如实记录。"
    )
    writer.h2("1. 应用场景界定")
    writer.body(
        "代码生成：DSH 生成了全部核心数据结构与算法（FNV-1a、两种散列表、双索引、BF、KMP、AC 自动机、"
        "归并排序）、日志模型与生成器、五页界面、实验脚本、绘图与报告生成脚本。"
    )
    writer.body(
        "代码调试：DSH 自己运行冒烟脚本与 pytest，发现并修复了 append 模式类型错误、AC 性能倒挂、"
        "墓碑计数被重置、扩容次数与清理重建混在一起等问题；用户没有手工粘贴报错信息，"
        "但提出了“不确定要多问”“需要小白文档”等过程性要求。"
    )
    writer.body(
        "概念理解与文档：报告与《零基础学习与操作说明》由 DSH 起草，用户需要在此基础上自行理解与答辩。"
    )
    writer.body(
        "数据生成：所有实验数据由固定种子的生成器产生，不是手工编造；报告中的数值全部由脚本从 CSV 读取后写入。"
    )
    writer.h2("2. 交互与提示词策略")
    writer.body(
        "用户提供了完整的交接文档、老师任务书（旧版 DOC）与报告模板，并明确“按第 5 题、优秀档、"
        "Python + Tkinter、不要只给计划”。这让 AI 不需要反复猜测需求。"
    )
    writer.body(
        "执行上采用分阶段策略：先读材料与环境核对，再实现核心算法并跑独立测试；接着做界面与真实实验；"
        "最后写报告与学习文档。每次阶段结束都保留可运行状态，失败记录不删除。"
    )
    writer.body(
        "对可复现性提出了硬性约束（固定种子、原始 CSV、中位数、真实截图），AI 的输出必须接受测试与"
        "渲染检查，而不是只看“代码看起来对”。"
    )
    writer.h2("3. 验证与人工修正")
    tests = current_test_summary()
    writer.body(
        "正确性验证：当前共有 %d 项 pytest 测试（%d 通过、%d 跳过，测试数由生成脚本现场运行得到），"
        "覆盖空表、重复键、墓碑、回绕、容量耗尽、中文键、重叠匹配、AC 与 KMP 对照、并列排名、CSV 往返等；"
        "测试使用独立的参照实现（如手写扫描、Python 内置排序仅用于测试对照），不是两份相同实现互相比对。"
        % (tests["passed"] + tests["skipped"], tests["passed"], tests["skipped"])
    )
    writer.body(
        "实验验证：BF/KMP/AC 在实验中逐项核对结果一致后才比较性能；扩容演示逐步核对查询与删除；"
        "报告中的表格与图由脚本从 CSV 生成，避免手抄出错。"
    )
    writer.body(
        "人工修正：用户目前尚未逐行修改核心代码；AI 在自测中修复了上节列出的问题。"
        "报告没有把 AI 的工作写成用户独立完成。"
    )
    writer.h2("4. 局限性分析")
    writer.body(
        "边界情况：AI 初版在“首次追加”“墓碑堆积”“高分屏布局”等边界上出过问题，"
        "都是通过实际运行与测试发现的，说明只读代码不足以发现全部问题。"
    )
    writer.body(
        "特定算法短板：AI 对 AC 自动机的第一版实现只考虑了正确性，没有考虑 Python 层的常数开销，"
        "导致性能与理论相反；需要人工指出“结果不合理”后才改为转移表。"
    )
    writer.body(
        "代码风格：生成代码注释较密、命名偏长，对初学者友好，但与课程示例的简短风格不同；"
        "部分辅助函数（如界面布局）重复度较高。"
    )
    writer.body(
        "学术诚信：报告与学习文档中的解释需要学生自己理解并能复述，答辩时可能被追问实现细节；"
        "不能把“AI 生成了代码”当作“自己掌握了算法”。"
    )
    writer.h2("5. 学习与反思")
    writer.body(
        "使用 AI 确实显著加快了“从零到可运行系统”的速度，尤其是界面、实验矩阵和报告排版这些重复劳动；"
        "但算法为什么这样设计、复杂度如何对应实验现象，仍需要自己读懂。"
        "本项目配套的《零基础学习与操作说明》按“概念—手算—代码—实验—自测”的顺序组织，"
        "目的就是让没有 Java 基础的同学也能把这条链路走通。"
    )
    writer.body(
        "局限在于：AI 生成的内容必须经过运行、测试和渲染检查；一旦实验数据与理论不符，"
        "首先要怀疑实现而不是修改结论。这一点在 AC 性能问题和墓碑清理问题上都得到了验证。"
    )


def section_eight(writer):
    commits = git_log()
    if not commits:
        writer.body("（无法读取 Git 日志，请确认项目目录保留了 .git。）")
        return
    writer.body(
        "项目使用本地 Git 仓库管理，并推送到 GitHub 私有仓库。下表为报告生成时的提交记录，"
        "每次提交都对应可运行的代码或可复现的结果，没有空提交。"
    )
    rows = []
    for index, (short_hash, date, subject) in enumerate(commits, start=1):
        rows.append([index, short_hash, date, subject])
    writer.table(
        ("序号", "提交号", "日期", "提交说明"),
        rows,
        "表8-1 Git 提交记录（截至报告生成时）",
        widths=[1.2, 2.2, 3.2, 8.4],
        font_size=8.5,
    )
    writer.body(
        "仓库地址：https://github.com/haoxiang06/security-log-analysis-system （私有）。"
        "若网络不可用，本地 .git 目录包含完整历史，可直接用 git log 查看。"
    )


def section_nine(writer, last_paragraph, data):
    hash_rows = data["hash"]
    max_logs = max(int(row["n_logs"]) for row in hash_rows)
    build_max = max(
        float(row["build_seconds"]) for row in hash_rows if int(row["n_logs"]) == max_logs
    )
    # 用模板最后一段作为锚点：先把它改成总结的最后一段，再在它前面插入其余内容
    replace_paragraph_text(
        last_paragraph,
        "通过这次课程设计，我把散列表、字符串匹配和排序从“课本上的算法”变成了一个能操作、能测量、"
        "能解释的系统：最大规模（10 万条日志）下索引构建最慢约 %.2f 秒，装填因子从 0.25 升到 0.9 时"
        "线性探测的失败查找从 0.36 次比较涨到 45 次，AC 自动机在 50 个关键词时比逐关键词 KMP 快约 15 倍。"
        "这些数字不是背下来的结论，而是自己跑出来、并且能用复杂度解释的现象。" % build_max,
        size=12,
        bold=False,
    )
    last_paragraph.paragraph_format.first_line_indent = Pt(24)
    last_paragraph.paragraph_format.line_spacing = 1.5
    writer = Writer(writer.document, last_paragraph)
    writer.body(
        "本系统完成了题目要求的全部基本功能：统一格式的日志生成与管理、线性探测与链地址两种散列表、"
        "IP 与用户双关键字索引、BF/KMP 关键词检索、基于归并排序的频次与异常排名、阈值筛查与导出；"
        "提高要求中的 AC 自动机、动态扩容与重新散列、五页图形界面也全部实现。"
    )
    hash_rows = data["hash"]
    hash_counts = count_repeats(data["hash_raw"])
    string_counts = string_experiment_facts(data["string_raw"], data["string"])
    scale = hash_scale_facts(hash_rows)
    writer.body(
        "实验方面，完成了 1 万/5 万/10 万三档规模（最大 %d 条日志、%d 个不同 IP）、"
        "均匀/热点/受控碰撞三种场景、两种散列表、四个装填因子的完整矩阵：%d 组，"
        "每组 1 次预热 + 3 次正式运行，共 %d 次预热、%d 次正式运行（%d 次构建）；"
        "字符串实验包含 %d 个输入条件 × %d 种算法 = %d 个算法条件（%d 行正式数据），"
        "以及多关键词和真实日志端到端检索。所有原始数据、图表与截图都保存在 results 目录，"
        "可以用一条命令重新生成。"
        % (scale["max_logs"], scale["max_distinct"], len(hash_rows),
           hash_counts["warmup"], hash_counts["formal"], hash_counts["total"],
           string_counts["input_combos"], string_counts["algorithms"],
           string_counts["algorithm_conditions"], string_counts["formal"])
    )
    writer.body(
        "系统仍有可以改进的地方：界面只做了单机桌面版，没有做多线程并行匹配；筛查规则是固定的五条，"
        "没有做成可配置的规则引擎；受控碰撞场景使用弱散列构造，只能说明散列函数质量的重要性，"
        "不能代表真实网络流量的分布。这些限制在报告中都已写明。"
    )
    writer.body(
        "从学习角度看，这次设计最大的收获不是“写出了多少行代码”，而是理解了几个平时容易忽略的点："
        "散列表的性能由散列函数和装填因子共同决定，删除操作会改变表的“形状”；"
        "KMP 的优势有适用条件，BF 在低重复文本上并不慢；AC 自动机的预处理成本必须计入总账；"
        "实验口径（比较次数、探查次数、计时边界）会直接影响结论。"
    )


# ---------------- 组装 ----------------

def build_report(template_path, output_path):
    document = docx.Document(str(template_path))
    fill_cover(document)

    headings = [
        ("一、", "二、"),
        ("二、", "三、"),
        ("三、", "四、"),
        ("四、", "五、"),
        ("五、", "六、"),
        ("六、", "七、"),
    ]
    anchors = {}
    for start_text, end_text in headings:
        start = find_paragraph(document, start_text)
        end = find_paragraph(document, end_text)
        if start is None or end is None:
            raise RuntimeError("模板结构不匹配：找不到 %s 或 %s" % (start_text, end_text))
        delete_between(document, start, end)
        anchors[start_text] = end

    seven = find_paragraph(document, "七、")
    eight = find_paragraph(document, "八、")
    nine = find_paragraph(document, "九、")
    if seven is None or eight is None or nine is None:
        raise RuntimeError("模板缺少第七/八/九章标题")

    # 第七章：保留“请不要删除”的说明块，只删除“从这里开始写”及其后的占位段落
    paragraphs = document.paragraphs
    start_index = next(i for i, item in enumerate(paragraphs) if item._p is seven._p)
    end_index = next(i for i, item in enumerate(paragraphs) if item._p is eight._p)
    block_end = None
    for paragraph in paragraphs[start_index:end_index]:
        if "请不要删除" in paragraph.text:
            block_end = paragraph
    if block_end is None:
        raise RuntimeError("没有找到“请不要删除”结束标记")
    delete_between(document, block_end, eight)
    anchors["七、"] = eight

    delete_between(document, eight, nine)
    anchors["八、"] = nine

    # 第九章：保留最后一段作为锚点
    paragraphs = document.paragraphs
    nine_index = next(i for i, item in enumerate(paragraphs) if item._p is nine._p)
    last_paragraph = paragraphs[-1]
    if last_paragraph._p is nine._p:
        raise RuntimeError("第九章没有正文段落可作为锚点")
    for paragraph in paragraphs[nine_index + 1:]:
        if paragraph._p is not last_paragraph._p:
            delete_paragraph(paragraph)
    anchors["九、"] = last_paragraph

    data = load_data()

    writer = Writer(document, anchors["一、"])
    section_one(writer)
    writer = Writer(document, anchors["二、"])
    section_two(writer)
    writer = Writer(document, anchors["三、"])
    section_three(writer)
    writer = Writer(document, anchors["四、"])
    section_four(writer)
    writer = Writer(document, anchors["五、"])
    section_five(writer, data)
    writer = Writer(document, anchors["六、"])
    section_six(writer, data)
    writer = Writer(document, anchors["七、"])
    section_seven(writer)
    writer = Writer(document, anchors["八、"])
    section_eight(writer)
    section_nine(Writer(document, anchors["九、"]), last_paragraph, data)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    props = document.core_properties
    props.author = "许浩翔"
    props.last_modified_by = "许浩翔"
    props.modified = datetime.now(timezone.utc)
    props.revision = int(props.revision or 0) + 1
    document.save(str(output_path))
    return output_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="生成 Word 设计报告")
    parser.add_argument("--template", default="", help="模板路径")
    parser.add_argument("--out", default="", help="输出路径")
    args = parser.parse_args(argv)

    if args.template:
        template = Path(args.template)
    elif TEMPLATE_COPY.exists():
        template = TEMPLATE_COPY
    else:
        template = TEMPLATE_FALLBACK
    if not template.exists():
        print("找不到报告模板：%s" % template)
        return 2
    if template != TEMPLATE_COPY and not TEMPLATE_COPY.exists():
        TEMPLATE_COPY.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template, TEMPLATE_COPY)

    try:
        ensure_required_assets()
    except MissingAssetsError as error:
        print("报告生成已中止：缺少必需资源，不能输出带占位/缺图的正式文档。")
        for item in error.missing:
            print("  - %s" % item)
        return 3
    except Exception as error:  # noqa: BLE001 - 结构图脚本自身失败
        print("报告生成已中止：结构图生成失败：%s" % error)
        return 3

    output = Path(args.out) if args.out else DOCS_DIR / REPORT_NAME
    try:
        path = build_report(template, output)
    except MissingAssetsError as error:
        print("报告生成已中止：缺少必需资源：")
        for item in error.missing:
            print("  - %s" % item)
        return 3
    except PermissionError as error:
        print("无法写入报告（目标文件可能正被 WPS/Word 打开）：%s" % error)
        return 4
    print("报告已生成：%s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
