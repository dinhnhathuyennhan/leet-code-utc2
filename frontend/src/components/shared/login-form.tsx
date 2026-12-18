"use client";

import * as React from "react";
import Image from "next/image";
import {
  Controller,
  FormProvider,
  useForm,
  useFormContext,
} from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import type { z } from "zod";
import { ArrowRight, AtSign, CircleX, Loader2, Lock } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { LanguageStrip } from "./language-strip";
import { PasswordInput } from "./password-input";

import { useAuth } from "@/context/auth-context";
import { ApiError } from "@/lib/api/error";
import { translate, translateMaybe, useLocale } from "@/lib/i18n";
import { loginSchema, type LoginFormValues } from "@/lib/validations/validate-field-form";
import { toast } from "sonner";

import type { UserResponse } from "@/lib/api/types";

interface LoginFormProps {
  onSuccess?: (user: UserResponse) => void;
  onSubmittingChange?: (isSubmitting: boolean) => void;
}

const FormField = Controller;

// ─── Helpers (module-scope — impure ops allowed) ───────────────────────

const WELCOME_STORAGE_KEY = "utc2:last-welcome-at";
const WELCOME_DEBOUNCE_MS = 5_000;

/**
 * Hiển thị toast chào mừng, tối đa 1 lần / 5 giây để tránh hiện lại
 * khi form remount do chuyển tab.
 *
 * Đặt ngoài component để ESLint `react-hooks/purity` không flag
 * `Date.now()` / `sessionStorage` (chỉ impure trong render, không phải callback).
 */
function maybeShowWelcomeToast(userName: string): void {
  if (typeof window === "undefined") return;
  const last = window.sessionStorage.getItem(WELCOME_STORAGE_KEY);
  const now = Date.now();
  if (last && now - Number(last) <= WELCOME_DEBOUNCE_MS) return;
  window.sessionStorage.setItem(WELCOME_STORAGE_KEY, String(now));
  const name = userName || translate("auth.login.welcomeFallback");
  toast.success(translate("auth.login.welcome", { name }));
}

function FormItem({
  children,
  className = "",
}: React.PropsWithChildren<{ className?: string }>) {
  return <div className={className}>{children}</div>;
}

function FormControl({ children }: React.PropsWithChildren) {
  return <>{children}</>;
}

function FormLabel({
  children,
  className = "",
  htmlFor,
}: React.PropsWithChildren<{ className?: string; htmlFor?: string }>) {
  return <label htmlFor={htmlFor} className={className}>{children}</label>;
}

function FormMessage({ name }: { name: string }) {
  const {
    formState: { errors },
  } = useFormContext();
  const message = errors[name]?.message;

  return message ? (
    <p className="text-xs font-normal text-red-500 mt-1">{translateMaybe(String(message))}</p>
  ) : null;
}

