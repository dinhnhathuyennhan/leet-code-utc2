import { afterEach, describe, expect, it } from "vitest";

import { localizeErrorDetail } from "@/lib/api/client";
import { resetLocaleStore, setStoredLocale } from "@/lib/i18n";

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

  it("lỗi máy chủ và mã lạ giữ nguyên message", () => {
    setStoredLocale("en");
    expect(localizeErrorDetail("INTERNAL_ERROR", "server", 500)).toBe("server");
    expect(localizeErrorDetail("SOMETHING_NEW", "chi tiết", 400)).toBe("chi tiết");
  });
});
