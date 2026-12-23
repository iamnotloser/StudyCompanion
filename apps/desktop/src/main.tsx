import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Block = { start: string; end: string };
type Routine = Block & { unavailable: Block[] };
type Task = { id: string; title: string; priority: "high" | "medium" | "low"; duration_minutes: number };
type Note = { title: string; note: string };
type PlanTask = Task & { note: string; start?: string; end?: string };
type Schedule = { date: string; tasks: PlanTask[]; unscheduled: PlanTask[] };
type ScheduleRequest = { date: string; not_before: string; routine: Routine; tasks: Task[] };
type Draft = { id: string; mode: string; request: ScheduleRequest; notes: Note[]; schedule: Schedule };
type SavedSchedule = { id: string; mode: string; request: ScheduleRequest; schedule: Schedule; created_at: string };
type OldPlan = { id: string; tasks: Note[]; created_at: string };
const api = "http://127.0.0.1:19001";
const emptyRoutine = (): Routine => ({ start: "09:00", end: "22:00", unavailable: [] });
const newTask = (): Task => ({ id: crypto.randomUUID(), title: "", priority: "medium", duration_minutes: 30 });
const dayString = () => { const now = new Date(); return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`; };
const timeString = () => { const now = new Date(); return `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`; };
const priorityLabel = { high: "高", medium: "中", low: "低" };
const copyRoutine = (r: Routine): Routine => ({ start: r.start.slice(0, 5), end: r.end.slice(0, 5), unavailable: r.unavailable.map(b => ({ start: b.start.slice(0, 5), end: b.end.slice(0, 5) })) });

function ScheduleView({ schedule }: { schedule: Schedule }) {
  return <>
    <p className="hint">计划日期：{schedule.date} · 按优先级安排，单项任务暂不拆分</p>
    {schedule.tasks.length ? <ol className="timeline">{schedule.tasks.map(t => <li key={t.id}>
      <strong>{t.start}–{t.end} · {t.title}</strong><span>优先级{priorityLabel[t.priority]} · {t.duration_minutes} 分钟</span><p>{t.note}</p>
    </li>)}</ol> : <p>当前时段没有可安排的任务。</p>}
    {schedule.unscheduled.length > 0 && <div className="unscheduled"><strong>暂时放不下</strong><ul>{schedule.unscheduled.map(t => <li key={t.id}>{t.title}（{t.duration_minutes} 分钟，优先级{priorityLabel[t.priority]}）</li>)}</ul><p>可调整日期、起始时间、作息或任务时长后重新生成。</p></div>}
  </>;
}

function App() {
  const [routine, setRoutine] = useState<Routine>(emptyRoutine);
  const [savedRoutine, setSavedRoutine] = useState<Routine | null>(null);
  const [tasks, setTasks] = useState<Task[]>([newTask()]);
  const [date, setDate] = useState(dayString);
  const [notBefore, setNotBefore] = useState(timeString);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [plans, setPlans] = useState<SavedSchedule[]>([]);
  const [oldPlans, setOldPlans] = useState<OldPlan[]>([]);
  const [mode, setMode] = useState("unknown");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [storageError, setStorageError] = useState("");
  const changedRoutine = JSON.stringify(routine) !== JSON.stringify(savedRoutine);
  const invalidate = () => { setDraft(null); setNotice(""); };

  async function loadPlans() {
    try {
      const [current, legacy] = await Promise.all([fetch(`${api}/api/dev/schedules`), fetch(`${api}/api/dev/plans`)]);
      if (!current.ok || !legacy.ok) throw new Error();
      setPlans((await current.json()).schedules);
      setOldPlans((await legacy.json()).plans);
      setStorageError("");
    } catch { setStorageError("无法读取本机计划，请检查数据库和本地存储配置。"); }
  }

  useEffect(() => {
    fetch(`${api}/health`).then(r => { if (!r.ok) throw new Error(); return r.json(); }).then(x => setMode(x.mode)).catch(() => setMode("unknown"));
    fetch(`${api}/api/dev/routine`).then(r => { if (!r.ok) throw new Error(); return r.json(); }).then(x => {
      if (x.routine) { const normalized = copyRoutine(x.routine); setRoutine(normalized); setSavedRoutine(normalized); }
    }).catch(() => setStorageError("无法读取作息，请检查数据库和本地存储配置。"));
    void loadPlans();
  }, []);

  function editTask(id: string, updates: Partial<Task>) { setTasks(current => current.map(t => t.id === id ? { ...t, ...updates } : t)); invalidate(); }
  function editRoutine(updated: Routine) { setRoutine(updated); invalidate(); }
  async function saveRoutine() {
    if (!routine.start || !routine.end || routine.start >= routine.end || routine.unavailable.some(b => !b.start || !b.end || b.start >= b.end)) { setNotice("请检查作息时间：每段结束时间都要晚于开始时间，目前不支持跨天。"); return; }
    setBusy(true); setNotice("");
    try {
      const res = await fetch(`${api}/api/dev/routine`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(routine) });
      if (!res.ok) throw new Error();
      setSavedRoutine(copyRoutine((await res.json()).routine)); setNotice("作息已保存到本机。"); setStorageError("");
    } catch { setNotice("作息保存失败，请检查本机数据库。设置还在页面上，可以重试。"); }
    finally { setBusy(false); }
  }
  async function preview(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !savedRoutine || changedRoutine) { setNotice("请先保存当前作息。"); return; }
    if (tasks.some(t => !t.title.trim() || !Number.isInteger(t.duration_minutes) || t.duration_minutes < 5 || t.duration_minutes > 720)) { setNotice("请填写任务名称和 5–720 分钟的整数时长。"); return; }
    if (!date || !notBefore || date < dayString() || (date === dayString() && notBefore < timeString())) { setNotice("请选择今天或以后的日期；今天的起始时间不能早于现在。"); return; }
    const request = { date, not_before: notBefore, routine: savedRoutine, tasks: tasks.map(t => ({ ...t, title: t.title.trim() })) };
    setBusy(true); setNotice(""); setDraft(null);
    try {
      const res = await fetch(`${api}/api/dev/schedule`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(request) });
      if (!res.ok) throw new Error();
      const data = await res.json(); setDraft({ id: crypto.randomUUID(), ...data });
    } catch { setNotice("无法生成计划，请检查本地服务及模型配置。"); }
    finally { setBusy(false); }
  }
  async function confirm() {
    if (!draft || busy) return;
    setBusy(true); setNotice("");
    try {
      const res = await fetch(`${api}/api/dev/schedules`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: draft.id, request: draft.request, notes: draft.notes, mode: draft.mode }) });
      if (!res.ok) throw new Error();
      setDraft(null); setTasks([newTask()]); setNotice("计划已保存到本机数据库。"); await loadPlans();
    } catch { setNotice("保存失败，草案仍在这里。请检查数据库后重试。"); }
    finally { setBusy(false); }
  }
  function reusePlan(plan: SavedSchedule) {
    const p = plan.request;
    setTasks(p.tasks.map(t => ({ ...t, id: crypto.randomUUID() })));
    const today = dayString(); const planDate = p.date < today ? today : p.date;
    setDate(planDate); setNotBefore(planDate === today ? timeString() : p.not_before.slice(0, 5));
    setDraft(null); setNotice("任务已带回编辑区，将使用当前保存的作息。重新生成并确认后会保存为一份新计划。");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return <main>
    <header><div className="badge">开发预览 · 单机测试</div><h1>学习小伙伴</h1><p>把今天要做的事写下来，一起安排合适的学习时间。</p></header>
    <p className="notice">{mode === "openai" ? "当前使用云模型。生成时，任务名称会发送给配置的模型服务商，可能产生费用；作息时间在本机计算。" : mode === "mock" ? "当前使用模拟模式，不会向模型服务商发送任务。" : "暂时无法确认模型模式，请检查本地服务。"}</p>
    {storageError && <p className="error" role="alert">{storageError}</p>}
    <section aria-labelledby="routine-heading" className="card">
      <h2 id="routine-heading">1. 设置日常学习时段</h2><p className="hint">输入同一天内可以学习的时间，以及其中不能学习的时段。暂不支持跨天。</p>
      <div className="row"><label>开始时间<input type="time" value={routine.start} disabled={busy} onChange={e => editRoutine({ ...routine, start: e.target.value })} /></label><label>结束时间<input type="time" value={routine.end} disabled={busy} onChange={e => editRoutine({ ...routine, end: e.target.value })} /></label></div>
      <h3>不能学习的时段</h3>{routine.unavailable.length === 0 && <p className="hint">还没有设置，可以添加午休、会议等时间。</p>}
      {routine.unavailable.map((block, index) => <div className="row block-row" key={index}>
        <label>开始<input type="time" value={block.start} disabled={busy} onChange={e => editRoutine({ ...routine, unavailable: routine.unavailable.map((b, i) => i === index ? { ...b, start: e.target.value } : b) })} /></label>
        <label>结束<input type="time" value={block.end} disabled={busy} onChange={e => editRoutine({ ...routine, unavailable: routine.unavailable.map((b, i) => i === index ? { ...b, end: e.target.value } : b) })} /></label>
        <button type="button" className="secondary" disabled={busy} onClick={() => editRoutine({ ...routine, unavailable: routine.unavailable.filter((_, i) => i !== index) })}>移除时段</button>
      </div>)}
      <button type="button" className="secondary" disabled={busy || routine.unavailable.length >= 20} onClick={() => editRoutine({ ...routine, unavailable: [...routine.unavailable, { start: "12:00", end: "13:00" }] })}>添加不可学习时段</button>
      <button type="button" disabled={busy || !changedRoutine} onClick={saveRoutine}>保存作息</button><span className="hint">{changedRoutine ? "有未保存的作息" : "作息已保存"}</span>
    </section>
    <form onSubmit={preview}>
      <section aria-labelledby="task-heading" className="card"><h2 id="task-heading">2. 添加学习任务</h2><p className="hint">最多 20 项；优先级高的任务会优先安排，相同优先级按列表顺序安排。</p>
      {tasks.map((t, index) => <div className="task-card" key={t.id}><div className="task-head"><h3>任务 {index + 1}</h3><button type="button" className="text-button" disabled={busy || tasks.length === 1} onClick={() => { setTasks(tasks.filter(x => x.id !== t.id)); invalidate(); }}>移除</button></div>
        <label>任务名称<input value={t.title} maxLength={500} disabled={busy} onChange={e => editTask(t.id, { title: e.target.value })} placeholder="例如：复习 Python 循环" /></label>
        <div className="row"><label>优先级<select value={t.priority} disabled={busy} onChange={e => editTask(t.id, { priority: e.target.value as Task["priority"] })}><option value="high">高</option><option value="medium">中</option><option value="low">低</option></select></label>
        <label>预计时长（分钟）<input type="number" min="5" max="720" step="5" value={t.duration_minutes || ""} disabled={busy} onChange={e => editTask(t.id, { duration_minutes: Number(e.target.value) })} /></label></div>
      </div>)}
      <button type="button" className="secondary" disabled={busy || tasks.length >= 20} onClick={() => { setTasks([...tasks, newTask()]); invalidate(); }}>添加任务</button></section>
      <section aria-labelledby="plan-heading" className="card"><h2 id="plan-heading">3. 生成计划</h2><div className="row"><label>计划日期<input type="date" min={dayString()} value={date} disabled={busy} onChange={e => { const value = e.target.value; setDate(value); setNotBefore(value === dayString() ? timeString() : routine.start); invalidate(); }} /></label><label>最早开始<input type="time" value={notBefore} disabled={busy} onChange={e => { setNotBefore(e.target.value); invalidate(); }} /></label></div>
      <p className="hint">先由模型给出每项任务的建议，再由本机按作息和优先级排时间；没有安排下的任务会单独列出。</p>
      <button disabled={busy || mode === "unknown" || !savedRoutine || changedRoutine}>{busy ? "处理中…" : "生成计划草案"}</button></section>
    </form>
    {draft && <section aria-labelledby="draft-heading" className="card"><h2 id="draft-heading">待确认的草案</h2><p className="hint">生成方式：{draft.mode === "mock" ? "模拟" : "云模型"}。确认后才会保存。</p><ScheduleView schedule={draft.schedule} />
      <button disabled={busy} onClick={confirm}>{busy ? "保存中…" : "确认并保存"}</button><button className="secondary" disabled={busy} onClick={() => setDraft(null)}>暂不保存</button></section>}
    <p role="status" aria-live="polite">{notice}</p>
    <section aria-labelledby="saved-heading"><h2 id="saved-heading">已保存的计划</h2>{plans.length === 0 && oldPlans.length === 0 && !storageError && <p>还没有保存的计划。</p>}
      {plans.map(plan => <article className="card" key={plan.id}><time dateTime={plan.created_at}>保存于 {new Date(plan.created_at).toLocaleString("zh-CN")}</time><ScheduleView schedule={plan.schedule} /><button type="button" className="secondary" disabled={busy} onClick={() => reusePlan(plan)}>调整任务并重新规划</button></article>)}
      {oldPlans.length > 0 && <><h3>早期保存的草案</h3>{oldPlans.map(plan => <article className="card" key={plan.id}><time dateTime={plan.created_at}>{new Date(plan.created_at).toLocaleString("zh-CN")}</time>{plan.tasks.map((t, index) => <p key={index}><strong>{t.title}</strong>：{t.note}</p>)}</article>)}</>}
      <p className="hint">计划与作息保存在这台电脑的开发数据库中，不会自动同步到其他设备。重新规划会保存新版本，保留原计划。</p>
    </section>
  </main>;
}
createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
