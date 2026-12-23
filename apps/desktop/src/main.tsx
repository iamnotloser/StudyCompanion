import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

function App() {
  const [task, setTask] = useState("");
  const [result, setResult] = useState("");
  async function preview() {
    try {
      const response = await fetch("http://127.0.0.1:8000/api/dev/plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ tasks: [task.trim()] }) });
      if (!response.ok) throw new Error("请求失败");
      const data = await response.json();
      setResult(`草案：${data.tasks[0].title}（待安排时间）`);
    } catch { setResult("无法连接本地后端，请先启动服务。"); }
  }
  return <main><div className="badge">M0 · 开发预览</div><h1>学习小伙伴</h1><p>先写下一件想完成的事，我们一起开始。</p><label htmlFor="task">今天的任务</label><input id="task" value={task} onChange={e => setTask(e.target.value)} placeholder="例如：学习 Python 循环"/><button disabled={!task.trim()} onClick={preview}>生成测试草案</button><p aria-live="polite">{result}</p><small>当前为模拟流程，不会调用 AI 或保存任务。</small></main>;
}
createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
