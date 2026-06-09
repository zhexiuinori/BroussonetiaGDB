import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react';
import { Modal, message as antdMessage } from 'antd';
import {
  SendOutlined, RobotOutlined, UserOutlined, BookOutlined,
  DatabaseOutlined, ReloadOutlined, DeleteOutlined,
  SearchOutlined, ExperimentOutlined, BranchesOutlined,
  MenuOutlined, PlusOutlined, BulbOutlined, BulbFilled,
  DownloadOutlined, FileTextOutlined, CodeOutlined,
  HistoryOutlined, SettingOutlined, ThunderboltOutlined,
  CloseOutlined, ClockCircleOutlined, ThunderboltFilled,
  CheckCircleFilled, InfoCircleFilled, FireOutlined,
  LikeOutlined, LikeFilled, DislikeOutlined, DislikeFilled,
} from '@ant-design/icons';
import { sendRAGQuery, getRAGStatus, postFeedback } from '../../services/ragService';
import './tokens.css';
import './RAGChat.css';

/* ============================================================
   常量
   ============================================================ */

const QUICK_QUESTIONS = [
  { label: '构树基因组', prompt: '构树的基因组大小是多少？有哪些特征？', icon: <BranchesOutlined /> },
  { label: 'BLAST指南', prompt: '如何使用BLAST进行序列比对？E-value怎么设置？', icon: <ExperimentOutlined /> },
  { label: 'SSR标记', prompt: '什么是SSR标记？如何搜索AT重复的SSR？', icon: <SearchOutlined /> },
  { label: '共线性分析', prompt: '构属三种植物之间的共线性关系如何？', icon: <DatabaseOutlined /> },
  { label: '基因组术语', prompt: 'CDS和基因有什么区别？什么是外显子和内含子？', icon: <BookOutlined /> },
  { label: '数据库使用', prompt: '如何使用这个基因组数据库？有哪些功能？', icon: <InfoCircleFilled /> },
];

const STORAGE_KEYS = {
  sessions: 'ragchat.sessions.v1',
  theme: 'ragchat.theme.v1',
  inputHistory: 'ragchat.inputHistory.v1',
  currentSession: 'ragchat.currentSession.v1',
};

const DEFAULT_PARAMS = {
  topK: 5,
  useHybrid: true,
  useRerank: false,
  temperature: 0.3,
  maxTokens: 2000,
  queryRewrite: true,
};

const WELCOME_MESSAGE = `您好！我是构属植物基因组数据库的 RAG 智能助手 🌿

我基于检索增强生成（RAG）技术，可以从知识库中检索相关资料来回答您的问题。

我可以帮您：
• 🧬 了解 BLAST 序列比对
• 🔍 查询 SSR 标记信息
• 🌳 了解构属植物物种
• 📖 查询基因组学术语
• 💡 获取数据库使用指南

请直接提问！`;

/* ============================================================
   工具函数
   ============================================================ */

const loadJSON = (key, fallback) => {
  try {
    const v = localStorage.getItem(key);
    return v ? JSON.parse(v) : fallback;
  } catch {
    return fallback;
  }
};

const saveJSON = (key, value) => {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
};

const fmtTime = (ts) => {
  const d = new Date(ts);
  const today = new Date();
  const isToday = d.toDateString() === today.toDateString();
  if (isToday) return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
  return d.toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' });
};

const fmtDateTime = (ts) => new Date(ts).toLocaleString('zh-CN', { hour: '2-digit', minute: '2-digit', month: '2-digit', day: '2-digit' });

const uid = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

const truncate = (s, n) => (s.length > n ? s.slice(0, n) + '…' : s);

const downloadFile = (filename, content, mime) => {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename; a.click();
  URL.revokeObjectURL(url);
};

/* ============================================================
   Markdown 简单渲染（带 [n] 引用上标）
   ============================================================ */