export function LoginForm({ onSuccess, onSubmittingChange }: LoginFormProps) {
  const auth = useAuth();
  const { login } = auth;
  const { t } = useLocale();
  const [connectionError, setConnectionError] = React.useState<string | null>(null);
  const [loginLocked, setLoginLocked] = React.useState(false);
  // Bị đá khỏi phiên vì tài khoản bị khoá (403 ACCOUNT_LOCKED), hoặc vừa đăng nhập đúng mật khẩu vào tài khoản bị khoá.
  const accountLocked =
    loginLocked || (auth.status === "unauthenticated" && auth.reason === "account-locked");

  const form = useForm<z.input<typeof loginSchema>, unknown, LoginFormValues>({
    resolver: zodResolver(loginSchema),
    mode: "onSubmit",
    reValidateMode: "onChange",
    defaultValues: {
      email: "",
      password: "",
      rememberMe: false,
    },
  });

  const isSubmitting = form.formState.isSubmitting;
  const errors = form.formState.errors;

  async function onSubmit(values: LoginFormValues) {
    setConnectionError(null);
    setLoginLocked(false);
    onSubmittingChange?.(true);
    try {
      const user = await login({
        email: values.email,
        password: values.password,
      });

      // Toast chỉ hiển thị 1 lần khi login thật sự (không hiện lại khi chuyển tab).
      // Lý do: form có thể bị remount do layout/state — chỉ fire nếu đây là login mới.
      maybeShowWelcomeToast(user.full_name);
      onSuccess?.(user);
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.isNetworkError) {
          setConnectionError(t("error.network"));
          toast.error(t("error.network"));
          return;
        }

        if (error.code === "ACCOUNT_LOCKED") {
          // Mật khẩu đúng nhưng tài khoản bị khoá: không đánh dấu ô mật khẩu là sai.
          setLoginLocked(true);
          toast.error(t("error.accountLocked"));
          return;
        }

        const message = error.detail || t("error.invalidCredentials");
        form.setError("password", {
          message,
        });
        form.resetField("password", { keepError: true });
        toast.error(message);
        return;
      }

      setConnectionError(t("error.generic"));
      toast.error(t("error.generic"));
    } finally {
      onSubmittingChange?.(false);
    }
  }

  return (
    <div className="w-full max-w-[520px] rounded-[2rem] bg-white/10 p-2.5 ring-1 ring-white/25 backdrop-blur-sm sm:rounded-[2.5rem] sm:p-4 lg:p-5">
      <div className="space-y-5 rounded-[1.5rem] bg-white p-4 shadow-2xl sm:space-y-6 sm:rounded-[2rem] sm:p-6 lg:p-7">
        {/* Header Section */}
        <header className="space-y-1.5 sm:space-y-2 text-center">
          <Image
            src="/images/code-logo.svg"
            alt="UTC2 Logo"
            width={72}
            height={40}
            className="mx-auto mb-3 h-10 w-auto sm:mb-5 sm:h-12"
          />
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-[#271756]">
            UTC2 Judge Master
          </h1>
          <p className="text-xs sm:text-sm text-slate-500 leading-relaxed max-w-[280px] sm:max-w-none mx-auto">
            {t("auth.login.subtitle")}
          </p>
        </header>

        <FormProvider {...form}>
          <form
            onSubmit={form.handleSubmit(onSubmit)}
            className="flex flex-col gap-4 sm:gap-5"
            noValidate
          >
            {/* Email Field */}
            <FormField
              control={form.control}
              name="email"
              render={({ field }) => (
                <FormItem className="flex w-full min-w-0 flex-col gap-1.5">
                  <FormLabel htmlFor="login-email" className="text-slate-700 text-xs sm:text-sm font-semibold">
                    {t("auth.login.email")} <span className="text-red-500">*</span>
                  </FormLabel>
                  <FormControl>
                    <div className="relative">
                      <AtSign
                        aria-hidden
                        className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-[#808D9F]"
                      />
                      <Input
                        id="login-email"
                        {...field}
                        type="email"
                        autoComplete="username"
                        disabled={isSubmitting}
                        placeholder="nguyenvana@st.utc2.edu.vn"
                        aria-invalid={!!errors.email}
                        className={`h-11 sm:h-12 lg:h-[48px] rounded-xl pl-11 text-xs sm:text-sm ${
                          errors.email
                            ? "border-red-500 !ring-0 focus-visible:!ring-3 focus-visible:!ring-red-500/20 focus-visible:border-red-500"
                            : ""
                        }`}
                      />
                    </div>
                  </FormControl>
                  <FormMessage name="email" />
                </FormItem>
              )}
            />

            {/* Password Field */}
            <FormField
              control={form.control}
              name="password"
              render={({ field }) => (
                <FormItem className="flex w-full min-w-0 flex-col gap-1.5">
                  <FormLabel htmlFor="login-password" className="text-slate-700 text-xs sm:text-sm font-semibold">
                    {t("auth.login.password")} <span className="text-red-500">*</span>
                  </FormLabel>
                  <FormControl>
                    <PasswordInput
                      id="login-password"
                      {...field}
                      autoComplete="current-password"
                      disabled={isSubmitting}
                      placeholder="••••••••••••"
                      aria-invalid={!!errors.password}
                      className={`h-11 sm:h-12 lg:h-[48px] rounded-xl text-xs sm:text-sm ${
                        errors.password
                          ? "border-red-500 !ring-0 focus-visible:!ring-3 focus-visible:!ring-red-500/20 focus-visible:border-red-500"
                          : ""
                      }`}
                    />
                  </FormControl>
                  <FormMessage name="password" />
                </FormItem>
              )}
            />

            {/* Remember Me Checkbox */}
            <FormField
              control={form.control}
              name="rememberMe"
              render={({ field }) => (
                <FormItem className="flex items-center gap-2.5 space-y-0 mb-0 pt-0.5">
                  <FormControl>
                    <Checkbox
                      checked={field.value}
                      onCheckedChange={field.onChange}
                      disabled={isSubmitting}
                    />
                  </FormControl>
                  <FormLabel className="text-xs sm:text-sm font-normal text-slate-600 cursor-pointer select-none">
                    {t("auth.login.remember")}
                  </FormLabel>
                </FormItem>
              )}
            />

            {/* Account Locked Alert */}
            {accountLocked && (
              <Alert
                variant="destructive"
                role="alert"
                className="items-center gap-2 rounded-xl border-red-300 bg-red-50 py-2.5 text-xs sm:text-sm text-red-600"
              >
                <Lock className="size-4 shrink-0" />
                <AlertDescription className="text-red-600">
                  {t("error.accountLocked")}
                </AlertDescription>
              </Alert>
            )}

            {/* Connection Error Alert */}
            {connectionError && (
              <Alert
                variant="destructive"
                className="items-center gap-2 rounded-xl border-red-300 bg-red-50 py-2.5 text-xs sm:text-sm text-red-600"
              >
                <CircleX className="size-4 shrink-0" />
                <AlertDescription className="text-red-600">
                  {connectionError}
                </AlertDescription>
              </Alert>
            )}

            {/* Submit Button */}
            <Button
              type="submit"
              disabled={isSubmitting}
              className="h-11 sm:h-12 lg:h-[48px] w-full rounded-xl bg-[linear-gradient(to_right,#1CB0FF_0%,#2F56D9_50%,#5F38B2_100%)] text-xs sm:text-base font-semibold shadow-lg shadow-blue-500/20 transition-[background-image,opacity] duration-200 hover:bg-[linear-gradient(to_right,#5F38B2_24%,#29184C_100%)] disabled:opacity-50"
            >
              {t("auth.login.submit")}
              {isSubmitting ? (
                <Loader2 className="ml-2 size-4 sm:size-5 animate-spin" />
              ) : (
                <ArrowRight className="ml-2 size-4 sm:size-5" />
              )}
            </Button>
          </form>
        </FormProvider>

        {/* Footer Language Strip */}
        <div className="pt-1">
          <LanguageStrip />
        </div>
      </div>
    </div>
  );
}
