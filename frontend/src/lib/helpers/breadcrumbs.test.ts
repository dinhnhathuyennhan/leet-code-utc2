import { describe, expect, it } from "vitest";
import { buildBreadcrumbs } from "./breadcrumbs";

/** Trang sinh viên đặt nhãn trang hiện tại qua `useBreadcrumbLabel` → slot `course`. */
const page = (label: string) => ({ course: label, session: null });

describe("buildBreadcrumbs", () => {
  it("keeps Admin links inside Admin and never creates an unknown role crumb", () => {
    expect(buildBreadcrumbs("/admin/accounts/import")).toEqual([
      { label: "Quản lý tài khoản", href: "/admin/accounts" },
      { label: "Nhập từ Excel", href: undefined },
    ]);
    expect(
      buildBreadcrumbs("/admin/courses/JAVA01/sessions/2/problems/3", {
        course: "JAVA01",
        session: "Mảng",
        page: "Tổng mảng",
      }),
    ).toEqual([
      { label: "Lớp học phần", href: "/admin/courses" },
      { label: "JAVA01", href: "/admin/courses/JAVA01" },
      { label: "Mảng", href: "/admin/courses/JAVA01/sessions/2" },
      { label: "Tổng mảng" },
    ]);
  });

  it("links Teacher pages to Teacher routes and falls back to the id while loading", () => {
    expect(
      buildBreadcrumbs("/teacher/courses/JAVA01", {
        course: "JAVA01",
        session: null,
      }),
    ).toEqual([
      { label: "Lớp học phần", href: "/teacher/courses" },
      { label: "JAVA01", href: undefined },
    ]);
    expect(
      buildBreadcrumbs("/teacher/courses/DEMO/sessions/2/problems/4", {
        course: "DEMO",
        session: "Mảng và chuỗi",
        page: "Đảo ngược mảng",
      }),
    ).toEqual([
      { label: "Lớp học phần", href: "/teacher/courses" },
      { label: "DEMO", href: "/teacher/courses/DEMO" },
      { label: "Mảng và chuỗi", href: "/teacher/courses/DEMO/sessions/2" },
      { label: "Đảo ngược mảng" },
    ]);
    expect(
      buildBreadcrumbs("/teacher/submissions/24", {
        course: "DEMO",
        session: "Buổi 1: Nhập môn",
        page: "SUM · Bài nộp #24",
      }),
    ).toEqual([
      { label: "Bài nộp", href: "/teacher/submissions" },
      { label: "DEMO", href: "/teacher/courses/DEMO" },
      { label: "Buổi 1: Nhập môn" },
      { label: "SUM · Bài nộp #24" },
    ]);
    expect(
      buildBreadcrumbs("/teacher/submissions/24", {
        course: null,
        session: null,
      }),
    ).toEqual([
      { label: "Bài nộp", href: "/teacher/submissions" },
      { label: "#24" },
    ]);
  });

  it("labels Student top-level pages and decodes encoded class codes", () => {
    expect(buildBreadcrumbs("/student/dashboard")).toEqual([
      { label: "Tổng quan" },
    ]);
    expect(buildBreadcrumbs("/student/classes")).toEqual([
      { label: "Lớp học phần" },
    ]);
    expect(
      buildBreadcrumbs("/student/assignments", page("nav.assignments")),
    ).toEqual([{ label: "Bài tập" }]);
    expect(buildBreadcrumbs("/student/history", page("nav.history"))).toEqual([
      { label: "Lịch sử nộp bài" },
    ]);
    expect(buildBreadcrumbs("/student/classes/A%20B")).toEqual([
      { label: "Lớp học phần", href: "/student/classes" },
      { label: "A B" },
    ]);
  });

  it("links Student class, assignment and submission pages only to routes that exist", () => {
    expect(
      buildBreadcrumbs("/student/classes/DEMO101-2026A", page("DEMO101-2026A")),
    ).toEqual([
      { label: "Lớp học phần", href: "/student/classes" },
      { label: "DEMO101-2026A" },
    ]);
    expect(
      buildBreadcrumbs(
        "/student/classes/DEMO101-2026A/assignments/1",
        page("Tổng hai số"),
      ),
    ).toEqual([
      { label: "Lớp học phần", href: "/student/classes" },
      { label: "DEMO101-2026A", href: "/student/classes/DEMO101-2026A" },
      { label: "Tổng hai số" },
    ]);
    expect(
      buildBreadcrumbs("/student/submissions/22", page("Kết quả #22")),
    ).toEqual([
      { label: "Lịch sử nộp bài", href: "/student/history" },
      { label: "Kết quả #22" },
    ]);
  });

  it("nối các trang luyện tập của sinh viên về trang lộ trình", () => {
    const practice = { label: "Luyện tập", href: "/student/practice" };
    expect(buildBreadcrumbs("/student/practice")).toEqual([{ label: "Luyện tập" }]);
    expect(buildBreadcrumbs("/student/practice/stages/2", page("Mảng và chuỗi"))).toEqual([practice, { label: "Mảng và chuỗi" }]);
    expect(buildBreadcrumbs("/student/practice/stages/2")).toEqual([practice, { label: "Chặng" }]);
    expect(buildBreadcrumbs("/student/practice/problems/5", page("Tổng mảng"))).toEqual([practice, { label: "Tổng mảng" }]);
    expect(buildBreadcrumbs("/student/practice/problems/5")).toEqual([practice, { label: "Bài tập" }]);
    expect(buildBreadcrumbs("/student/practice/history")).toEqual([practice, { label: "Lịch sử luyện tập" }]);
  });

  it("đặt nhãn cho trang quản lý lộ trình của Admin", () => {
    expect(buildBreadcrumbs("/admin/roadmap")).toEqual([{ label: "Lộ trình luyện tập", href: undefined }]);
    expect(buildBreadcrumbs("/admin/roadmap/2", { course: null, session: null, page: "Mảng và chuỗi" })).toEqual([
      { label: "Lộ trình luyện tập", href: "/admin/roadmap" },
      { label: "Mảng và chuỗi", href: undefined },
    ]);
  });
});
