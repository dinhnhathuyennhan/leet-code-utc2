/**
 * Form chữ ký hàm: sửa tên/tham số/kiểu, xem trước starter code do backend sinh
 * (`POST /problems/signature/preview`), hiện lỗi chữ ký kèm vị trí; chọn tag tối đa 5.
 */
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";

import { ProblemSignatureEditor, defaultSignature } from "./problem-signature-editor";
import { ProblemTagPicker } from "./problem-tags";
import { server } from "@/test/mocks/server";
import { renderWithProviders } from "@/test/utils/render";
import type { ProblemSignature } from "@/lib/types/problem";

const PREVIEW_URL = "http://localhost:8000/problems/signature/preview";

function mockPreview(requests: ProblemSignature[]) {
  server.use(
    http.post(PREVIEW_URL, async ({ request }) => {
      const { signature } = (await request.json()) as { signature: ProblemSignature };
      requests.push(signature);
      if (signature.params.some((param) => param.type === "any")) {
        return HttpResponse.json({
          supported_languages: ["python", "javascript"],
          starter_codes: { python: `class Solution:\n    def ${signature.function_name}(self):\n`, javascript: "var f;" },
        });
      }
      if (signature.function_name === "bad name") {
        return HttpResponse.json(
          { error_code: "INVALID_FORMAT", message: "signature.function_name: tên hàm không hợp lệ" },
          { status: 422 },
        );
      }
      return HttpResponse.json({
        supported_languages: ["python", "java"],
        starter_codes: {
          python: `class Solution:\n    def ${signature.function_name}(self):\n`,
          java: `class Solution {\n    public int ${signature.function_name}() {}\n}\n`,
        },
      });
    }),
  );
}

function Harness({ onChange }: { onChange?: (value: ProblemSignature) => void }) {
  const [value, setValue] = useState(defaultSignature());
  return (
    <ProblemSignatureEditor
      value={value}
      onChange={(next) => {
        setValue(next);
        onChange?.(next);
      }}
    />
  );
}

describe("ProblemSignatureEditor", () => {
  it("xem trước starter code theo từng ngôn ngữ backend hỗ trợ", async () => {
    const requests: ProblemSignature[] = [];
    mockPreview(requests);
    const user = userEvent.setup();
    renderWithProviders(<Harness />);

    expect(await screen.findByLabelText("Mã khởi tạo python")).toHaveTextContent("def solve(self)");
    expect(requests[0]).toEqual(defaultSignature());

    await user.click(screen.getByRole("tab", { name: /Java/ }));
    expect(screen.getByLabelText("Mã khởi tạo java")).toHaveTextContent("public int solve()");
  });

  it("đổi kiểu sang any thì chỉ còn Python/JavaScript", async () => {
    mockPreview([]);
    const user = userEvent.setup();
    renderWithProviders(<Harness />);
    await screen.findByLabelText("Mã khởi tạo python");

    await user.selectOptions(screen.getByLabelText("Kiểu tham số 1"), "any");

    expect(await screen.findByText(/Ngôn ngữ hỗ trợ: Python, JavaScript/, {}, { timeout: 5000 })).toBeInTheDocument();
  });

  it("hiện lỗi chữ ký từ backend", async () => {
    mockPreview([]);
    const user = userEvent.setup();
    renderWithProviders(<Harness />);
    await screen.findByLabelText("Mã khởi tạo python");

    await user.clear(screen.getByLabelText("Tên hàm"));
    await user.paste("bad name");

    expect(await screen.findByRole("alert")).toHaveTextContent("tên hàm không hợp lệ");
  });

  it("thêm/xoá tham số và chọn kiểu trả về void", async () => {
    mockPreview([]);
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<Harness onChange={onChange} />);

    await user.click(screen.getByRole("button", { name: /Thêm tham số/ }));
    await user.selectOptions(screen.getByLabelText("Kiểu trả về"), "void");
    await user.click(screen.getByRole("button", { name: "Xoá tham số 1" }));

    expect(onChange).toHaveBeenLastCalledWith({
      function_name: "solve",
      params: [{ name: "arg2", type: "int" }],
      return_type: "void",
    });
  });

  it("chưa nhập đủ tên thì không gọi preview", async () => {
    const requests: ProblemSignature[] = [];
    mockPreview(requests);
    const user = userEvent.setup();
    renderWithProviders(<Harness />);
    await screen.findByLabelText("Mã khởi tạo python");
    const before = requests.length;

    await user.clear(screen.getByLabelText("Tên tham số 1"));

    expect(await screen.findByText(/Nhập tên hàm và tên mọi tham số/)).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 600));
    expect(requests.length).toBe(before);
  });
});

describe("ProblemTagPicker", () => {
  it("chọn tối đa 5 tag", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    renderWithProviders(
      <ProblemTagPicker value={["array", "string", "hash-table", "math", "greedy"]} onChange={onChange} />,
    );

    await waitFor(() => expect(screen.getByRole("button", { name: /Mảng/ })).toBeInTheDocument());
    expect(screen.getByText("Tag (5/5)")).toBeInTheDocument();
    // Đủ 5 tag: tag chưa chọn bị khoá, tag đã chọn vẫn bỏ được
    await user.click(screen.getByRole("button", { name: /Mảng/ }));
    expect(onChange).toHaveBeenCalledWith(["string", "hash-table", "math", "greedy"]);
  });
});
