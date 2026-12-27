"""AGICTO speech recognition and synthesis."""
import base64
import io
import json
import os
import wave

import httpx

MAX_WAV_BYTES = 4_000_000
MAX_AUDIO_BYTES = 10_000_000


def validate_recording(wav_data: bytes) -> None:
    if len(wav_data) > MAX_WAV_BYTES:
        raise ValueError("recording too large")
    try:
        with wave.open(io.BytesIO(wav_data), "rb") as recording:
            if (recording.getnchannels() != 1 or recording.getsampwidth() != 2
                    or recording.getframerate() != 16000 or recording.getcomptype() != "NONE"
                    or recording.getnframes() > 16000 * 46):
                raise ValueError("unsupported recording")
    except (wave.Error, EOFError) as exc:
        raise ValueError("invalid recording") from exc


def transcribe_cloud(wav_data: bytes) -> str:
    validate_recording(wav_data)
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("missing API key")
    payload = {
        "model": "qwen3.8-omni-flash",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": "请逐字转写这段中文语音，仅输出说话内容。不要回答、总结或补充；听不清的地方标注[听不清]。"},
            {"type": "input_audio", "input_audio": {
                "data": "data:;base64," + base64.b64encode(wav_data).decode("ascii"), "format": "wav",
            }},
        ]}],
        "stream": False,
    }
    response = httpx.post("https://api.agicto.cn/v1/chat/completions", headers={"Authorization": f"Bearer {key}"}, json=payload, timeout=60, follow_redirects=False)
    response.raise_for_status()
    text = response.json()["choices"][0]["message"]["content"]
    if not isinstance(text, str):
        raise RuntimeError("speech provider returned no text")
    return text.strip()[:4000]


def synthesize(text: str) -> bytes:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("missing API key")
    # The user explicitly authorized AGICTO; do not send the key to arbitrary hosts.
    url = "https://api.agicto.cn/v1/api/v3/tts/unidirectional"
    payload = {"model": "seed-tts-2.0", "req_params": {
        "text": text, "speaker": "zh_female_vv_uranus_bigtts",
        "audio_params": {"format": "mp3", "sample_rate": 24000},
    }}
    parts = []
    size = 0
    with httpx.Client(timeout=45, follow_redirects=False) as client:
        with client.stream("POST", url, headers={"Authorization": f"Bearer {key}"}, json=payload) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.strip():
                    continue
                item = json.loads(line)
                if item.get("code") not in (0, 20000000):
                    raise RuntimeError("speech provider rejected request")
                if item.get("data"):
                    part = base64.b64decode(item["data"], validate=True)
                    size += len(part)
                    if size > MAX_AUDIO_BYTES:
                        raise RuntimeError("audio too large")
                    parts.append(part)
    if not parts:
        raise RuntimeError("speech provider returned no audio")
    return b"".join(parts)