const renderMessage = (text) => {
  const lines = text.split('\n');
  return lines.map((line, i) => {
    if (line.startsWith('### ')) return <div key={i} className="rag-msg-h3">{line.slice(4)}</div>;
    if (line.startsWith('## '))  return <div key={i} className="rag-msg-h3">{line.slice(3)}</div>;
    if (line.startsWith('---'))  return <hr key={i} className="rag-msg-rule" />;
    if (line.trim() === '')      return <div key={i} style={{ height: 8 }} />;
    // 行内格式：**[n] 引用上标** / `code` / 普通
    const parts = [];
    let rest = line;
    let key = 0;
    const re = /\[(\d+)\]|\*\*(.+?)\*\*|`([^`]+)`/g;
    let m;
    let lastIdx = 0;
    while ((m = re.exec(line)) !== null) {
      if (m.index > lastIdx) parts.push(line.slice(lastIdx, m.index));
      if (m[1] !== undefined) parts.push(<span key={`c${i}-${key++}`} className="rag-citation">[{m[1]}]</span>);
      else if (m[2] !== undefined) parts.push(<strong key={`b${i}-${key++}`}>{m[2]}</strong>);
      else if (m[3] !== undefined) parts.push(<code key={`x${i}-${key++}`}>{m[3]}</code>);
      lastIdx = re.lastIndex;
    }
    if (lastIdx < line.length) parts.push(line.slice(lastIdx));
    return <div key={i} className="rag-msg-line">{parts}</div>;
  });
};

/* ============================================================
   打字机 hook
   ============================================================ */
const useTypewriter = (text, enabled, speed = 16) => {
  const [out, setOut] = useState('');
  useEffect(() => {
    if (!enabled || !text) { setOut(text || ''); return; }
    setOut('');
    let i = 0;
    const id = setInterval(() => {
      i += 2;
      if (i >= text.length) { setOut(text); clearInterval(id); }
      else setOut(text.slice(0, i));
    }, speed);
    return () => clearInterval(id);
    // eslint-disable-next-line
  }, [text, enabled]);
  return out;
};

/* ============================================================
   顶栏 status 状态
   ============================================================ */
const StatusDot = ({ state }) => (
  <span className={`rag-status-dot ${state}`} />
);

/* ============================================================
   主组件
   ============================================================ */
const RAGChat = () => {
  /* === state === */
  const [sessions, setSessions] = useState(() => loadJSON(STORAGE_KEYS.sessions, []));
  const [currentSessionId, setCurrentSessionId] = useState(() => loadJSON(STORAGE_KEYS.currentSession, null));
  const [theme, setTheme] = useState(() => loadJSON(STORAGE_KEYS.theme, 'light'));
  const [inputHistory, setInputHistory] = useState(() => loadJSON(STORAGE_KEYS.inputHistory, []));
  const [serviceStatus, setServiceStatus] = useState(null);
  const [statusState, setStatusState] = useState('checking');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [showParams, setShowParams] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const [params, setParams] = useState(DEFAULT_PARAMS);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [showInputHistory, setShowInputHistory] = useState(false);
  const [latency, setLatency] = useState(null);
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  /* === 当前会话 === */
  const currentSession = useMemo(
    () => sessions.find(s => s.id === currentSessionId),
    [sessions, currentSessionId]
  );
  const messages = currentSession?.messages || [{
    id: '0',
    role: 'assistant',
    content: WELCOME_MESSAGE,
    timestamp: Date.now(),
  }];

  /* === 持久化 === */
  useEffect(() => { saveJSON(STORAGE_KEYS.sessions, sessions); }, [sessions]);
  useEffect(() => { saveJSON(STORAGE_KEYS.currentSession, currentSessionId); }, [currentSessionId]);
  useEffect(() => { saveJSON(STORAGE_KEYS.inputHistory, inputHistory); }, [inputHistory]);
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    saveJSON(STORAGE_KEYS.theme, theme);
  }, [theme]);

  /* === 检查服务状态 === */
  const checkStatus = useCallback(async () => {
    setStatusState('checking');
    const r = await getRAGStatus();
    if (r.success) {
      setServiceStatus(r.data);
      setStatusState('online');
    } else {
      setServiceStatus(null);
      setStatusState('offline');
    }
  }, []);

  useEffect(() => { checkStatus(); }, [checkStatus]);

  /* === 滚动到底部 === */
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length]);

  /* === 初始化第一个会话 === */
  useEffect(() => {
    if (sessions.length === 0) {
      const id = uid();
      setSessions([{ id, title: '新会话', messages: [], createdAt: Date.now(), updatedAt: Date.now() }]);
      setCurrentSessionId(id);
    } else if (!currentSessionId || !sessions.find(s => s.id === currentSessionId)) {
      setCurrentSessionId(sessions[0].id);
    }
  }, []); // eslint-disable-line

  /* === 快捷键 === */
  useEffect(() => {
    const onKey = (e) => {
      // Ctrl+Enter 发送
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        e.preventDefault();
        if (!isLoading) handleSend();
      }
      // Ctrl+K 切换侧边栏
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        setSidebarOpen(o => !o);
      }
      // Ctrl+T 切换主题
      if ((e.ctrlKey || e.metaKey) && e.key === 't') {
        e.preventDefault();
        setTheme(t => t === 'light' ? 'dark' : 'light');
      }
      // ↑ 上一条历史输入（仅 input 不在 IME 时）
      if (e.key === 'ArrowUp' && document.activeElement === inputRef.current && inputHistory.length > 0) {
        e.preventDefault();
        setInputValue(inputHistory[0]);
      }
      // Esc 关闭面板
      if (e.key === 'Escape') {
        setShowExport(false);
        setShowParams(false);
        setShowInputHistory(false);
        setSidebarOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isLoading, inputHistory]); // eslint-disable-line

  /* === 新建会话 === */
  const newSession = useCallback(() => {
    const id = uid();
    const s = { id, title: '新会话', messages: [], createdAt: Date.now(), updatedAt: Date.now() };
    setSessions(prev => [s, ...prev]);
    setCurrentSessionId(id);
    setSidebarOpen(false);
  }, []);

  /* === 切换会话 === */
  const switchSession = useCallback((id) => {
    setCurrentSessionId(id);
    setSidebarOpen(false);
  }, []);

  /* === 删除会话 === */
  const deleteSession = useCallback((id, e) => {
    e.stopPropagation();
    setSessions(prev => prev.filter(s => s.id !== id));
    if (id === currentSessionId) {
      const remaining = sessions.filter(s => s.id !== id);
      setCurrentSessionId(remaining[0]?.id || null);
    }
  }, [sessions, currentSessionId]);

  /* === 更新当前会话消息 === */
  const updateCurrentMessages = useCallback((updater) => {
    setSessions(prev => prev.map(s => {
      if (s.id !== currentSessionId) return s;
      const next = typeof updater === 'function' ? updater(s.messages) : updater;
      return { ...s, messages: next, updatedAt: Date.now() };
    }));
  }, [currentSessionId]);

  /* === 发送消息 === */
  const handleSend = useCallback(async (overrideText) => {
    const text = (overrideText ?? inputValue).trim();
    if (!text || isLoading) return;

    const userMsg = { id: uid(), role: 'user', content: text, timestamp: Date.now() };
    updateCurrentMessages(prev => [...prev, userMsg]);
    setInputValue('');
    setInputHistory(prev => [text, ...prev.filter(t => t !== text)].slice(0, 20));
    setIsLoading(true);
    setLatency(null);

    // 首次发送时改会话标题
    if (currentSession && (currentSession.title === '新会话' || !currentSession.title)) {
      setSessions(prev => prev.map(s => s.id === currentSessionId ? { ...s, title: truncate(text, 30) } : s));
    }

    const t0 = Date.now();
    try {
      const history = messages.slice(-10).filter(m => m.role === 'user' || m.role === 'assistant').map(m => ({
        role: m.role, content: m.content,
      }));
      const r = await sendRAGQuery(text, history, {
        top_k: params.topK,
        use_hybrid: params.useHybrid,
        use_rerank: params.useRerank,
        query_rewrite: params.queryRewrite,
        temperature: params.temperature,
        max_tokens: params.maxTokens,
      });
      const elapsed = Date.now() - t0;
      setLatency(elapsed);
      if (r.success) {
        const d = r.data;
        const assistantMsg = {
          id: uid(),
          role: 'assistant',
          content: d.answer,
          sources: d.sources || [],
          retrievedCount: d.retrieved_count || 0,
          promptType: d.prompt_type,
          retrievalMode: d.retrieval_mode,
          qualityScores: d.quality_scores,
          timestamp: Date.now(),
          latency: elapsed,
        };
        updateCurrentMessages(prev => [...prev, assistantMsg]);
      } else {
        throw new Error(r.error);
      }
    } catch (e) {
      updateCurrentMessages(prev => [...prev, {
        id: uid(), role: 'assistant', content: `抱歉，处理您的问题时遇到了错误：${e.message}`,
        isError: true, timestamp: Date.now(),
      }]);
    } finally {
      setIsLoading(false);
    }
  }, [inputValue, isLoading, messages, params, currentSession, currentSessionId, updateCurrentMessages]);

  /* === 清空当前会话 === */
  const clearCurrent = useCallback(() => {
    if (!currentSessionId) return;
    setSessions(prev => prev.map(s => s.id === currentSessionId ? { ...s, messages: [], updatedAt: Date.now() } : s));
  }, [currentSessionId]);

  /* === 导出对话 === */
  const exportAs = useCallback((fmt) => {
    if (!currentSession) return;
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    const filename = `ragchat-${stamp}.${fmt}`;
    if (fmt === 'md') {
      const md = messages.map(m => {
        const head = m.role === 'user' ? '## 👤 用户' : '## 🤖 助手';
        let body = `${m.content}\n`;
        if (m.sources?.length) body += `\n**参考来源**：${m.sources.join(', ')}\n`;
        if (m.promptType) body += `\n*Prompt: ${m.promptType} | 检索: ${m.retrievalMode} | 耗时: ${m.latency}ms*\n`;
        return `${head}\n\n${body}`;
      }).join('\n---\n\n');
      const title = `# RAG 智能助手 - 对话记录\n\n*会话：${currentSession.title}*\n*导出时间：${new Date().toLocaleString('zh-CN')}*\n\n---\n\n`;
      downloadFile(filename, title + md, 'text/markdown;charset=utf-8');
    } else if (fmt === 'json') {
      const data = { session: currentSession.title, exportedAt: new Date().toISOString(), messages };
      downloadFile(filename, JSON.stringify(data, null, 2), 'application/json;charset=utf-8');
    } else if (fmt === 'txt') {
      const txt = messages.map(m => `[${fmtDateTime(m.timestamp)}] ${m.role === 'user' ? '用户' : '助手'}：\n${m.content}\n`).join('\n==========\n\n');
      downloadFile(filename, txt, 'text/plain;charset=utf-8');
    }
    setShowExport(false);
  }, [currentSession, messages]);

  /* === 切换主题 === */
  const toggleTheme = useCallback(() => {
    setTheme(t => t === 'light' ? 'dark' : 'light');
  }, []);

  /* === 渲染一条消息（最后一条启用打字机） === */
  const renderMsg = (msg, idx) => (
    <MessageBubble
      key={msg.id}
      msg={msg}
      isLast={idx === messages.length - 1}
      sessionId={currentSessionId}
    />
  );

  return (
    <div className="rag-app-shell">
      {/* 移动端 sidebar 按钮 */}
      <button
        className="rag-sidebar-toggle"
        onClick={() => setSidebarOpen(true)}
        aria-label="打开侧边栏"
      >
        <MenuOutlined />
      </button>

      {/* 移动端 backdrop */}
      <div
        className={`rag-sidebar-backdrop ${sidebarOpen ? 'show' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />

      {/* === 侧边栏 === */}
      <aside className={`rag-sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="rag-sidebar-header">
          <h2 className="rag-sidebar-title">
            <BranchesOutlined style={{ color: 'var(--color-accent)' }} />
            构属基因组
          </h2>
          <button className="rag-new-chat-btn" onClick={newSession}>
            <PlusOutlined /> 新建会话
          </button>
        </div>
        <div className="rag-session-list rag-stagger">
          {sessions.length === 0 ? (
            <div style={{ padding: 'var(--space-4)', textAlign: 'center', color: 'var(--color-text-tertiary)', fontSize: 'var(--text-sm)' }}>
              暂无会话
            </div>
          ) : sessions.map(s => (
            <div
              key={s.id}
              className={`rag-session-item ${s.id === currentSessionId ? 'active' : ''}`}
              onClick={() => switchSession(s.id)}
            >
              <div className="rag-session-content">
                <div className="rag-session-title">{s.title || '新会话'}</div>
                <div className="rag-session-meta">
                  <ClockCircleOutlined style={{ fontSize: 10 }} />
                  {fmtTime(s.updatedAt)} · {s.messages.length} 条
                </div>
              </div>
              <button
                className="rag-session-delete"
                onClick={(e) => deleteSession(s.id, e)}
                aria-label="删除会话"
              >
                <CloseOutlined />
              </button>
            </div>
          ))}
        </div>
        <div className="rag-sidebar-footer">
          <span>v1.0 · 构属 RAG</span>
          <button className="rag-theme-toggle" onClick={toggleTheme}>
            {theme === 'light' ? <><BulbOutlined /> 暗</> : <><BulbFilled /> 亮</>}
          </button>
        </div>
      </aside>

      {/* === 主区 === */}
      <main className="rag-main">
        {/* 顶部状态栏 */}
        <div className="rag-topbar">
          <div className="rag-topbar-left">
            <div className="rag-topbar-status">
              <StatusDot state={statusState} />
              <span>{statusState === 'online' ? '已连接' : statusState === 'offline' ? '离线' : '检查中…'}</span>
            </div>
            {serviceStatus && (
              <>
                <div className="rag-topbar-divider" />
                <div className="rag-topbar-info">
                  <DatabaseOutlined /> 知识库 {serviceStatus.knowledge_count} 条
                </div>
                <div className="rag-topbar-divider" />
                <div className="rag-topbar-info">
                  <ExperimentOutlined /> {serviceStatus.embedding_model?.split('/').pop() || 'embedding'}
                </div>
                {latency !== null && (
                  <>
                    <div className="rag-topbar-divider" />
                    <div className="rag-topbar-info">
                      <ThunderboltOutlined /> {latency}ms
                    </div>
                  </>
                )}
              </>
            )}
          </div>
          <div className="rag-topbar-right">
            <button className="rag-icon-btn rag-tooltip" data-tooltip="刷新状态" onClick={checkStatus}>
              <ReloadOutlined />
            </button>
            <button className="rag-icon-btn rag-tooltip" data-tooltip="检索/生成参数" onClick={() => setShowParams(p => !p)}>
              <SettingOutlined />
            </button>
            <div className="rag-export-menu">
              <button className="rag-icon-btn rag-tooltip" data-tooltip="导出对话" onClick={() => setShowExport(e => !e)}>
                <DownloadOutlined />
              </button>
              {showExport && (
                <>
                  <div style={{ position: 'fixed', inset: 0, zIndex: 99 }} onClick={() => setShowExport(false)} />
                  <div className="rag-export-dropdown">
                    <button className="rag-export-item" onClick={() => exportAs('md')}>
                      <FileTextOutlined /> Markdown (.md)
                    </button>
                    <button className="rag-export-item" onClick={() => exportAs('txt')}>
                      <FileTextOutlined /> 纯文本 (.txt)
                    </button>
                    <button className="rag-export-item" onClick={() => exportAs('json')}>
                      <CodeOutlined /> JSON (.json)
                    </button>
                  </div>
                </>
              )}
            </div>
            <button className="rag-icon-btn danger rag-tooltip" data-tooltip="清空当前会话" onClick={clearCurrent}>
              <DeleteOutlined />
            </button>
          </div>
        </div>

        {/* 标题区：开始对话后自动收起 */}
        {messages.length <= 1 && (
          <div className="rag-header">
            <h1>构属植物基因组 · 智能问答</h1>
            <p className="rag-header-subtitle">
              基于 2100+ 知识库条目 · 检索增强生成 · 引用可追溯
            </p>
            <div className="rag-header-rule" />
          </div>
        )}

        {/* 消息区 */}
        <div className="rag-messages">
          <div className="rag-messages-inner">
            {messages.map(renderMsg)}
            {isLoading && <TypingIndicator />}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* 输入区 */}
        <div className="rag-input-area">
          <div className="rag-input-inner">
            {showParams && (
              <ParamsPanel
                params={params}
                setParams={setParams}
                onClose={() => setShowParams(false)}
              />
            )}
            {inputHistory.length > 0 && showInputHistory && inputValue === '' && (
              <InputHistory
                history={inputHistory}
                onPick={(v) => { setInputValue(v); setShowInputHistory(false); inputRef.current?.focus(); }}
              />
            )}
            <div className="rag-quick-questions rag-stagger">
              {QUICK_QUESTIONS.map((q, i) => (
                <button
                  key={i}
                  className="rag-quick-tag"
                  onClick={() => handleSend(q.prompt)}
                  disabled={isLoading}
                >
                  {q.icon} {q.label}
                </button>
              ))}
            </div>
            <div className="rag-input-row">
              <textarea
                ref={inputRef}
                className="rag-input"
                value={inputValue}
                onChange={(e) => { setInputValue(e.target.value); setShowInputHistory(true); }}
                onFocus={() => setShowInputHistory(true)}
                onBlur={() => setTimeout(() => setShowInputHistory(false), 150)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder="输入您的问题，例如：构树的基因组大小是多少？"
                rows={1}
                disabled={isLoading}
              />
              <button
                className="rag-send-btn"
                onClick={() => handleSend()}
                disabled={isLoading || !inputValue.trim()}
              >
                {isLoading ? <ThunderboltFilled spin /> : <><SendOutlined /> 发送</>}
              </button>
            </div>
            <div className="rag-input-hint">
              <span>
                <span className="rag-kbd">Enter</span> 发送 ·
                <span className="rag-kbd">Shift</span>+<span className="rag-kbd">Enter</span> 换行 ·
                <span className="rag-kbd">↑</span> 历史 ·
                <span className="rag-kbd">Ctrl</span>+<span className="rag-kbd">Enter</span> 强制发送
              </span>
              <span>
                <span className="rag-kbd">Ctrl</span>+<span className="rag-kbd">K</span> 侧栏 ·
                <span className="rag-kbd">Ctrl</span>+<span className="rag-kbd">T</span> 主题 ·
                <span className="rag-kbd">Esc</span> 关闭面板
              </span>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
};

/* ============================================================
   子组件：消息气泡（带打字机）
   ============================================================ */
const MessageBubble = ({ msg, isLast, sessionId }) => {
  const isUser = msg.role === 'user';
  const isAssistant = msg.role === 'assistant';
  // 最后一条 assistant 消息启用打字机
  const useType = isLast && isAssistant && !msg.isError;
  const displayText = useTypewriter(msg.content, useType);
  const showCursor = useType && displayText.length < msg.content.length;

  return (
    <div className={`rag-message ${msg.role} ${msg.isError ? 'error' : ''}`}>
      <div className={`rag-avatar ${msg.role}`}>
        {isUser ? <UserOutlined /> : <RobotOutlined />}
      </div>
      <div className="rag-msg-body">
        <div className="rag-msg-meta">
          <span className="rag-msg-author">{isUser ? '你' : 'RAG 助手'}</span>
          <span className="rag-msg-time">{fmtTime(msg.timestamp)}</span>
        </div>
        <div className="rag-msg-content">
          {renderMessage(displayText || msg.content)}
          {showCursor && <span className="rag-msg-cursor" />}
        </div>
        {isAssistant && !msg.isError && (msg.sources?.length > 0 || msg.promptType) && (
          <div className="rag-msg-footer">
            {msg.promptType && (
              <span className="rag-badge prompt-type">
                <FireOutlined /> {msg.promptType}
              </span>
            )}
            {msg.retrievalMode && (
              <span className="rag-badge latency">
                <DatabaseOutlined /> {msg.retrievalMode}
              </span>
            )}
            {msg.latency && (
              <span className="rag-badge latency">
                <ThunderboltOutlined /> {msg.latency}ms
              </span>
            )}
            {msg.retrievedCount > 0 && (
              <span className="rag-badge token">
                <FileTextOutlined /> 检索 {msg.retrievedCount} 条
              </span>
            )}
            {msg.sources?.map((s, i) => (
              <span key={i} className="rag-source-tag">
                <FileTextOutlined /> {s}
              </span>
            ))}
            <FeedbackButtons msg={msg} sessionId={sessionId} />
          </div>
        )}
      </div>
    </div>
  );
};

/* ============================================================
   子组件：反馈按钮（👍/👎）
   ============================================================ */
const FeedbackButtons = ({ msg, sessionId }) => {
  const [rated, setRated] = useState(null);     // null | 1 | -1
  const [modalOpen, setModalOpen] = useState(false);
  const [comment, setComment] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleUp = async () => {
    if (rated) return;  // 已点过
    setRated(1);
    const res = await postFeedback({
      sessionId,
      messageId: msg.id,
      rating: 1,
    });
    if (res.success) {
      antdMessage.success('感谢你的反馈！');
    } else {
      setRated(null);
      antdMessage.error(res.error || '提交失败');
    }
  };

  const handleDown = () => {
    if (rated) return;
    setModalOpen(true);
  };

  const submitDown = async () => {
    if (!comment.trim()) {
      antdMessage.warning('请说明哪里不对');
      return;
    }
    setSubmitting(true);
    const res = await postFeedback({
      sessionId,
      messageId: msg.id,
      rating: -1,
      comment: comment.trim(),
    });
    setSubmitting(false);
    if (res.success) {
      setRated(-1);
      setModalOpen(false);
      setComment('');
      antdMessage.success('已收到，将用于质量调优');
    } else {
      antdMessage.error(res.error || '提交失败');
    }
  };

  return (
    <>
      <div className="rag-feedback-btns">
        <button
          className={`rag-fb-btn up ${rated === 1 ? 'active' : ''}`}
          onClick={handleUp}
          disabled={rated !== null}
          title="这个回答有帮助"
        >
          {rated === 1 ? <LikeFilled /> : <LikeOutlined />}
        </button>
        <button
          className={`rag-fb-btn down ${rated === -1 ? 'active' : ''}`}
          onClick={handleDown}
          disabled={rated !== null}
          title="这个回答有问题"
        >
          {rated === -1 ? <DislikeFilled /> : <DislikeOutlined />}
        </button>
      </div>
      <Modal
        title="反馈：哪里不对？"
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={submitDown}
        confirmLoading={submitting}
        okText="提交"
        cancelText="取消"
      >
        <p style={{ color: 'var(--rag-text-secondary)', fontSize: 13, margin: '0 0 8px' }}>
          你的反馈将用于调优系统。请简述问题（如答错/答偏/太啰嗦/没找到）。
        </p>
        <textarea
          className="rag-fb-textarea"
          rows={4}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          placeholder="例如：BLASTX 回答错了，应该用核酸库比对"
          autoFocus
        />
      </Modal>
    </>
  );
};

/* ============================================================
   子组件：打字指示器
   ============================================================ */
const TypingIndicator = () => (
  <div className="rag-message assistant">
    <div className="rag-avatar assistant"><RobotOutlined /></div>
    <div className="rag-msg-body">
      <div className="rag-msg-content">
        <div className="rag-typing">
          <span className="rag-typing-dot" />
          <span className="rag-typing-dot" />
          <span className="rag-typing-dot" />
          <span className="rag-typing-text">正从知识库检索相关信息…</span>
        </div>
      </div>
    </div>
  </div>
);

/* ============================================================
   子组件：参数面板
   ============================================================ */
const ParamsPanel = ({ params, setParams, onClose }) => {
  const update = (k, v) => setParams(p => ({ ...p, [k]: v }));
  return (
    <div className="rag-params-panel">
      <div className="rag-param-item">
        <div className="rag-param-label">
          <span>Top-K 文档数</span>
          <span className="rag-param-value">{params.topK}</span>
        </div>
        <input
          type="range" min="1" max="20" value={params.topK}
          onChange={(e) => update('topK', +e.target.value)}
          className="rag-param-slider"
        />
      </div>
      <div className="rag-param-item">
        <div className="rag-param-label">
          <span>Temperature</span>
          <span className="rag-param-value">{params.temperature.toFixed(1)}</span>
        </div>
        <input
          type="range" min="0" max="1" step="0.1" value={params.temperature}
          onChange={(e) => update('temperature', +e.target.value)}
          className="rag-param-slider"
        />
      </div>
      <div className="rag-param-item">
        <div className="rag-param-label">
          <span>Max Tokens</span>
          <span className="rag-param-value">{params.maxTokens}</span>
        </div>
        <input
          type="range" min="500" max="4000" step="100" value={params.maxTokens}
          onChange={(e) => update('maxTokens', +e.target.value)}
          className="rag-param-slider"
        />
      </div>
      <div className="rag-param-item">
        <div className="rag-param-switch">
          <span>Hybrid 检索</span>
          <div
            className={`rag-toggle-switch ${params.useHybrid ? 'on' : ''}`}
            onClick={() => update('useHybrid', !params.useHybrid)}
          />
        </div>
      </div>
      <div className="rag-param-item">
        <div className="rag-param-switch">
          <span>Rerank 重排</span>
          <div
            className={`rag-toggle-switch ${params.useRerank ? 'on' : ''}`}
            onClick={() => update('useRerank', !params.useRerank)}
          />
        </div>
      </div>
      <div className="rag-param-item">
        <div className="rag-param-switch">
          <span>Query 改写</span>
          <div
            className={`rag-toggle-switch ${params.queryRewrite ? 'on' : ''}`}
            onClick={() => update('queryRewrite', !params.queryRewrite)}
          />
        </div>
      </div>
      <div className="rag-param-item" style={{ alignItems: 'flex-end' }}>
        <button className="rag-icon-btn" onClick={onClose}>
          <CheckCircleFilled /> 完成
        </button>
      </div>
    </div>
  );
};

/* ============================================================
   子组件：输入历史下拉
   ============================================================ */
const InputHistory = ({ history, onPick }) => (
  <div className="rag-export-dropdown" style={{ position: 'static', width: '100%', marginBottom: 8, animation: 'rag-fade-up 200ms' }}>
    <div style={{ padding: 'var(--space-2) var(--space-4)', fontSize: 11, color: 'var(--color-text-tertiary)', textTransform: 'uppercase', letterSpacing: 0.05 }}>
      <HistoryOutlined /> 最近提问
    </div>
    {history.slice(0, 6).map((h, i) => (
      <button key={i} className="rag-export-item" onClick={() => onPick(h)}>
        <SearchOutlined style={{ color: 'var(--color-text-tertiary)' }} />
        <span style={{ flex: 1, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{h}</span>
      </button>
    ))}
  </div>
);

export default RAGChat;
