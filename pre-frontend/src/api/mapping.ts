// Server data -> what the screens show. Only things the server really measures: no invented fields.
import type { CallLog, DialProfile, PastCallRecord } from "../types/call";
import type { CallRow, Flag, Hook } from "./types";

export const HOOK_LABELS: Record<Hook, string> = {
  none: "",
  authority_impersonation: "Mạo danh cơ quan chức năng",
  urgency: "Hối thúc, tạo áp lực thời gian",
  fear_of_loss: "Đe doạ, gây hoảng sợ",
  credential_request: "Hỏi thông tin bảo mật (OTP, tài khoản)",
  money_transfer: "Yêu cầu chuyển tiền",
  secrecy: "Yêu cầu giữ bí mật",
  reward_lure: "Dụ dỗ bằng phần thưởng",
};

export const reasons = (hooks: Hook[]) => hooks.map((h) => HOOK_LABELS[h]).filter(Boolean);

function queueTier(r: CallRow): number {
  if (r.active && r.alert_at_s !== null) return 0;
  if (r.active) return 1;
  if (r.alert_at_s !== null || r.max_call_risk >= 75) return 2;
  return 3;
}

/** Pin active/alerted/high-risk calls first, then newest first. */
export function sortCallsForQueue(rows: CallRow[]): CallRow[] {
  return [...rows].sort((a, b) => {
    const tierDiff = queueTier(a) - queueTier(b);
    return tierDiff !== 0 ? tierDiff : b.started_at - a.started_at;
  });
}

export function formatDuration(s: number): string {
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return m ? `${m} phút ${sec} giây` : `${sec} giây`;
}

export function formatTime(unix: number, now = new Date()): string {
  const d = new Date(unix * 1000);
  const hm = `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
  if (d.toDateString() === now.toDateString()) return `Hôm nay, ${hm}`;
  return `${d.getDate()}/${d.getMonth() + 1}, ${hm}`;
}

function verdict(r: CallRow): Pick<CallLog, "status" | "statusText"> {
  if (r.alert_at_s !== null) return { status: "warning", statusText: "Có dấu hiệu\nbất thường" };
  if (r.active) return { status: "unanalyzed", statusText: "Đang phân tích…" };
  return { status: "safe", statusText: "Không có dấu hiệu\nbất thường" };
}

function summaryText(r: CallRow): string {
  const found = reasons(r.hooks);
  if (r.alert_at_s !== null) return `TraceOn phát hiện: ${found.join(", ").toLowerCase()}.`;
  if (r.active) return "Cuộc gọi đang được phân tích.";
  return "Không phát hiện chiêu trò lừa đảo trong cuộc gọi.";
}

export function toCallLog(r: CallRow): CallLog {
  return {
    id: r.call_id,
    caller: r.caller ?? "Số ẩn",
    timestamp: formatTime(r.started_at),
    ...verdict(r),
    riskScore: r.max_call_risk,
    duration: formatDuration(r.duration_s),
    callType: "incoming",
    reasons: reasons(r.hooks),
    summary: summaryText(r),
  };
}

/** One number's profile, built from the subscriber's own calls with it (rows newest first). */
export function toDialProfile(caller: string, rows: CallRow[]): DialProfile {
  const mine = rows.filter((r) => (r.caller ?? "Số ẩn") === caller);
  const logs = mine.map(toCallLog);
  const warned = mine.some((r) => r.alert_at_s !== null);
  const found = [...new Set(mine.flatMap((r) => reasons(r.hooks)))];
  const pastCalls: PastCallRecord[] = logs.map((l) => ({
    ...l,
    summary: l.summary ?? "",
    reasons: l.reasons ?? [],
  }));
  return {
    caller,
    isBlocked: false,
    isContact: false,
    overallStatus: warned ? "warning" : logs.every((l) => l.status === "unanalyzed") ? "unanalyzed" : "safe",
    overallRiskScore: Math.max(0, ...mine.map((r) => r.max_call_risk)),
    conclusionTitle: "",
    conclusionSummary: warned
      ? `Số này có cuộc gọi bị TraceOn cảnh báo: ${found.join(", ").toLowerCase()}.`
      : "Chưa phát hiện dấu hiệu lừa đảo trong các cuộc gọi từ số này.",
    conclusionRecommendation: warned
      ? "Không chuyển tiền, không đọc mã OTP. Bạn có thể báo cáo số này cho nhà mạng."
      : "",
    threatBadges: found,
    totalCalls: mine.length,
    totalDurationText: formatDuration(mine.reduce((t, r) => t + r.duration_s, 0)),
    lastCallTimestamp: logs[0]?.timestamp ?? "",
    pastCalls,
  };
}

/** Split a window's transcript into plain and flagged parts, for highlighting. */
export function highlight(text: string, flags: Flag[] = []): { text: string; hook?: Hook }[] {
  const marks: { start: number; end: number; hook: Hook }[] = [];
  for (const f of flags) {
    const start = text.indexOf(f.phrase);
    const overlaps = marks.some((m) => start < m.end && start + f.phrase.length > m.start);
    if (start >= 0 && f.phrase && !overlaps) marks.push({ start, end: start + f.phrase.length, hook: f.hook });
  }
  marks.sort((a, b) => a.start - b.start);
  const parts: { text: string; hook?: Hook }[] = [];
  let at = 0;
  for (const m of marks) {
    if (m.start > at) parts.push({ text: text.slice(at, m.start) });
    parts.push({ text: text.slice(m.start, m.end), hook: m.hook });
    at = m.end;
  }
  if (at < text.length) parts.push({ text: text.slice(at) });
  return parts;
}
