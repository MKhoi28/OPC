import type { CallLog, DialProfile } from "../types/call";

export const initialCallLogs: CallLog[] = [
  {
    id: "call-1",
    caller: "+84900000000",
    timestamp: "Hôm nay, 8:30",
    status: "safe",
    statusText: "Không có dấu hiệu\nbất thường",
    riskScore: 2,
    duration: "1 phút 45 giây",
    callType: "incoming",
    category: "Liên lạc thông thường",
    reasons: [
      "Không phát hiện mẫu câu lừa đảo",
      "Âm điệu tự nhiên, không có dấu hiệu deepfake",
      "Số điện thoại có độ tin cậy cao",
    ],
    summary: "Cuộc gọi trao đổi công việc thường ngày, không chứa yêu cầu tài chính hoặc thông tin cá nhân nhạy cảm.",
  },
  {
    id: "call-2",
    caller: "Vợ ❤️",
    timestamp: "Hôm qua, 19:54",
    status: "safe",
    statusText: "Không có dấu hiệu\nbất thường",
    riskScore: 0,
    duration: "4 phút 12 giây",
    callType: "incoming",
    category: "Người thân trong danh bạ",
    reasons: [
      "Liên hệ đã xác thực trong danh bạ",
      "Giọng nói khớp với hồ sơ giọng quen thuộc",
    ],
    summary: "Cuộc gọi gia đình thường lệ, xác nhận an toàn tuyệt đối.",
  },
  {
    id: "call-3",
    caller: "+84336699000",
    timestamp: "Hôm qua, 19:54",
    status: "unanalyzed",
    statusText: "Chưa được\nphân tích",
    riskScore: 15,
    duration: "12 giây",
    callType: "missed",
    category: "Cuộc gọi nhỡ / quá ngắn",
    reasons: [
      "Thời lượng cuộc gọi dưới 15 giây không đủ mẫu âm thanh",
      "Số chưa có trong cơ sở dữ liệu báo cáo rủi ro",
    ],
    summary: "Cuộc gọi ngắn hoặc nhỡ chuông. TraceOn chưa đủ dữ liệu để đưa ra kết luận phân tích.",
  },
  {
    id: "call-4",
    caller: "+84321012300",
    timestamp: "Hôm qua, 19:54",
    status: "warning",
    statusText: "Có dấu hiệu\nbất thường",
    riskScore: 89,
    duration: "3 phút 10 giây",
    callType: "incoming",
    category: "Mạo danh cơ quan tư pháp",
    reasons: [
      "Từ khóa nghi vấn: 'Lệnh bắt tạm giam', 'Viện kiểm sát', 'Chuyển tiền bảo lãnh'",
      "Đặc trưng giọng nói AI tổng hợp (TTS / Voice clone)",
      "Số thuê bao nằm trong danh sách đen bị cộng đồng cảnh báo",
    ],
    summary: "Cảnh báo khẩn cấp: Đối tượng có kịch bản đe dọa tố tụng và yêu cầu chuyển tiền vào tài khoản chỉ định.",
  },
  {
    id: "call-5",
    caller: "+84248248248",
    timestamp: "Hôm qua, 19:54",
    status: "warning",
    statusText: "Có dấu hiệu\nbất thường",
    riskScore: 78,
    duration: "2 phút 05 giây",
    callType: "incoming",
    category: "Lừa đảo trúng thưởng / Đầu tư",
    reasons: [
      "Mẫu câu tiếp thị độc hại: 'Tài khoản quốc tế', 'Nhận quà tri ân không cần cọc'",
      "Kêu gọi truy cập liên kết lạ (smishing / phishing)",
    ],
    summary: "Phát hiện dấu hiệu dụ dỗ tham gia sàn giao dịch ảo trái phép.",
  },
  {
    id: "call-6",
    caller: "+84988776655",
    timestamp: "2 ngày trước",
    status: "safe",
    statusText: "Không có dấu hiệu\nbất thường",
    riskScore: 5,
    duration: "35 giây",
    callType: "incoming",
    category: "Giao hàng Shipper",
    reasons: ["Không có dấu hiệu gian lận"],
    summary: "Cuộc gọi giao bưu phẩm thông thường.",
  },
  {
    id: "call-7",
    caller: "+842899991234",
    timestamp: "3 ngày trước",
    status: "warning",
    statusText: "Có dấu hiệu\nbất thường",
    riskScore: 94,
    duration: "1 phút 20 giây",
    callType: "incoming",
    category: "Mạo danh CSKH Viễn thông",
    reasons: [
      "Dọa khóa SIM sau 2 giờ nếu không cung cấp OTP",
      "Tín hiệu giả mạo định danh cuộc gọi (caller ID spoofing)",
    ],
    summary: "Cuộc gọi giả mạo nhà mạng yêu cầu cung cấp mã định danh bảo mật cá nhân.",
  },
];

