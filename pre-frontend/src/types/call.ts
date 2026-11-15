export type CallStatus = "safe" | "warning" | "unanalyzed";

export interface AudioAnalysis {
  voiceType: string;
  deepfakeScore: number; // 0 - 100
  acousticTraits?: string[];
  backgroundNoise?: string;
  transcriptionSnippet?: string;
}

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
  audioAnalysis?: AudioAnalysis;
}

export interface DialProfile {
  caller: string;
  contactName?: string;
  formattedNumber?: string;
  carrier?: string;
  location?: string;
  isBlocked: boolean;
  isContact: boolean;
  communityReportsCount?: number;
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


