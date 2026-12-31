/** Bản dịch của trang quản lý lộ trình (Admin). Cấu trúc giống dictionary.ts: key phẳng "a.b.c" → { vi, en }. */
export const adminRoadmapMessages = {
  "nav.roadmap": { vi: "Lộ trình luyện tập", en: "Practice Roadmap" },

  "adminRoadmap.status.draft": { vi: "Bản nháp", en: "Draft" },
  "adminRoadmap.status.published": { vi: "Đã công bố", en: "Published" },

  // Key trùng `code` của `PublishIssue`; {problem} là tên bài, trang gọi tự tra theo `problem_id`.
  "adminRoadmap.issue.MISSING_PRACTICE": { vi: "Cần thêm bài Luyện tay: có {current}/{required}", en: "Needs more Practice problems: {current}/{required}" },
  "adminRoadmap.issue.MISSING_APPLY": { vi: "Cần thêm bài Vận dụng: có {current}/{required}", en: "Needs more Apply problems: {current}/{required}" },
  "adminRoadmap.issue.MISSING_READING_VI": { vi: "Thiếu bài đọc tiếng Việt", en: "The Vietnamese reading is missing" },
  "adminRoadmap.issue.MISSING_READING_EN": { vi: "Thiếu bài đọc tiếng Anh", en: "The English reading is missing" },
  "adminRoadmap.issue.PROBLEM_DISABLED": { vi: "Bài “{problem}” đang tắt luyện tập", en: "“{problem}” is turned off for practice" },
  "adminRoadmap.issue.PROBLEM_NO_TESTCASE": { vi: "Bài “{problem}” chưa có testcase", en: "“{problem}” has no test cases" },

  "adminRoadmap.inRoadmap": { vi: "Đang mở cho luyện tập", en: "Open for practice" },
};
