// Settings and HTTP calls to the live_app server. The call stream is in stream.ts.
import { reactive, watch } from "vue";
import type { CallRow, CallSummary, Decision, Health, ImageResult } from "./types";

const KEY = "traceon.settings";

function stored(): Record<string, unknown> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "{}");
  } catch {
    return {}; // storage blocked or damaged: use the defaults
  }
}

// Set at runtime, not at build time: the demo server gets a new address on every start.
export const settings = reactive({
  baseUrl: "http://127.0.0.1:8000",
  token: "dev",
  myNumber: "0987654321", // the subscriber's number: their app shows only calls to it
  protection: false, // the subscriber's consent
  loudAlarm: false, // off: only the subscriber hears the warning, so the caller isn't tipped off
  ...stored(),
});

watch(settings, (s) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* not saved: this session still works */
  }
});
// the console and the subscriber's app share one connection when they run side by side
addEventListener("storage", (e) => {
  if (e.key === KEY) Object.assign(settings, stored());
});

export function serverUrl(path: string, params: Record<string, string> = {}): string {
  const url = new URL(settings.baseUrl.replace(/\/+$/, "") + path);
  for (const [k, v] of Object.entries({ token: settings.token, ...params })) url.searchParams.set(k, v);
  return url.toString();
}

const PROBLEMS: Record<number, string> = {
  401: "Sai mã truy cập. Nhập lại mã trong phần “Kết nối máy chủ”.",
  404: "Máy chủ không còn giữ cuộc gọi này.",
  413: "Ảnh quá lớn. Hãy cắt bớt hoặc chụp lại ở độ phân giải thấp hơn.",
  415: "Không mở được ảnh này. Hãy dùng ảnh PNG hoặc JPEG.",
  503: "Máy chủ này chưa bật phần kiểm tra ảnh. Hãy báo người quản trị cài thêm, hoặc kết nối máy chủ khác.",
};

async function request<T>(path: string, params?: Record<string, string>, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(serverUrl(path, params), init);
  } catch {
    throw new Error("Không kết nối được máy chủ. Kiểm tra mạng và địa chỉ trong phần “Kết nối máy chủ”, rồi thử lại.");
  }
  if (!r.ok) throw new Error(PROBLEMS[r.status] ?? `Máy chủ báo lỗi ${r.status}.`);
  return r.json();
}

const call = (id: string) => `/calls/${encodeURIComponent(id)}`;
const POST = { method: "POST" };

export const health = () => request<Health>("/health");
export const listCalls = (filter?: { callee: string }) => request<CallRow[]>("/calls", filter);
export const getCall = (id: string) => request<CallSummary>(call(id));
export const reportCall = (id: string) => request<CallRow>(`${call(id)}/report`, {}, POST);
export const decideCall = (id: string, value: Decision) =>
  request<CallRow>(`${call(id)}/decision`, { value }, POST);

const MAX_BYTES = 5 * 1024 * 1024;
const MAX_PIXELS = 25_000_000;

export async function checkImage(file: Blob): Promise<ImageResult> {
  const body = await fit(file);
  return request("/check/image", {}, { ...POST, headers: { "Content-Type": body.type }, body });
}

/** The server takes PNG or JPEG up to 5 MiB and 25 megapixels: redraw anything else, such as a big phone photo. */
async function fit(file: Blob): Promise<Blob> {
  const image = await createImageBitmap(file).catch(() => {
    throw new Error(PROBLEMS[415]);
  });
  const small = file.size <= MAX_BYTES && image.width * image.height <= MAX_PIXELS;
  if (small && /^image\/(png|jpeg)$/.test(file.type)) return file;
  const scale = Math.min(1, 2400 / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "white"; // JPEG has no transparency: it would turn black
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done, fail) =>
    canvas.toBlob((b) => (b ? done(b) : fail(new Error(PROBLEMS[415]))), "image/jpeg", 0.9),
  );
}
