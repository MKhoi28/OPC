// The live_app server contract (OPC repo, SPEC-live-app.md "API contract"). Keep in sync with it.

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
  transcript?: string; // "ok" windows only
  window_risk?: number;
  flags?: Flag[];
  error?: string;
}

/** One row of GET /calls. */
export interface CallRow {
  call_id: string;
  caller: string | null;
  callee: string | null;
  active: boolean;
  max_call_risk: number;
  alert_at_s: number | null; // not null = the call alerted (call_risk reached 75)
  started_at: number; // unix seconds
  duration_s: number;
  hooks: Hook[];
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
