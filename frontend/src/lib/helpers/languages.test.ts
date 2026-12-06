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

  it("moi nguon ngu deu co duoi file", () => {
    for (const option of LANGUAGE_OPTIONS) {
      expect(option.extension).toBeTruthy();
      expect(option.label).toBeTruthy();
    }
  });
});

describe("findLanguageOption", () => {
  it("tim thay theo khoa nguon ngu", () => {
    expect(findLanguageOption("cpp")?.extension).toBe("cpp");
    expect(findLanguageOption("python")?.extension).toBe("py");
  });

  it("tra undefined cho nguon ngu la", () => {
    expect(findLanguageOption("cobol")).toBeUndefined();
  });
});
