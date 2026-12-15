/**
 * Bảng điểm dùng chung cho giảng viên (ghi đè điểm được) và Admin (`readOnly`: chỉ xem).
 */
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { CourseGradesTable } from "./course-grades-table";
import type { GradeRow, GradeSessionColumn } from "@/lib/types/course";
import * as dashboardApi from "@/lib/api/endpoints/dashboard";

const sessions: GradeSessionColumn[] = [
  { id: 1, order: 1, title: "Nhập môn", status: "open", problems: [{ id: 10, code: "BT-01", title: "Tổng hai số" }] },
];
const rows: GradeRow[] = [{
  student_id: "uuid-1", student_code: "6551071001", full_name: "Nguyễn Văn A", class_id: "CQ.65.CNTT",
  problem_scores: [], overall_score: 6.4,
  session_scores: { "1": [{ value: 7.5, submitted: true, submission_id: 1 }] },
  // Cố tình khác 7.5: bảng phải hiển thị số backend tính, không tự tính lại.
  session_totals: { "1": 6.4 },
}];

const HINT = "Double click vào ô điểm để ghi đè điểm và thêm nhận xét.";

describe("CourseGradesTable", () => {
  it("shows session and overall totals computed by the backend", () => {
    render(<CourseGradesTable readOnly courseId="CS101" rows={rows} sessions={sessions} />);

    expect(screen.getAllByText("6.4")).toHaveLength(2);
  });

  it("shows a dash when the backend has no total (no problems yet)", () => {
    const empty: GradeRow[] = [{ ...rows[0], overall_score: null, session_totals: { "1": null } }];
    render(<CourseGradesTable readOnly courseId="CS101" rows={empty} sessions={sessions} />);

    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(2);
  });

  it("lets the teacher open the grade override dialog", async () => {
    render(<CourseGradesTable courseId="CS101" rows={rows} sessions={sessions} />);

    expect(screen.getByText(HINT)).toBeInTheDocument();
    await userEvent.dblClick(screen.getByTitle("Double click để ghi đè điểm"));
    expect(screen.getByRole("heading", { name: "Ghi đè điểm" })).toBeInTheDocument();
  });

  it("is view-only in readOnly mode (Admin)", async () => {
    render(<CourseGradesTable readOnly courseId="CS101" rows={rows} sessions={sessions} />);

    expect(screen.queryByText(HINT)).not.toBeInTheDocument();
    expect(screen.queryByTitle("Double click để ghi đè điểm")).not.toBeInTheDocument();
    await userEvent.dblClick(screen.getAllByText("7.5")[0]);
    expect(screen.queryByRole("heading", { name: "Ghi đè điểm" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Xuất bảng điểm/ })).toBeInTheDocument();
  });

  it("saves an override and asks the parent to refetch", async () => {
    const updated = vi.spyOn(dashboardApi, "updateSubmission").mockResolvedValue({} as never);
    const onUpdated = vi.fn();
    render(<CourseGradesTable courseId="CS101" rows={rows} sessions={sessions} onUpdated={onUpdated} />);

    await userEvent.dblClick(screen.getByTitle("Double click để ghi đè điểm"));
    const score = screen.getByRole("spinbutton");
    await userEvent.clear(score);
    await userEvent.type(score, "8.5");
    await userEvent.click(screen.getByRole("button", { name: "Lưu điểm" }));

    expect(updated).toHaveBeenCalledWith(1, { manual_score: 8.5, feedback: "" });
    expect(onUpdated).toHaveBeenCalledOnce();
    updated.mockRestore();
  });
});
