"""D3 集成测试：插入 mock feedback → 跑 audit → 验证报告。

模拟场景：50 条反馈，👍 率 64%，多个负面评论共性。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import chat_store  # noqa: E402
from scripts.feedback_audit import audit, render_text  # noqa: E402


def main():
    chat_store.init_db()

    # 准备一个 session 和若干 message
    sid = chat_store.create_session(title="d3-test")
    msg_ids = []
    questions = [
        "什么是 BLASTX？",
        "Broussonetia 基因组大小？",
        "如何做 SSR 标记？",
        "BLAST E-value 阈值？",
        "Hi-C 挂载原理？",
        "FPKM 怎么算？",
        "MYB 家族？",
        "BUSCO 评估？",
        "GO 富集怎么做？",
        "Circos 圈图？",
    ]
    for i, q in enumerate(questions):
        # user 消息
        chat_store.upsert_message(sid, "user", q)
        # assistant 消息
        ans_text = "这是 " + q + " 的回答。" * 20  # 模拟长回答
        chat_store.upsert_message(sid, "assistant", ans_text)
        # 取 assistant 消息的 id（最后一条）
        mid = chat_store.get_last_message_id(sid)
        msg_ids.append(mid)

    # 插入 50 条反馈：32 👍 + 18 👎
    n_up, n_down = 32, 18
    bad_comments = [
        "答非所问，问的是 BLASTX 它回 BLASTP",
        "回答太长，重点不突出",
        "没找到具体物种信息",
        "答非所问，问的是 BLASTX 它回 BLASTP",
        "回答太长，重点不突出",
        "答非所问，问的是 GO 富集 它回 KEGG",
        "数据过时",
    ]
    for i in range(n_up):
        chat_store.add_feedback(
            session_id=sid, message_idx=msg_ids[i % len(msg_ids)],
            user_id="default", rating=1, comment=None,
        )
    for i in range(n_down):
        c = bad_comments[i % len(bad_comments)]
        chat_store.add_feedback(
            session_id=sid, message_idx=msg_ids[i % len(msg_ids)],
            user_id="default", rating=-1, comment=c,
        )

    # 跑 audit
    report = audit(days=7, user_id="default", limit=30)
    print(render_text(report))

    # 验证关键指标
    assert report["total"] == 50
    assert report["up"] == 32
    assert report["down"] == 18
    assert abs(report["up_rate"] - 0.64) < 0.01, f"up_rate={report['up_rate']}"
    assert len(report["low_rated"]) == 18
    assert any("答非所问" in c for c, _ in report["top_negative_comments"])
    assert any(s.startswith("⚠️") for s in report["suggestions"]), "应有警告类建议"

    # 清理
    with chat_store._connect() as conn:
        conn.execute("DELETE FROM feedbacks WHERE user_id = 'default'")
        conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))

    print("\n✓ D3 集成测试通过：")
    print(f"  总反馈 {report['total']} | 👍 率 {report['up_rate']:.1%} | 低分 {len(report['low_rated'])} 条")
    print(f"  负面评论 TOP: {report['top_negative_comments'][:3]}")
    print(f"  调优建议: {len(report['suggestions'])} 条（其中含 ⚠️ 警告）")


if __name__ == "__main__":
    main()
