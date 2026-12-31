"use client";

import { useEffect } from "react";

/**
 * Hỏi lại trước khi rời trang lúc còn thay đổi chưa lưu: đóng/tải lại tab, hoặc bấm một link trong ứng dụng.
 *
 * Chấp nhận không hỏi ở hai chỗ: nút Back của trình duyệt khi chuyển trang trong ứng dụng (Next.js không có
 * API cho việc này) và nút Đăng xuất (không phải link).
 */
export function useUnsavedGuard(dirty: boolean, message: string) {
  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (event: BeforeUnloadEvent) => event.preventDefault();
    // Nghe ở pha capture của document để chạy trước onClick của `next/link`.
    const onClick = (event: MouseEvent) => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href]") : null;
      if (!link || (link.target && link.target !== "_self")) return;
      // Sang tên miền khác là rời hẳn trang: `beforeunload` đã hỏi, hỏi ở đây nữa là hai lần.
      if (link.origin !== window.location.origin || link.pathname === window.location.pathname) return;
      if (window.confirm(message)) return;
      event.preventDefault();
      event.stopPropagation();
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    document.addEventListener("click", onClick, true);
    return () => {
      window.removeEventListener("beforeunload", onBeforeUnload);
      document.removeEventListener("click", onClick, true);
    };
  }, [dirty, message]);
}
