import { afterEach, describe, expect, it } from "vitest";

import { localizeErrorDetail, wrapAxiosError } from "@/lib/api/client";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { resetLocaleStore, setStoredLocale, translate } from "@/lib/i18n";

afterEach(() => {
  window.localStorage.clear();
  resetLocaleStore();
});

describe("localizeErrorDetail", () => {
  it("giữ nguyên message backend khi giao diện tiếng Việt", () => {
    setStoredLocale("vi");
    expect(localizeErrorDetail("VALIDATION_ERROR", "Testcase #3, tham số target: phải là int", 422)).toBe(
      "Testcase #3, tham số target: phải là int",
    );
  });

  it("mã lỗi có nghĩa cố định chỉ hiện bản dịch tiếng Anh", () => {
    setStoredLocale("en");
    expect(localizeErrorDetail("WRONG_PASSWORD", "Mật khẩu hiện tại không đúng", 400)).toBe(
      "The current password is incorrect.",
    );
  });

  it("mã lỗi dùng chung giữ kèm chi tiết backend sau bản dịch", () => {
    setStoredLocale("en");
    expect(localizeErrorDetail("VALIDATION_ERROR", "Testcase #3, tham số target: phải là int", 422)).toBe(
      "The input data is invalid. (Testcase #3, tham số target: phải là int)",
    );
    expect(
      localizeErrorDetail("CONFLICT", "Bài đã có bài nộp, không thể sửa thông tin ảnh hưởng đến chấm", 409),
    ).toContain("Bài đã có bài nộp");
  });

  it("bài luyện tập bị khoá khi đang thi có câu tiếng Anh riêng", () => {
    setStoredLocale("en");
    expect(localizeErrorDetail("PROBLEM_IN_EXAM", "Bài này nằm trong bài kiểm tra", 409)).toBe(
      "This problem is in the exam you are taking. Submit the exam to open it again.",
    );
  });

  it("lỗi máy chủ và mã lạ giữ nguyên message", () => {
    setStoredLocale("en");
    expect(localizeErrorDetail("INTERNAL_ERROR", "server", 500)).toBe("server");
    expect(localizeErrorDetail("SOMETHING_NEW", "chi tiết", 400)).toBe("chi tiết");
  });
});

describe("wrapAxiosError với lỗi máy chủ", () => {
  /** Câu người dùng nhìn thấy khi backend trả lỗi này. */
  function shown(status: number, error_code: string) {
    try {
      wrapAxiosError({ response: { status, data: { error_code, message: "chi tiết nội bộ" } } });
    } catch (error) {
      return getErrorMessage(error);
    }
  }

  it.each([
    ["vi", "JUDGE_BUSY", "Máy chấm đang bận. Vui lòng thử lại sau."],
    ["vi", "JUDGE_UNAVAILABLE", "Máy chấm đang không khả dụng. Vui lòng thử lại sau."],
    ["en", "JUDGE_BUSY", "The judge is busy. Try again later."],
    ["en", "JUDGE_UNAVAILABLE", "The judge is unavailable. Try again later."],
  ] as const)("%s: 503 %s hiện bản dịch riêng", (locale, code, text) => {
    setStoredLocale(locale);
    expect(shown(503, code)).toBe(text);
  });

  it.each([[503, "SOMETHING_ELSE"], [503, "CONFLICT"], [500, "JUDGE_BUSY"], [502, "JUDGE_UNAVAILABLE"]])(
    "%i %s vẫn dùng câu chung, không lộ message của server",
    (status, code) => {
      for (const locale of ["vi", "en"] as const) {
        setStoredLocale(locale);
        expect(shown(status, code)).toBe(translate("error.server"));
      }
    },
  );
});
