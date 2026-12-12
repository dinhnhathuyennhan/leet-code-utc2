import { describe, expect, it, vi, beforeEach } from "vitest";
import { renderWithProviders } from "@/test/utils/render";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import * as dashboardApi from "@/lib/api/endpoints/dashboard";
import SubmissionDetailPage from "./page";

const push = vi.fn();
let returnTo = "/teacher/submissions";
const submission = {
  id: 42,
  problem_id: 7,
  student_name: "Nguyễn Văn A",
  student_code: "6551071001",
  class_id: "CQ.65.CNTT",
  course_code: "CS101",
  course_name: "Nhập môn lập trình",
  session_label: "Buổi 1",
  problem_code: "BT-01",
  problem_title: "Tổng hai số",
  problem_description: "Tính tổng.",
  problem_constraints: "",
  problem_level: "easy",
  problem_function_name: "solve",
  language: "python",
  submitted_code: "def solve(a, b): return a + b",
  status: "wrong_answer",
  compile_output: null,
  feedback: null,
  manual_score: null,
  passed_count: 1,
  total_testcases: 2,
  submitted_datetime: "2026-01-10T10:00:00+07:00",
  testcases: [{ id: 1, input: [1, 2], expected_output: 3, is_sample: true, status: "accepted" }],
  testcase_results: [],
};

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "42" }),
  useRouter: () => ({ push }),
  useSearchParams: () => new URLSearchParams(`returnTo=${encodeURIComponent(returnTo)}`),
}));

describe("teacher submission detail page", () => {
  beforeEach(() => {
    push.mockReset();
    returnTo = "/teacher/submissions";
    vi.spyOn(dashboardApi, "getSubmissionDetail").mockResolvedValue(submission as never);
    vi.spyOn(dashboardApi, "updateSubmission").mockResolvedValue({ ...submission, manual_score: 8.5 } as never);
  });

  it("loads the result, saves a manual score, and returns to the internal page", async () => {
    renderWithProviders(<SubmissionDetailPage />);
    await screen.findByText("Nguyễn Văn A");

    expect(screen.getByText("BT-01", { exact: false })).toBeInTheDocument();
    const score = screen.getByRole("spinbutton");
    fireEvent.change(score, { target: { value: "8.5" } });
    fireEvent.click(screen.getByRole("button", { name: /Lưu nhận xét/ }));

    await waitFor(() => expect(dashboardApi.updateSubmission).toHaveBeenCalledWith("42", {
      feedback: "",
      manual_score: 8.5,
    }));
    expect(push).toHaveBeenCalledWith("/teacher/submissions");
  });

  it("does not redirect to an external returnTo URL", async () => {
    returnTo = "https://evil.example";
    renderWithProviders(<SubmissionDetailPage />);
    await screen.findByText("Nguyễn Văn A");
    expect(screen.getByRole("button", { name: /Quay lại/ })).toHaveAttribute("href", "/teacher/submissions");
  });
});
