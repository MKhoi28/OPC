// Streams a call's audio over WS /ws/call, as the operator's network would.
import { serverUrl } from "./api";
import { toPcm16 } from "./pcm";
import type { ServerMsg } from "./types";

const FILE_RATE = 16_000;
const FRAME_MS = 100;

export interface Meta {
  caller: string;
  callee: string;
}
export interface LiveCall {
  stop: () => void;
  done: Promise<void>; // the socket has closed
}
interface Source {
  rate: number;
  start: (send: (pcm: Int16Array<ArrayBuffer>) => void, end: () => void) => void;
  stop: () => void; // may be called twice
}

function stream(source: Source, meta: Meta, onMsg: (m: ServerMsg) => void): LiveCall {
  const ws = new WebSocket(serverUrl("/ws/call").replace(/^http/, "ws"));
  let started = false;
  let stopped = false;
  let explained = false; // the server said why it closes, or finished the call

  const stop = () => {
    source.stop();
    if (stopped) return;
    stopped = true;
    if (started) ws.send(JSON.stringify({ type: "stop" })); // the server answers with the summary
    else ws.close();
  };
  const send = (pcm: Int16Array<ArrayBuffer>) => {
    if (!stopped && ws.readyState === WebSocket.OPEN) ws.send(pcm);
  };

  ws.onopen = () => ws.send(JSON.stringify({ type: "start", sample_rate: source.rate, ...meta }));
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data) as ServerMsg;
    if (m.type === "started") {
      started = true;
      source.start(send, stop);
    }
    if (m.type === "summary" || m.type === "error") explained = true;
    onMsg(m);
    // an error after the start may still be followed by the summary, e.g. at the 15-minute limit
    if (m.type === "summary" || (m.type === "error" && !started)) ws.close();
  };
  const done = new Promise<void>((resolve) => {
    ws.onclose = () => {
      source.stop();
      if (!explained && !(stopped && !started)) {
        onMsg({ type: "error", message: started ? "Mất kết nối giữa cuộc gọi." : "Không kết nối được máy chủ." });
      }
      resolve();
    };
  });
  return { stop, done };
}

/** Decode any audio file the browser can play. */
export async function decode(file: File): Promise<AudioBuffer> {
  const ctx = new AudioContext();
  try {
    return await ctx.decodeAudioData(await file.arrayBuffer());
  } catch {
    throw new Error("Không đọc được tệp này. Hãy thử tệp .m4a, .mp3 hoặc .wav.");
  } finally {
    void ctx.close();
  }
}

/** Send a recording at the speed it was spoken, and play it aloud in step. */
export async function streamFile(
  audio: AudioBuffer, meta: Meta, onMsg: (m: ServerMsg) => void,
): Promise<LiveCall> {
  // a one-channel offline context mixes down and resamples for us
  const offline = new OfflineAudioContext(1, Math.ceil(audio.duration * FILE_RATE), FILE_RATE);
  const input = offline.createBufferSource();
  input.buffer = audio;
  input.connect(offline.destination);
  input.start();
  const pcm = toPcm16((await offline.startRendering()).getChannelData(0));

  let timer: ReturnType<typeof setInterval> | undefined;
  let speaker: AudioContext | undefined;
  return stream(
    {
      rate: FILE_RATE,
      start(send, end) {
        speaker = new AudioContext();
        const out = speaker.createBufferSource();
        out.buffer = audio;
        out.connect(speaker.destination);
        out.start();
        const t0 = performance.now();
        let sent = 0;
        timer = setInterval(() => {
          const spoken = Math.min(pcm.length, Math.floor(((performance.now() - t0) / 1000) * FILE_RATE));
          if (spoken > sent) send(pcm.slice(sent, spoken));
          sent = spoken;
          if (sent === pcm.length) end();
        }, FRAME_MS);
      },
      stop() {
        clearInterval(timer);
        void speaker?.close();
        speaker = undefined;
      },
    },
    meta,
    onMsg,
  );
}

export async function streamMic(meta: Meta, onMsg: (m: ServerMsg) => void): Promise<LiveCall> {
  if (!navigator.mediaDevices) throw new Error("Micro chỉ dùng được trên localhost, HTTPS hoặc trong ứng dụng.");
  const mic = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } }).catch(() => {
    throw new Error("Chưa được phép dùng micro. Hãy cấp quyền rồi thử lại.");
  });
  let ctx: AudioContext | undefined = new AudioContext();
  await ctx.audioWorklet.addModule("/mic-worklet.js");
  const node = new AudioWorkletNode(ctx, "mic");
  ctx.createMediaStreamSource(mic).connect(node).connect(ctx.destination); // silent output: it only keeps the node running
  return stream(
    {
      rate: ctx.sampleRate,
      start(send) {
        node.port.onmessage = (e: MessageEvent<Float32Array>) => send(toPcm16(e.data));
      },
      stop() {
        mic.getTracks().forEach((t) => t.stop());
        void ctx?.close();
        ctx = undefined;
      },
    },
    meta,
    onMsg,
  );
}
