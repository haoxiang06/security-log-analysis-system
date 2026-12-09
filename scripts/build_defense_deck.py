# -*- coding: utf-8 -*-
"""生成答辩演示 PPT（16:9，13 页正式 + 3 页备用）。

用法：
    python scripts/build_defense_deck.py
    python scripts/build_defense_deck.py --out docs/答辩准备/答辩演示.pptx

数据来自 results/ 下的汇总 CSV；改数据后重新生成即可。
"""

import argparse
import csv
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

# 颜色
NAVY = RGBColor(0x0B, 0x1F, 0x33)
NAVY_2 = RGBColor(0x13, 0x2E, 0x4A)
TEAL = RGBColor(0x0E, 0x7C, 0x86)
TEAL_LIGHT = RGBColor(0xD9, 0xF0, 0xF1)
AMBER = RGBColor(0xF2, 0xA9, 0x00)
AMBER_LIGHT = RGBColor(0xFF, 0xF3, 0xD6)
INK = RGBColor(0x1B, 0x2A, 0x3A)
GRAY = RGBColor(0x5A, 0x6B, 0x7B)
LIGHT = RGBColor(0xF4, 0xF7, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = RGBColor(0xB4, 0x3B, 0x3B)
GREEN = RGBColor(0x2F, 0x7D, 0x4F)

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
            shape.adjustments[0] = 0.12
        except Exception:
            pass
    shape.shadow.inherit = False
    return shape


def add_card(slide, x, y, w, h, fill=WHITE, line=rgb("DCE5EB"), radius=True):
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
        add_text(slide, x + 0.18, top, w - 0.36, 0.2, title, size=9, bold=True, color=AMBER, font=CODE_FONT)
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
    add_rect(slide, 0.6, 7.08, 12.13, 0.012, fill=rgb("DCE5EB"))
    add_text(slide, 0.6, 7.14, 8.0, 0.18, "算法与数据结构设计 · 许浩翔 B24041215", size=8.5, color=GRAY)
    add_text(slide, 11.0, 7.14, 1.73, 0.18, "%02d / %02d" % (index, total), size=8.5, color=GRAY, align=PP_ALIGN.RIGHT)


def add_title(slide, kicker, title, subtitle=None):
    add_text(slide, 0.7, 0.38, 8.0, 0.25, kicker.upper(), size=9, bold=True, color=TEAL)
    add_text(slide, 0.7, 0.64, 11.9, 0.62, title, size=26, bold=True, color=NAVY)
    add_rect(slide, 0.7, 1.30, 0.55, 0.045, fill=AMBER)
    if subtitle:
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
    }


# ---------------- 各页 ----------------

