import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Message = { role: "user" | "assistant"; content: string };
type Block = { start: string; end: string };
type Routine = Block & { unavailable: Block[] };
type PlanTask = { title: string; priority: "high" | "medium" | "low"; duration_minutes: number; note: string; start: string | null; end: string | null };
type Plan = { date: string; routine: Routine; remember_routine: boolean; tasks: PlanTask[] };
type Draft = { id: string; plan: Plan };
type Saved = { id: string; plan: Plan; save_routine: boolean; created_at: string };
type Previous = { id: string; schedule: { date: string; tasks: Array<{ title: string; note: string; start: string; end: string }>; unscheduled: Array<{ title: string }> }; created_at: string };
type Legacy = { id: string; tasks: Array<{ title: string; note: string }>; created_at: string };
type Focus = { id: string; plan_id: string; task_index: number; title: string; ends_at: string; state: string };
type CompletedTask = { plan_id: string; task_index: number };
type MemoryItem = { id: string; memory: string };
const api = "http://127.0.0.1:19001";
const displayTime = (value: string) => value.slice(0, 5);
const localNow = () => { const d = new Date(); const p = (n: number) => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:00`; };
const priority = { high: "高", medium: "中", low: "低" };

function PlanView({ plan, onStart, busy, completedIndices = [] }: { plan: Plan; onStart?: (index: number) => void; busy?: boolean; completedIndices?: number[] }) {
  const scheduled = plan.tasks.map((task, index) => ({ task, index })).filter(x => x.task.start !== null).sort((a,b) => a.task.start!.localeCompare(b.task.start!));
  const pending = plan.tasks.filter(t => t.start === null);
  return <>
    <p className="plan-meta">{plan.date} · 学习时段 {displayTime(plan.routine.start)}–{displayTime(plan.routine.end)}</p>
    {plan.routine.unavailable.length > 0 && <p className="hint">避开的时段：{plan.routine.unavailable.map(b => `${displayTime(b.start)}–${displayTime(b.end)}`).join("、")}</p>}
    {scheduled.length > 0 ? <ol className="timeline">{scheduled.map(({task: t, index}) => <li key={index}>
      <strong>{displayTime(t.start!)}–{displayTime(t.end!)} · {t.title}</strong><span>{t.duration_minutes} 分钟 · 建议优先级{priority[t.priority]}</span><p>{t.note}</p>
      {onStart && (completedIndices.includes(index) ? <span className="completed">已完成 ✓</span> : <button className="secondary small-button" disabled={busy} onClick={() => onStart(index)}>开始专注</button>)}
    </li>)}</ol> : <p>当前没有能安排进时段的任务。</p>}
    {pending.length > 0 && <div className="unscheduled"><strong>暂时安排不下</strong><ul>{pending.map((t,i) => <li key={i}>{t.title}（{t.duration_minutes} 分钟）</li>)}</ul><p>可以继续告诉我你想怎么调整。</p></div>}
  </>;
}

function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [plans, setPlans] = useState<Saved[]>([]);
  const [previous, setPrevious] = useState<Previous[]>([]);
  const [legacy, setLegacy] = useState<Legacy[]>([]);
  const [routine, setRoutine] = useState<Routine | null>(null);
  const [mode, setMode] = useState("unknown");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [storageError, setStorageError] = useState("");
  const [focus, setFocus] = useState<Focus | null>(null);
  const [completed, setCompleted] = useState(0);
  const [completedTasks, setCompletedTasks] = useState<CompletedTask[]>([]);
  const [memoryAvailable, setMemoryAvailable] = useState(false);
  const [useMemory, setUseMemory] = useState(false);
  const [memories, setMemories] = useState<MemoryItem[] | null>(null);
  const [now, setNow] = useState(Date.now());
  const inputRef = useRef<HTMLTextAreaElement>(null);

  async function loadSaved() {
    try {
      const responses = await Promise.all([fetch(`${api}/api/dev/chat-plans`), fetch(`${api}/api/dev/schedules`), fetch(`${api}/api/dev/plans`), fetch(`${api}/api/dev/routine`), fetch(`${api}/api/dev/focus`)]);
      if (responses.some(r => !r.ok)) throw new Error();
      const [a,b,c,d,e] = await Promise.all(responses.map(r => r.json()));
      setPlans(a.plans); setPrevious(b.schedules); setLegacy(c.plans); setRoutine(d.routine); setFocus(e.session); setCompleted(e.completed_count); setCompletedTasks(e.completed_tasks); setStorageError("");
    } catch { setStorageError("无法读取本机计划或作息，请检查本地数据库。"); }
  }
  useEffect(() => {
    fetch(`${api}/health`).then(r => { if (!r.ok) throw new Error(); return r.json(); }).then(x => setMode(x.mode)).catch(() => setMode("unknown"));
    fetch(`${api}/api/dev/memory-availability`).then(r => { if (!r.ok) throw new Error(); return r.json(); }).then(x => setMemoryAvailable(x.available)).catch(() => setMemoryAvailable(false));
    void loadSaved();
  }, []);
  useEffect(() => { const timer = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(timer); }, []);

  async function focusAction(path: string, body?: object) {
    setBusy(true); setNotice("");
    try {
      const response = await fetch(`${api}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
      if (!response.ok) { const error = await response.json(); throw new Error(error.detail || "操作失败"); }
      const data = await response.json(); setFocus(data.session); setCompleted(data.completed_count); setCompletedTasks(data.completed_tasks); setNow(Date.now());
      if (path.endsWith("/complete")) setNotice("完成啦！小伙伴的变化已经保存。");
      if (path.endsWith("/extend")) setNotice("已延长计时。如影响后续任务，可以继续告诉我重新安排；修改后的计划需要再次确认。");
    } catch (error) { setNotice(error instanceof Error ? error.message : "操作失败，请重试。"); await loadSaved(); }
    finally { setBusy(false); }
  }

  function startFocus(planId: string, taskIndex: number) {
    void focusAction("/api/dev/focus", { id: crypto.randomUUID(), plan_id: planId, task_index: taskIndex });
  }
  const remaining = focus ? Math.max(0, Math.ceil((new Date(focus.ends_at).getTime() - now) / 1000)) : 0;
  const clock = `${String(Math.floor(remaining / 3600)).padStart(2, "0")}:${String(Math.floor((remaining % 3600) / 60)).padStart(2, "0")}:${String(remaining % 60).padStart(2, "0")}`;

  async function loadMemories() {
    const response = await fetch(`${api}/api/dev/memories`);
    if (!response.ok) throw new Error("无法读取记忆，请检查配置。");
    setMemories((await response.json()).results);
  }
  async function remember(text: string) {
    setBusy(true); setNotice("");
    try {
      const response = await fetch(`${api}/api/dev/memories`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
      if (!response.ok) throw new Error();
      setNotice("这条消息已保存为本机记忆，并已发送给向量服务。");
      if (memories !== null) {
        try { await loadMemories(); } catch { setNotice("记忆已保存，但列表刷新失败，请稍后查看。"); }
      }
    } catch { setNotice("保存记忆失败，请检查记忆和向量服务配置。"); }
    finally { setBusy(false); }
  }
  async function showMemories() {
    setBusy(true); setNotice("");
    try { await loadMemories(); }
    catch { setNotice("无法读取记忆，请检查记忆配置。"); }
    finally { setBusy(false); }
  }
  async function forget(id: string) {
    setBusy(true); setNotice("");
    try {
      const response = await fetch(`${api}/api/dev/memories/${id}`, { method: "DELETE" });
      if (!response.ok) throw new Error();
      setNotice("记忆已从检索记录中删除；本机操作历史可能仍保留原文。");
      try { await loadMemories(); } catch { setNotice("记忆已删除，但列表刷新失败；本机操作历史可能仍保留原文。"); }
    } catch { setNotice("删除失败，请检查本地服务。"); }
    finally { setBusy(false); }
  }

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const text = input.trim();
    if (!text || busy || mode === "unknown") return;
    if (messages.length >= 28) { setNotice("这段对话已较长，请开始新对话后继续。"); return; }
    const next: Message[] = [...messages, { role: "user", content: text }];
    setPending(text); setBusy(true); setNotice("");
    try {
      const response = await fetch(`${api}/api/dev/conversation`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ messages: next, local_now: localNow(), use_memory: useMemory }) });
      if (!response.ok) throw new Error();
      const data = await response.json();
      const context = data.plan ? `${data.reply}\n\n刚才给出的计划草案：${JSON.stringify(data.plan)}` : data.reply;
      setMessages([...next, { role: "assistant", content: context }]);
      setInput("");
      setDraft(data.plan ? { id: crypto.randomUUID(), plan: data.plan } : null);
    } catch { setNotice("这次没有收到可用的回复，请检查服务后重试；你的文字还在输入框中。"); }
    finally { setPending(""); setBusy(false); }
  }

  async function confirm(saveRoutine: boolean) {
    if (!draft || busy) return;
    setBusy(true); setNotice("");
    try {
      const response = await fetch(`${api}/api/dev/chat-plans`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: draft.id, plan: draft.plan, save_routine: saveRoutine }) });
      if (response.status === 422) { setNotice("计划时间已过，请告诉我重新安排。"); return; }
      if (!response.ok) throw new Error();
      setDraft(null); setNotice(saveRoutine ? "计划和作息已保存到本机。" : "计划已保存到本机。"); await loadSaved();
    } catch { setNotice("保存失败，草案还在这里。请检查本地数据库后重试。"); }
    finally { setBusy(false); }
  }
  function showReply(content: string) { return content.split("\n\n刚才给出的计划草案：")[0]; }
  function prepareAdjustment(plan: Plan) {
    const tasks = plan.tasks.map(t => `${t.title}（${t.duration_minutes}分钟，${t.start && t.end ? `${displayTime(t.start)}至${displayTime(t.end)}` : "尚未安排"}）`).join("；");
    setInput(`我想调整已保存的 ${plan.date} 计划：${tasks}。我的调整要求是：`);
    inputRef.current?.focus();
    inputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    setNotice("已把计划带到对话框，请补充你的调整要求后发送。");
  }

  return <main>
    <header><div className="badge">开发预览 · 单机测试</div><h1>学习小伙伴</h1><p>直接告诉我你想学什么、什么时候有空，我们一起安排。</p></header>
    <p className="notice">{mode === "openai" ? "当前使用云模型。对话内容和已保存作息会发送给配置的模型服务商，可能产生费用；若启用 LangSmith 追踪，内容也会发送至追踪服务。请先使用虚构信息测试。" : mode === "mock" ? "当前为模拟模式；请先配置云模型，才能对话规划。" : "暂时无法确认模型状态，请检查本地服务。"}</p>
    {storageError && <p className="error" role="alert">{storageError}</p>}
    <section className="companion-card" aria-label="学习小伙伴和专注计时">
      <div className="pet" aria-label={completed >= 3 ? "小伙伴戴着围巾和小花" : completed >= 1 ? "小伙伴戴着围巾" : "小伙伴"}>
        <span className="pet-face">•ᴗ•</span>{completed >= 1 && <span className="scarf">▰</span>}{completed >= 3 && <span className="flower">✿</span>}
      </div>
      <div className="focus-panel"><h2>我陪你一起学</h2>
        {focus ? <><strong>{focus.title}</strong><div className="clock" aria-label="剩余时间">{clock}</div>
          <p className="hint">{remaining === 0 ? "时间到啦，完成了吗？也可以再延长一会儿。" : "按自己的节奏来，完成后告诉我。"} </p>
          <button disabled={busy} onClick={() => focusAction(`/api/dev/focus/${focus.id}/complete`)}>我完成了</button>
          <button className="secondary" disabled={busy} onClick={() => focusAction(`/api/dev/focus/${focus.id}/extend`, { minutes: 5 })}>延长 5 分钟</button>
          <button className="secondary" disabled={busy} onClick={() => focusAction(`/api/dev/focus/${focus.id}/cancel`)}>结束本次专注</button>
        </> : <p>确认计划后，可以从任务旁边开始专注。</p>}
        {completed >= 3 ? <p className="hint">你的陪伴让小伙伴有了围巾和一朵花。</p> : completed >= 1 ? <p className="hint">小伙伴获得了一条围巾。</p> : <p className="hint">完成任务后，小伙伴会慢慢发生变化。</p>}
      </div>
    </section>
    <section className="chat" aria-label="和学习小伙伴对话">
      <div className="bubble assistant"><strong>学习小伙伴</strong><p>你好！告诉我你有哪些学习任务、什么时候有空就好。如果信息不够，我会再问你。</p></div>
      {routine && <p className="hint">已有一份确认过的作息；你也可以直接告诉我这次要怎么调整。</p>}
      {messages.map((m, i) => <div className={`bubble ${m.role}`} key={i}><strong>{m.role === "user" ? "你" : "学习小伙伴"}</strong><p>{m.role === "assistant" ? showReply(m.content) : m.content}</p>{m.role === "user" && memoryAvailable && <button type="button" className="text-button" disabled={busy || m.content.length > 1000} onClick={() => remember(m.content)}>记住这整条消息</button>}</div>)}
      {pending && <div className="bubble user"><strong>你</strong><p>{pending}</p></div>}
      {busy && pending && <p className="hint" role="status">正在思考…</p>}
    </section>
    <section className="memory-controls" aria-label="记忆设置">
      <button type="button" className="secondary small-button" aria-pressed={useMemory} disabled={busy || !memoryAvailable} onClick={() => setUseMemory(!useMemory)}>使用已保存记忆：{useMemory ? "开" : "关"}</button>
      <button type="button" className="secondary small-button" disabled={busy || !memoryAvailable} onClick={showMemories}>查看记忆</button>
      <p className="hint">{memoryAvailable ? "点击消息下方的“记住”才会保存整条消息并发送给向量服务。打开记忆检索后，新消息会发送给向量服务，相关记忆会提供给模型。" : "记忆服务尚未配置；当前对话不会自动保存为记忆。"}</p>
      {memories !== null && <div><strong>已保存的记忆</strong>{memories.length === 0 ? <p className="hint">还没有记忆。</p> : <ul>{memories.map(m => <li key={m.id}>{m.memory} <button type="button" className="text-button" disabled={busy} onClick={() => forget(m.id)}>删除</button></li>)}</ul>}<p className="hint">删除会移除检索记录，但本机操作历史可能仍保留原文。</p></div>}
    </section>
    {draft && <section className="card" aria-labelledby="draft-heading"><h2 id="draft-heading">待你确认的计划</h2><p className="hint">这是大模型提出的草案，请看看时间和假设是否合适；你可以继续对话修改。</p><PlanView plan={draft.plan} />
      <button disabled={busy} onClick={() => confirm(false)}>确认并保存计划</button>
      <button className="secondary" disabled={busy} onClick={() => confirm(true)}>确认并记住这份作息</button>
      <p className="hint">选择“记住作息”会把上面的学习和不可学习时段保存到本机，以后对话可参考。</p></section>}
    <form onSubmit={send} className="composer"><label htmlFor="message">告诉我你的安排</label><textarea ref={inputRef} id="message" value={input} maxLength={4000} disabled={busy} onChange={e => setInput(e.target.value)} placeholder="例如：明天下午两点到五点有空，想复习英语一小时，再练习 Python 半小时。" rows={3} />
      <button disabled={busy || !input.trim() || mode === "unknown"}>发送</button><button type="button" className="secondary" disabled={busy || messages.length === 0} onClick={() => { setMessages([]); setDraft(null); setNotice("已开始新对话，已保存的计划和作息仍在本机。"); }}>开始新对话</button>
      <p className="hint">当前对话只在本次窗口中保留；确认的计划会保存到本机。</p></form>
    <p role="status" aria-live="polite">{notice}</p>
    <section aria-labelledby="saved-heading"><h2 id="saved-heading">已保存的计划</h2>
      {!plans.length && !previous.length && !legacy.length && !storageError && <p>还没有保存的计划。</p>}
      {plans.map(p => <article className="card" key={p.id}><time dateTime={p.created_at}>保存于 {new Date(p.created_at).toLocaleString("zh-CN")}</time><PlanView plan={p.plan} busy={busy || !!focus} completedIndices={completedTasks.filter(t => t.plan_id === p.id).map(t => t.task_index)} onStart={index => startFocus(p.id, index)} /><button className="secondary small-button" disabled={busy} onClick={() => prepareAdjustment(p.plan)}>和我调整这份计划</button></article>)}
      {previous.length > 0 && <><h3>以前的计划</h3>{previous.map(p => <article className="card" key={p.id}><p>{p.schedule.date}</p>{p.schedule.tasks.map((t,i) => <p key={i}><strong>{t.start}–{t.end} {t.title}</strong>：{t.note}</p>)}{p.schedule.unscheduled.map((t,i) => <p key={i}>未安排：{t.title}</p>)}</article>)}</>}
      {legacy.length > 0 && <><h3>早期保存的草案</h3>{legacy.map(p => <article className="card" key={p.id}>{p.tasks.map((t,i) => <p key={i}><strong>{t.title}</strong>：{t.note}</p>)}</article>)}</>}
      <p className="hint">计划和作息保存在本机，不会自动同步到其他设备。</p>
    </section>
  </main>;
}
createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
