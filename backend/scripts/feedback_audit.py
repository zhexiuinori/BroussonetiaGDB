"""D3 启动调优脚本：扫近 N 天 feedback，统计 👍 率 + 列低分 query + 调优建议。

用法：
    env -u PYTHONPATH /home/packages/miniconda3/envs/mineru_env/bin/python \\
        scripts/feedback_audit.py [--days 7] [--user-id default]
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag import chat_store  # noqa: E402


def _fmt_pct(n: int, total: int) -> str:
    return f"{(n * 100 / total):.1f}%" if total else "n/a"


def audit(days: int = 7, user_id: str = "default", limit: int = 30) -> dict:
    """跑一次审计，返回结构化报告。"""
    since_ts = time.time() - days * 86400
    out: dict = {"days": days, "user_id": user_id}

    # ── 1) 总体统计 ──
    with chat_store._connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total, "
            "SUM(CASE WHEN rating=1 THEN 1 ELSE 0 END) AS up, "
            "SUM(CASE WHEN rating=-1 THEN 1 ELSE 0 END) AS down "
            "FROM feedbacks WHERE created_at >= ? AND user_id = ?",
            (since_ts, user_id),
        ).fetchone()
    total = row["total"] or 0
    up = row["up"] or 0
    down = row["down"] or 0
    out["total"] = total
    out["up"] = up
    out["down"] = down
    out["up_rate"] = round(up / total, 3) if total else 0.0

    # ── 2) 低分 query 列表 ──
    with chat_store._connect() as conn:
        rows = conn.execute(
            """
            SELECT f.id AS fid, f.session_id, f.message_idx, f.comment, f.created_at
            FROM feedbacks f
            WHERE f.rating = -1 AND f.user_id = ? AND f.created_at >= ?
            ORDER BY f.created_at DESC LIMIT ?
            """,
            (user_id, since_ts, limit),
        ).fetchall()
        low_rated: list[dict] = []
        comment_counter: Counter[str] = Counter()
        for r in rows:
            # 取 assistant 答案
            ans = conn.execute(
                "SELECT content FROM messages WHERE id = ?", (r["message_idx"],)
            ).fetchone()
            ans_text = (ans["content"] if ans else "") or ""
            # 取上一条 user 消息
            q = conn.execute(
                "SELECT content FROM messages WHERE session_id = ? AND role = 'user' "
                "AND created_at <= (SELECT created_at FROM messages WHERE id = ?) "
                "ORDER BY created_at DESC LIMIT 1",
                (r["session_id"], r["message_idx"]),
            ).fetchone()
            q_text = (q["content"] if q else "") or ""
            low_rated.append({
                "feedback_id": r["fid"],
                "message_id": r["message_idx"],
                "session_id": r["session_id"],
                "comment": r["comment"] or "",
                "query": q_text[:200],
                "answer_len": len(ans_text),
                "created_at": r["created_at"],
            })
            if r["comment"]:
                comment_counter[r["comment"]] += 1
    out["low_rated"] = low_rated
    out["top_negative_comments"] = comment_counter.most_common(5)

    # ── 3) 调优建议 ──
    suggestions: list[str] = []
    if total == 0:
        suggestions.append("尚无反馈数据。建议先跑 1-2 周积累样本。")
    else:
        up_rate = out["up_rate"]
        if up_rate < 0.5:
            suggestions.append(
                f"⚠️ 整体 👍 率仅 {up_rate:.1%}，低于 50%。建议优先排查：\n"
                "  1) 检索召回率（hit_rate@5 应 > 60%）\n"
                "  2) 路由（query 类型识别是否准确）\n"
                "  3) Prompt 模板（是否在最新 prompt 引入退化）"
            )
        elif up_rate < 0.7:
            suggestions.append(
                f"👍 率 {up_rate:.1%}，中等。建议每周扫 5-10 个低分 query 看共性。"
            )
        else:
            suggestions.append(f"👍 率 {up_rate:.1%}，健康。继续保持。")

    # 负面评论聚类
    if comment_counter:
        top1, n1 = comment_counter.most_common(1)[0]
        if n1 >= 3:
            suggestions.append(
                f"⚠️ 负面评论出现频次最高的关键词（{n1} 次）：「{top1[:30]}」\n"
                f"  建议针对性排查：这条评论对应的 query 类型 + 检索路径 + Prompt。"
            )

    # 答案长度统计
    if low_rated:
        ans_lens = [r["answer_len"] for r in low_rated]
        avg_len = sum(ans_lens) / len(ans_lens)
        if avg_len > 1500:
            suggestions.append(
                f"⚠️ 低分回答平均 {avg_len:.0f} 字（> 1500），疑似「答非所问 / 太啰嗦」。\n"
                f"  建议：缩短 Prompt 模板的 max_tokens，或加 '简洁' 指令。"
            )
    out["suggestions"] = suggestions

    return out


def render_text(report: dict) -> str:
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append(f"  Feedback Audit  |  近 {report['days']} 天  |  user_id={report['user_id']}")
    lines.append("=" * 60)
    lines.append("")
    lines.append("【总体统计】")
    lines.append(f"  总反馈: {report['total']}")
    if report["total"]:
        lines.append(f"  👍  赞: {report['up']}  ({_fmt_pct(report['up'], report['total'])})")
        lines.append(f"  👎  踩: {report['down']} ({_fmt_pct(report['down'], report['total'])})")
        lines.append(f"  👍  率: {report['up_rate']:.1%}")
    else:
        lines.append("  暂无数据")
    lines.append("")

    if report.get("top_negative_comments"):
        lines.append("【负面评论 TOP 5】")
        for c, n in report["top_negative_comments"]:
            lines.append(f"  ({n}×) {c[:80]}")
        lines.append("")

    if report.get("low_rated"):
        lines.append(f"【低分 query 列表】共 {len(report['low_rated'])} 条")
        for i, r in enumerate(report["low_rated"], 1):
            ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(r["created_at"]))
            comment = r["comment"][:60] if r["comment"] else "(无评论)"
            lines.append(f"  {i:2d}. [{ts}] ans={r['answer_len']}字")
            lines.append(f"      Q: {r['query'][:80]}")
            lines.append(f"      💬 {comment}")
        lines.append("")

    if report.get("suggestions"):
        lines.append("【调优建议】")
        for s in report["suggestions"]:
            for line in s.split("\n"):
                lines.append(f"  {line}")
        lines.append("")

    lines.append("=" * 60)
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--user-id", type=str, default="default")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--json", action="store_true", help="输出 JSON 而非文本")
    args = p.parse_args()

    chat_store.init_db()
    report = audit(args.days, args.user_id, args.limit)

    if args.json:
        import json
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_text(report))


if __name__ == "__main__":
    main()
