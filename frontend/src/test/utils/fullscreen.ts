import { vi } from "vitest";

/**
 * jsdom không có Fullscreen API và luôn `visibilityState = "visible"`: dựng bản giả điều
 * khiển được từ test. `requestFullscreen` thành công thì phát `fullscreenchange`.
 */
export function installFullscreenMock({ supported = true }: { supported?: boolean } = {}) {
  let element: Element | null = null;
  let visibility: DocumentVisibilityState = "visible";
  let focused = true;
  Object.defineProperty(document, "fullscreenElement", { configurable: true, get: () => element });
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => visibility });
  Object.defineProperty(document, "hasFocus", { configurable: true, value: () => focused });
  const root = document.documentElement as unknown as { requestFullscreen?: () => Promise<void> };
  const request = vi.fn(async () => {
    element = document.documentElement;
    document.dispatchEvent(new Event("fullscreenchange"));
  });
  if (supported) root.requestFullscreen = request;
  else delete root.requestFullscreen;
  document.exitFullscreen = vi.fn(async () => {
    element = null;
    document.dispatchEvent(new Event("fullscreenchange"));
  });
  return {
    request,
    /** Người dùng bấm Esc / thoát toàn màn hình. */
    exit() {
      element = null;
      document.dispatchEvent(new Event("fullscreenchange"));
    },
    /** Chuyển tab / thu nhỏ cửa sổ. */
    hide() {
      visibility = "hidden";
      document.dispatchEvent(new Event("visibilitychange"));
    },
    /** Chuyển sang cửa sổ khác nhưng trang thi vẫn hiển thị (vd màn hình thứ hai). */
    blur() {
      focused = false;
      window.dispatchEvent(new Event("blur"));
    },
    focus() {
      focused = true;
      window.dispatchEvent(new Event("focus"));
    },
    restore() {
      focused = true;
      element = null;
      visibility = "visible";
      delete root.requestFullscreen;
    },
  };
}
