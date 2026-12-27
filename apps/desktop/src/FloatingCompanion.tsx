import React, { useEffect, useRef, useState } from "react";
import { VoiceControls, useSpeechReply } from "./VoiceControls";
import { invoke } from "@tauri-apps/api/core";
import "./floating.css";

type Session = { id: string; title: string; ends_at: string };
type FocusStatus = { session: Session | null; completed_count: number };
type SupervisionStatus = { enabled: boolean; message: string; reminder: boolean };
type Message = { role: "user" | "assistant"; content: string };
type Plan = { date: string; tasks: { title: string; duration_minutes: number; start: string | null; end: string | null }[] };
const api = "http://127.0.0.1:19001";

export function FloatingCompanion() {
  const [focus, setFocus] = useState<FocusStatus | null>(null);
  const lastFocus = useRef<FocusStatus | null>(null);
  const [now, setNow] = useState(Date.now());
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [monitor, setMonitor] = useState<SupervisionStatus | null>(null);
  const [consent, setConsent] = useState(false);
  const [monitorBusy, setMonitorBusy] = useState(false);
  const lease = useRef<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [draft, setDraft] = useState<{ id: string; plan: Plan } | null>(null);
  const [saved, setSaved] = useState<{ id: string; plan: Plan } | null>(null);
  const [panel, setPanel] = useState<"chat" | "monitor" | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [justCompleted, setJustCompleted] = useState(false);
  const speech = useSpeechReply();

  async function refresh() {
    try {
      const response = await fetch(`${api}/api/dev/focus`);
      if (!response.ok) throw new Error();
      const next: FocusStatus = await response.json();
      const previous = lastFocus.current;
      lastFocus.current = next;
      setFocus(next);
      if (previous?.session && !next.session && next.completed_count > previous.completed_count) {
        setJustCompleted(true);
        void openPanel("chat");
      }
    } catch { setError("无法连接本机服务"); }
    if (document.visibilityState === "visible") {
      try {
        const response = await fetch(`${api}/api/dev/supervision`);
        if (response.ok) {
          const current: SupervisionStatus = await response.json();
          setMonitor(current);
          if (!current.enabled) lease.current = null;
          if (current.enabled && lease.current) {
            const heartbeat = await fetch(`${api}/api/dev/supervision/heartbeat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ lease: lease.current }) });
            if (!heartbeat.ok) { lease.current = null; setMonitor({ enabled: false, message: "监督连接已失效", reminder: false }); }
          }
        }
      } catch { /* Leave the last known state visible. */ }
    }
  }

  async function toggleMonitor() {
    if (monitorBusy) return;
    const enable = !monitor?.enabled;
    if (enable && !consent) return;
    setMonitorBusy(true); setError("");
    try {
      const response = await fetch(`${api}/api/dev/supervision/${enable ? "start" : "stop"}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: enable ? JSON.stringify({ consent: true }) : undefined,
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => null);
        throw new Error(detail?.detail || "操作未成功");
      }
      const state = await response.json();
      lease.current = enable && typeof state.lease === "string" ? state.lease : null;
      setMonitor(state);
    } catch (err) { setError(err instanceof Error ? err.message : "操作未成功"); }
    finally { setMonitorBusy(false); }
  }

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const text = input.trim();
    if (!text || chatBusy) return;
    if (messages.length >= 28) { setError("对话较长，请到主窗口开始新对话。"); return; }
    const next: Message[] = [...messages, { role: "user", content: text }];
    const date = new Date();
    const pad = (n: number) => String(n).padStart(2, "0");
    const localNow = `${date.getFullYear()}-${pad(date.getMonth()+1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`;
    setChatBusy(true); setError("");
    try {
      const response = await fetch(`${api}/api/dev/conversation`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ messages: next, local_now: localNow, use_memory: false }) });
      if (!response.ok) throw new Error();
      const result = await response.json();
      const context = result.plan ? `${result.reply}\n\n刚才给出的计划草案：${JSON.stringify(result.plan)}` : result.reply;
      setMessages([...next, { role: "assistant", content: context }]); setInput("");
      setDraft(result.plan ? { id: crypto.randomUUID(), plan: result.plan } : null);
      setSaved(null); void speech.speak(result.reply);
    } catch { setError("没有收到回复，文字还在输入框中。"); }
    finally { setChatBusy(false); }
  }

  async function confirmPlan() {
    if (!draft || chatBusy) return;
    setChatBusy(true); setError("");
    try {
      const response = await fetch(`${api}/api/dev/chat-plans`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...draft, save_routine: false }) });
      if (!response.ok) throw new Error();
      setSaved(draft); setDraft(null);
    } catch { setError("保存计划失败，请检查时间和本地服务。"); }
    finally { setChatBusy(false); }
  }

  async function startTask(index: number) {
    if (!saved || chatBusy || focus?.session) return;
    setChatBusy(true); setError("");
    try {
      const response = await fetch(`${api}/api/dev/focus`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: crypto.randomUUID(), plan_id: saved.id, task_index: index }) });
      if (!response.ok) throw new Error();
      const next: FocusStatus = await response.json();
      lastFocus.current = next;
      setFocus(next); setNow(Date.now());
    } catch { setError("无法开始专注，请检查任务状态。"); }
    finally { setChatBusy(false); }
  }
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => { setNow(Date.now()); void refresh(); }, 3000);
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => {
    function onVisibilityChange() {
      if (document.visibilityState === "hidden" && monitor?.enabled) {
        void fetch(`${api}/api/dev/supervision/stop`, { method: "POST", keepalive: true });
      }
    }
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [monitor?.enabled]);

  async function action(operation: "complete" | "extend") {
    if (!focus?.session || busy) return;
    setBusy(true); setError("");
    try {
      const response = await fetch(`${api}/api/dev/focus/${focus.session.id}/${operation}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: operation === "extend" ? JSON.stringify({ minutes: 5 }) : undefined,
      });
      if (!response.ok) throw new Error();
      const next: FocusStatus = await response.json();
      lastFocus.current = next;
      setFocus(next); setNow(Date.now());
      if (operation === "complete") {
        setJustCompleted(true);
        await openPanel("chat");
      }
    } catch { setError("操作未成功，请重试"); await refresh(); }
    finally { setBusy(false); }
  }

  function dragPet(event: React.MouseEvent) {
    if (event.button === 0 && "__TAURI_INTERNALS__" in window) void invoke("drag_companion").catch(() => setError("无法拖动，请重试。"));
  }
  async function hidePet() {
    if (monitor?.enabled) {
      try { await fetch(`${api}/api/dev/supervision/stop`, { method: "POST", keepalive: true }); } catch { /* watchdog stops supervision if disconnected */ }
    }
    if ("__TAURI_INTERNALS__" in window) await invoke("hide_companion").catch(() => setError("无法隐藏，请重试。"));
  }

  async function resizePet(next: boolean) {
    if ("__TAURI_INTERNALS__" in window) {
      try { await invoke("resize_companion", { expanded: next }); }
      catch { setError("无法调整大小，请重试。"); return false; }
    }
    if (!next) { setPanel(null); setJustCompleted(false); }
    setExpanded(next);
    return true;
  }

  async function openPanel(next: "chat" | "monitor") {
    if (await resizePet(true)) setPanel(next);
  }

  const seconds = focus?.session ? Math.max(0, Math.ceil((new Date(focus.session.ends_at).getTime() - now) / 1000)) : 0;
  const clock = `${String(Math.floor(seconds / 3600)).padStart(2, "0")}:${String(Math.floor(seconds % 3600 / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
  return <main className="floating-shell">
    <div className={`pet-canvas ${expanded ? "is-expanded" : "is-compact"}`}>
      <div className="pet-visual">
      <img className="pet-art" src="/study-bear.png" alt="" draggable={false} />
      <div className="pet-drag" onMouseDown={dragPet} title="拖动小伙伴" aria-label="拖动小伙伴" />
      <button type="button" className="pet-hide" onClick={hidePet} aria-label="隐藏桌面小伙伴" title="隐藏，可在主窗口重新打开">×</button>
      <section className="pet-board" aria-label="学习小伙伴黑板">
        {!panel && <div className="pet-compact-board">
          {focus?.session ? <><span className="pet-compact-task" title={focus.session.title} data-length={focus.session.title.length > 12 ? "long" : focus.session.title.length > 7 ? "medium" : "short"}>{focus.session.title}</span><strong aria-label={`剩余时间 ${clock}`}>{clock}</strong></> : <div className="pet-inline-voice"><VoiceControls compact iconOnly disabled={chatBusy} onText={text => { setInput(previous => (previous ? `${previous}\n${text}` : text).slice(0, 4000)); setJustCompleted(true); void openPanel("chat"); }} /></div>}
          {(error || monitor?.enabled || monitor?.message.includes("已停止")) && <small role="status">{error || (monitor?.reminder ? monitor.message : monitor?.enabled ? "监督中" : "监督已停止")}</small>}
        </div>}
        {panel === "chat" && <div className="pet-panel floating-chat"><div className="pet-panel-heading"><strong>{justCompleted ? "完成啦，接下来呢？" : "和我聊聊"}</strong><button type="button" onClick={() => resizePet(false)}>返回</button></div>
      <form className="floating-chat-compose" onSubmit={send}>
        <VoiceControls compact disabled={chatBusy} onText={text => setInput(previous => (previous ? `${previous}\n${text}` : text).slice(0, 4000))} />
        <p className="voice-privacy">录音发送至 AGICTO，可能产生费用。</p>
        <label htmlFor="floating-message">确认或输入文字</label>
        <div className="floating-input-row"><textarea id="floating-message" value={input} maxLength={4000} onChange={event => setInput(event.target.value)} rows={2} disabled={chatBusy} placeholder="识别结果会显示在这里" /><button disabled={chatBusy || !input.trim()}>发送</button></div>
      </form>
      {messages.map((message, i) => <p className="floating-message" key={i}><strong>{message.role === "user" ? "你：" : "搭子："}</strong>{message.content.split("\n\n刚才给出的计划草案：")[0]}</p>)}
      {chatBusy && <p role="status">正在处理…</p>}
      {draft && <div className="floating-plan"><strong>待确认 · {draft.plan.date}</strong>{draft.plan.tasks.map((task, index) => <p key={index}>{task.start ? `${task.start.slice(0,5)}–${task.end?.slice(0,5)}` : "未安排"} {task.title} · {task.duration_minutes} 分钟</p>)}<button disabled={chatBusy} onClick={confirmPlan}>确认并保存</button></div>}
      {saved && <div className="floating-plan"><strong>计划已保存</strong>{saved.plan.tasks.map((task, index) => <p key={index}>{task.title} · {task.duration_minutes} 分钟 <button disabled={chatBusy || !!focus?.session} onClick={() => startTask(index)}>开始</button></p>)}</div>}
      <button type="button" className="floating-speech" aria-pressed={speech.enabled} onClick={speech.toggle}>语音回复：{speech.enabled ? "开" : "关"}</button>
      {speech.status && <p role="status">{speech.status}</p>}{speech.url && <audio key={speech.url} controls autoPlay src={speech.url}>不支持音频播放。</audio>}
      <p>录音、对话和语音回复会发送到 AGICTO，可能产生费用。当前悬浮窗对话仅在本次窗口中保留，不使用记忆。</p>
    {error && <p className="pet-error" role="status">{error}</p>}</div>}
    {panel === "monitor" && <div className="pet-panel floating-monitor"><div className="pet-panel-heading"><strong>监督 · {monitor?.enabled ? "已开启" : "已暂停"}</strong><button type="button" onClick={() => resizePet(false)}>返回</button></div>
      <p>开启后约每分钟截取当前窗口，发送截图、软件名、网页域名和任务给 AGICTO 判断，可能产生费用。敏感画面请手动暂停；自动跳过不保证识别全部隐私。</p>
      {!monitor?.enabled && <label><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} /> 我了解并同意开启</label>}
      <button disabled={monitorBusy || (!monitor?.enabled && (!consent || !focus?.session))} onClick={toggleMonitor}>{monitor?.enabled ? "暂停监督" : "开启监督"}</button>
      {!focus?.session && !monitor?.enabled && <p>请先从主窗口开始专注任务。</p>}
    {monitor && <p role="status">{monitor.message}</p>}{error && <p className="pet-error" role="status">{error}</p>}</div>}
      </section>
      </div>
      <nav className="pet-toolbar" aria-label="小伙伴操作">
        <button disabled={busy || !focus?.session} onClick={() => action("complete")} aria-label="完成当前任务">完成</button>
        <button disabled={busy || !focus?.session} onClick={() => action("extend")} aria-label="延长专注五分钟">+5分</button>
        <button onClick={() => openPanel("chat")}>聊天</button>
        <button onClick={() => openPanel("monitor")} aria-label={`学习监督，${monitor?.enabled ? "已开启" : "已暂停"}`}>监督{monitor?.enabled ? "●" : ""}</button>
      </nav>
    </div>
  </main>;
}
