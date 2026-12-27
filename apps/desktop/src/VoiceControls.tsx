import React, { useEffect, useRef, useState } from "react";

const api = "http://127.0.0.1:19001";
type Capture = { stream: MediaStream; context: AudioContext; source: MediaStreamAudioSourceNode; processor: ScriptProcessorNode; gain: GainNode; chunks: Float32Array[]; timer: number };

function wave(chunks: Float32Array[], sourceRate: number): Blob {
  const length = chunks.reduce((n, chunk) => n + chunk.length, 0);
  const input = new Float32Array(length);
  let offset = 0;
  chunks.forEach(chunk => { input.set(chunk, offset); offset += chunk.length; });
  const count = Math.floor(input.length * 16000 / sourceRate);
  const bytes = new ArrayBuffer(44 + count * 2);
  const view = new DataView(bytes);
  function write(at: number, value: string) { for (let i = 0; i < value.length; i++) view.setUint8(at + i, value.charCodeAt(i)); }
  write(0, "RIFF"); view.setUint32(4, 36 + count * 2, true); write(8, "WAVE"); write(12, "fmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, 16000, true); view.setUint32(28, 32000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  write(36, "data"); view.setUint32(40, count * 2, true);
  for (let i = 0; i < count; i++) {
    const pos = i * sourceRate / 16000;
    const index = Math.floor(pos);
    const fraction = pos - index;
    const sample = Math.max(-1, Math.min(1, input[index] * (1 - fraction) + (input[index + 1] ?? input[index]) * fraction));
    view.setInt16(44 + i * 2, sample < 0 ? sample * 32768 : sample * 32767, true);
  }
  return new Blob([bytes], { type: "audio/wav" });
}

export function VoiceControls({ disabled, onText, compact = false, iconOnly = false }: { disabled: boolean; onText: (text: string) => void; compact?: boolean; iconOnly?: boolean }) {
  const [state, setState] = useState<"idle" | "requesting" | "recording" | "recognizing">("idle");
  const [status, setStatus] = useState("");
  const capture = useRef<Capture | null>(null);
  const alive = useRef(true);

  function release() {
    const current = capture.current;
    capture.current = null;
    if (!current) return null;
    window.clearTimeout(current.timer);
    current.processor.onaudioprocess = null;
    current.source.disconnect(); current.processor.disconnect(); current.gain.disconnect();
    current.stream.getTracks().forEach(track => track.stop());
    void current.context.close();
    return current;
  }
  useEffect(() => { alive.current = true; return () => { alive.current = false; release(); }; }, []);

  async function finish(cancel = false) {
    const current = release();
    if (!current) return;
    if (cancel) { setState("idle"); setStatus("已取消录音。"); return; }
    setState("recognizing"); setStatus(compact ? "正在识别…" : "正在通过 AGICTO 识别，请稍等…");
    try {
      const response = await fetch(`${api}/api/dev/voice/transcribe`, { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wave(current.chunks, current.context.sampleRate) });
      if (!response.ok) {
        const error = await response.json().catch(() => null);
        throw new Error(typeof error?.detail === "string" ? error.detail : "语音识别服务暂时不可用，请重试。");
      }
      const result = await response.json();
      if (!alive.current) return;
      if (result.text) { onText(result.text); setStatus(compact ? "请确认文字后发送。" : "识别完成，请检查文字并点击发送。"); }
      else setStatus("没有听清，请再说一次，或直接输入文字。");
    } catch (error) {
      if (alive.current) setStatus(error instanceof TypeError ? "无法连接本机服务，请先启动学习小伙伴的后端。" : error instanceof Error ? error.message : "语音识别失败，请重试。");
    }
    finally { if (alive.current) setState("idle"); }
  }

  async function start() {
    setState("requesting"); setStatus("等待麦克风授权…");
    let stream: MediaStream | undefined;
    let context: AudioContext | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!alive.current) { stream.getTracks().forEach(track => track.stop()); return; }
      context = new AudioContext();
      const source = context.createMediaStreamSource(stream);
      const processor = context.createScriptProcessor(4096, 1, 1);
      const gain = context.createGain(); gain.gain.value = 0;
      const chunks: Float32Array[] = [];
      processor.onaudioprocess = event => chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
      source.connect(processor); processor.connect(gain); gain.connect(context.destination);
      await context.resume();
      const timer = window.setTimeout(() => { void finish(); }, 45000);
      capture.current = { stream, context, source, processor, gain, chunks, timer };
      setState("recording"); setStatus(compact ? "正在听，说完点结束。" : "正在听你说话，最长 45 秒；说完后点击结束录音。");
    } catch {
      stream?.getTracks().forEach(track => track.stop());
      if (context) void context.close();
      if (alive.current) { setState("idle"); setStatus("无法使用麦克风，请检查 Windows 和浏览器的麦克风权限。"); }
    }
  }

  return <div className="voice-controls">
    {state === "recording" ? <><button type="button" onClick={() => finish()}>{iconOnly ? "结束" : "结束录音"}</button><button type="button" className="secondary" onClick={() => finish(true)}>{iconOnly ? "取消" : "取消录音"}</button></> :
      <button type="button" className="secondary voice-button" disabled={disabled || state !== "idle"} onClick={start} aria-label={iconOnly ? "开始说话，录音发送至 AGICTO" : undefined} title={iconOnly ? "开始说话（录音发送至 AGICTO）" : undefined}><svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8"/></svg>{!iconOnly && " 开始说话"}</button>}
    {status && <p role="status" className="hint">{status}</p>}
  </div>;
}

export function useSpeechReply() {
  const [enabled, setEnabled] = useState(true);
  const [status, setStatus] = useState("");
  const [url, setUrl] = useState("");
  const request = useRef(0);
  const audioUrl = useRef("");
  useEffect(() => () => { request.current++; if (audioUrl.current) URL.revokeObjectURL(audioUrl.current); }, []);
  async function speak(text: string) {
    if (!enabled || !text.trim()) return;
    const id = ++request.current;
    setStatus("正在生成语音回复…");
    try {
      const response = await fetch(`${api}/api/dev/voice/speech`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: text.slice(0, 2000) }) });
      if (!response.ok) throw new Error();
      const blob = await response.blob();
      if (id !== request.current) return;
      if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
      const next = URL.createObjectURL(blob); audioUrl.current = next; setUrl(next); setStatus("");
    } catch { if (id === request.current) setStatus("语音回复暂时不可用，文字回复仍可使用。"); }
  }
  function toggle() { if (enabled) { request.current++; setUrl(""); if (audioUrl.current) URL.revokeObjectURL(audioUrl.current); audioUrl.current = ""; setStatus(""); } setEnabled(!enabled); }
  return { enabled, status, url, speak, toggle };
}
