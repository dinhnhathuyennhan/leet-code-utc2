import { describe, expect, it } from "vitest";

import { LANGUAGE_OPTIONS, findLanguageOption } from "./languages";

describe("LANGUAGE_OPTIONS", () => {
  it("khai bao day du 5 nguon ngu backend ho tro", () => {
    expect(LANGUAGE_OPTIONS.map((option) => option.value)).toEqual([
      "python",
      "cpp",
      "java",
      "c",
      "javascript",
    ]);
  });

  it("nhan nguon ngu khong ghi phien ban", () => {
    expect(LANGUAGE_OPTIONS.map((option) => option.label)).toEqual([
      "Python",
      "C++",
      "Java",
      "C",
      "JavaScript",
    ]);
  });
});

describe("findLanguageOption", () => {
  it("tim thay theo khoa nguon ngu", () => {
    expect(findLanguageOption("cpp")?.label).toBe("C++");
    expect(findLanguageOption("python")?.label).toBe("Python");
  });

  it("tra undefined cho nguon ngu la", () => {
    expect(findLanguageOption("cobol")).toBeUndefined();
  });
});
