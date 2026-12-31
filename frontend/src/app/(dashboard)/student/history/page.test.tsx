/** Lịch sử nộp bài trên lớp `/student/history`: điểm và số test chỉ hiện khi đã có kết quả chấm. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import SubmissionHistoryPage from "./page";
import { resetLocaleStore } from "@/lib/i18n";
import type { StudentSubmission, StudentSubmissionStatus } from "@/lib/types/submission";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

vi.mock("next/navigation", () => ({ usePathname: () => "/student/history" }));

const base: StudentSubmission = {
  id: 1, problem_id: 5, problem_code: "BT05", problem_title: "Tính tổng", course_id: "c1",
  course_name: "Nhập môn", lesson_id: 2, session_label: "Buổi 1", language: "python",
  status: "accepted", passed_count: 0, total_testcases: 10, submitted_datetime: "2026-12-30T13:15:00Z",
};

async function renderRow(status: StudentSubmissionStatus, passed: number) {
  server.use(http.get("*/submissions/mine", () => HttpResponse.json({
    items: [{ ...base, status, passed_count: passed }],
    total: 1,
    counts: { all: 1, accepted: 0, wrong_answer: 0, compile_error: 0, pending: 0 },
  })));
  renderWithProviders(<SubmissionHistoryPage />);
  return screen.findByRole("link", { name: /Tính tổng/ });
}

beforeEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
});

describe("SubmissionHistoryPage", () => {
  it.each(["pending", "processing", "internal_error"] as const)(
    "bài %s không hiện điểm và số test",
    async (status) => {
      const row = await renderRow(status, 0);
      expect(within(row).queryByText(/\/10/)).not.toBeInTheDocument();
    },
  );

  it.each([
    ["wrong_answer", 0, "0.0/10"],
    ["accepted", 10, "10.0/10"],
  ] as const)("bài %s đúng %i test hiện điểm %s", async (status, passed, score) => {
    const row = await renderRow(status, passed);
    expect(within(row).getByText(score)).toBeInTheDocument();
    expect(within(row).getByText(`${passed}/10 test`)).toBeInTheDocument();
  });
});