export const dialProfilesData: Record<string, DialProfile> = {
  "+84321012300": {
    caller: "+84 321 012 300",
    formattedNumber: "+84 321 012 300",
    carrier: "Viettel Mobile",
    location: "Hà Nội, Việt Nam",
    isBlocked: false,
    isContact: false,
    communityReportsCount: 14,
    overallStatus: "warning",
    overallRiskScore: 89,
    conclusionTitle: "Có dấu hiệu bất thường",
    conclusionSummary:
      "Mạo danh cơ quan tư pháp và đe dọa truy tố nhằm yêu cầu chuyển tiền bảo lãnh.",
    conclusionRecommendation:
      "Khuyến cáo chặn số ngay lập tức. Tuyệt đối không chuyển tiền hay cung cấp thông tin cá nhân.",
    threatBadges: [],
    totalCalls: 3,
    totalDurationText: "5 phút 22 giây",
    lastCallTimestamp: "Hôm qua, 19:54",
    pastCalls: [
      {
        id: "call-4-sub-1",
        timestamp: "Hôm qua, 19:54",
        duration: "3 phút 10 giây",
        callType: "incoming",
        status: "warning",
        statusText: "Có dấu hiệu bất thường",
        riskScore: 89,
        category: "Mạo danh cơ quan tư pháp",
        summary:
          "Đối tượng tự xưng cán bộ điều tra thông báo có lệnh bắt và yêu cầu chuyển tiền bảo lãnh.",
        reasons: [
          "Từ khóa đe dọa tố tụng: 'Lệnh bắt tạm giam', 'Chuyển tiền bảo lãnh'",
          "Đặc trưng giọng máy tổng hợp (TTS)",
        ],
      },
      {
        id: "call-4-sub-2",
        timestamp: "3 ngày trước, 10:15",
        duration: "2 phút 04 giây",
        callType: "incoming",
        status: "warning",
        statusText: "Có dấu hiệu bất thường",
        riskScore: 82,
        category: "Thăm dò thông tin cá nhân",
        summary:
          "Thông báo bưu phẩm triệu tập và thúc ép xác nhận thông tin CCCD, tài khoản ngân hàng.",
        reasons: ["Khai thác dữ liệu cá nhân nhạy cảm"],
      },
      {
        id: "call-4-sub-3",
        timestamp: "1 tuần trước, 14:02",
        duration: "8 giây",
        callType: "missed",
        status: "unanalyzed",
        statusText: "Chưa được phân tích",
        riskScore: 40,
        category: "Cuộc gọi nháy máy",
        summary: "Cuộc gọi nhỡ không để lại lời nhắn.",
        reasons: ["Thời lượng quá ngắn"],
      },
    ],
  },

  "Vợ ❤️": {
    caller: "Vợ ❤️",
    contactName: "Vợ ❤️",
    formattedNumber: "+84 912 345 678",
    carrier: "Vinaphone",
    location: "TP. Hồ Chí Minh",
    isBlocked: false,
    isContact: true,
    communityReportsCount: 0,
    overallStatus: "safe",
    overallRiskScore: 0,
    conclusionTitle: "Không có dấu hiệu bất thường",
    conclusionSummary:
      "Liên hệ an toàn trong danh bạ gia đình. Giọng nói quen thuộc, không có dấu hiệu bất thường.",
    conclusionRecommendation: "",
    threatBadges: [],
    totalCalls: 3,
    totalDurationText: "11 phút 32 giây",
    lastCallTimestamp: "Hôm qua, 19:54",
    pastCalls: [
      {
        id: "call-2-sub-1",
        timestamp: "Hôm qua, 19:54",
        duration: "4 phút 12 giây",
        callType: "incoming",
        status: "safe",
        statusText: "Không có dấu hiệu bất thường",
        riskScore: 0,
        category: "Người thân trong danh bạ",
        summary: "Cuộc gọi gia đình thường lệ, trao đổi sinh hoạt hàng ngày.",
        reasons: ["Liên hệ đã xác thực trong danh bạ"],
      },
      {
        id: "call-2-sub-2",
        timestamp: "2 ngày trước, 12:20",
        duration: "1 phút 50 giây",
        callType: "incoming",
        status: "safe",
        statusText: "Không có dấu hiệu bất thường",
        riskScore: 0,
        category: "Người thân trong danh bạ",
        summary: "Trao đổi việc gia đình.",
        reasons: ["Giọng nói tự nhiên quen thuộc"],
      },
      {
        id: "call-2-sub-3",
        timestamp: "4 ngày trước, 18:45",
        duration: "5 phút 30 giây",
        callType: "outgoing",
        status: "safe",
        statusText: "Không có dấu hiệu bất thường",
        riskScore: 0,
        category: "Người thân trong danh bạ",
        summary: "Cuộc gọi đi liên lạc thông thường.",
        reasons: ["Cuộc gọi đi an toàn"],
      },
    ],
  },

  "+842899991234": {
    caller: "+84 28 9999 1234",
    formattedNumber: "+84 28 9999 1234",
    carrier: "Tổng đài giả mạo",
    location: "TP. Hồ Chí Minh",
    isBlocked: false,
    isContact: false,
    communityReportsCount: 27,
    overallStatus: "warning",
    overallRiskScore: 94,
    conclusionTitle: "Có dấu hiệu bất thường",
    conclusionSummary:
      "Mạo danh nhân viên viễn thông đe dọa khóa SIM và yêu cầu cung cấp mã OTP để chiếm đoạt tài khoản.",
    conclusionRecommendation:
      "Khuyến cáo chặn số. Tuyệt đối không cung cấp mã OTP cho bất kỳ ai qua điện thoại.",
    threatBadges: [],
    totalCalls: 2,
    totalDurationText: "2 phút 30 giây",
    lastCallTimestamp: "3 ngày trước, 14:15",
    pastCalls: [
      {
        id: "call-7-sub-1",
        timestamp: "3 ngày trước, 14:15",
        duration: "1 phút 20 giây",
        callType: "incoming",
        status: "warning",
        statusText: "Có dấu hiệu bất thường",
        riskScore: 94,
        category: "Mạo danh CSKH Viễn thông",
        summary: "Đe dọa khóa SIM sau 2 giờ và yêu cầu đọc mã OTP để chuẩn hóa thuê bao.",
        reasons: ["Yêu cầu cung cấp mã xác thực OTP", "Thúc ép thời gian"],
      },
      {
        id: "call-7-sub-2",
        timestamp: "5 ngày trước, 09:00",
        duration: "1 phút 10 giây",
        callType: "incoming",
        status: "warning",
        statusText: "Có dấu hiệu bất thường",
        riskScore: 91,
        category: "Giả mạo nợ cước viễn thông",
        summary: "Thông báo nợ cước và đe dọa phong tỏa tài sản.",
        reasons: ["Tạo áp lực nợ cước ảo"],
      },
    ],
  },

  "+84248248248": {
    caller: "+84 24 8248 248",
    formattedNumber: "+84 24 8248 248",
    carrier: "Số cố định",
    location: "Hà Nội, Việt Nam",
    isBlocked: false,
    isContact: false,
    communityReportsCount: 19,
    overallStatus: "warning",
    overallRiskScore: 78,
    conclusionTitle: "Có dấu hiệu bất thường",
    conclusionSummary:
      "Dấu hiệu lừa đảo mời gọi đầu tư tài chính quốc tế và tặng quà tri ân có phí.",
    conclusionRecommendation:
      "Khuyến cáo chặn số và không truy cập vào các đường dẫn gửi kèm.",
    threatBadges: [],
    totalCalls: 2,
    totalDurationText: "3 phút 45 giây",
    lastCallTimestamp: "Hôm qua, 19:54",
    pastCalls: [
      {
        id: "call-5-sub-1",
        timestamp: "Hôm qua, 19:54",
        duration: "2 phút 05 giây",
        callType: "incoming",
        status: "warning",
        statusText: "Có dấu hiệu bất thường",
        riskScore: 78,
        category: "Lừa đảo đầu tư",
        summary: "Mời tham gia sàn đầu tư cam kết lợi nhuận cao và tặng quà tri ân.",
        reasons: ["Mẫu câu tiếp thị lừa đảo", "Kêu gọi truy cập liên kết lạ"],
      },
      {
        id: "call-5-sub-2",
        timestamp: "4 ngày trước, 16:30",
        duration: "1 phút 40 giây",
        callType: "incoming",
        status: "warning",
        statusText: "Có dấu hiệu bất thường",
        riskScore: 75,
        category: "Quà tặng tri ân giả mạo",
        summary: "Tặng quà miễn phí nhưng yêu cầu trả phí vận chuyển cao.",
        reasons: ["Mô hình quà tri ân thu phí khống"],
      },
    ],
  },

  "+84336699000": {
    caller: "+84 336 699 000",
    formattedNumber: "+84 336 699 000",
    carrier: "Viettel Mobile",
    location: "Chưa xác định",
    isBlocked: false,
    isContact: false,
    communityReportsCount: 1,
    overallStatus: "unanalyzed",
    overallRiskScore: 15,
    conclusionTitle: "Chưa được phân tích",
    conclusionSummary:
      "Thời lượng cuộc gọi dưới 15 giây, chưa đủ dữ liệu âm thanh để đưa ra kết luận phân tích.",
    conclusionRecommendation:
      "Cảnh giác nếu số này gọi lại. Không cung cấp thông tin cá nhân cho người lạ.",
    threatBadges: [],
    totalCalls: 2,
    totalDurationText: "18 giây",
    lastCallTimestamp: "Hôm qua, 19:54",
    pastCalls: [
      {
        id: "call-3-sub-1",
        timestamp: "Hôm qua, 19:54",
        duration: "12 giây",
        callType: "missed",
        status: "unanalyzed",
        statusText: "Chưa được phân tích",
        riskScore: 15,
        category: "Cuộc gọi nhỡ",
        summary: "Cuộc gọi ngắn hoặc nhỡ chuông, không đủ mẫu âm thanh.",
        reasons: ["Thời lượng dưới 15 giây"],
      },
      {
        id: "call-3-sub-2",
        timestamp: "5 ngày trước, 11:05",
        duration: "6 giây",
        callType: "missed",
        status: "unanalyzed",
        statusText: "Chưa được phân tích",
        riskScore: 10,
        category: "Cuộc gọi nháy máy",
        summary: "Cuộc gọi nháy máy không để lại lời nhắn.",
        reasons: ["Thời lượng quá ngắn"],
      },
    ],
  },

  "+84900000000": {
    caller: "+84 900 000 000",
    formattedNumber: "+84 900 000 000",
    carrier: "Mobifone",
    location: "Đà Nẵng, Việt Nam",
    isBlocked: false,
    isContact: false,
    communityReportsCount: 0,
    overallStatus: "safe",
    overallRiskScore: 2,
    conclusionTitle: "Không có dấu hiệu bất thường",
    conclusionSummary:
      "Cuộc gọi trao đổi công việc thông thường, không chứa yêu cầu tài chính hay thông tin nhạy cảm.",
    conclusionRecommendation: "",
    threatBadges: [],
    totalCalls: 2,
    totalDurationText: "3 phút 57 giây",
    lastCallTimestamp: "Hôm nay, 8:30",
    pastCalls: [
      {
        id: "call-1-sub-1",
        timestamp: "Hôm nay, 8:30",
        duration: "1 phút 45 giây",
        callType: "incoming",
        status: "safe",
        statusText: "Không có dấu hiệu bất thường",
        riskScore: 2,
        category: "Liên lạc công việc",
        summary: "Trao đổi công việc thường ngày, không có dấu hiệu bất thường.",
        reasons: ["Không phát hiện mẫu câu lừa đảo"],
      },
      {
        id: "call-1-sub-2",
        timestamp: "4 ngày trước, 15:10",
        duration: "2 phút 12 giây",
        callType: "outgoing",
        status: "safe",
        statusText: "Không có dấu hiệu bất thường",
        riskScore: 0,
        category: "Liên lạc công việc",
        summary: "Cuộc gọi đi trao đổi tài liệu dự án.",
        reasons: ["Cuộc gọi đi bình thường"],
      },
    ],
  },

  "+84988776655": {
    caller: "+84 988 776 655",
    formattedNumber: "+84 988 776 655",
    carrier: "Viettel Mobile",
    location: "TP. Hồ Chí Minh",
    isBlocked: false,
    isContact: false,
    communityReportsCount: 0,
    overallStatus: "safe",
    overallRiskScore: 5,
    conclusionTitle: "Không có dấu hiệu bất thường",
    conclusionSummary:
      "Số liên hệ giao hàng (shipper) thông thường, nội dung xác nhận nhận bưu phẩm hợp lệ.",
    conclusionRecommendation: "",
    threatBadges: [],
    totalCalls: 2,
    totalDurationText: "1 phút 17 giây",
    lastCallTimestamp: "2 ngày trước",
    pastCalls: [
      {
        id: "call-6-sub-1",
        timestamp: "2 ngày trước, 11:20",
        duration: "35 giây",
        callType: "incoming",
        status: "safe",
        statusText: "Không có dấu hiệu bất thường",
        riskScore: 5,
        category: "Giao hàng Shipper",
        summary: "Shipper thông báo bưu phẩm đã đến, hẹn nhận hàng.",
        reasons: ["Không có dấu hiệu gian lận"],
      },
      {
        id: "call-6-sub-2",
        timestamp: "1 tuần trước, 09:45",
        duration: "42 giây",
        callType: "incoming",
        status: "safe",
        statusText: "Không có dấu hiệu bất thường",
        riskScore: 3,
        category: "Giao hàng Shipper",
        summary: "Xác nhận đơn hàng đã thanh toán trước.",
        reasons: ["Xác thực nội dung bưu tá"],
      },
    ],
  },
};

