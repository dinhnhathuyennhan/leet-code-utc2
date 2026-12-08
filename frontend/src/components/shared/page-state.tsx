"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { Inbox, Loader2, RefreshCw, WifiOff, TriangleAlert, type LucideIcon } from "lucide-react";
import { ApiError } from "@/lib/api/error";

import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { useLocale } from "@/lib/i18n";

interface ErrorStateProps {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}

/** Lỗi tải dữ liệu — hiện message từ ApiError + nút thử lại. */
export function ErrorState({ error, onRetry, className }: ErrorStateProps) {
  const { t } = useLocale();
  const [retrying, setRetrying] = useState(false);
  const retry = async () => {
    if (!onRetry || retrying) return;
    setRetrying(true);
    try { await onRetry(); } finally { setRetrying(false); }
  };
  if (error instanceof ApiError && error.isNetworkError) {
    return (
      <div role="alert" className={`flex min-h-56 flex-col items-center justify-center gap-3 rounded-xl border bg-card px-6 py-10 text-center ${className ?? ""}`}>
        <WifiOff className="size-9 text-amber-500" />
        <h2 className="text-lg font-semibold">{t("state.connectionLostTitle")}</h2>
        <p className="max-w-md text-sm text-muted-foreground">{t("state.connectionLostDesc")}</p>
        {onRetry && <Button onClick={() => void retry()} disabled={retrying} variant="outline" size="sm">{retrying ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />} {t("state.reconnect")}</Button>}
      </div>
    );
  }
  return (
    <div role="alert" className={`flex flex-col items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-6 py-10 text-center dark:border-red-500/30 dark:bg-red-500/10 ${className ?? ""}`}>
      <TriangleAlert className="size-8 text-red-500" />
      <p className="max-w-md text-sm font-medium text-red-700 dark:text-red-300">{getErrorMessage(error)}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry} className="border-red-300 bg-card text-red-600 hover:bg-red-50">
          <RefreshCw className="size-4" /> {t("action.retry")}
        </Button>
      )}
    </div>
  );
}

export function ConnectionLostState({ onRetry, retrying = false }: { onRetry: () => void; retrying?: boolean }) {
  const { t } = useLocale(); return <div role="alert" className="flex min-h-[100dvh] flex-col items-center justify-center gap-4 bg-slate-50 px-6 text-center dark:bg-slate-950"><WifiOff className="size-12 text-amber-500" /><h1 className="text-2xl font-bold">{t("state.cannotConnectTitle")}</h1><p className="max-w-md text-sm text-muted-foreground">{t("state.cannotConnectDesc")}</p><Button onClick={onRetry} disabled={retrying}>{retrying ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />} {t("action.retry")}</Button></div>;
}

export function ServerErrorState({ onRetry, retrying = false }: { onRetry: () => void; retrying?: boolean }) {
  const { t } = useLocale(); return <div role="alert" className="fixed inset-0 z-[100] flex min-h-[100dvh] flex-col items-center justify-center gap-4 bg-slate-50 px-6 text-center dark:bg-slate-950"><TriangleAlert className="size-12 text-red-500" /><h1 className="text-2xl font-bold">{t("state.serverErrorTitle")}</h1><p className="max-w-md text-sm text-muted-foreground">{t("state.serverErrorDesc")}</p><Button onClick={onRetry} disabled={retrying}>{retrying ? <Loader2 className="size-4 animate-spin" /> : <RefreshCw className="size-4" />} {t("action.retry")}</Button></div>;
}

export function ForbiddenState() {
  const { t } = useLocale(); return <div role="alert" className="fixed inset-0 z-[100] flex min-h-[100dvh] flex-col items-center justify-center gap-4 bg-slate-50 px-6 text-center dark:bg-slate-950"><TriangleAlert className="size-12 text-amber-500" /><h1 className="text-3xl font-bold">403</h1><p className="max-w-md text-sm text-muted-foreground">{t("state.forbiddenDesc")}</p><Link href="/" className="inline-flex h-9 items-center rounded-md bg-[#34227a] px-4 text-sm font-medium text-white">{t("state.backHome")}</Link></div>;
}

export function NotFoundState({ description }: { description?: string }) {
  const { t } = useLocale(); return <div role="alert" className="fixed inset-0 z-[100] flex min-h-[100dvh] flex-col items-center justify-center gap-4 bg-slate-50 px-6 text-center dark:bg-slate-950"><Inbox className="size-12 text-indigo-500" /><h1 className="text-3xl font-bold">404</h1><p className="max-w-md text-sm text-muted-foreground">{description ?? t("state.notFoundDesc")}</p><Link href="/" className="inline-flex h-9 items-center rounded-md bg-[#34227a] px-4 text-sm font-medium text-white">{t("state.backHome")}</Link></div>;
}

interface EmptyStateProps {
  icon?: LucideIcon;
  title: string;
  description?: string;
  children?: ReactNode;
}

export function EmptyState({ icon: Icon = Inbox, title, description, children }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed bg-card px-6 py-14 text-center">
      <span className="mb-1 flex size-12 items-center justify-center rounded-full bg-indigo-50 text-indigo-500 dark:bg-indigo-500/15">
        <Icon className="size-6" />
      </span>
      <p className="text-base font-semibold">{title}</p>
      {description && <p className="max-w-sm text-sm text-muted-foreground">{description}</p>}
      {children}
    </div>
  );
}
