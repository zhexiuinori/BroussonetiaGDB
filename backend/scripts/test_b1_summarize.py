"""B1 验证：30 轮滚动摘要。

不调真实 LLM，用 mock summarize_fn 验证：
1. 32 条消息触发摘要
2. 摘要被写入 sessions.summary
3. 最早 10 条被删除
4. 二次触发时，old summary 被拼接
5. 失败容错（summarize_fn 抛异常不影响主流程）
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

# 允许独立运行
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import chat_store  # noqa: E402


def make_fake_messages(sid: str, n_rounds: int) -> None:
    """插入 n_rounds 轮（每轮 1 user + 1 assistant）消息。"""
    topics = [
        "BLAST 比对参数怎么设置",
        "e-value 阈值推荐多少",
        "Broussonetia papyrifera 基因组大小",
        "SSR 标记开发流程",
        "转录组数据 FPKM 计算",
        "MYB 转录因子家族",
        "染色体级别基因组组装",
        "Hi-C 挂载技术",
        "基因家族扩张收缩分析",
        "Ka/Ks 选择压力",
    ]
    for i in range(n_rounds):
        topic = topics[i % len(topics)]
        chat_store.upsert_message(
            session_id=sid,
            role="user",
            content=f"第{i+1}轮问题：{topic}（细节问题{chr(65+i%26)}）",
        )
        chat_store.upsert_message(
            session_id=sid,
            role="assistant",
            content=f"第{i+1}轮回答：关于{topic}，根据知识库检索结果...（省略200字）",
        )
        # 间隔避免时间戳冲突
        time.sleep(0.001)


def test_30_rounds_trigger():
    print("\n=== Test 1: 32 条消息触发摘要 ===")
    sid = chat_store.create_session(title="b1-test-1")
    print(f"  创建 session: {sid}")

    make_fake_messages(sid, n_rounds=16)  # 32 条
    n_before = chat_store.count_messages(sid)
    print(f"  插入后消息数: {n_before}")
    assert n_before == 32, f"期望 32 条，实际 {n_before}"

    summary = chat_store.get_session_summary(sid)
    print(f"  触发前 summary: {summary}")
    assert summary is None

    # 模拟 LLM 摘要
    def mock_summarize(text: str) -> str:
        return f"[MOCK 摘要] 包含 {len(text)} 字输入，涵盖 BLAST、e-value、基因组、SSR 等主题。"

    triggered = chat_store.maybe_summarize(sid, mock_summarize)
    print(f"  触发结果: {triggered}")
    assert triggered, "应触发摘要"

    summary_after = chat_store.get_session_summary(sid)
    n_after = chat_store.count_messages(sid)
    print(f"  触发后 summary: {summary_after}")
    print(f"  触发后消息数: {n_after}")

    assert summary_after is not None, "summary 应被设置"
    assert n_after == 22, f"期望剩余 22 条（删 10 条），实际 {n_after}"
    print("  ✓ Test 1 通过")
    return sid


def test_below_threshold_no_trigger():
    print("\n=== Test 2: 22 条消息不触发摘要 ===")
    sid = chat_store.create_session(title="b1-test-2")
    make_fake_messages(sid, n_rounds=10)  # 20 条 + 还差几条
    chat_store.upsert_message(sid, role="user", content="补充问题")
    chat_store.upsert_message(sid, role="assistant", content="补充回答")

    n = chat_store.count_messages(sid)
    print(f"  消息数: {n}")
    assert n == 22

    triggered = chat_store.maybe_summarize(sid, lambda t: "fake")
    print(f"  触发结果: {triggered}")
    assert not triggered, "22 条不应触发"
    print("  ✓ Test 2 通过")


def test_second_trigger_with_old_summary():
    print("\n=== Test 3: 二次触发时拼接旧摘要 ===")
    sid = chat_store.create_session(title="b1-test-3")
    make_fake_messages(sid, n_rounds=16)  # 32 条
    captured = {}

    def capture_summarize(text: str) -> str:
        captured["text"] = text
        return f"[第 2 次摘要] 输入含 {len(text)} 字，含旧摘要"

    chat_store.maybe_summarize(sid, lambda t: "[第 1 次摘要] 主题A")
    print(f"  第一次摘要后消息数: {chat_store.count_messages(sid)}")
    assert chat_store.count_messages(sid) == 22

    # 再插 10 条到 32 条
    make_fake_messages(sid, n_rounds=5)  # 22 + 10 = 32
    triggered = chat_store.maybe_summarize(sid, capture_summarize)
    print(f"  第二次触发: {triggered}")
    assert triggered

    text_passed = captured.get("text", "")
    has_old_summary = "【历史摘要】" in text_passed
    has_old_content = "[第 1 次摘要] 主题A" in text_passed
    has_new_msg = "【最近对话】" in text_passed
    print(f"  摘要输入含【历史摘要】: {has_old_summary}")
    print(f"  摘要输入含旧摘要内容: {has_old_content}")
    print(f"  摘要输入含【最近对话】: {has_new_msg}")
    assert has_old_summary and has_old_content and has_new_msg

    final_summary = chat_store.get_session_summary(sid)
    print(f"  最终 summary: {final_summary}")
    print(f"  最终消息数: {chat_store.count_messages(sid)}")
    assert "[第 2 次摘要]" in final_summary
    print("  ✓ Test 3 通过")


def test_failure_does_not_break():
    print("\n=== Test 4: LLM 失败容错 ===")
    sid = chat_store.create_session(title="b1-test-4")
    make_fake_messages(sid, n_rounds=16)

    def boom(text: str) -> str:
        raise RuntimeError("LLM 调用失败")

    triggered = chat_store.maybe_summarize(sid, boom)
    print(f"  异常时触发: {triggered}")
    assert not triggered, "失败时返回 False"

    # 消息数不变
    n = chat_store.count_messages(sid)
    print(f"  异常后消息数: {n}")
    assert n == 32, "失败时消息不应被删"
    print("  ✓ Test 4 通过")


def test_empty_summarize_fn():
    print("\n=== Test 5: LLM 返回空内容不更新 ===")
    sid = chat_store.create_session(title="b1-test-5")
    make_fake_messages(sid, n_rounds=16)

    triggered = chat_store.maybe_summarize(sid, lambda t: "")
    print(f"  空内容触发: {triggered}")
    assert not triggered

    n = chat_store.count_messages(sid)
    print(f"  消息数: {n}")
    assert n == 32
    print("  ✓ Test 5 通过")


if __name__ == "__main__":
    # 干净启动
    chat_store.init_db()
    print(f"DB: {chat_store._DB_PATH}")

    try:
        sid1 = test_30_rounds_trigger()
        test_below_threshold_no_trigger()
        test_second_trigger_with_old_summary()
        test_failure_does_not_break()
        test_empty_summarize_fn()

        # 清理
        for title in ("b1-test-1", "b1-test-2", "b1-test-3", "b1-test-4", "b1-test-5"):
            with chat_store._connect() as conn:
                conn.execute("DELETE FROM sessions WHERE title = ?", (title,))

        print("\n==========")
        print("B1 验证：5/5 全部通过 ✓")
        print("==========")
    except AssertionError as e:
        print(f"\n❌ 断言失败: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 运行异常: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
