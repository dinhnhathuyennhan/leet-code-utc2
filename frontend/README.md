# ChamCode: frontend

Giao diện Next.js 16 (App Router) / React 19 của ChamCode. Hướng dẫn chạy toàn hệ thống nằm ở [README.md](../README.md) ở thư mục gốc.

## Chạy riêng frontend

Cần Node 20 và backend đang chạy ở `NEXT_PUBLIC_API_URL` (mặc định `http://localhost:8000`).

```bash
npm install --legacy-peer-deps
npm run dev          # http://localhost:3000
```

## Kiểm tra (giống CI)

```bash
npm run lint         # eslint --max-warnings=0
npx tsc --noEmit
npm test             # vitest, API được mock bằng MSW
npm run build
```

Chạy một file test: `npm test -- path/to/file.test.tsx`. Trên Windows đừng gọi thẳng `npx vitest`.

Các script `npm run test:ui*` và `test:e2e-create` là test Playwright. Chúng cần backend và frontend đang chạy, và không nằm trong CI.

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `src/app/(auth)` | Đăng nhập và đổi mật khẩu |
| `src/app/(dashboard)/{admin,teacher,student}` | Trang theo vai trò. `route-guard.tsx` chặn truy cập sai vai trò và bắt đổi mật khẩu tạm |
| `src/lib/api` | Axios client, `endpoints/` và `transformers/` (chuyển response backend sang kiểu UI) |
| `src/context/auth-context.tsx` | Phiên đăng nhập. Sau khi tải lại trang, phiên được dựng lại từ cookie refresh và claim của access token |
| `src/lib/validations` | Schema zod cho form (react-hook-form) |
| `src/lib/i18n` | Song ngữ vi/en |
