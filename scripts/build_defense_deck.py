# -*- coding: utf-8 -*-
"""生成答辩演示 PPT（16:9，13 页正式 + 3 页备用）。

用法：
    python scripts/build_defense_deck.py
    python scripts/build_defense_deck.py --out docs/答辩准备/答辩演示.pptx

数据来自 results/ 下的汇总 CSV；改数据后重新生成即可。
"""

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS = PROJECT_ROOT / "results"
FIGURES = RESULTS / "figures"
SHOTS = RESULTS / "screenshots"
DECK_FIGURES = PROJECT_ROOT / "docs" / "_render_tmp" / "deck_figures"

# 颜色
NAVY = RGBColor(0x19, 0x2E, 0x43)
NAVY_2 = RGBColor(0x2C, 0x43, 0x59)
TEAL = RGBColor(0x35, 0x58, 0x77)
TEAL_LIGHT = RGBColor(0xD8, 0xE2, 0xEC)
AMBER = TEAL
AMBER_LIGHT = RGBColor(0xEB, 0xEF, 0xF3)
INK = RGBColor(0x21, 0x30, 0x3E)
GRAY = RGBColor(0x55, 0x64, 0x72)
LIGHT = RGBColor(0xF7, 0xF8, 0xFA)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = NAVY_2
GREEN = TEAL

FONT = "Microsoft YaHei"
CODE_FONT = "Consolas"


# ---------------- 基础工具 ----------------

def rgb(hex_text):
    hex_text = hex_text.strip().lstrip("#")
    return RGBColor(int(hex_text[0:2], 16), int(hex_text[2:4], 16), int(hex_text[4:6], 16))


