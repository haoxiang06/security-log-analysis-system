"""数据生成入口。

用法示例：
    python scripts/generate_data.py --demo
    python scripts/generate_data.py --count 10000 --scenario uniform --out data/generated/uniform_10000.csv
    python scripts/generate_data.py --matrix

--demo     生成界面演示用的小数据集（纳入版本库）
--matrix   按实验矩阵生成全部大样本（data/generated/，不纳入版本库）
"""

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import (  # noqa: E402
    BASE_SEED,
    DEMO_DATA_DIR,
    GENERATED_DATA_DIR,
    ensure_directories,
)
from core.dataset import generate_logs, actual_distinct_ip_count, hotspot_share  # noqa: E402
from core.logmodel import save_logs_csv  # noqa: E402
from core.hashtable import ChainedHashTable  # noqa: E402


def write_demo():
    ensure_directories()
    records = generate_logs(
        count=1500,
        seed=BASE_SEED,
        scenario="hotspot",
        distinct_ips=60,
        start_time="2026-12-01 00:00:00",
    )
    path = DEMO_DATA_DIR / "demo_logs.csv"
    save_logs_csv(path, records)

    # 演示"导入时报告错误行"用的小样本：故意混入 3 行非法数据
    sample = generate_logs(40, seed=BASE_SEED + 1, distinct_ips=8)
    lines = ["timestamp,ip,user_id,event_type,message"]
    for index, record in enumerate(sample):
        row = ",".join(record.csv_row())
        if index == 5:
            row = row.replace(record.ip, "10.0.0.999", 1)
        elif index == 9:
            row = row.replace(record.timestamp, "2026-12-32 00:00:00", 1)
        elif index == 13:
            row = row.replace(record.event_type, "UNKNOWN_EVENT", 1)
        lines.append(row)
    error_path = DEMO_DATA_DIR / "demo_logs_with_errors.csv"
    with open(error_path, "w", encoding="utf-8", newline="") as handle:
        handle.write("\n".join(lines) + "\n")

    keywords_path = DEMO_DATA_DIR / "keywords.txt"
    keywords = [
        "登录失败",
        "union select",
        "admin",
        "../",
        "cmd.exe",
        "访问拒绝",
        "root",
        "DELETE",
    ]
    with open(keywords_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(keywords) + "\n")

    from core.dataset import ip_frequency_table
    from core.sorting import top_n

    table = ip_frequency_table(records)
    hotspot_ips = [ip for ip, _count in top_n(table.items(), 20)]
    print("演示数据：%s" % path)
    print("  记录数：%d，不同 IP：%d" % (len(records), actual_distinct_ip_count(records)))
    print("  前 20 个 IP 记录占比：%.3f" % hotspot_share(records, hotspot_ips))
    print("含错误行样本：%s" % error_path)
    print("演示关键词：%s" % keywords_path)
    return path


def write_one(count, scenario, seed, distinct_ips):
    ensure_directories()
    records = generate_logs(count, seed, scenario=scenario, distinct_ips=distinct_ips)
    path = GENERATED_DATA_DIR / ("%s_%d.csv" % (scenario, count))
    save_logs_csv(path, records)
    print(
        "%s：%d 条，不同 IP %d，场景 %s，种子 %d"
        % (path, len(records), actual_distinct_ip_count(records), scenario, seed)
    )
    return path


def write_matrix():
    started = time.perf_counter()
    ensure_directories()
    for size in (10000, 50000, 100000):
        for scenario in ("uniform", "hotspot", "collision"):
            write_one(size, scenario, BASE_SEED + size % 1000, size // 10)
    print("矩阵数据生成完成，耗时 %.2f 秒" % (time.perf_counter() - started))


def main(argv=None):
    parser = argparse.ArgumentParser(description="生成安全日志测试数据")
    parser.add_argument("--demo", action="store_true", help="生成界面演示数据")
    parser.add_argument("--matrix", action="store_true", help="生成实验矩阵数据")
    parser.add_argument("--count", type=int, default=0, help="记录条数")
    parser.add_argument("--scenario", default="uniform", choices=("uniform", "hotspot", "collision"))
    parser.add_argument("--seed", type=int, default=BASE_SEED)
    parser.add_argument("--distinct-ips", type=int, default=0, help="不同 IP 数，默认 count/10")
    parser.add_argument("--out", default="", help="输出路径（可选）")
    args = parser.parse_args(argv)

    if args.demo:
        write_demo()
        return 0
    if args.matrix:
        write_matrix()
        return 0
    if args.count > 0:
        distinct = args.distinct_ips if args.distinct_ips > 0 else max(1, args.count // 10)
        records = generate_logs(args.count, args.seed, scenario=args.scenario, distinct_ips=distinct)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
        else:
            ensure_directories()
            out_path = GENERATED_DATA_DIR / ("%s_%d.csv" % (args.scenario, args.count))
        save_logs_csv(out_path, records)
        print(
            "%s：%d 条，不同 IP %d，场景 %s，种子 %d"
            % (out_path, len(records), actual_distinct_ip_count(records), args.scenario, args.seed)
        )
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
