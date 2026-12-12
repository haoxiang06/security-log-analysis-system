"""绘制报告与答辩使用的结构图和算法示意图。"""

import sys
from pathlib import Path
import xml.etree.ElementTree as ET

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

from core.config import FIGURE_DIR
from scripts.make_charts import setup_style

INK = "#213547"
ACCENT = "#355C7D"
MUTED = "#62778A"
BORDER = "#C2CED8"
PALE = "#E9F0F5"
LIGHT = "#F6F8FA"
WHITE = "#FFFFFF"
SVG_DIR = PROJECT_ROOT / "assets" / "diagrams"


class Diagram:
    """以印刷点为坐标，PNG 和可编辑 SVG 共用同一套布局。"""

    def __init__(self, height, width=504):
        self.figure = plt.figure(figsize=(width / 72, height / 72))
        self.axis = self.figure.add_axes((0, 0, 1, 1))
        self.axis.set(xlim=(0, width), ylim=(height, 0))
        self.axis.axis("off")
        self.figure.patch.set_facecolor(WHITE)
        self.groups = {}

    def text(self, x, y, value, size=10, bold=False, color=INK,
             align="center", group=None):
        item = self.axis.text(
            x, y, value, fontsize=size, color=color, ha=align, va="center",
            weight="bold" if bold else "normal", linespacing=1.55,
            fontfamily="Microsoft YaHei",
        )
        self._register(item, group)
        return item

    def _register(self, item, group):
        if group:
            members = self.groups.setdefault(group, [])
            item_id = f"{group}-{len(members)}"
            item.set_gid(item_id)
            members.append(item_id)

    def box(self, x, y, w, h, title="", detail="", fill=LIGHT, group=None):
        shape = FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0,rounding_size=3",
            facecolor=fill, edgecolor=BORDER, linewidth=0.8,
        )
        self.axis.add_patch(shape)
        self._register(shape, group)
        if detail:
            self.text(x + w / 2, y + 17, title, bold=True, group=group)
            self.text(x + w / 2, y + h / 2 + 11, detail, size=9, color=MUTED, group=group)
        elif title:
            self.text(x + w / 2, y + h / 2, title, group=group)

    def arrow(self, start, end, color=ACCENT, dashed=False, bend=0):
        item = FancyArrowPatch(
            start, end, arrowstyle="-|>", mutation_scale=9,
            linewidth=1.15, color=color, shrinkA=1.5, shrinkB=1.5,
            linestyle=(0, (4, 3)) if dashed else "solid",
            connectionstyle=f"arc3,rad={bend}",
        )
        self.axis.add_patch(item)

    def line(self, points, color=BORDER):
        self.axis.plot(*zip(*points), color=color, linewidth=0.9)

    def circle(self, x, y, label, accent=False, radius=15, group=None):
        shape = Circle((x, y), radius, facecolor=PALE if accent else WHITE,
                       edgecolor=ACCENT if accent else BORDER, linewidth=1)
        self.axis.add_patch(shape)
        self._register(shape, group)
        self.text(x, y, label, size=9, bold=accent, group=group)

    def save(self, name):
        FIGURE_DIR.mkdir(parents=True, exist_ok=True)
        SVG_DIR.mkdir(parents=True, exist_ok=True)
        png = FIGURE_DIR / f"{name}.png"
        svg = SVG_DIR / f"{name}.svg"
        self.figure.savefig(png, dpi=360)
        self.figure.savefig(svg, metadata={"Date": None})
        self._group_svg(svg)
        plt.close(self.figure)
        print(f"已生成 {png.name} / {svg.name}")

    def _group_svg(self, path):
        # 同一节点的边框与文字放在一个组里，方便在矢量编辑器中移动。
        ns = "http://www.w3.org/2000/svg"
        ET.register_namespace("", ns)
        ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
        tree = ET.parse(path)
        root = tree.getroot()
        parent_of = {child: parent for parent in root.iter() for child in parent}
        by_id = {item.get("id"): item for item in root.iter() if item.get("id")}
        for name, member_ids in self.groups.items():
            members = [by_id[key] for key in member_ids]
            parent = parent_of[members[0]]
            group = ET.Element(f"{{{ns}}}g", {"id": f"node-{name}"})
            parent.insert(list(parent).index(members[0]), group)
            for item in members:
                parent_of[item].remove(item)
                group.append(item)
        tree.write(path, encoding="utf-8", xml_declaration=True)