def slide_cover(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, NAVY)
    # 装饰
    add_rect(slide, 0.0, 0.0, 0.18, 7.5, fill=TEAL)
    add_rect(slide, 12.9, 0.0, 0.44, 7.5, fill=NAVY_2)
    add_rect(slide, 0.85, 1.05, 0.07, 4.55, fill=AMBER)

    add_text(slide, 1.15, 0.85, 9.5, 0.3, "算法与数据结构设计 · 第 5 题", size=11, bold=True, color=TEAL_LIGHT)
    add_text(slide, 1.12, 1.30, 10.9, 1.5, "基于散列表与字符串匹配的", size=34, bold=True, color=WHITE)
    add_text(slide, 1.12, 2.18, 10.9, 0.9, "安全日志分析系统", size=46, bold=True, color=WHITE)
    add_text(
        slide, 1.15, 3.36, 10.5, 0.5,
        "从“能跑”到“能解释”：一份可复现的课程设计",
        size=18, color=AMBER,
    )
    add_text(
        slide, 1.15, 4.25, 8.8, 0.8,
        "手写两种散列表 · 手写 BF/KMP/AC · 手写归并排序\n10 万条日志 · 72 组实验 · 197 项测试",
        size=13, color=rgb("C9D8E4"), line_spacing=1.35,
    )
    add_text(slide, 1.15, 6.15, 7.0, 0.28, "许浩翔  ·  B24041215  ·  信息安全  ·  B240412", size=12, color=WHITE)
    add_text(slide, 1.15, 6.50, 7.0, 0.25, "指导教师：杨尚东    2026—2027 学年第一学期", size=10, color=rgb("9FB3C4"))

    # 右侧关键词
    add_text(slide, 10.35, 2.35, 2.4, 0.3, "FNV-1a", size=11, bold=True, color=TEAL_LIGHT)
    add_text(slide, 10.35, 2.75, 2.4, 0.3, "LINEAR / CHAIN", size=11, bold=True, color=TEAL_LIGHT)
    add_text(slide, 10.35, 3.15, 2.4, 0.3, "BF / KMP / AC", size=11, bold=True, color=AMBER)
    add_text(slide, 10.35, 3.55, 2.4, 0.3, "MERGE SORT", size=11, bold=True, color=TEAL_LIGHT)
    add_text(slide, 10.35, 3.95, 2.4, 0.3, "TKINTER GUI", size=11, bold=True, color=TEAL_LIGHT)

    add_notes(
        slide,
        "开场 20 秒：老师好，我是信息安全 B240412 的许浩翔，学号 B24041215。"
        "第 5 题，基于散列表与字符串匹配的安全日志分析系统。"
        "今天用八分钟，从系统、算法、实验和工程过程四个方面汇报。",
    )
    return slide


def slide_summary(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "ONE-SENTENCE PITCH", "30 秒讲清楚：我在解决什么问题")

    # 三步流程
    steps = [
        ("01", "日志", "统一 CSV\n5 个字段 + log_id", TEAL),
        ("02", "索引 / 匹配", "双散列索引\nBF / KMP / AC", AMBER),
        ("03", "统计 / 证据", "排名 · 阈值筛查\nCSV 导出", GREEN),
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
        "把“日志很多、查不动”变成可查询、可统计、可解释的证据。",
        size=15, bold=True, color=NAVY,
    )

    # KPI
    add_kpi(slide, 9.20, 1.85, 1.65, 1.42, "10 万", "条日志", "最大实验规模", TEAL)
    add_kpi(slide, 11.02, 1.85, 1.65, 1.42, "72", "组实验", "3×3×2×4", AMBER)
    add_kpi(slide, 9.20, 3.45, 1.65, 1.42, "197", "项测试", "1 skipped", GREEN)
    add_kpi(slide, 11.02, 3.45, 1.65, 1.42, "5", "个页面", "真实可操作", TEAL)

    add_rect(slide, 0.78, 5.00, 11.9, 0.02, fill=rgb("DCE5EB"))
    add_text(
        slide, 0.78, 5.18, 11.9, 0.5,
        "不是“做了一个能跑的界面”，而是让每个结论都能回到原始日志、CSV 和代码。",
        size=13, color=GRAY,
    )
    add_text(slide, 0.78, 5.78, 11.9, 0.4, "演示路线：日志 → 索引 → 检索 → 统计 → 实验", size=11, color=TEAL, bold=True)

    add_footer(slide, 2, 16)
    add_notes(
        slide,
        "这个系统解决一个具体问题：日志多了以后，怎么按 IP 或用户快速找历史，"
        "怎么在内容里找关键词，怎么把异常筛出来并留下证据。"
        "三层：日志用列表保存，用 log_id 串起来；两种手写散列表建双索引；"
        "BF/KMP/AC 做内容匹配；归并排序做排名。"
        "四个数字：10 万条、72 组、197 项测试、5 个页面。",
    )
    return slide


