import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";

import { AdminProblemTestcases } from "./admin-problem-testcases";
import type { AdminProblem } from "@/lib/types/admin";
import { renderWithProviders } from "@/test/utils/render";

const PROBLEM = {
  id: 1,
  signature: { function_name: "f", params: [{ name: "a", type: "int" }], return_type: "int" },
  testcases: [],
} as unknown as AdminProblem;

describe("AdminProblemTestcases", () => {
  it("bài ngân hàng: nói chỉ khoá khi còn bài đang chấm, không nói có bài nộp là khoá", () => {
    renderWithProviders(<AdminProblemTestcases problem={PROBLEM} onChanged={vi.fn()} />);

    expect(screen.getByText(/Chỉ tạm khoá khi còn bài nộp đang chấm/)).toBeInTheDocument();
    expect(screen.queryByText(/Khi đã có bài nộp/)).not.toBeInTheDocument();
  });
});
