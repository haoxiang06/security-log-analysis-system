"""从真实整窗截图中裁剪关键局部图，供报告放大展示。

不重新绘制界面、不拉伸放大：只对 `results/screenshots/` 下的原始截图做像素裁剪，
并把来源、裁剪框、用途写回 manifest。整窗原图保留。

用法：
    python scripts/crop_screenshots.py
    python scripts/crop_screenshots.py --check   # 只检查现有局部图是否齐全

裁剪框用归一化坐标 (left, top, right, bottom)，按原图像素尺寸换算，便于截图
重新抓取后仍然适用。
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image  # noqa: E402

from core.config import SCREENSHOT_DIR  # noqa: E402

MANIFEST_PATH = SCREENSHOT_DIR / "manifest.json"

# 每张局部图：输出文件名、来源整窗图、归一化裁剪框、用途说明
DETAIL_SPECS = (
    {
        "file": "detail_index_status.png",
        "source": "02_索引查询.png",
        "box": (0.004, 0.112, 0.600, 0.392),
        "use": "索引设置、当前索引状态与按 IP 查询摘要（报告图5-3）",
        "description": "索引查询页局部：线性探测状态、容量/装填因子、查询结果统计",
    },
    {
        "file": "detail_compare_table.png",
        "source": "04_三算法对比.png",
        "box": (0.0, 0.0, 1.0, 0.66),
        "use": "BF/KMP/AC 三算法对比表格与一致性核对（报告图5-6）",
        "description": "三算法对比对话框局部：匹配数、比较次数、预处理与总用时、一致性",
    },
    {
        "file": "detail_stats_screening.png",
        "source": "05_统计分析.png",
        "box": (0.458, 0.190, 0.995, 0.548),
        "use": "待核查记录与触发原因局部（报告图5-8）",
        "description": "统计分析页局部：待核查记录的编号、IP、事件类型与触发原因",
    },
)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def crop_one(spec, image_cache):
    source_path = SCREENSHOT_DIR / spec["source"]
    if not source_path.exists():
        raise FileNotFoundError("缺少整窗截图：%s" % source_path)
    if source_path.name not in image_cache:
        image_cache[source_path.name] = Image.open(source_path).convert("RGB")
    image = image_cache[source_path.name]
    width, height = image.size
    left = int(round(spec["box"][0] * width))
    top = int(round(spec["box"][1] * height))
    right = int(round(spec["box"][2] * width))
    bottom = int(round(spec["box"][3] * height))
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError("裁剪框越界：%s %r" % (spec["file"], spec["box"]))

    cropped = image.crop((left, top, right, bottom))
    output_path = SCREENSHOT_DIR / spec["file"]
    cropped.save(output_path)
    return {
        "file": spec["file"],
        "source": spec["source"],
        "source_sha256": sha256_of(source_path),
        "source_size": [width, height],
        "crop_box_norm": [round(value, 4) for value in spec["box"]],
        "crop_box_px": [left, top, right, bottom],
        "output_size": [cropped.width, cropped.height],
        "description": spec["description"],
        "use": spec["use"],
        "generated_by": "scripts/crop_screenshots.py",
    }


def load_manifest():
    if not MANIFEST_PATH.exists():
        return []
    with open(MANIFEST_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


def save_manifest(entries, details):
    payload = entries + details
    with open(MANIFEST_PATH, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description="裁剪界面截图的关键局部图")
    parser.add_argument("--check", action="store_true", help="只检查局部图是否存在")
    args = parser.parse_args(argv)

    if args.check:
        missing = [spec["file"] for spec in DETAIL_SPECS
                   if not (SCREENSHOT_DIR / spec["file"]).exists()]
        if missing:
            print("缺少局部图：%s" % ", ".join(missing))
            return 1
        print("局部图齐全：%s" % ", ".join(spec["file"] for spec in DETAIL_SPECS))
        return 0

    image_cache = {}
    details = []
    for spec in DETAIL_SPECS:
        record = crop_one(spec, image_cache)
        details.append(record)
        print("已生成 %s（%dx%d，来自 %s）" % (
            record["file"], record["output_size"][0], record["output_size"][1], record["source"]))

    manifest = load_manifest()
    # 去掉上一轮生成的 detail_* 条目，避免重复追加
    base = [entry for entry in manifest
            if not (isinstance(entry, dict) and entry.get("file", "").startswith("detail_"))]
    save_manifest(base, details)
    print("manifest 已更新：%s" % MANIFEST_PATH)
    return 0


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
