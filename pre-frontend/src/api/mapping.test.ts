// node --test src/api/  (Node 23.6+ runs TypeScript directly)
import assert from "node:assert/strict";
import { test } from "node:test";
import { toPcm16 } from "./audio.ts";
import { formatDuration, highlight, sortCallsForQueue, toCallLog, toDialProfile } from "./mapping.ts";
import type { CallRow } from "./types.ts";

const row = (over: Partial<CallRow> = {}): CallRow => ({
  call_id: "c-1", caller: "0901", callee: "0987", active: false, max_call_risk: 10,
  alert_at_s: null, started_at: 1_763_000_000, duration_s: 65, hooks: [], ...over,
});

test("verdict follows the alert, not the risk number", () => {
  assert.equal(toCallLog(row({ max_call_risk: 68 })).status, "safe");
  assert.equal(toCallLog(row({ active: true })).status, "unanalyzed");
  const warn = toCallLog(row({ alert_at_s: 6, hooks: ["money_transfer", "none"] }));
  assert.equal(warn.status, "warning");
  assert.deepEqual(warn.reasons, ["Yêu cầu chuyển tiền"]);
});

test("profile only counts calls from that number", () => {
  const p = toDialProfile("0901", [row({ alert_at_s: 6, hooks: ["secrecy"] }), row({ caller: "0902" })]);
  assert.equal(p.totalCalls, 1);
  assert.equal(p.overallStatus, "warning");
  assert.deepEqual(p.threatBadges, ["Yêu cầu giữ bí mật"]);
});

test("durations", () => {
  assert.equal(formatDuration(65), "1 phút 5 giây");
  assert.equal(formatDuration(9.6), "10 giây");
});

test("highlight splits around flags and skips missing or overlapping ones", () => {
  const parts = highlight("anh chuyển tiền ngay nhé", [
    { phrase: "chuyển tiền", hook: "money_transfer", score: 0.9 },
    { phrase: "tiền ngay", hook: "urgency", score: 0.8 }, // overlaps: skipped
    { phrase: "không có", hook: "secrecy", score: 0.5 }, // not in the text
    { phrase: "nhé", hook: "urgency", score: 0.5 },
  ]);
  assert.deepEqual(parts, [
    { text: "anh " }, { text: "chuyển tiền", hook: "money_transfer" }, { text: " ngay " },
    { text: "nhé", hook: "urgency" },
  ]);
  assert.equal(parts.map((p) => p.text).join(""), "anh chuyển tiền ngay nhé");
});

test("PCM16 conversion clips and scales", () => {
  assert.deepEqual([...toPcm16(new Float32Array([0, 1, -1, 2, -2, 0.5]))], [0, 32767, -32768, 32767, -32768, 16384]);
});

test("sortCallsForQueue pins active alerted, active, then high-risk calls", () => {
  const safeNew = row({ call_id: "safe-new", started_at: 300, max_call_risk: 10 });
  const highRisk = row({ call_id: "high", started_at: 100, max_call_risk: 80, alert_at_s: 6 });
  const activeSafe = row({ call_id: "act-safe", started_at: 200, active: true, max_call_risk: 20 });
  const activeAlert = row({ call_id: "act-alert", started_at: 50, active: true, max_call_risk: 85, alert_at_s: 4 });
  const sorted = sortCallsForQueue([safeNew, highRisk, activeSafe, activeAlert]);
  assert.deepEqual(
    sorted.map((r) => r.call_id),
    ["act-alert", "act-safe", "high", "safe-new"],
  );
});
