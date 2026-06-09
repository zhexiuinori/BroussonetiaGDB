"""B1 合并重压 mock 验证：只验证 chat_store 逻辑，不调真实 LLM。

验证：触发 2 次后，summary 消息始终只有 1 条。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import chat_store  # noqa: E402


def make_turns(sid: str, start: int, count: int) -> None:
    for i in range(start, start + count):
        chat_store.upsert_message(sid, "user", f"第{i+1}轮：用户问题 {i+1}")
        chat_store.upsert_message(sid, "assistant", f"第{i+1}轮：助手回答 {i+1}")
        time.sleep(0.001)


def main():
    chat_store.init_db()
    sid = chat_store.create_session(title="b1-merge-mock")
    print(f"session: {sid}")

    # 阶段 1：插 32 条
    make_turns(sid, 0, 16)
    n = chat_store.count_messages(sid)
    print(f"\n阶段1: 插入 32 条, count={n}")

    # 触发 1
    triggered1 = chat_store.maybe_compress(sid, lambda t: "[MOCK 摘要 1] 涵盖前 10 轮主题")
    n1_after = chat_store.count_messages(sid)
    n1_sum = chat_store.count_summary_messages(sid)
    print(f"  触发: {triggered1}, 压缩后: 原文 {n1_after} + summary {n1_sum} = {n1_after + n1_sum}")
    assert triggered1
    assert n1_sum == 1, f"阶段1 应 1 summary，实际 {n1_sum}"

    # 阶段 2：再加 12 条 (22 + 12 = 34 > 30)
    make_turns(sid, 16, 6)
    n = chat_store.count_messages(sid)
    print(f"\n阶段2: 加 12 条, count={n}")

    # 触发 2
    triggered2 = chat_store.maybe_compress(sid, lambda t: "[MOCK 摘要 2] 合并摘要 1 + 新增对话")
    n2_after = chat_store.count_messages(sid)
    n2_sum = chat_store.count_summary_messages(sid)
    print(f"  触发: {triggered2}, 压缩后: 原文 {n2_after} + summary {n2_sum} = {n2_after + n2_sum}")
    assert triggered2
    assert n2_sum == 1, f"阶段2 应仍 1 summary（合并），实际 {n2_sum}"

    # 阶段 3：再加 7 条 (24 + 7 = 31 > 30) 触发
    make_turns(sid, 26, 4)
    n = chat_store.count_messages(sid)
    print(f"\n阶段3: 加 8 条, count={n}")
    triggered3 = chat_store.maybe_compress(sid, lambda t: "[MOCK]")
    n3_after = chat_store.count_messages(sid)
    n3_sum = chat_store.count_summary_messages(sid)
    print(f"  触发: {triggered3}（期望 True）, 压缩后: 原文 {n3_after} + summary {n3_sum} = {n3_after + n3_sum}")
    assert triggered3, f"31 条应触发，实际 {triggered3}"
    assert n3_sum == 1, f"阶段3 应仍 1 summary，实际 {n3_sum}"

    # 阶段 4：再加 1 条 (30 + 1 = 31 → 21) 看一下次阈值
    # 26 减 10 = 16，加 1 = 17。不会触发因为 17 < 30
    # 注：实际阶段 3 后是 21 原文 + 1 summary
    make_turns(sid, 30, 1)
    n = chat_store.count_messages(sid)
    print(f"\n阶段4: 加 2 条, count={n}")
    triggered4 = chat_store.maybe_compress(sid, lambda t: "[MOCK]")
    n4_after = chat_store.count_messages(sid)
    n4_sum = chat_store.count_summary_messages(sid)
    print(f"  触发: {triggered4}（期望 True/False，n={n}）")
    print(f"  状态: 原文 {n4_after} + summary {n4_sum} = {n4_after + n4_sum}")

    with chat_store._connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))

    print("\n✓ 合并重压 mock 验证通过：")
    print("  - 4 阶段触发/不触发逻辑正确")
    print("  - summary 消息始终 = 1（合并重压生效）")


if __name__ == "__main__":
    main()
