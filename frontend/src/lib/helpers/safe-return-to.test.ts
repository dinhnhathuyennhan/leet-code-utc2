import { describe, expect, it } from "vitest";

import { safeReturnTo } from "./safe-return-to";

describe("safeReturnTo", () => {
  it.each([
    "/teacher/submissions",
    "/teacher/courses/DEMO101/sessions/1/problems/2",
    "/teacher/courses/A%20B/sessions/1?tab=all#submissions",
  ])("keeps the internal path %s", (path) => {
    expect(safeReturnTo(path)).toBe(path);
  });

  it.each([
    null,
    "",
    "teacher/submissions",
    "https://evil.example/login",
    "//evil.example",
    "/\\evil.example",
    "\\\\evil.example",
    "/\t/evil.example",
    "javascript:alert(1)",
    " /teacher",
  ])("rejects %j", (value) => {
    expect(safeReturnTo(value)).toBeNull();
  });
});
