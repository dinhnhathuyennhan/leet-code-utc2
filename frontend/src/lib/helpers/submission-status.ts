import type { StudentSubmissionStatus } from "@/lib/types/submission";
import { translate, type TranslationKey } from "@/lib/i18n";

export interface StatusMeta {
  label: string;
  /** Key tra cứu bản dịch — dùng để hiển thị đúng ngôn ngữ đang chọn. */
  labelKey: TranslationKey;
  /** Badge / chip classes. */
  className: string;
  /** Icon component từ lucide-react. */
  icon: "check" | "x" | "alert" | "clock" | "bug" | "loader";
}

/**
 * Nhãn + màu cho từng trạng thái bài nộp.
 *
 * Backend trả về status đã chuẩn hoá (accepted / wrong_answer / compile_error /
 * runtime_error / time_limit_exceeded / internal_error / error / pending).
 */
export const SUBMISSION_STATUS: Record<StudentSubmissionStatus, StatusMeta> = {
  accepted: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.accepted",
    className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300",
    icon: "check",
  },
  wrong_answer: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.wrongAnswer",
    className: "bg-red-100 text-red-700 dark:bg-red-500/20 dark:text-red-300",
    icon: "x",
  },
  compile_error: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.compileError",
    className: "bg-orange-100 text-orange-800 dark:bg-orange-500/20 dark:text-orange-300",
    icon: "alert",
  },
  runtime_error: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.runtimeError",
    className: "bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300",
    icon: "bug",
  },
  time_limit_exceeded: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.timeLimitExceeded",
    className: "bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300",
    icon: "clock",
  },
  internal_error: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.internalError",
    className: "bg-slate-100 text-slate-700 dark:bg-slate-500/20 dark:text-slate-300",
    icon: "alert",
  },
  error: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.error",
    className: "bg-slate-100 text-slate-700 dark:bg-slate-500/20 dark:text-slate-300",
    icon: "alert",
  },
  pending: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.pending",
    className: "bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:text-sky-300",
    icon: "loader",
  },
  processing: {
    get label() { return translate(this.labelKey); },
    labelKey: "status.processing",
    className: "bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:text-sky-300",
    icon: "loader",
  },
};

const FALLBACK: StatusMeta = {
  get label() { return translate(this.labelKey); },
  labelKey: "status.unknown",
  className: "bg-slate-100 text-slate-700 dark:bg-slate-500/20 dark:text-slate-300",
  icon: "alert",
};

/** Lấy metadata của một status, có fallback cho status lạ (dữ liệu cũ). */
export function submissionStatusMeta(status: string): StatusMeta {
  return SUBMISSION_STATUS[status as StudentSubmissionStatus] ?? {
    labelKey: FALLBACK.labelKey,
    className: FALLBACK.className,
    icon: FALLBACK.icon,
    label: status || FALLBACK.label,
  };
}

/** Bài nộp đang chờ hoặc đang chấm, chưa có kết quả cuối. */
export function isGradingStatus(status: string | null | undefined): boolean {
  return status === "pending" || status === "processing";
}

/**
 * Bài nộp đã có kết quả chấm thật.
 *
 * Đang chấm hoặc máy chấm lỗi thì số test đạt chưa có nghĩa, hiện 0 điểm sẽ gây hiểu lầm.
 */
export function hasGradingResult(status: string | null | undefined): boolean {
  return !isGradingStatus(status) && status !== "internal_error";
}

export type TestcaseVerdictTone = "pass" | "fail" | "skip" | "unknown";

/**
 * Nhãn + màu cho kết quả chấm của MỘT testcase (`status` lấy từ backend).
 *
 * - `skipped`: hệ thống dừng chấm sớm sau test quá thời gian.
 * - `null`/`undefined`: bài nộp cũ chưa lưu kết quả từng test.
 */
export function testcaseVerdict(status: string | null | undefined): {
  label: string;
  tone: TestcaseVerdictTone;
} {
  if (!status) return { label: translate("verdict.none"), tone: "unknown" };
  if (status === "accepted") return { label: translate("verdict.pass"), tone: "pass" };
  if (status === "skipped") return { label: translate("verdict.skipped"), tone: "skip" };
  return { label: submissionStatusMeta(status).label, tone: "fail" };
}

/**
 * Bài nộp được "Review code" bằng AI khi đã pass TOÀN BỘ testcase.
 *
 * Khớp điều kiện backend (`is_fully_accepted`): status accepted, bài có ít nhất
 * một testcase và số test đạt bằng tổng số test.
 */
export function canReviewCode(submission: {
  status: string;
  passed_count: number;
  total_testcases: number;
} | null | undefined): boolean {
  if (!submission) return false;
  return (
    submission.status === "accepted" &&
    submission.total_testcases > 0 &&
    submission.passed_count >= submission.total_testcases
  );
}

/** Điểm quy đổi ra thang 10 từ số testcase đạt. */
export function scoreOutOfTen(passed: number, total: number): number | null {
  if (!total) return null;
  return Math.round((passed / total) * 10 * 10) / 10;
}
