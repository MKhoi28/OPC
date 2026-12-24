// Server data to words on the screen, and the order of the review queue.
import type { CallRow, Flag, Hook, ImageFlag } from "./types";

export const ALERT_AT = 75; // the server decides on alerts; this only places the line and the colours

export const HOOKS: Record<Exclude<Hook, "none">, string> = {
  authority_impersonation: "Mạo danh cơ quan chức năng",
  urgency: "Hối thúc làm ngay",
  fear_of_loss: "Đe doạ gây hoảng sợ",
  credential_request: "Hỏi mã OTP hoặc thông tin bảo mật",
  money_transfer: "Yêu cầu chuyển tiền",
  secrecy: "Yêu cầu giữ bí mật",
  reward_lure: "Dụ dỗ bằng phần thưởng",
};

export function hookNames(hooks: Hook[]): string[] {
  return [...new Set(hooks)].flatMap((h) => (h === "none" ? [] : [HOOKS[h]]));
}

const FLAGS: Record<string, string> = {
  blocklisted: "Trang này nằm trong danh sách lừa đảo của ChongLuaDao.",
  app_download: "Liên kết này tải về một ứng dụng hoặc chương trình.",
  vietqr_bad_checksum: "Mã chuyển tiền đã bị sửa sau khi tạo.",
  scam_text: "Nội dung chuyển khoản giống lời lừa đảo.",
  brand_mismatch: "Dùng tên ngân hàng hoặc cơ quan, nhưng không phải trang chính thức.",
  shortener: "Liên kết rút gọn, che mất địa chỉ thật.",
  ip_host: "Địa chỉ chỉ là một dãy số, không phải tên trang web.",
  punycode: "Địa chỉ dùng chữ cái trông giống chữ khác để đánh lừa.",
};
export const flagText = (f: ImageFlag) => FLAGS[f.code] ?? f.message;

export type Level = "high" | "watch" | "low";
export const level = (risk: number): Level => (risk >= ALERT_AT ? "high" : risk >= 40 ? "watch" : "low");

export const needsReview = (r: CallRow) =>
  r.active || ((r.alert_at_s !== null || r.reported) && r.decision === null);

function urgency(r: CallRow): number {
  if (r.alert_at_s !== null && r.active) return 0;
  if (r.active) return 1;
  return needsReview(r) ? 2 : 3;
}
/** Alerted calls still running, then other running calls, then what waits for a decision. */
export const sortQueue = (rows: CallRow[]) =>
  [...rows].sort((a, b) => urgency(a) - urgency(b) || b.started_at - a.started_at);

export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export function duration(seconds: number): string {
  const s = Math.round(seconds);
  return s < 60 ? `${s} giây` : `${Math.floor(s / 60)} phút ${s % 60} giây`;
}

export function when(unix: number, now = new Date()): string {
  const d = new Date(unix * 1000);
  const time = clock(d.getHours() * 60 + d.getMinutes());
  return d.toDateString() === now.toDateString() ? time : `${time} ngày ${d.getDate()}/${d.getMonth() + 1}`;
}

/** Where `phrase` stands as whole words: "ạ" is not in "dạ". */
function findWords(text: string, phrase: string, from: number): number {
  const letter = (c = "") => /[\p{L}\p{M}\p{N}]/u.test(c);
  let i = text.indexOf(phrase, from);
  while (i >= 0 && (letter(text[i - 1]) || letter(text[i + phrase.length]))) i = text.indexOf(phrase, i + 1);
  return i;
}

/** Split a transcript into plain and flagged parts. Flags are whole words, in spoken order. */
export function highlight(text: string, flags: Flag[] = []): { text: string; hook?: Hook }[] {
  const parts: { text: string; hook?: Hook }[] = [];
  let at = 0;
  for (const { phrase, hook } of flags) {
    const start = phrase ? findWords(text, phrase, at) : -1;
    if (start < 0) continue;
    if (start > at) parts.push({ text: text.slice(at, start) });
    at = start + phrase.length;
    parts.push({ text: phrase, hook });
  }
  if (at < text.length) parts.push({ text: text.slice(at) });
  return parts;
}
