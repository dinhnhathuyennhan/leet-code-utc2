/** Origin giả chỉ dùng để phân giải đường dẫn tương đối; không bao giờ được điều hướng tới. */
const BASE = "http://internal.invalid";

/**
 * Giữ lại `returnTo` khi nó trỏ về chính trang web này, ngược lại trả `null`.
 *
 * Không chỉ kiểm tra tiền tố `/`: trình duyệt coi `/\evil.com` (và `/<tab>/evil.com`)
 * là `//evil.com`, tức là một host khác. Vì vậy phải phân giải URL giống trình duyệt
 * rồi so origin.
 */
export function safeReturnTo(value: string | null): string | null {
  if (!value || !value.startsWith("/")) return null;
  let url: URL;
  try {
    url = new URL(value, BASE);
  } catch {
    return null;
  }
  if (url.origin !== BASE) return null;
  return `${url.pathname}${url.search}${url.hash}`;
}
