import { DICTIONARY, type TranslationKey } from "./dictionary";
import { getLocaleSnapshot } from "./locale";

export type TranslateParams = Record<string, string | number>;

/** Thay `{name}` trong chuỗi dịch bằng giá trị tương ứng. */
export function interpolate(text: string, params?: TranslateParams): string {
  if (!params) return text;
  let result = text;
  for (const [name, value] of Object.entries(params)) {
    result = result.replaceAll(`{${name}}`, String(value));
  }
  return result;
}

/**
 * Dịch theo locale hiện tại cho code ngoài component (helper, API client, nhãn trạng thái).
 *
 * Component nên dùng `useLocale().t` để re-render khi đổi ngôn ngữ; helper gọi trong lúc
 * render của component đó cũng nhận đúng locale mới vì component re-render lại.
 */
export function translate(key: TranslationKey, params?: TranslateParams): string {
  const entry = DICTIONARY[key];
  return interpolate(entry ? entry[getLocaleSnapshot()] : key, params);
}

/**
 * Dịch nếu `text` là một key của dictionary, ngược lại trả nguyên văn.
 * Dùng cho message khai báo ở cấp module (vd schema zod giữ key, form hiển thị qua hàm này).
 */
export function translateMaybe(text: string | undefined | null, params?: TranslateParams): string {
  if (!text) return "";
  return text in DICTIONARY ? translate(text as TranslationKey, params) : text;
}