def slide_requirements(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "REQUIREMENT MAP", "题目要求 → 我的实现", "每一项都能指到文件或界面，不靠“大概做了”")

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

    add_text(slide, 0.72, 6.55, 11.9, 0.25, "报告第 1 章列出要求，第 3 章给出结构，第 5 章给出数据。", size=10, color=GRAY)
    add_footer(slide, 3, 16)
    add_notes(
        slide,
        "基本四条全做了；提高三条也全做了；实验不是跑几个数，是完整矩阵。"
        "这一页只说明覆盖度，细节在后面几页。",
    )
    return slide


def slide_architecture(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "ARCHITECTURE", "系统架构：三层 + 一条主线", "core 不依赖界面，实验和测试可以独立跑")

    add_image_fit(slide, FIGURES / "framework.png", 0.65, 1.65, 7.35, 4.55)
    add_text(slide, 0.72, 6.30, 7.2, 0.25, "图：framework.png（由 scripts/make_diagrams.py 生成）", size=8, color=GRAY)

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
        "core 只放数据结构和算法，不依赖界面；ui 只调用接口；scripts 负责复现。"
        "主线是 log_id：日志存列表，索引存编号，匹配结果带编号，筛查也按编号找回原记录。"
        "这样索引和日志解耦，删除只动编号列表。",
    )
    return slide


def slide_hash(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "HASH TABLE", "散列表：两种冲突处理，一套接口", "FNV-1a → 桶；线性探测用墓碑，链地址用桶链")

    # 左：流程图
    add_card(slide, 0.68, 1.70, 6.55, 4.40)
    add_text(slide, 0.88, 1.84, 1.2, 0.3, "key", size=11, bold=True, color=GRAY)
    add_rect(slide, 1.85, 1.78, 1.15, 0.42, fill=TEAL_LIGHT, line=TEAL, radius=True)
    add_text(slide, 1.92, 1.86, 1.0, 0.25, "FNV-1a", size=10, bold=True, color=TEAL, font=CODE_FONT)
    add_text(slide, 3.02, 1.85, 0.32, 0.25, "→", size=14, bold=True, color=TEAL)
    add_rect(slide, 3.36, 1.78, 1.3, 0.42, fill=AMBER_LIGHT, line=AMBER, radius=True)
    add_text(slide, 3.43, 1.86, 1.18, 0.25, "mix % capacity", size=9.5, bold=True, color=NAVY, font=CODE_FONT)
    add_text(slide, 4.68, 1.85, 0.32, 0.25, "→", size=14, bold=True, color=TEAL)
    add_rect(slide, 5.02, 1.78, 1.65, 0.42, fill=rgb("E8F3EC"), line=GREEN, radius=True)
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
        add_rect(slide, x, 4.48, 0.52, 0.38, fill=rgb("E8F3EC"), line=GREEN, radius=False)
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

    add_rect(slide, 0.68, 6.15, 11.88, 0.52, fill=NAVY, line=None, radius=True)
    add_text(
        slide, 0.88, 6.25, 11.5, 0.30,
        "α=0.9：线性探测失败 ASL %.1f 次  ·  链地址 %.2f 次  →  这就是 0.75 扩容的理由"
        % (float(facts["h100_90_lin"]["failed_asl"]), float(facts["h100_90_chain"]["failed_asl"])),
        size=10.5, bold=True, color=WHITE,
    )

    add_footer(slide, 5, 16)
    add_notes(
        slide,
        "FNV-1a 对 UTF-8 字节先异或再乘质数，截断 64 位；再做固定混淆，避免非质数容量只用低位。"
        "线性探测删除留墓碑，墓碑超 15% 清理；新键超 0.75 扩容。链地址删除摘链。"
        "_locate 最多走一整圈，所以不会死循环。",
    )
    return slide


def slide_index(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "DOUBLE INDEX", "双索引：一个 log_id 串起查询")

    add_image_fit(slide, SHOTS / "detail_index_status.png", 0.68, 1.55, 11.95, 2.55)
    add_text(slide, 0.72, 4.12, 8.0, 0.22, "图：detail_index_status.png（真实运行截图局部裁剪）", size=8, color=GRAY)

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
        "桶里存 log_id 列表，不存整条日志。新增时两个索引都 append，删除时两个都移除，"
        "桶空了才删键。切换两种散列表，重建后查同一个 IP，结果逐项一致。"
        "截图里能看到容量、装填因子、冲突和查询统计。",
    )
    return slide


