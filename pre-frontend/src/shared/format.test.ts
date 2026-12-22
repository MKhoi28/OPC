import assert from "node:assert/strict";
import { test } from "node:test";
import { clock, duration, flagText, highlight, hookNames, level, needsReview, sortQueue, when } from "./format.ts";
import { toPcm16 } from "./pcm.ts";
import type { CallRow } from "./types.ts";

const row = (over: Partial<CallRow> = {}): CallRow => ({
  call_id: "c", caller: "0901", callee: "0987", active: false, max_call_risk: 10, alert_at_s: null,
  started_at: 100, duration_s: 65, hooks: [], reported: false, decision: null, ...over,
});

test("the queue puts running alerts first and decided calls last", () => {
  const rows = [
    row({ call_id: "quiet", started_at: 900 }),
    row({ call_id: "decided", started_at: 800, alert_at_s: 6, decision: "reviewed" }),
    row({ call_id: "alerted", started_at: 300, alert_at_s: 6 }),
    row({ call_id: "reported", started_at: 400, reported: true }),
    row({ call_id: "running", started_at: 200, active: true }),
    row({ call_id: "running-alert", started_at: 100, active: true, alert_at_s: 4 }),
  ];
  assert.deepEqual(
    sortQueue(rows).map((r) => r.call_id),
    ["running-alert", "running", "reported", "alerted", "quiet", "decided"],
  );
  assert.deepEqual(rows.filter(needsReview).map((r) => r.call_id), ["alerted", "reported", "running", "running-alert"]);
});

test("highlight marks flagged phrases and skips missing or overlapping ones", () => {
  const parts = highlight("anh chuyển tiền ngay nhé", [
    { phrase: "chuyển tiền", hook: "money_transfer", score: 0.9 },
    { phrase: "tiền ngay", hook: "urgency", score: 0.8 }, // overlaps
    { phrase: "không có", hook: "secrecy", score: 0.5 }, // not in the text
    { phrase: "", hook: "secrecy", score: 0.5 },
    { phrase: "nhé", hook: "urgency", score: 0.5 },
  ]);
  assert.deepEqual(parts, [
    { text: "anh " }, { text: "chuyển tiền", hook: "money_transfer" }, { text: " ngay " }, { text: "nhé", hook: "urgency" },
  ]);
  assert.deepEqual(highlight(""), []);
  const words = highlight("dạ đúng rồi ạ", [{ phrase: "ạ", hook: "urgency", score: 0.5 }]);
  assert.deepEqual(words, [{ text: "dạ đúng rồi " }, { text: "ạ", hook: "urgency" }]);
});

test("words for hooks, flags and risk", () => {
  assert.deepEqual(hookNames(["secrecy", "none", "secrecy"]), ["Yêu cầu giữ bí mật"]);
  assert.equal(flagText({ code: "brand_new_code", message: "From the server.", alert: false }), "From the server.");
  assert.deepEqual([39, 40, 74, 75].map(level), ["low", "watch", "watch", "high"]);
});

test("times", () => {
  assert.equal(clock(65.9), "1:05");
  assert.equal(duration(59.6), "1 phút 0 giây");
  assert.equal(duration(9.4), "9 giây");
  const noon = new Date(2026, 11, 22, 12, 5);
  assert.equal(when(noon.getTime() / 1000, noon), "12:05");
  assert.equal(when(noon.getTime() / 1000, new Date(2026, 11, 23)), "12:05 ngày 22/12");
});

test("PCM16 conversion scales and clips", () => {
  assert.deepEqual([...toPcm16(new Float32Array([0, 1, -1, 2, -2, 0.5]))], [0, 32767, -32768, 32767, -32768, 16384]);
});
