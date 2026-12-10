// Talks to the live_app server: settings, REST and the call WebSocket. Shared by both apps.
import { reactive, watch } from "vue";
import type {
  CallRow,
  CallSummary,
  HealthResponse,
  ImageCheckResponse,
  ServerMsg,
} from "./types";

const KEY = "traceon.settings";

function load(): Record<string, unknown> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}");
  } catch {
    return {}; // private mode or blocked storage: defaults
  }
}

// Kaggle gives a new URL on every start, so these are set at runtime (developer menu), not built in.
export const settings = reactive({
  baseUrl: "http://127.0.0.1:8000",
  token: "dev",
  myNumber: "0987654321", // the subscriber's number: the phone shows only calls to it
  protection: false, // the subscriber's opt-in
  ...load(),
});

watch(settings, (s) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* not saved: fine, defaults next time */
  }
});

function url(path: string, params: Record<string, string | undefined> = {}): string {
  const u = new URL(settings.baseUrl.replace(/\/+$/, "") + path);
  u.searchParams.set("token", settings.token);
  for (const [k, v] of Object.entries(params)) if (v) u.searchParams.set(k, v);
  return u.toString();
}

async function getJSON<T>(path: string, params?: Record<string, string | undefined>): Promise<T> {
  const r = await fetch(url(path, params));
  if (r.status === 401) throw new Error("Sai token");
  if (!r.ok) throw new Error(`Máy chủ trả lỗi ${r.status}`);
  return r.json();
}

export const health = () => getJSON<HealthResponse>("/health");
export const listCalls = (filter: { caller?: string; callee?: string } = {}) =>
  getJSON<CallRow[]>("/calls", filter);
export const getCall = (id: string) => getJSON<CallSummary>(`/calls/${encodeURIComponent(id)}`);

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

export async function checkImage(file: Blob): Promise<ImageCheckResponse> {
  if (file.size > MAX_IMAGE_BYTES) throw new Error("Ảnh vượt quá giới hạn 5 MiB");
  const contentType = file.type === "image/jpeg" || file.type === "image/png" ? file.type : "image/png";
  const r = await fetch(url("/check/image"), {
    method: "POST",
    headers: { "Content-Type": contentType },
    body: file,
  });
  if (r.status === 401) throw new Error("Sai token");
  if (r.status === 413) throw new Error("Ảnh quá lớn (tối đa 5 MiB / 25 MP)");
  if (r.status === 415) throw new Error("Chỉ hỗ trợ ảnh PNG hoặc JPEG");
  if (!r.ok) throw new Error(`Máy chủ trả lỗi ${r.status}`);
  return r.json();
}

const FRAME_MS = 100;

/**
 * Stream a call like the operator's network would: start, PCM16 frames at real-time pace, stop.
 * Every server message goes to onMsg. Resolves with the summary (null if the call failed).
 */
export function streamCall(
  pcm: Int16Array,
  rate: number,
  meta: { caller?: string; callee?: string },
  onMsg: (m: ServerMsg) => void,
): { stop: () => void; done: Promise<CallSummary | null> } {
  const ws = new WebSocket(url("/ws/call").replace(/^http/, "ws"));
  let timer: ReturnType<typeof setInterval> | undefined;
  let sent = 0;
  let stopped = false;
  let serverErrored = false;

  const stop = () => {
    clearInterval(timer);
    if (!stopped && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "stop" }));
    stopped = true;
  };

  const done = new Promise<CallSummary | null>((resolve) => {
    ws.onopen = () => ws.send(JSON.stringify({ type: "start", sample_rate: rate, ...meta }));
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data) as ServerMsg;
      onMsg(m);
      if (m.type === "started") {
        const t0 = performance.now();
        timer = setInterval(() => {
          // send only audio that has "been spoken" by now; Int16Array is little-endian on every
          // platform we target, which is what the server expects
          const due = Math.min(pcm.length, Math.floor(((performance.now() - t0) / 1000) * rate));
          if (due > sent) ws.send(pcm.slice(sent, due));
          sent = due;
          if (sent >= pcm.length) stop();
        }, FRAME_MS);
      } else if (m.type === "summary") {
        resolve(m);
        ws.close();
      } else if (m.type === "error") {
        serverErrored = true;
        resolve(null);
        ws.close();
      }
    };
    ws.onerror = () => {
      if (!serverErrored) onMsg({ type: "error", message: "Không kết nối được máy chủ" });
    };
    ws.onclose = () => {
      clearInterval(timer);
      resolve(null); // no-op if the summary already resolved it
    };
  });

  return { stop, done };
}

/**
 * Stream live microphone audio via AudioWorklet (`public/pcm-worklet.js`) over WS /ws/call.
 */
export async function streamMic(
  meta: { caller?: string; callee?: string },
  onMsg: (m: ServerMsg) => void,
): Promise<{ stop: () => void; done: Promise<CallSummary | null> }> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
  const ctx = new AudioContext();
  await ctx.audioWorklet.addModule("/pcm-worklet.js");
  const node = new AudioWorkletNode(ctx, "pcm-sender");
  const source = ctx.createMediaStreamSource(stream);
  source.connect(node);
  node.connect(ctx.destination);

  const ws = new WebSocket(url("/ws/call").replace(/^http/, "ws"));
  ws.binaryType = "arraybuffer";
  let started = false;
  let stopped = false;
  let serverErrored = false;

  const cleanupAudio = () => {
    node.disconnect();
    source.disconnect();
    for (const track of stream.getTracks()) track.stop();
    if (ctx.state !== "closed") void ctx.close();
  };

  const stop = () => {
    if (!stopped && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "stop" }));
    stopped = true;
    cleanupAudio();
  };

  node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
    if (started && !stopped && ws.readyState === WebSocket.OPEN) ws.send(e.data);
  };

  const done = new Promise<CallSummary | null>((resolve) => {
    ws.onopen = () => ws.send(JSON.stringify({ type: "start", sample_rate: ctx.sampleRate, ...meta }));
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data) as ServerMsg;
      onMsg(m);
      if (m.type === "started") {
        started = true;
      } else if (m.type === "summary") {
        cleanupAudio();
        resolve(m);
        ws.close();
      } else if (m.type === "error") {
        serverErrored = true;
        cleanupAudio();
        resolve(null);
        ws.close();
      }
    };
    ws.onerror = () => {
      if (!serverErrored) onMsg({ type: "error", message: "Không kết nối được máy chủ" });
    };
    ws.onclose = () => {
      cleanupAudio();
      resolve(null);
    };
  });

  return { stop, done };
}
