export type CallStatus = "safe" | "warning" | "unanalyzed";

export interface PastCallRecord {
  id: string;
  timestamp: string;
  duration: string;
  callType: "incoming" | "outgoing" | "missed";
  status: CallStatus;
  statusText: string;
  riskScore: number; // 0 - 100
  category?: string;
  summary: string;
  reasons: string[];
}

export interface DialProfile {
  caller: string;
  contactName?: string;
  formattedNumber?: string;
  isBlocked: boolean;
  isContact: boolean;
  overallStatus: CallStatus;
  overallRiskScore: number; // 0 - 100
  conclusionTitle: string;
  conclusionSummary: string;
  conclusionRecommendation: string;
  threatBadges: string[];
  totalCalls: number;
  totalDurationText: string;
  lastCallTimestamp: string;
  pastCalls: PastCallRecord[];
}

export interface CallLog {
  id: string;
  caller: string;
  timestamp: string;
  status: CallStatus;
  statusText: string;
  riskScore: number; // 0 - 100
  duration: string;
  callType: "incoming" | "outgoing" | "missed";
  category?: string;
  reasons?: string[];
  summary?: string;
}


