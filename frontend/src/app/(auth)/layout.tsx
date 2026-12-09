import type { ReactNode } from "react";

export default function AuthRouteLayout({ children }: { children: ReactNode }) {
	// Màn hình đăng nhập / đổi mật khẩu dùng thẻ nền trắng cố định: ép bảng màu sáng để
	// ô nhập không bị chữ trắng trên nền trắng khi người dùng bật theme tối.
	return <div className="light-surface contents">{children}</div>;
}
