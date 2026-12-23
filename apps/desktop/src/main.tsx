import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type PlanItem = { title: string; note: string };
type Plan = { id: string; tasks: PlanItem[]; created_at: string };
type Draft = { id: string; tasks: PlanItem[]; mode: string };
const api = "http://127.0.0.1:19001";

function App() {
  const [task, setTask] = useState("");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [mode, setMode] = useState("unknown");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [storageMessage, setStorageMessage] = useState("");

  async function refreshPlans() {
    try {
      const response = await fetch(`${api}/api/dev/plans`);
      if (!response.ok) throw new Error();
      const data = await response.json();
      setPlans(data.plans);
      setStorageMessage("");
    } catch {
      setStorageMessage("无法读取本机计划，请检查数据库和本地存储配置。");
    }
  }

  useEffect(() => {
    fetch(`${api}/health`).then(r => {
      if (!r.ok) throw new Error();
      return r.json();
    }).then(data => setMode(data.mode)).catch(() => setMode("unknown"));
    void refreshPlans();
  }, []);

  async function preview(event: React.FormEvent) {
    event.preventDefault();
    if (!task.trim() || busy) return;
    setBusy(true);
    setMessage("");
    setDraft(null);
    try {
      const response = await fetch(`${api}/api/dev/plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tasks: [task.trim()] }),
      });
      if (!response.ok) throw new Error();
      const data = await response.json();
      setDraft({ id: crypto.randomUUID(), tasks: data.tasks, mode: data.mode });
    } catch {
      setMessage("暂时无法生成草案，请检查后端和模型配置后重试。");
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!draft || busy) return;
    setBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${api}/api/dev/plans`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: draft.id, tasks: draft.tasks }),
      });
      if (!response.ok) throw new Error();
      setDraft(null);
      setTask("");
      setMessage("计划已保存到本机数据库。");
      await refreshPlans();
    } catch {
      setMessage("保存失败，草案仍在这里。请检查本机数据库后重试。");
    } finally {
      setBusy(false);
    }
  }

  return <main>
    <div className="badge">开发预览 · 单机测试</div>
    <h1>学习小伙伴</h1>
    <p>先写下一件想完成的事，我们一起开始。</p>
    <p className="notice">{mode === "openai"
      ? "当前使用云模型。生成草案时，任务文字会发送给你配置的模型服务商，可能产生费用。"
      : mode === "mock" ? "当前使用模拟模式，任务不会发送给模型服务商。"
      : "暂时无法确认模型模式，请检查本地服务。"}</p>
    <form onSubmit={preview}>
      <label htmlFor="task">今天的任务</label>
      <input id="task" value={task} maxLength={500} disabled={busy} onChange={e => { setTask(e.target.value); setDraft(null); }} placeholder="例如：学习 Python 循环" />
      <button disabled={!task.trim() || busy || mode === "unknown"}>{busy ? "处理中…" : "生成计划草案"}</button>
    </form>
    {draft && <section aria-labelledby="draft-heading" className="card">
      <h2 id="draft-heading">待确认的草案</h2>
      <p className="hint">生成方式：{draft.mode === "mock" ? "模拟" : "云模型"}。确认后才会保存。</p>
      <ul>{draft.tasks.map((item, index) => <li key={index}><strong>{item.title}</strong><p>{item.note}</p></li>)}</ul>
      <button onClick={confirm} disabled={busy}>{busy ? "保存中…" : "确认并保存"}</button>
      <button className="secondary" onClick={() => setDraft(null)} disabled={busy}>暂不保存</button>
    </section>}
    <p role="status" aria-live="polite">{message}</p>
    <section aria-labelledby="saved-heading">
      <h2 id="saved-heading">已保存的计划</h2>
      {storageMessage ? <p>{storageMessage}</p> : plans.length === 0 ? <p>还没有保存的计划。</p> :
        <ul className="saved">{plans.map(plan => <li key={plan.id}>
          <time dateTime={plan.created_at}>{new Date(plan.created_at).toLocaleString("zh-CN")}</time>
          {plan.tasks.map((item, index) => <div key={index}><strong>{item.title}</strong><p>{item.note}</p></div>)}
        </li>)}</ul>}
      <p className="hint">确认的计划保存在这台电脑的开发数据库中，不会自动同步到其他设备。</p>
    </section>
  </main>;
}
createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