/**
 * Returns a complete DialProfile for a given caller string or CallLog object.
 * If pre-curated data exists, it uses it; otherwise it synthesizes a realistic DialProfile.
 */
export function getDialProfile(callOrCaller: CallLog | string): DialProfile {
  const callerKey = typeof callOrCaller === "string" ? callOrCaller : callOrCaller.caller;

  if (dialProfilesData[callerKey]) {
    return dialProfilesData[callerKey];
  }

  // Fallback dynamic synthesis if a new call log entry is provided
  if (typeof callOrCaller !== "string") {
    const call = callOrCaller;
    return {
      caller: call.caller,
      formattedNumber: call.caller,
      carrier: "",
      location: "",
      isBlocked: false,
      isContact: false,
      communityReportsCount: 0,
      overallStatus: call.status,
      overallRiskScore: call.riskScore,
      conclusionTitle:
        call.status === "warning"
          ? "Có dấu hiệu bất thường"
          : call.status === "safe"
          ? "Không có dấu hiệu bất thường"
          : "Chưa được phân tích",
      conclusionSummary:
        call.summary ||
        (call.status === "warning"
          ? "Phát hiện dấu hiệu bất thường trong cuộc gọi."
          : call.status === "safe"
          ? "Cuộc gọi an toàn, không có dấu hiệu bất thường."
          : "Chưa đủ dữ liệu để phân tích."),
      conclusionRecommendation:
        call.status === "warning"
          ? "Khuyến cáo cảnh giác hoặc chặn số này."
          : "",
      threatBadges: [],
      totalCalls: 1,
      totalDurationText: call.duration,
      lastCallTimestamp: call.timestamp,
      pastCalls: [
        {
          id: `${call.id}-p1`,
          timestamp: call.timestamp,
          duration: call.duration,
          callType: call.callType,
          status: call.status,
          statusText: call.statusText,
          riskScore: call.riskScore,
          category: call.category,
          summary: call.summary || "Cuộc gọi ghi nhận trong hệ thống.",
          reasons: call.reasons || [],
        },
      ],
    };
  }

  // Generic fallback
  return {
    caller: callerKey,
    formattedNumber: callerKey,
    carrier: "",
    location: "",
    isBlocked: false,
    isContact: false,
    communityReportsCount: 0,
    overallStatus: "safe",
    overallRiskScore: 0,
    conclusionTitle: "Không có dấu hiệu bất thường",
    conclusionSummary: "Không có dấu hiệu bất thường.",
    conclusionRecommendation: "",
    threatBadges: [],
    totalCalls: 1,
    totalDurationText: "1 phút",
    lastCallTimestamp: "Hôm nay",
    pastCalls: [],
  };
}



