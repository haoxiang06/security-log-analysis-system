# 基于散列表与字符串匹配的安全日志分析系统

南京邮电大学《算法与数据结构设计》第 5 题，2026—2027 学年第一学期。

- 学生：许浩翔　学号：B24041215　班级：B240412　专业：信息安全
- 指导教师：杨尚东
- 环境：Python 3、Tkinter/ttk、Matplotlib

系统支持模拟日志生成、CSV 导入导出、IP 与用户查询、关键词检索、统计排名和阈值筛查。
散列表、BF、KMP、AC 和归并排序均在 `core/` 中逐步实现。

## 运行

在项目目录双击以下入口：

| 入口 | 作用 |
|---|---|
| `启动程序.bat` | 打开五个页面的图形界面 |
| `运行测试.bat` | 运行独立测试 |
| `复现实验.bat` | 生成数据、运行测试与完整实验、绘制图表 |
| `生成报告.bat` | 读取实验结果生成 Word 报告 |

首次使用，先在安装了 Tkinter 的 Python 环境中安装依赖：

```bat
python -m pip install -r requirements.txt
```

命令行运行方式：

```bat
python app.py
python -m pytest tests -q
python scripts\run_all_experiments.py
python scripts\build_report.py
```

多个 Python 环境共存时，可在 CMD 中用 `set PYTHON=解释器完整路径` 指定批处理使用的环境。
程序启动后，在“日志管理”页选择“载入演示数据”，即可使用随附的 1500 条日志进行操作。
从界面导出的日志、筛查记录和排名默认保存在 `demo_output/`。

## 文件结构

| 路径 | 内容 |
|---|---|
| `app.py`、`ui/` | 窗口、页面和后台任务调度 |
| `core/` | 日志模型、散列表、双索引、字符串匹配、排序、统计与实验 |
| `tests/` | 独立测试与边界用例 |
| `scripts/` | 数据生成、实验、绘图、截图、报告和演示文稿生成 |
| `config/experiments.json` | 实验参数 |
| `data/demo/` | 演示日志、含错误行的日志和关键词 |
| `results/hash/`、`results/string/` | 原始实验数据、汇总数据和运行元数据 |
| `results/figures/`、`results/screenshots/` | 图表、界面截图及来源记录 |
| `docs/` | 设计报告、模板副本和演示文稿 |
| `assets/diagrams/` | 结构与算法示意图的 SVG 源文件 |

报告为 `docs/基于散列表与字符串匹配的安全日志分析系统-设计报告.docx`，同名 PDF 用于阅读。
演示文稿为 `docs/答辩准备/答辩演示.pptx`，附同名 PDF。
报告第七章记录了 AI 辅助的范围、验证过程和局限。

## 算法与实验

线性探测和链地址实现相同的插入、查找与删除接口。线性探测删除使用墓碑，支持清理重建；
IP 与用户索引的桶内保存 `log_id` 列表。BF、KMP 和 AC 返回匹配位置并保留重叠匹配；
统计排名使用自底向上的稳定归并排序。

散列表实验使用固定种子 `20261207`，比较 1 万、5 万、10 万条日志，均匀、热点和受控碰撞
三类场景，两种表和四个装填因子，共 72 组。每组预热 1 次、正式运行 3 次，耗时取中位数。
成功与失败查询各 2000 次；ASL 统计关键字比较次数，空槽不计入。计时、操作计数和内存测量分别执行。

字符串实验包含 63 个输入条件、BF 与 KMP 两种算法，以及 5、20、50 个关键词的 AC 对比。
模拟日志端到端实验中，AC 与逐关键词 KMP 得到相同的 4019 条命中日志、6461 处匹配。

运行完整复现会更新 `results/` 中的实验结果和图表。只检查流程时使用：

```bat
python scripts\run_all_experiments.py --quick
```

快速结果写入 `results/quick/`，不用于正式报告。耗时随机器和负载变化；固定输入下的匹配结果、
操作计数及实验组合应一致。完整运行的状态保存在 `results/runs/reproduce_full_summary.json`。
重新运行实验后，可执行 `生成报告.bat` 更新 DOCX，再用 Word 导出 PDF。

## 适用范围与版本记录

日志为模拟数据，阈值命中表示需要进一步检查。弱散列仅用于构造碰撞对照，默认索引使用
64 位 FNV-1a 和整数混淆。当前实现是单机桌面程序，包含五条固定筛查规则。

项目使用 Git 保存增量修改，报告附提交记录。可用以下命令查看历史与某次修改：

```bat
git log --date=short --format="%h %ad %s"
git show 提交号 --stat
```

仓库地址：https://github.com/haoxiang06/security-log-analysis-system
