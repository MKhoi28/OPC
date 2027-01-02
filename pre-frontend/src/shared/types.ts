// What the live_app server sends. Contracts: SPEC-live-app.md and SPEC-msg-check.md.

export type Hook =
  | "none"
  | "authority_impersonation"
  | "urgency"
  | "fear_of_loss"
  | "credential_request"
  | "money_transfer"
  | "secrecy"
  | "reward_lure";

export interface Flag {
  phrase: string;
  hook: Hook;
  score: number;
}

export interface WindowMsg {
  type: "window";
  status: "ok" | "silent" | "error";
  index: number;
  start_s: number;
  end_s: number;
  call_risk: number;
  transcript?: string; // "ok" windows only, like the two below
  window_risk?: number;
  flags?: Flag[];
  error?: string;
}

export type Decision = "escalated" | "reviewed";

/** One row of GET /calls. */
export interface CallRow {
  call_id: string;
  caller: string | null;
  callee: string | null;
  active: boolean;
  max_call_risk: number;
  alert_at_s: number | null; // set once, when the call's risk reaches 75
  started_at: number; // unix seconds
  duration_s: number;
  hooks: Hook[];
  reported: boolean; // by the subscriber
  decision: Decision | null; // by the operator
}

/** GET /calls/{id}, and the last WebSocket message of a call. */
export interface CallSummary extends CallRow {
  type: "summary";
  transcript: string;
  windows: WindowMsg[];
}

export type ServerMsg =
  | { type: "started"; call_id: string }
  | WindowMsg
  | { type: "alert"; at_s: number; call_risk: number }
  | { type: "lag"; behind_s: number }
  | CallSummary
  | { type: "error"; message: string };

export interface Health {
  status: string;
  model: string;
  device: string;
  window_s: number;
}

export interface ImageFlag {
  code: string; // new codes may appear: show `message` for one we don't know
  message: string;
  alert: boolean;
}

export interface LinkCheck {
  url: string;
  host: string;
  flags: ImageFlag[];
  alert: boolean;
  opened?: boolean; // the server has opened it: host and flags are those of the page it leads to
}

export interface VietQr {
  bank: string;
  bin: string;
  account: string;
  name: string | null;
  amount: number | null; // null: the payer types it in
  currency: string;
  note: string | null;
  checksum_ok: boolean;
}

export interface QrCode {
  type: "link" | "vietqr" | "other";
  data: string;
  link: LinkCheck | null;
  vietqr: VietQr | null;
  flags: ImageFlag[];
  alert: boolean;
}

/** The phone's check of a chat's latest messages (MessageAnalyzer.kt). */
export interface MessageResult {
  alert: boolean;
  risk: number; // 0 without reasons: not scored, too short or not Vietnamese
  reasons: { phrase: string; score: number }[];
  links: LinkCheck[];
  asks?: boolean; // a person asks for money or a code; missing in older results
}

export interface ImageResult {
  alert: boolean;
  qr_codes: QrCode[];
  text: string | null;
  text_risk: number | null; // null with a text: the server couldn't score it
  reasons: { phrase: string; score: number }[];
  links: LinkCheck[];
  asks?: boolean; // a person asks for money or a code; missing in older results
}
