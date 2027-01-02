// Server data to words on the screen, and the order of the review queue.
import type { CallRow, Flag, Hook, ImageFlag, ImageResult, MessageResult } from "./types";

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
  fake_login: "Trang này mạo danh ngân hàng hoặc cơ quan để lấy mật khẩu, mã OTP hoặc số thẻ.",
  asks_secret: "Trang này đòi mật khẩu, mã OTP hoặc số thẻ. Chỉ nhập nếu bạn chắc chắn biết trang này.",
  unopened: "Không mở thử được trang này, nên chưa biết bên trong có gì.",
  unseen: "Trang này giấu nội dung với phần mở thử, nên chưa biết bên trong có gì.",
};
export const flagText = (f: ImageFlag) => FLAGS[f.code] ?? f.message;

export type Level = "high" | "watch" | "low";
export const level = (risk: number): Level => (risk >= ALERT_AT ? "high" : risk >= 40 ? "watch" : "low");

export type Tone = "alarm" | "watch" | "calm" | "plain";

const CALL_BACK = {
  tone: "watch" as const,
  title: "Cần xem kỹ trước khi tin",
  advice: "Có người hỏi tiền hoặc mã OTP. Hãy gọi họ theo số bạn đã lưu để hỏi lại, đừng hỏi qua tin nhắn.",
};

/** The headline for a checked image: how worried to be, and what to do next. */
export function imageVerdict(r: ImageResult, operator = false): { tone: Tone; title: string; advice: string } {
  const links = [...r.links, ...r.qr_codes.flatMap((q) => q.link ?? [])];
  if (r.alert || links.some((l) => l.alert)) // a link can turn out bad once it is opened
    return operator
      ? {
          tone: "alarm",
          title: "Nguy cơ lừa đảo cao, chuyển quản trị viên xử lý",
          advice: "TraceOn không tự chặn. Nhân viên quyết định bước tiếp theo.",
        }
      : {
          tone: "alarm",
          title: "Ảnh này có dấu hiệu lừa đảo",
          advice: "Đừng chuyển tiền, đừng mở liên kết và đừng đọc mã OTP cho ai.",
        };
  if (!r.text && !r.qr_codes.length)
    return {
      tone: "plain",
      title: "Không đọc được chữ hay mã QR nào",
      advice: "Hãy chụp lại rõ hơn, để cả mã QR nằm trong ảnh.",
    };
  if (r.asks) return CALL_BACK;
  const flagged = [...links, ...r.qr_codes].some((x) => x.flags.length);
  if (flagged || level(r.text_risk ?? 0) !== "low")
    return { tone: "watch", title: "Cần xem kỹ trước khi tin", advice: "Có vài điểm đáng ngờ bên dưới." };
  if (r.text && r.text_risk === null)
    return {
      tone: "watch",
      title: "Cần xem kỹ trước khi tin",
      advice: "TraceOn chỉ chấm được tin nhắn tiếng Việt. Hãy tự đọc kỹ, nhất là khi ảnh đòi tiền hoặc mã OTP.",
    };
  // the server has no rule for these codes, so "no sign of a scam" would claim a check nobody made
  if (!r.text && r.qr_codes.every((q) => q.type === "other"))
    return {
      tone: "plain",
      title: "TraceOn không đánh giá được loại mã này",
      advice: "Chỉ kiểm tra được mã chuyển tiền và mã mở liên kết. Hãy đọc nội dung bên dưới trước khi dùng mã.",
    };
  return {
    tone: "calm",
    title: "Chưa thấy dấu hiệu lừa đảo",
    advice: r.qr_codes.some((q) => q.vietqr)
      ? "Kết quả này có thể sót. Hãy kiểm tra đúng tên và số tài khoản người nhận trước khi chuyển tiền."
      : "Kết quả này có thể sót. Nếu vẫn nghi ngờ, hãy gọi số chính thức để hỏi lại.",
  };
}

/** The same for a chat; `short` is for the list. */
export function messageVerdict(r: MessageResult | null): { tone: Tone; title: string; short: string; advice: string } {
  if (r?.alert || r?.links.some((l) => l.alert))
    return {
      tone: "alarm",
      title: "Có dấu hiệu lừa đảo",
      short: "Có dấu hiệu lừa đảo",
      advice: "Đừng chuyển tiền, đừng mở liên kết và đừng đọc mã OTP cho ai.",
    };
  if (r?.asks) return { ...CALL_BACK, short: "Hỏi tiền hoặc mã OTP" };
  if (r && (level(r.risk) !== "low" || r.links.some((l) => l.flags.length)))
    return {
      tone: "watch",
      title: "Cần xem kỹ trước khi tin",
      short: "Cần xem kỹ",
      advice: "Có vài điểm đáng ngờ. Hãy gọi số chính thức để hỏi lại trước khi làm theo.",
    };
  if (!r || (r.risk === 0 && !r.reasons.length))
    return {
      tone: "plain",
      title: "Chưa đủ để đánh giá",
      short: "Chưa đánh giá",
      advice: "TraceOn chỉ chấm được tin nhắn tiếng Việt từ 8 từ trở lên.",
    };
  return {
    tone: "calm",
    title: "Chưa thấy dấu hiệu lừa đảo",
    short: "Chưa thấy dấu hiệu",
    advice: "Kết quả này có thể sót. Nếu vẫn nghi ngờ, hãy gọi số chính thức để hỏi lại.",
  };
}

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

/** For lists: "Hôm nay, 8:30", "Hôm qua, 19:54", "22/12, 19:54". */
export function whenShort(unix: number, now = new Date()): string {
  const d = new Date(unix * 1000);
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  const day =
    d.toDateString() === now.toDateString()
      ? "Hôm nay"
      : d.toDateString() === yesterday.toDateString()
        ? "Hôm qua"
        : `${d.getDate()}/${d.getMonth() + 1}`;
  return `${day}, ${clock(d.getHours() * 60 + d.getMinutes())}`;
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
