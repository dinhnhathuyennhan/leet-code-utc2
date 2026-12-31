/** Hộp import đề: câu ghép từ nhiều đoạn dịch không được dính chữ. */
import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ProblemImportDialog } from "./problem-import-dialog";
import { previewProblemImport } from "@/lib/api/endpoints/problems";
import { renderWithProviders } from "@/test/utils/render";

vi.mock("@/lib/api/endpoints/problems", () => ({ previewProblemImport: vi.fn(), importProblems: vi.fn() }));

describe("ProblemImportDialog", () => {
  it("có khoảng trắng giữa các đoạn hướng dẫn và kết quả kiểm tra", async () => {
    vi.mocked(previewProblemImport).mockResolvedValue({
      valid: true, problem_count: 2, ready_problem_count: 2, testcase_count: 20,
      sample_testcase_count: 6, hidden_testcase_count: 14, issues: [],
    } as unknown as Awaited<ReturnType<typeof previewProblemImport>>);
    renderWithProviders(<ProblemImportDialog open onClose={vi.fn()} onImported={vi.fn()} onImportOutcomeUncertain={vi.fn()} />);
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Testcase là JSON: input là mảng");
    expect(dialog).toHaveTextContent("Testcase sai kiểu");

    await userEvent.upload(screen.getByLabelText("Chọn file JSON"), new File(["{}"], "de.json", { type: "application/json" }));
    await userEvent.click(screen.getByRole("button", { name: "Kiểm tra file" }));

    await screen.findByText("Kiểm tra hợp lệ");
    expect(dialog).toHaveTextContent("2/2 problem hợp lệ · 20 testcase");
  });
});
