from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Optional

from config import settings

_DB_PATH = Path(settings.CHROMA_PERSIST_DIR) / "chat_history.db"

# 30 轮滚动摘要阈值
SUMMARY_THRESHOLD = 30
SUMMARY_WINDOW = 10  # 摘要后保留的旧消息条数（向下兼容字段名）
MAX_KEEP = 20       # 触发摘要后保留的最近消息条数


def _connect() -> sqlite3.Connection:
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # 开启 WAL 模式，提升并发性能
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db() -> None:
    with _connect() as conn:
        # ── Step 1: 在线升级旧表（必须在 CREATE INDEX 之前） ──
        # 旧 db 可能在 sessions/messages 上缺列，先补齐
        _add_column_if_missing(conn, "sessions", "user_id", "TEXT NOT NULL DEFAULT 'default'")
        _add_column_if_missing(conn, "sessions", "summary", "TEXT")
        _add_column_if_missing(conn, "messages", "prompt_type", "TEXT")
        _add_column_if_missing(conn, "messages", "latency_ms", "INTEGER")

        # ── Step 2: 新建表 / 索引（IF NOT EXISTS） ──
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id          TEXT PRIMARY KEY,
                user_id     TEXT NOT NULL DEFAULT 'default',
                title       TEXT NOT NULL DEFAULT '新对话',
                summary     TEXT,                          -- 30 轮滚动摘要
                created_at  REAL NOT NULL,
                updated_at  REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_sessions_user
                ON sessions(user_id, updated_at DESC);

            CREATE TABLE IF NOT EXISTS messages (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  TEXT NOT NULL,
                role        TEXT NOT NULL,                 -- user / assistant / summary
                content     TEXT NOT NULL,
                sources     TEXT,                          -- JSON list
                prompt_type TEXT,
                latency_ms  INTEGER,
                created_at  REAL NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_messages_session
                ON messages(session_id, created_at);

            -- user profiles（user-level 长期偏好）
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id     TEXT NOT NULL,
                key         TEXT NOT NULL,                 -- level/topic/style/...
                value       TEXT NOT NULL,                 -- JSON
                updated_at  REAL NOT NULL,
                PRIMARY KEY (user_id, key)
            );

            -- feedbacks（用户对回答的反馈）
            CREATE TABLE IF NOT EXISTS feedbacks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  TEXT,
                message_idx INTEGER,                       -- 对应 messages 表的 id
                user_id     TEXT,
                rating      INTEGER NOT NULL,              -- 1=赞 / -1=踩
                comment     TEXT,
                created_at  REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_feedbacks_user
                ON feedbacks(user_id, created_at DESC);
            """
        )


def _add_column_if_missing(conn: sqlite3.Connection, table: str, col: str, decl: str) -> None:
    """SQLite 无 ADD COLUMN IF NOT EXISTS，手工检查列存在性后补齐。"""
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    existing = {r["name"] for r in rows}
    if col not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


init_db()


# ============================================================
# Sessions
# ============================================================

def create_session(title: str = "新对话", user_id: str = "default") -> str:
    sid = uuid.uuid4().hex[:16]
    now = time.time()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO sessions (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (sid, user_id, title, now, now),
        )
    return sid


def list_sessions(user_id: Optional[str] = None, limit: int = 50) -> list[dict]:
    with _connect() as conn:
        if user_id:
            rows = conn.execute(
                "SELECT id, user_id, title, created_at, updated_at, summary IS NOT NULL AS has_summary "
                "FROM sessions WHERE user_id = ? ORDER BY updated_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, user_id, title, created_at, updated_at, summary IS NOT NULL AS has_summary "
                "FROM sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def session_exists(sid: str) -> bool:
    with _connect() as conn:
        r = conn.execute("SELECT 1 FROM sessions WHERE id = ?", (sid,)).fetchone()
        return r is not None


def get_session(sid: str) -> Optional[dict]:
    with _connect() as conn:
        r = conn.execute(
            "SELECT id, user_id, title, summary, created_at, updated_at FROM sessions WHERE id = ?",
            (sid,),
        ).fetchone()
    return dict(r) if r else None


def get_session_summary(sid: str) -> Optional[str]:
    with _connect() as conn:
        r = conn.execute("SELECT summary FROM sessions WHERE id = ?", (sid,)).fetchone()
    return r["summary"] if r else None


def set_session_summary(sid: str, summary: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE sessions SET summary = ? WHERE id = ?", (summary, sid))


# ============================================================
# Messages
# ============================================================

def upsert_message(
    session_id: str,
    role: str,
    content: str,
    sources: list[str] | None = None,
    prompt_type: str | None = None,
    latency_ms: int | None = None,
) -> str:
    now = time.time()
    with _connect() as conn:
        if not session_exists(session_id):
            conn.execute(
                "INSERT INTO sessions (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (session_id, "default", "新对话", now, now),
            )
        sources_json = json.dumps(sources or [], ensure_ascii=False) if sources else None
        conn.execute(
            "INSERT INTO messages (session_id, role, content, sources, prompt_type, latency_ms, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, role, content, sources_json, prompt_type, latency_ms, now),
        )
        if role == "user":
            # 自动用首条 user 消息作为标题
            existing = conn.execute(
                "SELECT title FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if existing and existing["title"] in ("新对话", ""):
                conn.execute(
                    "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                    (content[:60], now, session_id),
                )
            else:
                conn.execute(
                    "UPDATE sessions SET updated_at = ? WHERE id = ?",
                    (now, session_id),
                )
        else:
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
    return session_id


def get_last_message_id(session_id: str) -> Optional[int]:
    """取 session 最后一条消息的 id（用于反馈关联）。"""
    with _connect() as conn:
        r = conn.execute(
            "SELECT id FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    return r["id"] if r else None


def list_messages(session_id: str, limit: int = 200) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, role, content, sources, prompt_type, latency_ms, created_at "
            "FROM messages WHERE session_id = ? ORDER BY created_at ASC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    out: list[dict] = []
    for r in rows:
        d = dict(r)
        if d.get("sources"):
            try:
                d["sources"] = json.loads(d["sources"])
            except Exception:
                d["sources"] = []
        else:
            d["sources"] = []
        out.append(d)
    return out


def build_context_messages(session_id: str, keep_recent: int = 20) -> list[dict]:
    """C3 记忆注入：从 DB 拼出 LLM 上下文。

    返回结构：
      [
        {"role": "system", "content": "【历史对话摘要】\n..."},   # 可选
        {"role": "user", "content": "..."},
        {"role": "assistant", "content": "..."},
        ...（最近 keep_recent 条原文）
      ]

    - summary 来自 messages 表 role='summary' 的最新一条
    - 原文取最近 keep_recent 条 user/assistant（按 created_at DESC）
    - 返回列表按时间正序：summary 在前，原文在后

    如果 session 不存在或没有消息，返回空列表。
    """
    with _connect() as conn:
        # 1) 取最新一条 summary（按时间序，如果有）
        summary_row = conn.execute(
            "SELECT content, created_at FROM messages "
            "WHERE session_id = ? AND role = 'summary' "
            "ORDER BY created_at ASC LIMIT 1",
            (session_id,),
        ).fetchone()

        # 2) 取最近 keep_recent 条 user/assistant 原文（DESC 取，再 reverse 回 ASC）
        recent_rows = conn.execute(
            "SELECT role, content, created_at FROM messages "
            "WHERE session_id = ? AND role IN ('user', 'assistant') "
            "ORDER BY created_at DESC LIMIT ?",
            (session_id, keep_recent),
        ).fetchall()
        recent_rows = list(reversed(recent_rows))  # 转成正序

    out: list[dict] = []
    if summary_row and (summary_row["content"] or "").strip():
        out.append({
            "role": "system",
            "content": f"【历史对话摘要】\n{summary_row['content'].strip()}",
        })
    for r in recent_rows:
        content = (r["content"] or "").strip()
        if not content:
            continue
        out.append({"role": r["role"], "content": content})
    return out


def count_messages(session_id: str) -> int:
    with _connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE session_id = ? AND role IN ('user', 'assistant')",
            (session_id,),
        ).fetchone()["n"]


def delete_oldest_messages(session_id: str, n: int) -> int:
    """删除指定 session 最早的 n 条 user/assistant 消息"""
    with _connect() as conn:
        ids = conn.execute(
            "SELECT id FROM messages WHERE session_id = ? AND role IN ('user','assistant') "
            "ORDER BY created_at ASC LIMIT ?",
            (session_id, n),
        ).fetchall()
        if not ids:
            return 0
        id_list = [r["id"] for r in ids]
        placeholders = ",".join("?" * len(id_list))
        conn.execute(
            f"DELETE FROM messages WHERE id IN ({placeholders})",
            id_list,
        )
    return len(id_list)


# ============================================================
# 30 轮滚动摘要
# ============================================================

def build_summary_text(session_id: str, mode: str = "all") -> Optional[str]:
    """拼接待摘要文本。

    mode="all"（默认）：取除最新 max_keep 条之外的所有 user/assistant 消息 + 已有 summary。
    mode="head"：只取最早的 n 条（兼容旧用法）。

    返回 None 表示没有内容需要摘要。
    """
    with _connect() as conn:
        old_summary = conn.execute(
            "SELECT summary FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        old_summary_text = old_summary["summary"] if old_summary and old_summary["summary"] else None

        if mode == "head":
            # 兼容旧用法：只取前 n 条
            rows = conn.execute(
                "SELECT role, content, created_at FROM messages "
                "WHERE session_id = ? AND role IN ('user','assistant') "
                "ORDER BY created_at ASC LIMIT ?",
                (session_id, SUMMARY_WINDOW),
            ).fetchall()
        else:
            # 新用法：取除最新 max_keep 条之外的全部
            rows = conn.execute(
                "SELECT id, role, content, created_at FROM messages "
                "WHERE session_id = ? AND role IN ('user','assistant') "
                "ORDER BY created_at DESC LIMIT -1 OFFSET ?",
                (session_id, MAX_KEEP),
            ).fetchall()
            # 重新按时间正序
            rows.reverse()

    if not rows and not old_summary_text:
        return None

    parts: list[str] = []
    if old_summary_text:
        parts.append(f"【历史摘要】\n{old_summary_text.strip()}\n")
    if rows:
        parts.append("【最近对话】")
        for r in rows:
            role = "用户" if r["role"] == "user" else "助手"
            content = (r["content"] or "").strip()
            if not content:
                continue
            # 单条截断，避免摘要输入超长
            if len(content) > 400:
                content = content[:400] + "..."
            parts.append(f"{role}：{content}")
    return "\n".join(parts)


def apply_summary(session_id: str, new_summary: str, delete_count: int) -> None:
    """应用新摘要：更新 sessions.summary + 删除已摘要的旧消息。"""
    now = time.time()
    with _connect() as conn:
        conn.execute(
            "UPDATE sessions SET summary = ?, updated_at = ? WHERE id = ?",
            (new_summary, now, session_id),
        )
        if delete_count > 0:
            ids = conn.execute(
                "SELECT id FROM messages WHERE session_id = ? AND role IN ('user','assistant') "
                "ORDER BY created_at ASC LIMIT ?",
                (session_id, delete_count),
            ).fetchall()
            if ids:
                id_list = [r["id"] for r in ids]
                placeholders = ",".join("?" * len(id_list))
                conn.execute(
                    f"DELETE FROM messages WHERE id IN ({placeholders})",
                    id_list,
                )


def maybe_summarize(session_id: str, summarize_fn) -> bool:
    """写后实时检测：消息数 > 30 轮则触发摘要。

    summarize_fn: callable(text) -> str，接收拼接文本返回新摘要。

    返回 True 表示触发了摘要。
    """
    n = count_messages(session_id)
    if n <= SUMMARY_THRESHOLD:
        return False
    text = build_summary_text(session_id, mode="head")  # 单阶段向后兼容：只摘要前 N 条
    if not text:
        return False
    try:
        new_summary = summarize_fn(text)
        if not new_summary or not new_summary.strip():
            return False
        apply_summary(session_id, new_summary.strip(), SUMMARY_WINDOW)
        return True
    except Exception as e:
        # 摘要失败不影响主流程
        print(f"[chat_store] summarize failed for {session_id}: {e}")
        return False


def maybe_summarize_two_stage(
    session_id: str,
    stage1_fn,
    stage2_fn,
) -> bool:
    """两阶段摘要：抽主题 → 合并旧摘要。

    - stage1_fn(text) -> str：阶段1，输入拼接好的对话，输出主题列表
    - stage2_fn(topics_text, old_summary) -> str：阶段2，输出最终摘要

    摘要时取「除最新 MAX_KEEP 条之外的所有对话」+ 旧摘要，
    保证不丢失任何主题。摘要后保留最近 MAX_KEEP 条原文 + 新摘要。
    """
    n = count_messages(session_id)
    if n <= SUMMARY_THRESHOLD:
        return False
    text = build_summary_text(session_id, mode="all")
    if not text:
        return False
    try:
        topics_text = stage1_fn(text)
        if not topics_text or not topics_text.strip():
            return False
        old_summary = get_session_summary(session_id) or ""
        final = stage2_fn(topics_text=topics_text.strip(), old_summary=old_summary)
        if not final or not final.strip():
            return False
        apply_summary(session_id, final.strip(), MAX_KEEP)
        return True
    except Exception as e:
        print(f"[chat_store] two-stage summarize failed for {session_id}: {e}")
        return False


# ============================================================
# Map 策略摘要：拆段 → 独立摘要 → 程序拼接
# ============================================================

CHUNK_TURNS = 4  # 每段 4 轮（8 条消息）


def build_chunked_texts(session_id: str, chunk_turns: int = CHUNK_TURNS) -> list[str]:
    """把除最新 MAX_KEEP 条之外的对话切成 N 段，每段 chunk_turns 轮。

    返回 N 个拼接好的文本，调用方对每段独立调 LLM 摘要。
    """
    chunk_msgs = chunk_turns * 2  # 每段消息数
    with _connect() as conn:
        # 取除最新 MAX_KEEP 之外的全部
        rows = conn.execute(
            "SELECT id, role, content, created_at FROM messages "
            "WHERE session_id = ? AND role IN ('user','assistant') "
            "ORDER BY created_at DESC LIMIT -1 OFFSET ?",
            (session_id, MAX_KEEP),
        ).fetchall()
        rows.reverse()

    if not rows:
        return []

    chunks: list[str] = []
    for i in range(0, len(rows), chunk_msgs):
        seg = rows[i : i + chunk_msgs]
        parts = [f"[第 {i // chunk_msgs + 1} 段]"]
        for r in seg:
            role = "用户" if r["role"] == "user" else "助手"
            content = (r["content"] or "").strip()
            if not content:
                continue
            if len(content) > 400:
                content = content[:400] + "..."
            parts.append(f"{role}：{content}")
        chunks.append("\n".join(parts))
    return chunks


def maybe_summarize_map(
    session_id: str,
    map_fn,
) -> bool:
    """Map 策略：拆段 → 每段独立 LLM 摘要 → 程序拼接。

    - map_fn(text) -> str：接收一段对话文本，输出该段小摘要

    适用：单阶段 LLM 在长输入下会丢主题，但拆成小段后不会丢。
    """
    n = count_messages(session_id)
    if n <= SUMMARY_THRESHOLD:
        return False
    chunks = build_chunked_texts(session_id, CHUNK_TURNS)
    if not chunks:
        return False
    try:
        partials: list[str] = []
        for i, ch in enumerate(chunks):
            s = map_fn(ch)
            if s and s.strip():
                partials.append(s.strip())
        if not partials:
            return False
        # 程序拼接 + 旧摘要（如果有）
        old_summary = get_session_summary(session_id) or ""
        if old_summary:
            final = f"{old_summary.strip()}\n\n" + "\n\n".join(partials)
        else:
            final = "\n\n".join(partials)
        apply_summary(session_id, final.strip(), MAX_KEEP)
        return True
    except Exception as e:
        print(f"[chat_store] map summarize failed for {session_id}: {e}")
        return False


# ============================================================
# Extract 策略：程序提取关键句 + 1 次 LLM 润色
# ============================================================

EXTRACT_USER_MAX = 80       # 单条 user 消息截断到 80 字
EXTRACT_ASSISTANT_MAX = 200 # 单条 assistant 答案截断到 200 字
EXTRACT_TOTAL_MAX = 4000    # 全部提取文本上限


def extract_key_lines(session_id: str) -> Optional[str]:
    """程序层提取关键句：每轮 Q + A 关键事实，拼接成候选摘要。

    不调 LLM。给后续 1 次 LLM 润色用，最大限度保留信息。
    """
    with _connect() as conn:
        rows = conn.execute(
            "SELECT role, content, created_at FROM messages "
            "WHERE session_id = ? AND role IN ('user','assistant') "
            "ORDER BY created_at DESC LIMIT -1 OFFSET ?",
            (session_id, MAX_KEEP),
        ).fetchall()
        rows.reverse()

    if not rows:
        return None

    parts: list[str] = []
    for r in rows:
        content = (r["content"] or "").strip()
        if not content:
            continue
        if r["role"] == "user":
            short = content[:EXTRACT_USER_MAX]
            parts.append(f"Q: {short}")
        else:
            short = content[:EXTRACT_ASSISTANT_MAX]
            parts.append(f"A: {short}")
    text = "\n".join(parts)
    if len(text) > EXTRACT_TOTAL_MAX:
        text = text[:EXTRACT_TOTAL_MAX] + "..."
    return text


def maybe_summarize_extract(
    session_id: str,
    polish_fn,
) -> bool:
    """Extract 策略：程序提取关键句 → 1 次 LLM 润色 → 应用摘要。

    - polish_fn(text) -> str：接收提取好的关键句，输出最终摘要
    """
    n = count_messages(session_id)
    if n <= SUMMARY_THRESHOLD:
        return False
    text = extract_key_lines(session_id)
    if not text:
        return False
    try:
        old_summary = get_session_summary(session_id) or ""
        if old_summary:
            full_text = f"【历史摘要】\n{old_summary}\n\n【本次新增】\n{text}"
        else:
            full_text = text
        final = polish_fn(full_text)
        if not final or not final.strip():
            return False
        apply_summary(session_id, final.strip(), MAX_KEEP)
        return True
    except Exception as e:
        print(f"[chat_store] extract summarize failed for {session_id}: {e}")
        return False


# ============================================================
# Compress 策略：把前 N 条原文压缩成 1 条 summary 消息插回 messages
# ============================================================

COMPRESS_THRESHOLD = 30    # 触发阈值：消息数 > 30
COMPRESS_BATCH = 10        # 每次压缩前 10 条原文
COMPRESS_KEEP_RECENT = 20  # 触发后保留的最近原文条数（不含 summary 消息）


def build_compress_text(session_id: str, n: int = COMPRESS_BATCH) -> Optional[str]:
    """合并所有现有 summary + 取除最近 keep 之外的最早 N 条原文，拼接成待压缩文本。

    注意：排除已存在的 summary 消息（role='summary'）的原文路径。
    """
    with _connect() as conn:
        # 1) 取所有 summary（按时间序）
        summaries = conn.execute(
            "SELECT content, created_at FROM messages "
            "WHERE session_id = ? AND role = 'summary' "
            "ORDER BY created_at ASC",
            (session_id,),
        ).fetchall()

        # 2) 取所有 user/assistant（按时间序）
        all_user_assist = conn.execute(
            "SELECT id, role, content, created_at FROM messages "
            "WHERE session_id = ? AND role IN ('user','assistant') "
            "ORDER BY created_at ASC",
            (session_id,),
        ).fetchall()

    if not all_user_assist:
        return None

    # 3) 排除最近 keep 条 → 旧原文
    if len(all_user_assist) > COMPRESS_KEEP_RECENT:
        old = all_user_assist[: len(all_user_assist) - COMPRESS_KEEP_RECENT]
    else:
        return None  # 还不到要压缩的程度

    # 4) 取前 N 条原文
    seg = old[:n]
    if not seg and not summaries:
        return None

    parts: list[str] = []
    if summaries:
        parts.append("【历史摘要（按时间序）】")
        for i, s in enumerate(summaries, 1):
            text = (s["content"] or "").strip()
            if text:
                parts.append(f"[{i}] {text}")
        parts.append("")  # 空行分隔
    if seg:
        parts.append(f"【本次新增对话（前 {n} 条）】")
        for r in seg:
            role = "用户" if r["role"] == "user" else "助手"
            content = (r["content"] or "").strip()
            if not content:
                continue
            if len(content) > 400:
                content = content[:400] + "..."
            parts.append(f"{role}：{content}")
    return "\n".join(parts)


def apply_compress(session_id: str, summary_text: str, n: int) -> None:
    """把前 N 条原文 + 所有现有 summary 替换成 1 条新 summary 消息（插在原位置）。

    - 插入 1 条新 role='summary' 消息（created_at = 第一条原文的 created_at）
    - 删除前 N 条 user/assistant 原文
    - 删除所有现有 role='summary' 消息
    """
    now = time.time()
    with _connect() as conn:
        # 取第一条要删的原文的 created_at（保留时间序）
        first = conn.execute(
            "SELECT created_at FROM messages "
            "WHERE session_id = ? AND role IN ('user','assistant') "
            "ORDER BY created_at ASC LIMIT 1",
            (session_id,),
        ).fetchone()
        first_ts = first["created_at"] if first else now

        # 先查要删的所有 ID（user/assistant 前 N 条 + 全部 summary）
        ua_ids = conn.execute(
            "SELECT id FROM messages "
            "WHERE session_id = ? AND role IN ('user','assistant') "
            "ORDER BY created_at ASC LIMIT ?",
            (session_id, n),
        ).fetchall()
        sum_ids = conn.execute(
            "SELECT id FROM messages "
            "WHERE session_id = ? AND role = 'summary'",
            (session_id,),
        ).fetchall()
        ids_to_delete = [r["id"] for r in ua_ids] + [r["id"] for r in sum_ids]

        # 插入 1 条新 summary 消息
        conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at) "
            "VALUES (?, 'summary', ?, ?)",
            (session_id, summary_text.strip(), first_ts),
        )

        # 删 user/assistant 前 N 条 + 所有旧 summary
        if ids_to_delete:
            placeholders = ",".join("?" * len(ids_to_delete))
            conn.execute(
                f"DELETE FROM messages WHERE id IN ({placeholders})",
                ids_to_delete,
            )


def count_summary_messages(session_id: str) -> int:
    """统计 session 内的 summary 消息数。"""
    with _connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM messages "
            "WHERE session_id = ? AND role = 'summary'",
            (session_id,),
        ).fetchone()["n"]


def maybe_compress(
    session_id: str,
    compress_fn,
) -> bool:
    """Compress 策略：消息数 > 30 时，压缩前 10 条原文 → 1 条 summary 消息。

    - compress_fn(text) -> str：接收拼接好的待压缩文本，输出 summary

    返回 True 表示触发了压缩。
    """
    # 触发条件：除 summary 之外的消息数 > COMPRESS_THRESHOLD
    with _connect() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM messages "
            "WHERE session_id = ? AND role IN ('user','assistant')",
            (session_id,),
        ).fetchone()["n"]

    if n <= COMPRESS_THRESHOLD:
        return False

    text = build_compress_text(session_id, COMPRESS_BATCH)
    if not text:
        return False

    try:
        summary_text = compress_fn(text)
        if not summary_text or not summary_text.strip():
            return False
        apply_compress(session_id, summary_text, COMPRESS_BATCH)
        return True
    except Exception as e:
        print(f"[chat_store] compress failed for {session_id}: {e}")
        return False


def delete_session(session_id: str) -> int:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        n_msgs = cur.rowcount
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return n_msgs


# ============================================================
# User Profiles
# ============================================================

def get_profile(user_id: str, key: str) -> Optional[dict]:
    with _connect() as conn:
        r = conn.execute(
            "SELECT value, updated_at FROM user_profiles WHERE user_id = ? AND key = ?",
            (user_id, key),
        ).fetchone()
    if not r:
        return None
    try:
        return json.loads(r["value"])
    except Exception:
        return None


def get_all_profiles(user_id: str) -> dict[str, dict]:
    """返回该 user 全部 profile，key → value"""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT key, value, updated_at FROM user_profiles WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    out = {}
    for r in rows:
        try:
            out[r["key"]] = json.loads(r["value"])
        except Exception:
            out[r["key"]] = r["value"]
    return out


def set_profile(user_id: str, key: str, value) -> None:
    now = time.time()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO user_profiles (user_id, key, value, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (user_id, key, json.dumps(value, ensure_ascii=False), now),
        )


def delete_profile(user_id: str, key: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM user_profiles WHERE user_id = ? AND key = ?", (user_id, key))


# ============================================================
# Feedbacks
# ============================================================

def add_feedback(
    session_id: Optional[str],
    message_idx: Optional[int],
    user_id: Optional[str],
    rating: int,
    comment: Optional[str] = None,
) -> int:
    now = time.time()
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO feedbacks (session_id, message_idx, user_id, rating, comment, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, message_idx, user_id, rating, comment, now),
        )
    return cur.lastrowid


def get_feedback(message_idx: int) -> Optional[dict]:
    with _connect() as conn:
        r = conn.execute(
            "SELECT id, session_id, message_idx, user_id, rating, comment, created_at "
            "FROM feedbacks WHERE message_idx = ? ORDER BY created_at DESC LIMIT 1",
            (message_idx,),
        ).fetchone()
    return dict(r) if r else None


def list_feedbacks(user_id: Optional[str] = None, limit: int = 200) -> list[dict]:
    with _connect() as conn:
        if user_id:
            rows = conn.execute(
                "SELECT id, session_id, message_idx, user_id, rating, comment, created_at "
                "FROM feedbacks WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, session_id, message_idx, user_id, rating, comment, created_at "
                "FROM feedbacks ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def feedback_stats(user_id: Optional[str] = None) -> dict:
    """统计：total / 👍 / 👎 / 👍 率"""
    with _connect() as conn:
        if user_id:
            row = conn.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN rating=1 THEN 1 ELSE 0 END) AS up, "
                "SUM(CASE WHEN rating=-1 THEN 1 ELSE 0 END) AS down "
                "FROM feedbacks WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN rating=1 THEN 1 ELSE 0 END) AS up, "
                "SUM(CASE WHEN rating=-1 THEN 1 ELSE 0 END) AS down "
                "FROM feedbacks"
            ).fetchone()
    total = row["total"] or 0
    up = row["up"] or 0
    down = row["down"] or 0
    return {
        "total": total,
        "up": up,
        "down": down,
        "up_rate": round(up / total, 3) if total else 0.0,
    }
