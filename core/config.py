"""全局路径与常量。

所有入口都通过这里定位项目目录，源代码中不出现用户本机的绝对路径。
"""

from pathlib import Path

# core/config.py -> core/ -> 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
DEMO_DATA_DIR = DATA_DIR / "demo"
GENERATED_DATA_DIR = DATA_DIR / "generated"
DEMO_OUTPUT_DIR = PROJECT_ROOT / "demo_output"

RESULTS_DIR = PROJECT_ROOT / "results"
HASH_RESULT_DIR = RESULTS_DIR / "hash"
STRING_RESULT_DIR = RESULTS_DIR / "string"
FIGURE_DIR = RESULTS_DIR / "figures"
SCREENSHOT_DIR = RESULTS_DIR / "screenshots"
RUNLOG_DIR = RESULTS_DIR / "runs"

DOCS_DIR = PROJECT_ROOT / "docs"

# 实验基础种子，用于重复生成同一组输入。
BASE_SEED = 20261207

# 日志事件类型：内部统一使用英文常量，界面显示中文
EVENT_LOGIN_SUCCESS = "LOGIN_SUCCESS"
EVENT_LOGIN_FAILURE = "LOGIN_FAILURE"
EVENT_ACCESS_SUCCESS = "ACCESS_SUCCESS"
EVENT_ACCESS_DENIED = "ACCESS_DENIED"

# 用元组而不是字典保存"常量 -> 中文名"，避免在核心模块里引入映射容器
EVENT_TYPE_TABLE = (
    (EVENT_LOGIN_SUCCESS, "登录成功"),
    (EVENT_LOGIN_FAILURE, "登录失败"),
    (EVENT_ACCESS_SUCCESS, "访问成功"),
    (EVENT_ACCESS_DENIED, "访问拒绝"),
)

EVENT_TYPE_NAMES = tuple(name for name, _ in EVENT_TYPE_TABLE)

# CSV 固定表头（顺序不能改，导入时按此校验）
CSV_HEADER = ("timestamp", "ip", "user_id", "event_type", "message")

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"

# 日常模式：新键占用超过该装填因子就扩容
DEFAULT_MAX_LOAD_FACTOR = 0.75

# 线性探测：墓碑占比超过该比例时就地清理重建
DEFAULT_TOMBSTONE_LIMIT = 0.15


def event_display_name(event_type):
    """把英文事件类型翻译成界面用的中文名；未知类型原样返回。"""
    for name, display in EVENT_TYPE_TABLE:
        if name == event_type:
            return display
    return event_type


def is_known_event(event_type):
    for name in EVENT_TYPE_NAMES:
        if name == event_type:
            return True
    return False


def ensure_directories():
    """创建运行所需的目录（幂等）。"""
    for path in (
        DATA_DIR,
        DEMO_DATA_DIR,
        GENERATED_DATA_DIR,
        DEMO_OUTPUT_DIR,
        RESULTS_DIR,
        HASH_RESULT_DIR,
        STRING_RESULT_DIR,
        FIGURE_DIR,
        SCREENSHOT_DIR,
        RUNLOG_DIR,
        DOCS_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
