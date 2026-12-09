"use client";

// Cầu nối duy nhất giữa AppShell và auth-context.
// Dùng AuthProvider làm nguồn dữ liệu duy nhất cho shell.

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/context/auth-context";
import { useLocale } from "@/lib/i18n";

export type ShellRole = "admin" | "teacher" | "student";

export interface ShellUser {
  fullName: string;
  subtitle: string;
}

export function useShellUser(role: ShellRole) {
  const router = useRouter();
  const auth = useAuth();
  const { t } = useLocale();

  useEffect(() => {
    if (auth.status === "unauthenticated") {
      router.replace("/login");
    } else if (auth.status === "authenticated") {
      const expectedRole = role === "admin" ? 1 : role === "teacher" ? 2 : 3;
      if (auth.user.role_id !== expectedRole) router.replace("/");
    }
  }, [auth, role, router]);

  const user: ShellUser = auth.status === "authenticated"
    ? {
        fullName: auth.user.full_name || auth.user.email,
        subtitle: role === "admin" ? t("layout.admin") : role === "teacher" ? t("layout.teacher") : t("layout.student"),
      }
    : { fullName: "", subtitle: "" };

  return { user, logout: auth.logout };
}