def slide_strings(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "STRING MATCHING", "字符串匹配：BF / KMP / AC", "单关键词看输入，多关键词看模式数")

    columns = [
        (
            "BF", "朴素匹配", TEAL,
            ["每个起点逐字符比", "失配整体后移一位", "最好 O(n)，最坏 O(n×m)"],
            "低重复文本：够用，常数小",
        ),
        (
            "KMP", "前缀表", AMBER,
            ["table[i] = 最长相等前后缀", "文本指针不回退", "O(n+m)，空间 O(m)"],
            "重复前缀/长文本：稳定 O(n)",
        ),
        (
            "AC", "Trie + fail", GREEN,
            ["一次扫描多个模式", "fail = 最长真后缀", "输出传播，不回溯"],
            "多模式：预处理贵，匹配省",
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

    add_rect(slide, 0.70, 6.20, 11.92, 0.48, fill=NAVY, line=None, radius=True)
    add_text(
        slide, 0.90, 6.29, 11.5, 0.28,
        "选择不是“谁更高级”，而是“输入长什么样、模式有多少、预处理能不能摊回来”。",
        size=10.5, bold=True, color=WHITE,
    )

    add_footer(slide, 7, 16)
    add_notes(
        slide,
        "BF 每个起点重比，最坏 O(nm)。KMP 前缀表复用已匹配后缀，文本指针不回退，O(n+m)。"
        "AC 是 Trie + fail + 输出传播，一次扫描多个模式；代价在构建和转移表。"
        "低重复文本 BF 不一定慢，模式多、文本长 AC 才划算。",
    )
    return slide


def slide_hash_results(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "EXPERIMENT 1", "散列表实验：负载因子决定“形状”", "N=10 万、均匀访问、每组 2000 成功 + 2000 失败、3 次取中位数")

    add_image_fit(slide, FIGURES / "hash_asl_theory.png", 0.62, 1.62, 7.25, 3.80)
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

    add_rect(slide, 0.62, 6.10, 11.98, 0.55, fill=AMBER_LIGHT, line=None, radius=True)
    add_text(
        slide, 0.82, 6.20, 11.6, 0.30,
        "结论：0.75 扩容不是拍脑袋；失败查找的差距，比成功查找更能说明问题。",
        size=10.5, bold=True, color=NAVY,
    )

    add_footer(slide, 8, 16)
    add_notes(
        slide,
        "72 组 = 3 规模 × 3 场景 × 2 实现 × 4 装填因子；每组 2000 成功 + 2000 失败，预热 1 次、正式 3 次取中位数。"
        "看 10 万均匀：线性成功 1.15 到 4.45，失败 0.36 到 45.44；链地址 1.14 到 1.47、0.23 到 0.95。"
        "理论曲线是公式，不是拟合；失败理论线已经减了 1。",
    )
    return slide


def slide_string_results(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "EXPERIMENT 2", "字符串 / AC：什么时候值得用 AC", "AC 的代价在构建，收益在模式数和文本长度")

    add_image_fit(slide, FIGURES / "ac_vs_kmp.png", 0.62, 1.62, 6.55, 3.95)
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
        "单关键词：压力文本 BF 65480、KMP 16377，差近 4 倍；低重复 8491 vs 8485，几乎一样。"
        "多关键词：50 个模式 AC 2.03 ms、KMP 31.08 ms，约 15 倍；AC 构建 5.74 ms。"
        "端到端 AC 103.42 ms、KMP 672.03 ms，约 6.5 倍，结果都是 4019 条/6461 处。",
    )
    return slide


def slide_tests(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "CORRECTNESS", "正确性：不是“跑通了”，是可核对", "197 项通过、1 项跳过；独立参照 + 结构不变量 + GUI 真实操作")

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
        "197 项通过、1 项跳过。分四层：算法层用独立参照和明确预期；索引层查同步和不变量；"
        "界面层真实创建 Tk 控件跑后台任务；工程层查元数据、报告资源和一键复现。"
        "测试不是自己跟自己比，KMP 用朴素扫描对照，排序用内置排序只作 oracle。",
    )
    return slide


