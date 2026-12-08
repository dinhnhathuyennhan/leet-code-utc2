// app/login/page.tsx
"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowLeft, Loader2, LogOut } from "lucide-react";
import { LoginForm } from "@/components/shared/login-form";
import type { UserResponse } from "@/lib/api/types";
import { AuthLayout } from "@/components/shared/auth-layout";
import { getHomePath } from "@/lib/auth/redirect";
import { useAuth } from "@/context/auth-context";
import { Button } from "@/components/ui/button";
import { useLocale } from "@/lib/i18n";

export default function LoginPage() {
  const router = useRouter();
  const auth = useAuth();
  const { t } = useLocale();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [isRedirecting, setIsRedirecting] = useState(false);
  const [isSubmittingLogin, setIsSubmittingLogin] = useState(false);

  const handleSubmittingChange = (isSubmitting: boolean) => {
    setIsSubmittingLogin(isSubmitting);
  };

  const handleLoginSuccess = (user: UserResponse) => {
    setIsRedirecting(true);
    router.replace(getHomePath(user));
  };

  const handleLogout = async () => {
    setIsLoggingOut(true);
    await auth.logout();
    setIsLoggingOut(false);
  };

  if (isRedirecting) {
    return (
      <div className="flex h-[100dvh] w-full items-center justify-center bg-slate-900" aria-busy="true">
        <Loader2 className="size-8 animate-spin text-white" />
      </div>
    );
  }

  if (
    auth.status === "authenticated" &&
    !isSubmittingLogin
  ) {
    return (
      <AuthLayout>
        <div className="w-full max-w-md rounded-3xl bg-white p-8 text-center shadow-2xl">
          <h1 className="text-2xl font-bold text-slate-900">{t("auth.alreadyTitle")}</h1>
          <p className="mt-3 text-sm leading-6 text-slate-600">
            {t("auth.alreadyDesc", { email: auth.user.email })}
          </p>
          <div className="mt-7 flex flex-col-reverse gap-3 sm:flex-row sm:justify-center">
            <Button type="button" variant="outline" onClick={() => router.back()}>
              <ArrowLeft />
              {t("action.cancel")}
            </Button>
            <Button type="button" onClick={handleLogout} disabled={isLoggingOut}>
              <LogOut />
              {isLoggingOut ? t("auth.loggingOut") : t("layout.logout")}
            </Button>
          </div>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout>
      <LoginForm
        onSuccess={handleLoginSuccess}
        onSubmittingChange={handleSubmittingChange}
      />
    </AuthLayout>
  );
}