def framework():
    d = Diagram(276)
    d.box(12, 10, 304, 50, "图形界面", "日志管理 · 索引查询 · 检索 · 统计 · 实验", group="ui")
    d.box(332, 10, 160, 50, "命令行脚本", "数据生成 · 实验 · 绘图", group="scripts")
    d.arrow((164, 61), (164, 88))
    d.arrow((412, 61), (412, 88))
    d.box(12, 88, 480, 112, fill=WHITE, group="core")
    d.text(252, 101, "共用核心模块", size=10, bold=True)
    d.box(24, 118, 144, 68, "日志与索引", "LogStore · LogIndex\n线性探测 / 链地址", group="index")
    d.box(180, 118, 144, 68, "内容检索", "BF / KMP\nAC 多关键词匹配", group="search")
    d.box(336, 118, 144, 68, "统计与筛查", "频次 / 阈值\n归并排序", group="stats")
    d.arrow((252, 201), (252, 226))
    d.box(12, 226, 480, 38, "日志记录与索引     /     CSV 数据与实验结果", fill=PALE, group="data")
    d.save("framework")


def dataflow():
    d = Diagram(318)
    d.box(135, 10, 234, 39, "生成日志 / 导入 CSV", group="input")
    d.arrow((252, 50), (252, 70))
    d.box(135, 71, 234, 39, "校验字段 · 分配 log_id", group="validate")
    d.arrow((369, 90), (404, 90), color=MUTED)
    d.box(405, 74, 88, 33, "错误行提示", group="errors")
    d.arrow((252, 111), (252, 133))
    d.box(135, 134, 234, 39, "保存日志 · 建立编号与双关键字索引", fill=PALE, group="store")
    d.line([(82, 196), (422, 196)])
    d.line([(252, 174), (252, 196)])
    for x, name, detail, result, key in [
        (12, "按 IP / 用户查询", "散列表定位编号", "对应日志记录", "query"),
        (182, "按内容检索", "BF / KMP / AC", "关键词与匹配位置", "search"),
        (352, "统计与筛查", "计数 / 排序 / 阈值", "排名与待核查记录", "stats"),
    ]:
        d.arrow((x + 70, 196), (x + 70, 215))
        d.box(x, 216, 140, 50, name, detail, group=key)
        d.arrow((x + 70, 267), (x + 70, 287))
        d.text(x + 70, 300, result, size=9, color=ACCENT)
    d.save("dataflow")


def hash_delete():
    d = Diagram(228)
    d.text(12, 14, "固定容量 7，h(k) = k mod 7", size=10, color=MUTED, align="left")
    left, cell = 138, 45
    for i in range(7):
        d.text(left + i * cell + 20, 38, str(i), size=9, color=MUTED)
    rows = [
        (57, "① 插入 1、8、15", ["空", "1", "8", "15", "空", "空", "空"]),
        (114, "② 删除 8，查找 15", ["空", "1", "墓碑", "15", "空", "空", "空"]),
        (174, "③ 插入 22", ["空", "1", "22", "15", "空", "空", "空"]),
    ]
    for row, (y, label, values) in enumerate(rows):
        d.text(12, y + 14, label, size=10, bold=True, align="left")
        for i, value in enumerate(values):
            fill = PALE if value != "空" else WHITE
            d.box(left + i * cell, y, 40, 28, value, fill=fill, group=f"r{row}-s{i}")
    d.arrow((left + 65, 149), (left + 110, 149))
    d.arrow((left + 110, 149), (left + 155, 149))
    d.text(324, 151, "越过墓碑，找到 15", size=9, color=ACCENT, align="left")
    d.text(160, 215, "记住墓碑位置；确认无重复键后复用", size=9, color=ACCENT, align="left")
    d.save("hash_delete")