def slide_bugs(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "DEBUGGING", "三个真实坑，三次真实修正", "不是“AI 一次写对”，是跑出来、测出来、改出来的")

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
    add_text(slide, 0.72, 6.50, 11.8, 0.25, "三个问题都保留在报告第 6 章；失败记录不删除，修复后复测。", size=9, color=GRAY, italic=True)

    add_footer(slide, 11, 16)
    add_notes(
        slide,
        "讲三个真实问题：墓碑假满，加 15% 清理；AC 第一版比 KMP 慢，改成转移表；"
        "Tk 后台线程直接更新控件报错，改成 queue + after。"
        "这三个都不是一次写对，是跑出来、测出来、改出来的。",
    )
    return slide


def slide_limits(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BOUNDARIES", "边界与下一步", "知道哪里不行，比假装哪里都行更加分")

    add_card(slide, 0.70, 1.80, 5.85, 4.55)
    add_text(slide, 0.92, 1.98, 5.3, 0.35, "已经写进报告的边界", size=14, bold=True, color=RED)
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
    add_text(slide, 7.07, 1.98, 5.2, 0.35, "下一步（按投入产出排序）", size=14, bold=True, color=GREEN)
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

    add_rect(slide, 0.70, 6.55, 11.90, 0.32, fill=AMBER_LIGHT, line=None, radius=True)
    add_text(
        slide, 0.90, 6.60, 11.5, 0.22,
        "课程项目优先保证“完整、可解释、可复现”，不追求生产级部署。",
        size=9.5, bold=True, color=NAVY,
    )

    add_footer(slide, 12, 16)
    add_notes(
        slide,
        "边界：日志是模拟的；弱散列只用于对照；筛查规则固定五条；单机桌面版。"
        "下一步：规则配置化、批量并行、生产级带密钥散列和访问控制。"
        "知道边界，答辩时反而更可信。",
    )
    return slide


def slide_summary_end(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, NAVY)
    add_text(slide, 0.85, 0.75, 10.0, 0.3, "SUMMARY", size=10, bold=True, color=TEAL_LIGHT)
    add_text(slide, 0.85, 1.15, 11.0, 0.8, "三句话，收住今天", size=32, bold=True, color=WHITE)
    add_rect(slide, 0.85, 2.05, 0.6, 0.05, fill=AMBER)

    items = [
        ("01", "完成度", "基本要求 4/4、提高要求 3/3、实验矩阵 4/4。"),
        ("02", "可复现", "核心结构手写；原始 CSV、图表和报告同源，一条命令重跑。"),
        ("03", "能解释", "任意核心函数、任意一组实验数字，能讲清边界。"),
    ]
    y = 2.55
    for num, title, body in items:
        add_text(slide, 0.88, y, 0.6, 0.35, num, size=12, bold=True, color=AMBER)
        add_text(slide, 1.55, y - 0.03, 1.5, 0.35, title, size=15, bold=True, color=WHITE)
        add_text(slide, 3.10, y - 0.03, 9.0, 0.45, body, size=12, color=rgb("C9D8E4"))
        y += 0.92

    add_rect(slide, 0.85, 5.35, 11.6, 0.02, fill=rgb("2A4258"))
    add_text(slide, 0.85, 5.60, 8.0, 0.55, "谢谢老师，请提问。", size=28, bold=True, color=WHITE)
    add_text(slide, 0.88, 6.35, 9.0, 0.3, "许浩翔 · B24041215 · 信息安全 · B240412", size=10, color=rgb("9FB3C4"))
    add_text(slide, 9.85, 6.35, 2.6, 0.3, "答辩演示 · 2026.12", size=9, color=rgb("9FB3C4"), align=PP_ALIGN.RIGHT)

    add_notes(
        slide,
        "总结三句：完成度、可复现、能解释。"
        "我的汇报到这里，谢谢老师，请提问。",
    )
    return slide


def slide_backup_code1(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BACKUP 1", "备用：两个核心函数", "老师指到代码时，先讲不变量，再指关键行")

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
    add_code(slide, 0.65, 1.65, 5.95, 4.55, code1, size=7.8, title="core/hashtable.py:254  线性探测 _locate")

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
    add_code(slide, 6.78, 1.65, 5.90, 4.55, code2, size=7.8, title="core/stringmatch.py:49  KMP 前缀表")

    add_text(
        slide, 0.70, 6.35, 11.9, 0.40,
        "_locate 的不变量：桶下标到第一个空槽之间，所有同键记录都被检查过；build_prefix_table 的不变量：table[i] 是最长相等前后缀长度。",
        size=9, color=GRAY,
    )
    add_footer(slide, 14, 16)
    add_notes(slide, "备用页。老师指到 _locate，先说不变量和整圈终止；指到前缀表，先说 table[i] 定义和回退。")
    return slide


def slide_backup_code2(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BACKUP 2", "备用：AC 构建与归并排序", "一个讲“多模式怎么共享前缀”，一个讲“排名怎么稳定”")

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
    add_code(slide, 0.65, 1.65, 5.95, 4.55, code1, size=7.6, title="core/ac.py:109  AC build：BFS + fail + 输出传播")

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
    add_code(slide, 6.78, 1.65, 5.90, 4.55, code2, size=7.6, title="core/sorting.py:8  自底向上归并")

    add_text(
        slide, 0.70, 6.35, 11.9, 0.40,
        "AC：fail 是最长真后缀；输出传播让匹配不用回溯。归并：<= 0 先取左段，稳定；时间 O(n log n)，空间 O(n)。",
        size=9, color=GRAY,
    )
    add_footer(slide, 15, 16)
    add_notes(slide, "备用页。AC 重点讲 BFS 为什么能算 fail、输出传播解决什么；归并重点讲稳定性和复杂度。")
    return slide


def slide_backup_evidence(prs, facts):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_background(slide, LIGHT)
    add_title(slide, "BACKUP 3", "备用：参数、测试、Git、AI", "老师问“数据哪来的/过程怎么证明”时翻这页")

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
             "12-10 计划：最终回归/报告收口\n"
             "当前日期：%s" % dates,
             size=8.6, color=GRAY, line_spacing=1.15)

    # AI
    add_card(slide, 6.85, 4.02, 5.75, 2.20)
    add_text(slide, 7.05, 4.16, 5.2, 0.30, "AI 协作（报告第 7 章）", size=12, bold=True, color=NAVY_2)
    add_text(slide, 7.05, 4.52, 5.2, 1.55,
             "AI：代码/界面/实验脚本/报告初稿。\n"
             "本人：选题、技术栈、优秀档要求、验收、\n"
             "复现要求、最终判断、代码走查。\n"
             "验证：独立测试 + 结果一致 + 现场解释。\n"
             "未把 AI 工作写成独立完成。",
             size=8.6, color=GRAY, line_spacing=1.15)

    add_footer(slide, 16, 16)
    add_notes(slide, "备用页。参数、测试、Git、AI 四块，老师问证据时直接翻。")
    return slide


def build(out_path):
    facts = load_facts()
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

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

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    print("已生成 %s（%d 页）" % (out_path, len(prs.slides)))
    print("Git 日期：%s" % ", ".join(facts["git_dates"]))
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
    raise SystemExit(main())
