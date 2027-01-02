/** Phần làm bài dùng chung. Luồng chạy thử/nộp trên lớp đã có test ở `student-assignment-page.test.tsx`. */
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { ProblemWorkspace, type ProblemWorkspaceProps } from "./problem-workspace";
import { LocaleProvider, resetLocaleStore, setStoredLocale } from "@/lib/i18n";
import { usePracticeProblem } from "@/lib/hooks/use-practice";
import { mockPracticeProblem } from "@/test/fixtures/practice";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

const API = "http://localhost:8000";
const HINT = mockPracticeProblem.hint as string;

function renderWorkspace(props: Partial<ProblemWorkspaceProps> = {}) {
  const user = userEvent.setup();
  renderWithProviders(
    <LocaleProvider>
      <ProblemWorkspace
        problem={mockPracticeProblem}
        header={({ languageLabel }) => <h1>Đề · {languageLabel}</h1>}
        onRun={vi.fn()}
        onSubmit={vi.fn()}
        {...props}
      />
    </LocaleProvider>,
  );
  return user;
}

beforeEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
  toast.error.mockReset();
  toast.success.mockReset();
});

describe("ProblemWorkspace — gợi ý", () => {
  it("mặc định hiện gợi ý ngay như trang trên lớp", () => {
    renderWorkspace();
    expect(screen.getByText(HINT)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /gợi ý/i })).not.toBeInTheDocument();
  });

  it("collapseHint che gợi ý tới khi bấm, bấm lại thì che", async () => {
    const user = renderWorkspace({ collapseHint: true });
    expect(screen.queryByText(HINT)).not.toBeInTheDocument();

    const toggle = screen.getByRole("button", { name: "Hiện gợi ý" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(screen.getByText(HINT)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Ẩn gợi ý" }));
    expect(screen.queryByText(HINT)).not.toBeInTheDocument();
  });

  it.each([null, ""])("đề không có gợi ý (%j) thì không có nút", (hint) => {
    renderWorkspace({ collapseHint: true, problem: { ...mockPracticeProblem, hint } });
    expect(screen.queryByRole("button", { name: /gợi ý/i })).not.toBeInTheDocument();
  });

  it("có bản tiếng Anh", () => {
    setStoredLocale("en");
    renderWorkspace({ collapseHint: true });
    expect(screen.getByRole("button", { name: "Show hint" })).toBeInTheDocument();
  });
});

describe("ProblemWorkspace — nộp bài", () => {
  it("chờ chấm xong rồi hiện kết quả kèm thao tác của trang gọi", async () => {
    server.use(
      http.get(`${API}/submissions/77/result`, () =>
        HttpResponse.json({ submission_id: 77, status: "internal_error", passed_count: 0, total_testcases: 10, compile_output: null })),
    );
    const onSubmit = vi.fn().mockResolvedValue({ submission_id: 77, status: "pending" });
    const user = renderWorkspace({
      onSubmit,
      renderResultActions: (result) => <button type="button">{`${result.submission_id}:${result.status}`}</button>,
    });

    await user.click(screen.getByRole("button", { name: /Nộp bài/ }));

    expect(onSubmit.mock.calls[0][0]).toEqual({ code: mockPracticeProblem.starter_codes.python, language: "python" });
    expect(await screen.findByRole("button", { name: "77:internal_error" })).toBeInTheDocument();
  });

  it("nộp thành công thì xoá kết quả chạy thử cũ; nộp bị từ chối thì giữ", async () => {
    server.use(http.get(`${API}/submissions/77/result`, () =>
      HttpResponse.json({ submission_id: 77, status: "wrong_answer", passed_count: 1, total_testcases: 10, compile_output: null })));
    const onSubmit = vi.fn().mockRejectedValueOnce(new Error("Đang có bài chờ chấm")).mockResolvedValue({ submission_id: 77, status: "pending" });
    const user = renderWorkspace({ onSubmit, onRun: vi.fn().mockResolvedValue({ status: "accepted", compile_output: null, cases: [] }) });
    await user.click(screen.getByRole("button", { name: /Chạy thử/ }));
    await screen.findByTestId("check-answer-panel");

    await user.click(screen.getByRole("button", { name: /Nộp bài/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Đang có bài chờ chấm"));
    expect(screen.getByTestId("check-answer-panel")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Nộp bài/ }));
    expect(await screen.findByText("Kết quả bài nộp")).toBeInTheDocument();
    expect(screen.queryByTestId("check-answer-panel")).not.toBeInTheDocument();
  });

  it("chạy thử về sau khi đã nộp thì không chèn lên kết quả nộp", async () => {
    server.use(http.get(`${API}/submissions/77/result`, () =>
      HttpResponse.json({ submission_id: 77, status: "wrong_answer", passed_count: 1, total_testcases: 10, compile_output: null })));
    let finishRun: (value: Awaited<ReturnType<ProblemWorkspaceProps["onRun"]>>) => void = () => {};
    const user = renderWorkspace({
      onRun: () => new Promise((resolve) => { finishRun = resolve; }),
      onSubmit: vi.fn().mockResolvedValue({ submission_id: 77, status: "pending" }),
    });
    await user.click(screen.getByRole("button", { name: /Chạy thử/ }));
    await user.click(screen.getByRole("button", { name: /Nộp bài/ }));
    await screen.findByText("Kết quả bài nộp");

    await act(async () => finishRun({ status: "accepted", compile_output: null, cases: [] }));

    expect(screen.queryByTestId("check-answer-panel")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Chạy thử" })).toBeEnabled();
  });

  it("nộp hoặc chạy thử lỗi: báo lỗi và giữ nguyên code", async () => {
    const user = renderWorkspace({
      onSubmit: vi.fn().mockRejectedValue(new Error("Đang có bài chờ chấm")),
      onRun: vi.fn().mockRejectedValue(new Error("Máy chấm bận")),
    });
    const editor = screen.getByLabelText("Mã nguồn bài nộp");
    await user.clear(editor);
    await user.paste("code của tôi");

    await user.click(screen.getByRole("button", { name: /Nộp bài/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Đang có bài chờ chấm"));
    await user.click(screen.getByRole("button", { name: /Chạy thử/ }));
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Máy chấm bận"));
    expect(editor).toHaveValue("code của tôi");
  });

  it("đề tải lại thì giữ code, đổi sang bài khác thì nạp mã mẫu của bài đó", async () => {
    function Harness() {
      const [problem, setProblem] = useState(mockPracticeProblem);
      return (
        <>
          <button type="button" onClick={() => setProblem({ ...problem, solved: true, complexity: "O(n)" })}>tải lại</button>
          <button type="button" onClick={() => setProblem({ ...problem, id: 999, starter_codes: { python: "# bài khác" } })}>bài khác</button>
          <ProblemWorkspace problem={problem} header={() => null} onRun={vi.fn()} onSubmit={vi.fn()} />
        </>
      );
    }
    const user = userEvent.setup();
    renderWithProviders(<Harness />);
    const editor = () => screen.getByLabelText("Mã nguồn bài nộp");
    await user.clear(editor());
    await user.paste("code của tôi");

    await user.click(screen.getByRole("button", { name: "tải lại" }));
    expect(editor()).toHaveValue("code của tôi");
    await user.click(screen.getByRole("button", { name: "bài khác" }));
    expect(editor()).toHaveValue("# bài khác");
  });

  it("usePracticeProblem tải lại đề thì cập nhật đề nhưng giữ code đang soạn", async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/practice/problems/102`, () => {
        calls += 1;
        return HttpResponse.json({ ...mockPracticeProblem, description: `Đề lần ${calls}` });
      }),
    );
    function Page() {
      const query = usePracticeProblem(102);
      return (
        <>
          <button type="button" onClick={() => void query.refetch()}>tải lại</button>
          {query.data && <ProblemWorkspace problem={query.data} header={() => null} onRun={vi.fn()} onSubmit={vi.fn()} />}
        </>
      );
    }
    const user = userEvent.setup();
    renderWithProviders(<Page />);
    await screen.findByText("Đề lần 1");
    const editor = screen.getByLabelText("Mã nguồn bài nộp");
    await user.clear(editor);
    await user.paste("code của tôi");

    await user.click(screen.getByRole("button", { name: "tải lại" }));

    expect(await screen.findByText("Đề lần 2")).toBeInTheDocument();
    expect(screen.getByLabelText("Mã nguồn bài nộp")).toHaveValue("code của tôi");
  });
});