def kmp_fallback():
    d = Diagram(250)
    x0, cell = 140, 27
    d.text(12, 15, "模式串与前缀表", bold=True, align="left")
    for label, y, values in [
        ("字符下标", 41, [str(i) for i in range(7)]),
        ("pattern", 64, list("ababaca")),
        ("prefix", 90, list("0012301")),
    ]:
        d.text(12, y, label, size=9, color=MUTED, align="left")
        for i, value in enumerate(values):
            if label != "字符下标":
                d.box(x0 + i * cell - 11, y - 11, 22, 22,
                      fill=PALE if i == 4 else LIGHT, group=f"{label}-{i}")
            d.text(x0 + i * cell, y, value, size=10, bold=label == "prefix")
    d.text(12, 123, "失配前", bold=True, align="left")
    for i, ch in enumerate("abababacaba"):
        d.text(x0 + i * cell, 122, ch, color=ACCENT if i == 5 else INK, bold=i == 5)
    for i, ch in enumerate("ababaca"):
        d.text(x0 + i * cell, 145, ch, color=ACCENT if i == 5 else MUTED, bold=i == 5)
    d.text(12, 172, "回退后", bold=True, align="left")
    for i, ch in enumerate("abababacaba"):
        d.text(x0 + i * cell, 172, ch, color=ACCENT if i == 5 else INK, bold=i == 5)
    for i, ch in enumerate("ababaca"):
        d.text(x0 + (i + 2) * cell, 195, ch, color=ACCENT)
    d.text(252, 231, "已匹配长度 5 → prefix[4] = 3；文本仍停在下标 5", size=10, color=ACCENT)
    d.save("kmp_fallback")


def ac_failure():
    d = Diagram(305)
    d.text(12, 14, "关键词：he、she、his、hers", size=10, color=MUTED, align="left")
    nodes = {
        "root": (38, 133, "根"), "h": (128, 76, "h"),
        "he": (224, 51, "he"), "her": (315, 51, "her"),
        "hers": (410, 51, "hers"), "hi": (224, 110, "hi"),
        "his": (315, 110, "his"), "s": (128, 193, "s"),
        "sh": (224, 193, "sh"), "she": (315, 193, "she"),
    }
    edges = [("root", "h", "h"), ("h", "he", "e"), ("he", "her", "r"),
             ("her", "hers", "s"), ("h", "hi", "i"), ("hi", "his", "s"),
             ("root", "s", "s"), ("s", "sh", "h"), ("sh", "she", "e")]
    for a, b, ch in edges:
        ax, ay, _ = nodes[a]
        bx, by, _ = nodes[b]
        dx, dy = bx - ax, by - ay
        length = (dx * dx + dy * dy) ** 0.5
        d.arrow((ax + dx / length * 17, ay + dy / length * 17),
                (bx - dx / length * 17, by - dy / length * 17), color=MUTED)
        d.text((ax + bx) / 2, (ay + by) / 2 - 10, ch, size=9, color=MUTED)
    for name, (x, y, label) in nodes.items():
        d.circle(x, y, label, accent=name in ("he", "she", "his", "hers"),
                 radius=17, group=name)
    d.arrow((302, 177), (235, 68), dashed=True, bend=-0.12)
    d.text(220, 147, "fail", size=9, color=ACCENT)
    d.text(365, 165, "输出：she、he", size=10, bold=True, color=ACCENT, align="left")
    d.text(365, 187, "构建时合并后缀输出", size=9, color=MUTED, align="left")
    d.line([(12, 230), (492, 230)])
    d.text(12, 254, "扫描 ushers", bold=True, align="left")
    d.text(180, 254, "she @ 1     he @ 2     hers @ 2", color=ACCENT, align="left")
    d.text(180, 285, "命中 she 时，同步报告后缀 he", size=9, color=MUTED, align="left")
    d.save("ac_failure")


def main():
    setup_style()
    plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "log-analysis"})
    for draw in (framework, dataflow, hash_delete, kmp_fallback, ac_failure):
        draw()
    return 0


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
