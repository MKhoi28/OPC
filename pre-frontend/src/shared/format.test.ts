import assert from "node:assert/strict";
import { test } from "node:test";
import { clock, duration, flagText, highlight, hookNames, imageVerdict, level, messageVerdict, needsReview, sortQueue, when, whenShort } from "./format.ts";
import { toPcm16 } from "./pcm.ts";
import type { CallRow, ImageResult, LinkCheck, MessageResult, QrCode } from "./types.ts";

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

test("the verdict on a checked image never sounds safer than the check was", () => {
  const image = (over: Partial<ImageResult> = {}): ImageResult => ({
    alert: false, qr_codes: [], text: null, text_risk: null, reasons: [], links: [], ...over,
  });
  const code = (type: QrCode["type"], over: Partial<QrCode> = {}): QrCode => ({
    type, data: "x", link: null, vietqr: null, flags: [], alert: false, ...over,
  });
  const vietqr = {
    bank: "ACB", bin: "970416", account: "1", name: null, amount: null, currency: "VND", note: null, checksum_ok: true,
  };
  const shortened: LinkCheck = {
    url: "bit.ly/a", host: "bit.ly", flags: [{ code: "shortener", message: "", alert: false }], alert: false,
  };
  const tone = (over: Partial<ImageResult>) => imageVerdict(image(over)).tone;

  assert.equal(tone({}), "plain"); // nothing found
  assert.equal(tone({ alert: true, text: "a", text_risk: 90 }), "alarm");
  assert.deepEqual([39, 40, 74].map((text_risk) => tone({ text: "a", text_risk })), ["calm", "watch", "watch"]);
  assert.equal(tone({ text: "a" }), "watch"); // read, but not scored
  assert.match(imageVerdict(image({ text: "a" })).advice, /tiếng Việt/);
  assert.equal(tone({ text: "a", text_risk: 1, links: [shortened] }), "watch");
  assert.equal(tone({ qr_codes: [code("link", { link: shortened })] }), "watch");
  const fake = { ...shortened, alert: true, opened: true }; // found bad by opening it, after the image was checked
  assert.equal(tone({ qr_codes: [code("link", { link: fake })] }), "alarm");
  assert.equal(tone({ text: "a", text_risk: 1, links: [fake] }), "alarm");
  assert.equal(tone({ text: "a", text_risk: 1, asks: true }), "watch"); // never "no sign of a scam"
  assert.equal(tone({ text: "a", text_risk: 90, alert: true, asks: true }), "alarm");
  assert.equal(tone({ qr_codes: [code("other"), code("other")] }), "plain"); // no rule looked at these
  assert.equal(tone({ qr_codes: [code("other"), code("vietqr", { vietqr })] }), "calm");
  assert.match(imageVerdict(image({ qr_codes: [code("vietqr", { vietqr })] })).advice, /tên và số tài khoản/);
  assert.match(imageVerdict(image({ alert: true }), true).title, /chuyển quản trị viên/);
});

test("a chat's verdict", () => {
  const link = (code: string): LinkCheck => ({ url: "a.vn", host: "a.vn", flags: [{ code, message: "", alert: false }], alert: false });
  const tone = (risk: number, over: Partial<MessageResult> = {}) =>
    messageVerdict({ alert: false, risk, reasons: [{ phrase: "a", score: 1 }], links: [], ...over }).tone;
  assert.equal(messageVerdict(null).tone, "plain");
  assert.equal(tone(0, { reasons: [] }), "plain"); // not scored
  assert.equal(tone(0, { reasons: [], links: [link("shortener")] }), "watch");
  assert.deepEqual([1, 39, 40, 74].map((risk) => tone(risk)), ["calm", "calm", "watch", "watch"]);
  assert.equal(tone(0, { alert: true, reasons: [] }), "alarm"); // a link alone
  assert.deepEqual([0, 37].map((risk) => tone(risk, { asks: true })), ["watch", "watch"]);
  assert.equal(tone(90, { alert: true, asks: true }), "alarm");
});

test("times", () => {
  assert.equal(clock(65.9), "1:05");
  assert.equal(duration(59.6), "1 phút 0 giây");
  assert.equal(duration(9.4), "9 giây");
  const noon = new Date(2026, 11, 22, 12, 5);
  assert.equal(when(noon.getTime() / 1000, noon), "12:05");
  assert.equal(when(noon.getTime() / 1000, new Date(2026, 11, 23)), "12:05 ngày 22/12");
  const at = (day: number) => whenShort(noon.getTime() / 1000, new Date(2026, 11, day, 0, 1));
  assert.deepEqual([22, 23, 24].map(at), ["Hôm nay, 12:05", "Hôm qua, 12:05", "22/12, 12:05"]);
});

test("PCM16 conversion scales and clips", () => {
  assert.deepEqual([...toPcm16(new Float32Array([0, 1, -1, 2, -2, 0.5]))], [0, 32767, -32768, 32767, -32768, 16384]);
});