def set_background(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def style_run(run, size=16, bold=False, color=INK, font=FONT, italic=False):
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    # 中文字体需要显式设置 a:ea，否则 PowerPoint 可能回退到宋体
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find(qn("a:ea"))
    if ea is None:
        ea = rpr.makeelement(qn("a:ea"), {})
        rpr.append(ea)
    ea.set("typeface", font)


def add_text(
    slide,
    x,
    y,
    w,
    h,
    text,
    size=16,
    color=INK,
    bold=False,
    align=PP_ALIGN.LEFT,
    font=FONT,
    anchor=MSO_ANCHOR.TOP,
    line_spacing=1.08,
    margins=(0, 0, 0, 0),
    italic=False,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left, tf.margin_right, tf.margin_top, tf.margin_bottom = [Inches(v) for v in margins]
    lines = text.split("\n")
    for index, line in enumerate(lines):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        run = p.add_run()
        run.text = line
        style_run(run, size=size, bold=bold, color=color, font=font, italic=italic)
    return box


def add_bullets(slide, x, y, w, h, items, size=14, color=INK, bullet_color=TEAL, spacing=6):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0)
    for index, item in enumerate(items):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.space_after = Pt(spacing)
        p.line_spacing = 1.08
        marker = p.add_run()
        marker.text = "• "
        style_run(marker, size=size, bold=True, color=bullet_color)
        run = p.add_run()
        run.text = item
        style_run(run, size=size, color=color)
    return box


def add_rect(slide, x, y, w, h, fill, line=None, radius=False, line_width=1):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(line_width)
    if radius:
        try:
            shape.adjustments[0] = 0.025
        except Exception:
            pass
    shape.shadow.inherit = False
    # Theme effectRef can retain a drop shadow even with inherit=False.
    effect_ref = shape._element.find(".//" + qn("a:effectRef"))
    if effect_ref is not None:
        effect_ref.set("idx", "0")
    return shape


def add_card(slide, x, y, w, h, fill=WHITE, line=rgb("DCE5EB"), radius=False):
    return add_rect(slide, x, y, w, h, fill=fill, line=line, radius=radius)


def add_kpi(slide, x, y, w, h, number, label, caption="", accent=TEAL):
    add_card(slide, x, y, w, h)
    add_text(slide, x + 0.18, y + 0.12, w - 0.36, 0.55, number, size=28, bold=True, color=accent)
    add_text(slide, x + 0.18, y + 0.66, w - 0.36, 0.3, label, size=11, bold=True, color=INK)
    if caption:
        add_text(slide, x + 0.18, y + 0.96, w - 0.36, 0.28, caption, size=9, color=GRAY)


def add_code(slide, x, y, w, h, code, size=10, title=None):
    add_rect(slide, x, y, w, h, fill=rgb("0F2233"), line=None, radius=True)
    top = y + 0.12
    if title:
        add_text(slide, x + 0.18, top, w - 0.36, 0.2, title, size=9, bold=True, color=TEAL_LIGHT, font=CODE_FONT)
        top += 0.25
    box = slide.shapes.add_textbox(Inches(x + 0.18), Inches(top), Inches(w - 0.36), Inches(h - (top - y) - 0.1))
    tf = box.text_frame
    tf.word_wrap = False
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for index, line in enumerate(code.split("\n")):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.line_spacing = 1.05
        run = p.add_run()
        run.text = line
        style_run(run, size=size, color=rgb("D6E6F2"), font=CODE_FONT)
    return box


def add_image_fit(slide, path, x, y, w, h, border=True):
    from PIL import Image

    image = Image.open(path)
    iw, ih = image.size
    scale = min(w / iw, h / ih)
    draw_w, draw_h = iw * scale, ih * scale
    left = x + (w - draw_w) / 2
    top = y + (h - draw_h) / 2
    if border:
        add_rect(slide, left - 0.03, top - 0.03, draw_w + 0.06, draw_h + 0.06, WHITE, line=rgb("DCE5EB"))
    return slide.shapes.add_picture(str(path), Inches(left), Inches(top), Inches(draw_w), Inches(draw_h))


def add_footer(slide, index, total):
    """身份信息只放首页；正文不重复页脚和页码。"""
    return None


def add_title(slide, kicker, title, subtitle=None):
    add_text(slide, 0.7, 0.64, 11.9, 0.62, title, size=26, bold=True, color=NAVY)
    if subtitle and not subtitle.startswith(("老师", "每一项", "知道哪里")):
        add_text(slide, 0.7, 1.40, 11.9, 0.3, subtitle, size=11, color=GRAY)


def add_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text.strip()


def add_step(slide, x, y, w, h, number, title, body, accent=TEAL):
    add_card(slide, x, y, w, h)
    add_text(slide, x + 0.16, y + 0.12, 0.34, 0.34, number, size=13, bold=True, color=accent)
    add_text(slide, x + 0.52, y + 0.12, w - 0.68, 0.32, title, size=13, bold=True, color=INK)
    add_text(slide, x + 0.16, y + 0.52, w - 0.32, h - 0.6, body, size=10.5, color=GRAY, line_spacing=1.05)


# ---------------- 数据 ----------------

def read_csv(path):
    with open(path, "r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def pick(rows, **conditions):
    for row in rows:
        if all(str(row.get(key)) == str(value) for key, value in conditions.items()):
            return row
    raise KeyError("找不到数据行：%r" % conditions)


def load_test_summary():
    """运行一次 pytest，读回真实通过/跳过数，避免 PPT 里的测试数写死。"""
    from exp_common import utf8_environment

    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=utf8_environment(),
        timeout=300,
    )
    if proc.returncode != 0:
        raise SystemExit("pytest 未通过，停止生成 PPT：\n" + proc.stdout[-2000:] + proc.stderr[-1000:])
    match = re.search(r"(\d+) passed(?:, (\d+) skipped)?", proc.stdout)
    if match is None:
        raise SystemExit("无法读取 pytest 结果：\n" + proc.stdout[-2000:] + proc.stderr[-1000:])
    return {
        "tests_passed": int(match.group(1)),
        "tests_skipped": int(match.group(2) or 0),
        "tests_total": int(match.group(1)) + int(match.group(2) or 0),
        "test_modules": len(list((PROJECT_ROOT / "tests").glob("test_*.py"))),
    }


def load_facts():
    hash_rows = read_csv(RESULTS / "hash" / "hash_summary.csv")
    string_rows = read_csv(RESULTS / "string" / "string_summary.csv")
    ac_rows = read_csv(RESULTS / "string" / "ac_summary.csv")
    log_rows = read_csv(RESULTS / "string" / "log_search_summary.csv")

    h100_25 = pick(hash_rows, n_logs="100000", scenario="uniform", table_kind="linear", target_load="0.25")
    h100_50_lin = pick(hash_rows, n_logs="100000", scenario="uniform", table_kind="linear", target_load="0.5")
    h100_50_chain = pick(hash_rows, n_logs="100000", scenario="uniform", table_kind="chained", target_load="0.5")
    h100_90_lin = pick(hash_rows, n_logs="100000", scenario="uniform", table_kind="linear", target_load="0.9")
    h100_90_chain = pick(hash_rows, n_logs="100000", scenario="uniform", table_kind="chained", target_load="0.9")
    max_build = max(float(row["build_seconds"]) for row in hash_rows if row["n_logs"] == "100000")

    s_low = pick(string_rows, text_length="8192", text_kind="low_repeat", keyword_length="8", case="present", algorithm="BF")
    s_low_kmp = pick(string_rows, text_length="8192", text_kind="low_repeat", keyword_length="8", case="present", algorithm="KMP")
    s_high = pick(string_rows, text_length="8192", text_kind="high_repeat", keyword_length="8", case="present", algorithm="BF")
    s_high_kmp = pick(string_rows, text_length="8192", text_kind="high_repeat", keyword_length="8", case="present", algorithm="KMP")
    s_stress = pick(string_rows, text_length="8192", text_kind="stress", keyword_length="8", case="stress", algorithm="BF")
    s_stress_kmp = pick(string_rows, text_length="8192", text_kind="stress", keyword_length="8", case="stress", algorithm="KMP")

    ac50 = pick(ac_rows, pattern_count="50")
    log_ac = pick(log_rows, approach="AC")
    log_kmp = pick(log_rows, approach="KMP")

    test_summary = load_test_summary()

    git_dates = []
    try:
        output = subprocess.check_output(
            ["git", "log", "--date=short", "--pretty=format:%ad"],
            cwd=str(PROJECT_ROOT),
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        git_dates = sorted(set(output.split()))
    except Exception:
        git_dates = []

    return {
        "h100_25": h100_25,
        "h100_50_lin": h100_50_lin,
        "h100_50_chain": h100_50_chain,
        "h100_90_lin": h100_90_lin,
        "h100_90_chain": h100_90_chain,
        "max_build_ms": max_build * 1000.0,
        "s_low": int(float(s_low["char_compares"])),
        "s_low_kmp": int(float(s_low_kmp["char_compares"])),
        "s_high": int(float(s_high["char_compares"])),
        "s_high_kmp": int(float(s_high_kmp["char_compares"])),
        "s_stress": int(float(s_stress["char_compares"])),
        "s_stress_kmp": int(float(s_stress_kmp["char_compares"])),
        "ac50_build_ms": float(ac50["ac_build_us"]) / 1000.0,
        "ac50_match_ms": float(ac50["ac_match_us"]) / 1000.0,
        "ac50_kmp_ms": float(ac50["kmp_match_us"]) / 1000.0,
        "ac50_speedup": float(ac50["kmp_match_us"]) / max(1e-9, float(ac50["ac_match_us"])),
        "log_ac_ms": float(log_ac["match_us"]) / 1000.0,
        "log_kmp_ms": float(log_kmp["match_us"]) / 1000.0,
        "log_speedup": float(log_kmp["match_us"]) / max(1e-9, float(log_ac["match_us"])),
        "log_matched": int(log_ac["matched_logs"]),
        "log_matches": int(log_ac["matches"]),
        "git_dates": git_dates,
        **test_summary,
    }


# ---------------- 各页 ----------------

def prepare_slide_figures():
    """从同一 CSV 重绘两张蓝灰色演示图，不覆盖报告图和原始数据。"""
    import make_charts

    original_dir = make_charts.FIGURE_DIR
    original_colors = make_charts.COLORS
    original_index = list(make_charts.FIGURE_INDEX)
    try:
        make_charts.FIGURE_DIR = DECK_FIGURES
        make_charts.COLORS = {
            "linear": "#253E55", "chained": "#758C9F",
            "BF": "#253E55", "KMP": "#758C9F", "AC": "#253E55",
        }
        make_charts.setup_style()
        make_charts.chart_theory(make_charts.read_rows(RESULTS / "hash" / "hash_summary.csv"))
        make_charts.chart_ac(make_charts.read_rows(RESULTS / "string" / "ac_summary.csv"), [])
    finally:
        make_charts.FIGURE_DIR = original_dir
        make_charts.COLORS = original_colors
        make_charts.FIGURE_INDEX[:] = original_index


def add_architecture_map(slide):
    """使用原生形状表达模块关系，统一蓝灰色且保留可编辑性。"""
    rows = [
        ("界面", ["日志管理", "索引查询", "关键词检索", "统计分析", "实验对比"]),
        ("业务", ["LogStore\n日志仓库", "LogIndex\nIP / 用户索引", "统计与筛查\n排名 / 导出", "实验调度\n参数 / 结果"]),
        ("算法", ["线性探测", "链地址", "BF / KMP", "AC 自动机", "归并排序"]),
        ("数据", ["日志列表 + 编号索引 + 双索引", "CSV 日志 / 实验结果 / 图表"]),
    ]
    for row, (label, values) in enumerate(rows):
        y = 2.08 + row * 1.02
        add_text(slide, 0.70, y + 0.20, 0.65, 0.30, label, size=11, color=GRAY, bold=True)
        width = (6.70 - 0.10 * (len(values)-1)) / len(values)
        for j, text in enumerate(values):
            x = 1.40 + j * (width + 0.10)
            add_rect(slide, x, y, width, 0.66, fill=AMBER_LIGHT, line=None)
            add_text(slide, x + 0.06, y + 0.07, width - 0.12, 0.52, text,
                     size=10, color=INK, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if row < 3:
            add_text(slide, 4.45, y + 0.68, 0.5, 0.32, "↓", size=16,
                     color=GRAY, align=PP_ALIGN.CENTER)

def slide_cover(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, NAVY)
    add_text(slide, 1.15, 0.85, 9.5, 0.3, "算法与数据结构设计 · 第 5 题", size=11, bold=True, color=TEAL_LIGHT)
    add_text(slide, 1.12, 1.30, 10.9, 1.5, "基于散列表与字符串匹配的", size=34, bold=True, color=WHITE)
    add_text(slide, 1.12, 2.18, 10.9, 0.9, "安全日志分析系统", size=46, bold=True, color=WHITE)
    add_text(
        slide, 1.15, 3.36, 10.5, 0.5,
        "散列表索引、字符串匹配与实验验证",
        size=18, color=TEAL_LIGHT,
    )
    add_text(
        slide, 1.15, 4.25, 8.8, 0.8,
        "手写两种散列表 · 手写 BF/KMP/AC · 手写归并排序\n10 万条日志 · 72 组实验 · 197 项测试",
        size=13, color=rgb("C9D8E4"), line_spacing=1.35,
    )
    add_text(slide, 1.15, 6.15, 7.0, 0.28, "许浩翔  ·  B24041215  ·  信息安全  ·  B240412", size=12, color=WHITE)
    add_text(slide, 1.15, 6.50, 7.0, 0.25, "指导教师：杨尚东    2026—2027 学年第一学期", size=10, color=rgb("9FB3C4"))

    add_notes(
        slide,
        "老师好，我是信息安全 B240412 班的许浩翔。我的课程设计题目是《基于散列表与字符串匹配的安全日志分析系统》。下面介绍系统功能、核心算法和实验结果。",
    )
    return slide


def slide_summary(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "ONE-SENTENCE PITCH", "安全日志从存储到分析")

    # 三步流程
    steps = [
        ("01", "日志", "统一 CSV\n5 个字段 + log_id", TEAL),
        ("02", "索引 / 匹配", "双散列索引\nBF / KMP / AC", AMBER),
        ("03", "统计 / 筛查", "排名 · 阈值筛查\nCSV 导出", GREEN),
    ]
    x = 0.75
    for index, (num, title, body, color) in enumerate(steps):
        add_card(slide, x, 1.85, 2.35, 1.55)
        add_text(slide, x + 0.18, 1.98, 0.4, 0.3, num, size=11, bold=True, color=color)
        add_text(slide, x + 0.18, 2.30, 1.9, 0.35, title, size=17, bold=True, color=INK)
        add_text(slide, x + 0.18, 2.72, 2.0, 0.55, body, size=10, color=GRAY, line_spacing=1.08)
        if index < 2:
            add_text(slide, x + 2.40, 2.45, 0.32, 0.3, "→", size=18, bold=True, color=TEAL)
        x += 2.78

    add_text(
        slide, 0.78, 3.70, 8.3, 0.55,
        "按 IP 和用户查询历史，按关键词检索内容，按阈值筛查记录",
        size=15, bold=True, color=NAVY,
    )

    # KPI
    add_kpi(slide, 9.20, 1.85, 1.65, 1.42, "10 万", "条日志", "最大实验规模", TEAL)
    add_kpi(slide, 11.02, 1.85, 1.65, 1.42, "72", "组实验", "3×3×2×4", AMBER)
    add_kpi(slide, 9.20, 3.45, 1.65, 1.42, "197", "项测试", "1 skipped", GREEN)
    add_kpi(slide, 11.02, 3.45, 1.65, 1.42, "5", "个页面", "功能界面", TEAL)

    add_footer(slide, 2, 16)
    add_notes(
        slide,
        "系统从统一格式的日志开始，按 IP 和用户建立索引，用 BF、KMP 和 AC 检索内容，再统计排名并筛出需要核查的记录。日志通过 log_id 与索引和检索结果关联。实验最大规模为 10 万条日志，散列表共测试 72 组条件。",
    )
    return slide


def slide_requirements(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "REQUIREMENT MAP", "题目要求与实现", "")

    columns = [
        (
            "基本要求", "4 / 4", TEAL,
            [
                "日志生成、CSV 导入导出、分页查询",
                "线性探测 + 链地址 + IP/用户双索引",
                "手写 BF / KMP，输出位置与次数",
                "统计排名 + 阈值筛查 + 导出",
            ],
        ),
        (
            "提高要求", "3 / 3", AMBER,
            [
                "AC 自动机：Trie + fail + 输出传播",
                "动态扩容 / 重散列 / 墓碑清理",
                "五页 GUI：查询、检索、统计、实验",
            ],
        ),
        (
            "实验与分析", "4 / 4", GREEN,
            [
                "1/5/10 万；均匀/热点/碰撞",
                "两种表 × 4 个装填因子 = 72 组",
                "BF/KMP：63 个输入条件 × 2 算法",
                "边界用例 + 一键复现 + 报告",
            ],
        ),
    ]
    x = 0.72
    for title, count, color, items in columns:
        add_card(slide, x, 1.82, 3.82, 4.55)
        add_rect(slide, x, 1.82, 3.82, 0.10, fill=color)
        add_text(slide, x + 0.22, 2.02, 2.3, 0.35, title, size=16, bold=True, color=INK)
        add_text(slide, x + 2.85, 2.02, 0.75, 0.35, count, size=16, bold=True, color=color, align=PP_ALIGN.RIGHT)
        y = 2.55
        for item in items:
            add_text(slide, x + 0.22, y, 0.25, 0.3, "✓", size=12, bold=True, color=color)
            add_text(slide, x + 0.48, y, 3.1, 0.6, item, size=10.5, color=GRAY, line_spacing=1.05)
            y += 0.78
        x += 4.02

    add_footer(slide, 3, 16)
    add_notes(
        slide,
        "基本功能包括日志管理、两种散列表、关键词检索和统计筛查。提高部分实现了 AC 多关键词匹配、动态扩容和图形界面。实验比较不同规模、分布和装填因子，也覆盖空输入、删除和重叠匹配等边界情况。",
    )
    return slide


def slide_architecture(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "ARCHITECTURE", "系统结构与数据流", "核心算法、界面和实验脚本分别组织")

    add_architecture_map(slide)

    cards = [
        ("core", "日志模型 / 两种散列表 / 双索引 / BF/KMP/AC / 归并排序 / 统计", TEAL),
        ("ui", "五个页面；只调用 LogStore、LogIndex 和算法函数；后台任务 + 分页", AMBER),
        ("scripts", "数据生成、完整实验、绘图、截图、报告生成；一条命令复现", GREEN),
    ]
    y = 1.72
    for name, body, color in cards:
        add_card(slide, 8.35, y, 4.25, 1.30)
        add_text(slide, 8.53, y + 0.12, 1.1, 0.3, name, size=13, bold=True, color=color, font=CODE_FONT)
        add_text(slide, 9.42, y + 0.10, 3.0, 0.95, body, size=9.5, color=GRAY, line_spacing=1.05)
        y += 1.45

    add_rect(slide, 8.35, 6.18, 4.25, 0.52, fill=AMBER_LIGHT, line=None, radius=True)
    add_text(slide, 8.52, 6.28, 3.95, 0.32, "log_id 是主线：日志 ↔ 索引 ↔ 匹配 ↔ 筛查", size=9.5, bold=True, color=NAVY)

    add_footer(slide, 4, 16)
    add_notes(
        slide,
        "core 保存数据结构、算法和业务逻辑，ui 调用这些接口，scripts 负责生成数据、运行实验和输出报告。日志保存在列表中，索引桶保存 log_id。新增或删除日志时，编号索引和 IP、用户索引需要同步更新。",
    )
    return slide


def slide_hash(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "HASH TABLE", "散列表的冲突处理", "FNV-1a → 桶；线性探测用墓碑，链地址用桶链")

    # 左：流程图
    add_card(slide, 0.68, 1.70, 6.55, 4.40)
    add_text(slide, 0.88, 1.84, 1.2, 0.3, "key", size=11, bold=True, color=GRAY)
    add_rect(slide, 1.85, 1.78, 1.15, 0.42, fill=TEAL_LIGHT, line=TEAL, radius=True)
    add_text(slide, 1.92, 1.86, 1.0, 0.25, "FNV-1a", size=10, bold=True, color=TEAL, font=CODE_FONT)
    add_text(slide, 3.02, 1.85, 0.32, 0.25, "→", size=14, bold=True, color=TEAL)
    add_rect(slide, 3.36, 1.78, 1.3, 0.42, fill=AMBER_LIGHT, line=AMBER, radius=True)
    add_text(slide, 3.43, 1.86, 1.18, 0.25, "mix % capacity", size=9.5, bold=True, color=NAVY, font=CODE_FONT)
    add_text(slide, 4.68, 1.85, 0.32, 0.25, "→", size=14, bold=True, color=TEAL)
    add_rect(slide, 5.02, 1.78, 1.65, 0.42, fill=TEAL_LIGHT, line=GREEN, radius=True)
    add_text(slide, 5.10, 1.86, 1.50, 0.25, "bucket index", size=9.5, bold=True, color=GREEN, font=CODE_FONT)

    # 线性探测数组
    add_text(slide, 0.90, 2.55, 2.2, 0.28, "线性探测（数组）", size=10, bold=True, color=INK)
    labels = ["0", "1", "2", "3", "4", "5", "6"]
    values = ["", "K1", "T", "K2", "K3", "", ""]
    colors = [rgb("EDF1F4"), TEAL_LIGHT, AMBER_LIGHT, TEAL_LIGHT, TEAL_LIGHT, rgb("EDF1F4"), rgb("EDF1F4")]
    for i, (label, value, fill) in enumerate(zip(labels, values, colors)):
        x = 0.90 + i * 0.66
        add_rect(slide, x, 2.88, 0.62, 0.55, fill=fill, line=rgb("C9D6DF"), radius=False)
        add_text(slide, x, 2.94, 0.62, 0.2, value, size=9, bold=True, color=INK, align=PP_ALIGN.CENTER)
        add_text(slide, x, 3.48, 0.62, 0.18, label, size=7, color=GRAY, align=PP_ALIGN.CENTER)
    add_text(slide, 0.90, 3.78, 5.8, 0.25, "T = 墓碑：查找不能停，插入可复用", size=8.5, color=AMBER, bold=True)

    # 链地址
    add_text(slide, 0.90, 4.15, 2.2, 0.28, "链地址（桶链）", size=10, bold=True, color=INK)
    for i in range(4):
        x = 0.90 + i * 0.72
        add_rect(slide, x, 4.48, 0.52, 0.38, fill=TEAL_LIGHT, line=GREEN, radius=False)
        add_text(slide, x, 4.53, 0.52, 0.2, "B%d" % i, size=8.5, bold=True, color=GREEN, align=PP_ALIGN.CENTER)
    add_text(slide, 3.82, 4.55, 0.3, 0.2, "→", size=12, bold=True, color=GREEN)
    add_text(slide, 4.12, 4.50, 2.7, 0.35, "K1 → K4 → K7", size=10, color=GRAY, font=CODE_FONT)
    add_text(slide, 0.90, 5.02, 5.9, 0.50, "删除摘链，不需要墓碑；每个结点多一次对象开销。", size=9, color=GRAY)

    # 右：代码
    code = (
        "for _ in range(capacity):\n"
        "    state = self._state[index]\n"
        "    if state == OCCUPIED:\n"
        "        if self._keys[index] == key:\n"
        "            return index, index, ...\n"
        "    elif state == TOMBSTONE:\n"
        "        first_tombstone = ...\n"
        "    else:\n"
        "        return -1, insert_pos, ...\n"
        "    index = (index + 1) % capacity"
    )
    add_code(slide, 7.48, 1.70, 5.08, 2.74, code, size=8.5, title="_locate：最多一整圈，保证终止")

    add_bullets(
        slide, 7.48, 4.62, 5.05, 1.25,
        [
            "α > 0.75 扩容到下一个质数；墓碑 > 15% 清理重建。",
            "固定容量模式整圈无空位时，明确抛容量不足。",
        ],
        size=9.5, spacing=4,
    )

    add_footer(slide, 5, 16)
    add_notes(
        slide,
        "散列函数先对 UTF-8 字节计算 64 位 FNV-1a，再做整数混淆并对容量取模。线性探测遇到冲突就检查下一个槽位，删除时留下墓碑；链地址把同桶的键连起来，删除时摘除结点。新键插入后装填因子将超过 0.75 时扩容，墓碑超过容量的 15% 时同容量重建。",
    )
    return slide


def slide_index(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "DOUBLE INDEX", "IP 与用户双索引")

    add_image_fit(slide, SHOTS / "detail_index_status.png", 0.68, 1.55, 11.95, 2.55)

    steps = [
        ("1", "新增", "IP 表、用户表都 append(log_id)", TEAL),
        ("2", "删除", "两个表都移除编号，桶空才删键", AMBER),
        ("3", "切换", "重建后同一查询逐项一致", GREEN),
    ]
    x = 0.68
    for num, title, body, color in steps:
        add_step(slide, x, 4.50, 3.82, 1.18, num, title, body, accent=color)
        x += 4.02

    add_rect(slide, 0.68, 5.95, 11.95, 0.52, fill=TEAL_LIGHT, line=None, radius=True)
    add_text(
        slide, 0.86, 6.04, 11.6, 0.30,
        "不变量：同一批日志、同一个关键字，切换线性探测/链地址后查询结果必须逐项一致。",
        size=9.5, bold=True, color=TEAL,
    )

    add_footer(slide, 6, 16)
    add_notes(
        slide,
        "同一 IP 或用户可能对应多条日志，因此桶里保存编号列表。新增时向两个索引追加编号，删除时从两个索引移除编号，桶空了才删除键。切换散列表实现后，用同一关键字查询应得到相同的日志。截图展示了索引状态和一次查询的结果。",
    )
    return slide


def slide_strings(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "STRING MATCHING", "三种字符串匹配方法", "单关键词：BF、KMP；多关键词：AC")

    columns = [
        (
            "BF", "朴素匹配", TEAL,
            ["每个起点逐字符比", "失配整体后移一位", "最好 O(n)，最坏 O(n×m)"],
            "适合短模式、低重复文本",
        ),
        (
            "KMP", "前缀表", AMBER,
            ["table[i] = 最长相等真前后缀长度", "文本指针不回退", "O(n+m)，空间 O(m)"],
            "匹配阶段 O(n)，预处理 O(m)",
        ),
        (
            "AC", "Trie + fail", GREEN,
            ["一次扫描多个模式", "fail 指向可继续匹配的后缀状态", "构建时合并输出，匹配时直接读取"],
            "一次扫描；构建与匹配分别计时",
        ),
    ]
    x = 0.70
    for name, subtitle, color, bullets, footer in columns:
        add_card(slide, x, 1.78, 3.80, 4.25)
        add_rect(slide, x, 1.78, 3.80, 0.10, fill=color)
        add_text(slide, x + 0.22, 1.98, 1.0, 0.45, name, size=24, bold=True, color=color, font=CODE_FONT)
        add_text(slide, x + 1.20, 2.08, 2.2, 0.28, subtitle, size=10, color=GRAY)
        y = 2.62
        for bullet in bullets:
            add_text(slide, x + 0.22, y, 0.22, 0.25, "·", size=14, bold=True, color=color)
            add_text(slide, x + 0.46, y, 3.1, 0.55, bullet, size=10.5, color=INK, line_spacing=1.05)
            y += 0.68
        add_rect(slide, x + 0.20, 4.95, 3.38, 0.02, fill=rgb("DCE5EB"))
        add_text(slide, x + 0.20, 5.10, 3.38, 0.55, footer, size=9, color=GRAY, italic=True)

        x += 3.99

    add_footer(slide, 7, 16)
    add_notes(
        slide,
        "BF 从每个候选位置逐字符比较。KMP 用前缀表保存可复用的匹配长度，失配时只调整模式下标，文本下标不后退。AC 把多个关键词放入 Trie，用 fail 指针处理失配，并在构建时合并输出。三种算法的结果都包含匹配位置，允许重叠。",
    )
    return slide


def slide_hash_results(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "EXPERIMENT 1", "装填因子对查找开销的影响", "N=10 万、均匀访问、每组 2000 成功 + 2000 失败、3 次取中位数")

    add_image_fit(slide, DECK_FIGURES / "hash_asl_theory.png", 0.62, 1.62, 7.25, 3.80)
    add_text(slide, 0.70, 5.48, 7.1, 0.22, "图：实测 ASL 与理论曲线（比较次数口径，失败理论已减 1）", size=8, color=GRAY)

    h25 = facts["h100_25"]
    h90 = facts["h100_90_lin"]
    c25 = pick(read_csv(RESULTS / "hash" / "hash_summary.csv"),
               n_logs="100000", scenario="uniform", table_kind="chained", target_load="0.25")
    c90 = facts["h100_90_chain"]
    add_card(slide, 8.05, 1.68, 4.55, 1.45)
    add_text(slide, 8.22, 1.80, 4.2, 0.28, "线性探测（α=0.25 → 0.90）", size=10, bold=True, color=TEAL)
    add_text(slide, 8.22, 2.12, 4.2, 0.40,
             "成功 %.2f → %.2f" % (float(h25["success_asl"]), float(h90["success_asl"])),
             size=17, bold=True, color=INK)
    add_text(slide, 8.22, 2.55, 4.2, 0.40,
             "失败 %.2f → %.2f" % (float(h25["failed_asl"]), float(h90["failed_asl"])),
             size=17, bold=True, color=RED)

    add_card(slide, 8.05, 3.25, 4.55, 1.45)
    add_text(slide, 8.22, 3.37, 4.2, 0.28, "链地址（α=0.25 → 0.90）", size=10, bold=True, color=GREEN)
    add_text(slide, 8.22, 3.69, 4.2, 0.40,
             "成功 %.2f → %.2f" % (float(c25["success_asl"]), float(c90["success_asl"])),
             size=17, bold=True, color=INK)
    add_text(slide, 8.22, 4.12, 4.2, 0.40,
             "失败 %.2f → %.2f" % (float(c25["failed_asl"]), float(c90["failed_asl"])),
             size=17, bold=True, color=GREEN)

    add_text(slide, 8.05, 4.95, 4.55, 1.25,
             "α=0.9 时线性探测失败查找要走过整段聚集；\n链地址失败只走到桶尾。",
             size=10, color=GRAY, line_spacing=1.2)

    add_footer(slide, 8, 16)
    add_notes(
        slide,
        "图中是 10 万条日志、均匀场景的结果。装填因子从 0.25 增至 0.90，线性探测的失败查找从约 0.36 次比较增至 45.44 次，链地址从约 0.23 次增至 0.95 次。线性探测受连续聚集影响较大。这里统计关键字比较次数，空槽不算比较；理论失败曲线因此扣除了最后一次空槽探查。",
    )
    return slide


def slide_string_results(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "EXPERIMENT 2", "多关键词检索的效率比较", "匹配耗时与预处理耗时分别比较")

    add_image_fit(slide, DECK_FIGURES / "ac_vs_kmp.png", 0.62, 1.62, 6.55, 3.95)
    add_text(slide, 0.70, 5.60, 6.3, 0.22, "图：AC 一次扫描 vs 逐关键词 KMP（文本 8192）", size=8, color=GRAY)

    add_card(slide, 7.35, 1.68, 5.22, 1.55)
    add_text(slide, 7.52, 1.80, 4.9, 0.28, "重复前缀压力（8192 字符 / 关键词 8）", size=10, bold=True, color=TEAL)
    add_text(slide, 7.52, 2.12, 4.9, 0.35,
             "BF {:,} 次   vs   KMP {:,} 次".format(facts["s_stress"], facts["s_stress_kmp"]),
             size=15, bold=True, color=INK)
    add_text(slide, 7.52, 2.50, 4.9, 0.35,
             "低重复：{:,} vs {:,}（几乎一样）".format(facts["s_low"], facts["s_low_kmp"]),
             size=9.5, color=GRAY)

    add_card(slide, 7.35, 3.38, 5.22, 1.55)
    add_text(slide, 7.52, 3.50, 4.9, 0.28, "50 个模式（匹配阶段，文本 8192）", size=10, bold=True, color=AMBER)
    add_text(slide, 7.52, 3.82, 4.9, 0.35,
             "AC %.2f ms   vs   KMP %.2f ms" % (facts["ac50_match_ms"], facts["ac50_kmp_ms"]),
             size=15, bold=True, color=INK)
    add_text(slide, 7.52, 4.20, 4.9, 0.35,
             "约 %.1f 倍；但 AC 构建 %.2f ms" % (facts["ac50_speedup"], facts["ac50_build_ms"]),
             size=9.5, color=GRAY)

    add_card(slide, 7.35, 5.08, 5.22, 1.15)
    add_text(slide, 7.52, 5.18, 4.9, 0.28, "端到端（1 万条日志 / 20 词）", size=10, bold=True, color=GREEN)
    add_text(slide, 7.52, 5.48, 4.9, 0.32,
             "AC %.2f ms  vs  KMP %.2f ms（约 %.1f 倍）"
             % (facts["log_ac_ms"], facts["log_kmp_ms"], facts["log_speedup"]),
             size=11, bold=True, color=INK)
    add_text(slide, 7.52, 5.82, 4.9, 0.28,
             "命中 %d 条 / %d 处，两法一致" % (facts["log_matched"], facts["log_matches"]),
             size=9, color=GRAY)

    add_footer(slide, 9, 16)
    add_notes(
        slide,
        "单关键词的重复前缀压力输入中，BF 比较 65480 次，KMP 比较 16377 次；低重复输入的比较次数接近。50 个关键词时，AC 匹配约 2.03 毫秒，逐关键词 KMP 约 31.08 毫秒，AC 还需约 5.74 毫秒构建。模拟日志端到端检索中，两种方法都得到 4019 条日志、6461 处匹配。",
    )
    return slide


def slide_tests(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "CORRECTNESS", "正确性验证", "197 项通过、1 项跳过；覆盖算法、索引、界面与实验流程")

    add_card(slide, 0.70, 1.78, 3.10, 2.15)
    add_text(slide, 0.92, 1.95, 2.6, 0.75, "197", size=54, bold=True, color=TEAL)
    add_text(slide, 0.94, 2.78, 2.6, 0.3, "passed", size=14, bold=True, color=GRAY)
    add_text(slide, 0.94, 3.12, 2.6, 0.3, "1 skipped（仅线性探测的容量参数）", size=8, color=GRAY)

    layers = [
        ("算法层", "朴素扫描 / 明确预期 / 不变量", TEAL),
        ("索引层", "双索引同步 / 删除后一致", AMBER),
        ("界面层", "Tk 真实控件 + 后台任务", GREEN),
        ("工程层", "元数据 / 报告资源 / 一键复现", NAVY_2),
    ]
    positions = [(4.15, 1.80), (8.15, 1.80), (4.15, 3.45), (8.15, 3.45)]
    for (title, body, color), (x, y) in zip(layers, positions):
        add_card(slide, x, y, 3.75, 1.40)
        add_text(slide, x + 0.18, y + 0.15, 1.0, 0.28, title, size=11, bold=True, color=color)
        add_text(slide, x + 0.18, y + 0.55, 3.4, 0.65, body, size=10, color=GRAY, line_spacing=1.08)

    add_text(slide, 0.72, 5.10, 5.2, 0.30, "边界用例（节选）", size=11, bold=True, color=NAVY)
    edge_items = [
        "空表 / 同键更新 / 多键冲突",
        "删除链中部 / 墓碑后查询 / 回绕",
        "容量耗尽 / 全部删除 / 重复扩容",
        "aaaa 找 aa → 0,1,2（重叠）",
        "AC 一个模式是另一个的前后缀",
        "CSV 逗号、引号、换行往返",
    ]
    for index, item in enumerate(edge_items):
        col = index % 2
        row = index // 2
        add_text(slide, 0.78 + col * 5.95, 5.48 + row * 0.38, 5.6, 0.28, "· " + item, size=9, color=GRAY)

    add_footer(slide, 10, 16)
    add_notes(
        slide,
        "当前测试为 200 项通过、1 项跳过。算法测试用朴素扫描、明确预期值和结构不变量检查结果，索引测试检查增删后的同步，界面测试创建实际 Tk 控件并运行后台任务。跳过的一项是链地址实现不适用的线性探测容量耗尽用例。",
    )
    return slide


def slide_bugs(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "DEBUGGING", "开发中的问题与修正", "")

    cards = [
        (
            "01", "墓碑假满", TEAL,
            "删除大量键后，有效键不多但插入越来越慢。",
            "墓碑 > 15% 清理重建；插入优先复用墓碑。",
            "扩容演示：6 次扩容 + 1 次清理，全部查询/删除正确。",
        ),
        (
            "02", "AC 性能倒挂", AMBER,
            "512 字符 / 5 模式：AC 0.92 ms，KMP 0.16 ms。",
            "每字符两次链地址查找 → 构建状态×字母表转移表。",
            "同条件 AC 降到约 0.14 ms；测试保留结果一致性。",
        ),
        (
            "03", "Tk 线程错误", GREEN,
            "后台线程直接更新控件，偶发卡死/Tcl 报错。",
            "worker 只进 queue.Queue；主线程 after(80) 轮询。",
            "五个页面都有真实后台任务测试。",
        ),
    ]
    x = 0.68
    for num, title, color, symptom, fix, evidence in cards:
        add_card(slide, x, 1.78, 3.82, 4.55)
        add_rect(slide, x, 1.78, 3.82, 0.09, fill=color)
        add_text(slide, x + 0.22, 1.98, 0.55, 0.35, num, size=12, bold=True, color=color)
        add_text(slide, x + 0.75, 1.98, 2.9, 0.35, title, size=14, bold=True, color=INK)
        add_text(slide, x + 0.22, 2.55, 3.35, 0.25, "现象", size=8, bold=True, color=color)
        add_text(slide, x + 0.22, 2.82, 3.35, 0.75, symptom, size=9.5, color=GRAY, line_spacing=1.05)
        add_text(slide, x + 0.22, 3.60, 3.35, 0.25, "修正", size=8, bold=True, color=color)
        add_text(slide, x + 0.22, 3.87, 3.35, 0.75, fix, size=9.5, color=INK, line_spacing=1.05)
        add_text(slide, x + 0.22, 4.72, 3.35, 0.25, "证据", size=8, bold=True, color=color)
        add_text(slide, x + 0.22, 4.99, 3.35, 0.95, evidence, size=9, color=GRAY, line_spacing=1.05)
        x += 4.02

    add_rect(slide, 0.68, 6.48, 11.92, 0.30, fill=WHITE, line=None)

    add_footer(slide, 11, 16)
    add_notes(
        slide,
        "墓碑积累会增加探查长度，因此加入同容量清理和墓碑复用。AC 初版在 Python 中逐字符查找孩子结点，常数开销较大，改为构建完整转移表后减少了匹配阶段的查找。Tk 控件统一由主线程更新，后台任务通过队列返回结果，避免跨线程操作控件。",
    )
    return slide


def slide_limits(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BOUNDARIES", "适用范围与改进方向", "")

    add_card(slide, 0.70, 1.80, 5.85, 4.55)
    add_text(slide, 0.92, 1.98, 5.3, 0.35, "当前适用范围", size=14, bold=True, color=RED)
    items = [
        ("模拟日志", "阈值命中只代表规则命中，不代表真实攻击。"),
        ("弱散列", "只用于受控碰撞实验，不代表默认 FNV 的表现。"),
        ("固定规则", "五条筛查规则，不是可配置规则引擎。"),
        ("单机桌面", "没有并行匹配、没有服务端/数据库/访问控制。"),
    ]
    y = 2.52
    for title, body in items:
        add_text(slide, 0.92, y, 1.3, 0.28, title, size=10.5, bold=True, color=INK)
        add_text(slide, 2.10, y, 4.25, 0.60, body, size=9.5, color=GRAY, line_spacing=1.05)
        y += 0.88

    add_card(slide, 6.85, 1.80, 5.75, 4.55)
    add_text(slide, 7.07, 1.98, 5.2, 0.35, "后续改进", size=14, bold=True, color=GREEN)
    next_items = [
        ("1", "规则配置化", "把五条硬编码规则抽成配置 + 测试。"),
        ("2", "批量并行", "日志分块、匹配并行，保持结果可核对。"),
        ("3", "生产级散列", "带密钥散列防 hash flooding；访问控制/脱敏。"),
    ]
    y = 2.55
    for num, title, body in next_items:
        add_text(slide, 7.08, y, 0.35, 0.3, num, size=12, bold=True, color=GREEN)
        add_text(slide, 7.48, y, 1.55, 0.3, title, size=10.5, bold=True, color=INK)
        add_text(slide, 9.05, y, 3.25, 0.65, body, size=9.5, color=GRAY, line_spacing=1.05)
        y += 0.95

    add_footer(slide, 12, 16)
    add_notes(
        slide,
        "当前输入是模拟日志，筛查结果表示命中了规则，还需要进一步核查。弱散列只用于构造碰撞对照。系统采用单机桌面界面和五条固定规则，后续可以支持规则配置、分块并行匹配，以及带密钥散列和访问控制。",
    )
    return slide


def slide_summary_end(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, NAVY)
    add_text(slide, 0.85, 1.15, 11.0, 0.8, "总结", size=32, bold=True, color=WHITE)

    items = [
        ("01", "完成度", "基本要求 4/4、提高要求 3/3、实验矩阵 4/4。"),
        ("02", "可复现", "核心结构手写；原始 CSV、图表和报告同源，一条命令重跑。"),
        ("03", "可核对", "测试、数据与代码对应，关键机制可逐步验证。"),
    ]
    y = 2.55
    for num, title, body in items:
        add_text(slide, 0.88, y, 0.6, 0.35, num, size=12, bold=True, color=TEAL_LIGHT)
        add_text(slide, 1.55, y - 0.03, 1.5, 0.35, title, size=15, bold=True, color=WHITE)
        add_text(slide, 3.10, y - 0.03, 9.0, 0.45, body, size=12, color=rgb("C9D8E4"))
        y += 0.92

    add_rect(slide, 0.85, 5.35, 11.6, 0.02, fill=rgb("2A4258"))
    add_text(slide, 0.85, 5.60, 8.0, 0.55, "谢谢老师，请提问。", size=28, bold=True, color=WHITE)

    add_notes(
        slide,
        "系统完成了日志管理、索引、检索和统计筛查，并实现了 AC、动态扩容和图形界面。原始实验数据、测试脚本和图表均已保存，可以重新运行核对。我的汇报到这里，谢谢老师。",
    )
    return slide


def slide_backup_code1(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BACKUP 1", "线性探测与 KMP 关键实现", "关键步骤节选，省略计数与参数检查")

    code1 = (
        "def _locate(self, key):\n"
        "    index = bucket(key, capacity)\n"
        "    first_tombstone = -1\n"
        "    for _ in range(capacity):\n"
        "        state = self._state[index]\n"
        "        if state == OCCUPIED:\n"
        "            if self._keys[index] == key:\n"
        "                return index, index, ...\n"
        "        elif state == TOMBSTONE:\n"
        "            if first_tombstone < 0:\n"
        "                first_tombstone = index\n"
        "        else:\n"
        "            return -1, insert_pos, ...\n"
        "        index = (index + 1) % capacity\n"
        "    return -1, first_tombstone, ..."
    )
    add_code(slide, 0.65, 1.65, 5.95, 4.55, code1, size=7.8, title="线性探测 _locate（节选）")

    code2 = (
        "def build_prefix_table(pattern):\n"
        "    table = [0] * m\n"
        "    length = 0\n"
        "    index = 1\n"
        "    while index < m:\n"
        "        if pattern[index] == pattern[length]:\n"
        "            length += 1\n"
        "            table[index] = length\n"
        "            index += 1\n"
        "        elif length > 0:\n"
        "            length = table[length - 1]\n"
        "        else:\n"
        "            table[index] = 0\n"
        "            index += 1\n"
        "    return table"
    )
    add_code(slide, 6.78, 1.65, 5.90, 4.55, code2, size=7.8, title="KMP 前缀表（节选）")

    add_text(
        slide, 0.70, 6.35, 11.9, 0.40,
        "_locate：沿同一探查链继续搜索，墓碑不能截断查找；前缀表：table[i] 是最长相等真前后缀长度。",
        size=9, color=GRAY,
    )
    add_footer(slide, 14, 16)
    add_notes(slide, "在线性探测中，墓碑只记录为候选插入位置，查找还要沿探查链继续，避免漏掉后面的键。循环最多执行 capacity 次。KMP 的 table[i] 表示截至 i 的子串中最长相等真前后缀的长度，失配时据此尝试更短的前缀。")
    return slide


def slide_backup_code2(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BACKUP 2", "AC 构建与归并排序", "关键步骤节选，省略参数检查")

    code1 = (
        "queue = [0]; head = 0\n"
        "while head < len(queue):\n"
        "    state = queue[head]; head += 1\n"
        "    node = self.nodes[state]\n"
        "    for char, child in node.children.items():\n"
        "        if state == 0:\n"
        "            fail[child] = 0\n"
        "        else:\n"
        "            fail[child] = self._goto(fail[state], char)\n"
        "        fail_outputs = self.nodes[fail[child]].outputs\n"
        "        if fail_outputs:\n"
        "            self.nodes[child].outputs += fail_outputs\n"
        "        queue.append(child)\n"
        "self._built = True\n"
        "self._materialize_table()"
    )
    add_code(slide, 0.65, 1.65, 5.95, 4.55, code1, size=7.6, title="AC build：BFS + fail + 输出传播（节选）")

    code2 = (
        "width = 1\n"
        "while width < count:\n"
        "    start = 0\n"
        "    while start < count:\n"
        "        middle = min(start + width, count)\n"
        "        end = min(start + 2*width, count)\n"
        "        ...\n"
        "        if compare(source[left], source[right]) <= 0:\n"
        "            buffer[write] = source[left]; left += 1\n"
        "        else:\n"
        "            buffer[write] = source[right]; right += 1\n"
        "        ...\n"
        "    source, buffer = buffer, source\n"
        "    width *= 2\n"
        "return source"
    )
    add_code(slide, 6.78, 1.65, 5.90, 4.55, code2, size=7.6, title="自底向上归并（节选）")

    add_text(
        slide, 0.70, 6.35, 11.9, 0.40,
        "AC：构建时合并 fail 状态的输出。归并：相等时先取左段；时间 O(n log n)，空间 O(n)。",
        size=9, color=GRAY,
    )
    add_footer(slide, 15, 16)
    add_notes(slide, "AC 按层构建，使较短后缀状态的 fail 和输出先准备好。例如 she 的 fail 指向 he，构建时把 he 的输出合并进来。归并排序从长度为 1 的有序段开始，每轮将段长翻倍；相等时先取左侧元素，所以相对次序保持不变。")
    return slide


def slide_backup_evidence(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BACKUP 3", "实验配置与开发记录", "")

    # 参数
    add_card(slide, 0.68, 1.68, 5.85, 2.15)
    add_text(slide, 0.88, 1.82, 5.3, 0.30, "实验参数", size=12, bold=True, color=TEAL)
    add_text(slide, 0.88, 2.18, 5.4, 1.55,
             "种子 20261207；N=1/5/10 万；U=N/10；\n"
             "场景 uniform/hotspot/collision；\n"
             "α=0.25/0.50/0.75/0.90；2000+2000 查询；\n"
             "预热 1 + 正式 3；时间 perf_counter_ns；\n"
             "内存 tracemalloc 单独测。",
             size=9, color=GRAY, line_spacing=1.20)

    # 测试
    add_card(slide, 6.85, 1.68, 5.75, 2.15)
    add_text(slide, 7.05, 1.82, 5.2, 0.30, "测试与复现", size=12, bold=True, color=GREEN)
    add_text(slide, 7.05, 2.18, 5.2, 1.55,
             "197 passed / 1 skipped；\n"
             "17 个测试模块 + conftest；\n"
             "pytest tests -q；\n"
             "复现实验.bat：环境→数据→测试→实验→图；\n"
             "status=ok，missing=[]。",
             size=9, color=GRAY, line_spacing=1.20)

    # Git
    add_card(slide, 0.68, 4.02, 5.85, 2.20)
    add_text(slide, 0.88, 4.16, 5.3, 0.30, "Git（%d 个日期）" % len(facts["git_dates"]), size=12, bold=True, color=AMBER)
    dates = "、".join(facts["git_dates"]) if facts["git_dates"] else "以 git log 为准"
    add_text(slide, 0.88, 4.52, 5.4, 1.55,
             "12-07 框架/算法/界面/首轮实验\n"
             "12-08 截图/版式/代码样式\n"
             "12-09 计时口径/理论曲线/统计功能\n"
             "12-10 Word 复核/报告整理\n"
             + ("12-12 编码修正/验证/材料整理\n" if "2026-12-12" in facts["git_dates"] else "") +
             "提交日期：%s" % dates,
             size=8.6, color=GRAY, line_spacing=1.15)

    # AI
    add_card(slide, 6.85, 4.02, 5.75, 2.20)
    add_text(slide, 7.05, 4.16, 5.2, 0.30, "AI 协作（报告第 7 章）", size=12, bold=True, color=NAVY_2)
    add_text(slide, 7.05, 4.52, 5.2, 1.55,
             "DeepSeek Harness：代码、测试、界面与报告初稿。\n"
             "Codex：复核、问题修正与文档整理。\n"
             "本人：确定选题、技术路线与验收要求。\n"
             "验证：自动测试、结果对照、完整复现。\n"
             "使用范围与局限见报告第 7 章。",
             size=8.6, color=GRAY, line_spacing=1.15)

    add_footer(slide, 16, 16)
    add_notes(slide, "实验使用固定种子，预热一次，正式运行三次取中位数，计时和操作计数分开执行。Git 保留了各阶段的增量修改。DeepSeek Harness 和 Codex 参与了代码、测试、实验脚本及报告的生成与修订，报告第七章记录了使用范围和验证过程。")
    return slide


def refresh_dynamic_text(prs, facts):
    """把页面上仍写死的测试数/日期计划替换成本次真实值。"""
    pairs = (
        ("197", str(facts["tests_passed"])),
        ("198 项", "%d 项" % facts["tests_total"]),
        ("12-10 计划：最终回归/报告收口", "12-10 Word 复核/最终收口"),
        ("任意核心函数", "已走查的核心函数"),
        ("任意一组实验数字", "已整理的关键实验数字"),
        ("17 个测试模块", "%d 个测试模块" % facts["test_modules"]),
    )

    def fix_frame(text_frame):
        for paragraph in text_frame.paragraphs:
            for run in paragraph.runs:
                for old, new in pairs:
                    if old in run.text:
                        run.text = run.text.replace(old, new)

    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                fix_frame(shape.text_frame)
        if slide.has_notes_slide:
            fix_frame(slide.notes_slide.notes_text_frame)


def build(out_path):
    facts = load_facts()
    prepare_slide_figures()
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    prs.core_properties.title = "基于散列表与字符串匹配的安全日志分析系统"
    prs.core_properties.subject = "算法与数据结构设计答辩"
    prs.core_properties.author = "许浩翔"
    prs.core_properties.last_modified_by = "许浩翔"
    prs.core_properties.comments = ""
    prs.core_properties.keywords = ""

    slide_cover(prs)
    slide_summary(prs, facts)
    slide_requirements(prs)
    slide_architecture(prs)
    slide_hash(prs, facts)
    slide_index(prs)
    slide_strings(prs, facts)
    slide_hash_results(prs, facts)
    slide_string_results(prs, facts)
    slide_tests(prs)
    slide_bugs(prs)
    slide_limits(prs)
    slide_summary_end(prs)
    slide_backup_code1(prs)
    slide_backup_code2(prs)
    slide_backup_evidence(prs, facts)
    refresh_dynamic_text(prs, facts)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    print("已生成 %s（%d 页）" % (out_path, len(prs.slides)))
    print("Git 日期：%s" % ", ".join(facts["git_dates"]))
    print("测试：%d passed, %d skipped" % (facts["tests_passed"], facts["tests_skipped"]))
    return prs


def main(argv=None):
    parser = argparse.ArgumentParser(description="生成答辩演示 PPT")
    parser.add_argument(
        "--out",
        default=str(PROJECT_ROOT / "docs" / "答辩准备" / "答辩演示.pptx"),
        help="输出路径",
    )
    args = parser.parse_args(argv)
    build(Path(args.out))
    return 0


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
