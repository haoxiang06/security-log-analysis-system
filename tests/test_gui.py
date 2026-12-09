"""界面测试：真实创建五个页面并执行主要操作。

没有图形环境时自动跳过。测试会在后台任务里跑真实算法，因此比单元测试慢。
"""

import time

import pytest

tk = pytest.importorskip("tkinter")

from app import App  # noqa: E402


@pytest.fixture(scope="module")
def gui():
    try:
        app = App()
    except tk.TclError as error:  # pragma: no cover - 无显示环境
        pytest.skip("没有可用的图形环境：%s" % error)
    app.withdraw()
    app.update()
    yield app
    try:
        app.destroy()
    except tk.TclError:
        pass


def pump(app, timeout=120.0):
    """跑 Tk 事件循环直到后台任务结束。"""
    started = time.time()
    while getattr(app.task, "busy", False):
        app.update()
        time.sleep(0.01)
        if time.time() - started > timeout:
            raise AssertionError("后台任务超时")
    app.update()


def test_load_demo_and_pagination(gui):
    logs_page = gui.pages[0]
    logs_page.load_demo()
    pump(gui)
    assert len(gui.store) == 1500
    assert "1500" in gui.info_var.get()
    # 第一页应当只显示 page_size 行
    rows = logs_page.tree.get_children()
    assert len(rows) == logs_page.page_size
    logs_page.goto_page(1)
    assert "第 2 /" in logs_page.page_label.cget("text")
    logs_page.goto_page(0)


def test_index_page_rebuild_and_query(gui):
    index_page = gui.pages[1]
    index_page.kind_var.set("linear")
    index_page.resize_var.set("auto")
    index_page.rebuild_index()
    pump(gui)
    assert gui.store.index.kind == "linear"

    first_ip = gui.store.records[0].ip
    index_page.query_type.current(0)
    index_page.key_var.set(first_ip)
    index_page.do_query()
    gui.update()
    expected = len(gui.store.records_for_ip(first_ip))
    assert len(index_page.result_tree.get_children()) == expected
    assert first_ip in index_page.query_summary.cget("text")

    index_page.query_type.current(1)
    first_user = gui.store.records[0].user_id
    index_page.key_var.set(first_user)
    index_page.do_query()
    gui.update()
    assert len(index_page.result_tree.get_children()) == len(gui.store.records_for_user(first_user))


def test_search_page_kmp_ac_and_compare(gui):
    search_page = gui.pages[2]
    search_page.keywords_text.delete("1.0", "end")
    search_page.keywords_text.insert("1.0", "登录失败\nadmin")
    search_page.algorithm_var.set("KMP")
    search_page.do_search()
    pump(gui)
    assert "KMP" in search_page.summary_var.get()
    assert "命中" in search_page.summary_var.get()

    search_page.algorithm_var.set("AC 自动机（多关键词一次扫描）")
    search_page.do_search()
    pump(gui)
    assert "AC" in search_page.summary_var.get()

    search_page.compare()
    pump(gui)
    assert "BF/KMP=True" in gui.status_var.get() or "AC/KMP=True" in gui.status_var.get()


def test_stats_page_run_and_ranking(gui):
    stats_page = gui.pages[3]
    stats_page.run_statistics()
    pump(gui)
    assert len(stats_page.rank_tree.get_children()) > 0
    assert "待核查" in stats_page.summary_label.cget("text")
    # 切换排名依据后仍应有 20 行以内
    stats_page.rank_var.set("异常事件数")
    stats_page.refresh_ranking()
    gui.update()
    assert 0 < len(stats_page.rank_tree.get_children()) <= 20

    # 切换到用户维度：表头与关键字都应变用户标识
    stats_page.dimension_var.set("用户标识")
    stats_page._change_dimension()
    gui.update()
    assert stats_page.rank_tree.heading("key")["text"] == "用户标识"
    rows = stats_page.rank_tree.get_children()
    assert rows
    first_key = stats_page.rank_tree.item(rows[0], "values")[1]
    assert first_key.startswith("u") or first_key in ("admin", "test", "guest")

    # 切回 IP 维度
    stats_page.dimension_var.set("IP 地址")
    stats_page._change_dimension()
    gui.update()
    assert stats_page.rank_tree.heading("key")["text"] == "IP 地址"


def test_experiment_page_quick_run(gui):
    page = gui.pages[4]
    page.mode_var.set("快速冒烟（小规模，约几秒）")
    page.run_experiment()
    pump(gui, timeout=180)
    assert len(page.tree.get_children()) > 0
    assert "汇总" in page.info_var.get()


def test_delete_record_syncs_index(gui):
    log_id = gui.store.records[3].log_id
    record = gui.store.get(log_id)
    ip_before = gui.store.index.count_for_ip(record.ip)
    assert gui.delete_record(log_id) is True
    assert gui.store.index.count_for_ip(record.ip) == ip_before - 1
    assert gui.store.get(log_id) is None
    gui.update()
