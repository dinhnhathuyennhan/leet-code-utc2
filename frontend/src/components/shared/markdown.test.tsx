import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { Markdown } from "./markdown";

describe("Markdown", () => {
  it("dựng heading, danh sách, chữ đậm và khối code", () => {
    render(<Markdown>{"# Mảng\n\n## Khi nào dùng\n\n- một\n- hai\n\n**quan trọng** và `a[i]`\n\n```python\nprint(1)\n```"}</Markdown>);

    // `#` trong bài đọc hạ xuống h2 để trang chỉ có một h1.
    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 2 }).map((node) => node.textContent)).toEqual(["Mảng", "Khi nào dùng"]);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText("quan trọng").tagName).toBe("STRONG");
    expect(screen.getByText("a[i]").tagName).toBe("CODE");
    expect(screen.getByText("print(1)").closest("pre")).toBeInTheDocument();
  });

  it("không dựng HTML thô", () => {
    const { container } = render(
      <Markdown>{'<script>window.hacked = 1</script>\n\nchữ <img src="x" onerror="alert(1)"> <b>đậm</b>\n\n<iframe src="https://evil.test"></iframe>'}</Markdown>,
    );

    expect(container.querySelector("script, img, iframe, b")).toBeNull();
  });

  it("link ngoài mở tab mới, link trong trang thì không", () => {
    render(<Markdown>{"[ngoài](https://example.com) [trong](/student/practice)"}</Markdown>);

    const external = screen.getByRole("link", { name: "ngoài" });
    expect(external).toHaveAttribute("target", "_blank");
    expect(external).toHaveAttribute("rel", "noopener noreferrer");
    const internal = screen.getByRole("link", { name: "trong" });
    expect(internal).toHaveAttribute("href", "/student/practice");
    expect(internal).not.toHaveAttribute("target");
  });

  it.each(["javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,x", "vbscript:x"])(
    "bỏ link nguy hiểm %s, chỉ giữ chữ",
    (url) => {
      const { container } = render(<Markdown>{`[bấm](${url})`}</Markdown>);

      expect(container.querySelector("a")).toBeNull();
      expect(screen.getByText("bấm")).toBeInTheDocument();
    },
  );

  it("nội dung rỗng không lỗi", () => {
    const { container } = render(<Markdown>{""}</Markdown>);
    expect(container).toHaveTextContent("");
  });

  it("dựng ảnh; URL bị chặn thì chỉ hiện chữ thay thế", () => {
    const { container } = render(
      <Markdown>{"![Sơ đồ mảng](https://example.com/a.png)\n\n![ảnh hỏng](javascript:alert(1))\n\n![](data:image/svg+xml,x)"}</Markdown>,
    );

    expect(screen.getByRole("img", { name: "Sơ đồ mảng" })).toHaveAttribute("src", "https://example.com/a.png");
    expect(container.querySelectorAll("img")).toHaveLength(1);
    expect(screen.getByText("ảnh hỏng")).toBeInTheDocument();
  });
});
