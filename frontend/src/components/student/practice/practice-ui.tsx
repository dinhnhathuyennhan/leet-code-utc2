"use client";

import Link from "next/link";
import { ArrowLeft, Check, LockKeyhole, LockKeyholeOpen, type LucideIcon } from "lucide-react";
import type { ComponentProps } from "react";

import { buttonVariants } from "@/components/ui/button";
import { useLocale, type TranslationKey } from "@/lib/i18n";
import type { StageStatus } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

type LinkProps = ComponentProps<typeof Link>;

/** Link trông như nút chính. Không dùng `Button asChild` vì nó đổi vai trò của link thành button. */
export function PrimaryLink({ className, ...props }: LinkProps) {
  return (
    <Link
      className={cn(buttonVariants({ size: "lg" }), "bg-[#352078] px-4 font-semibold text-white hover:bg-[#2b1a63]", className)}
      {...props}
    />
  );
}

export function OutlineLink({ className, ...props }: LinkProps) {
  return <Link className={cn(buttonVariants({ variant: "outline", size: "lg" }), "px-3", className)} {...props} />;
}

export function BackLink({ href, children }: { href: string; children: string }) {
  return (
    <Link href={href} className="inline-flex items-center gap-1 text-sm text-indigo-700 hover:underline dark:text-indigo-300">
      <ArrowLeft className="size-4" aria-hidden /> {children}
    </Link>
  );
}

const STATUS: Record<StageStatus, { icon: LucideIcon; className: string }> = {
  passed: { icon: Check, className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300" },
  unlocked: { icon: LockKeyholeOpen, className: "bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-200" },
  locked: { icon: LockKeyhole, className: "bg-muted text-muted-foreground" },
};

export function StageStatusBadge({ status }: { status: StageStatus }) {
  const { t } = useLocale();
  const { icon: Icon, className } = STATUS[status];
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-0.5 text-xs font-semibold", className)}>
      <Icon className="size-3.5" aria-hidden /> {t(`practice.status.${status}`)}
    </span>
  );
}

/** Tiến độ bài bắt buộc của chặng. `value` và `max` đếm theo số bài. */
export function RequiredProgress({ value, max }: { value: number; max: number }) {
  const { t } = useLocale();
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
        <span>{t("practice.requiredProgress")}</span>
        <span className="font-semibold tabular-nums text-foreground">{value}/{max}</span>
      </div>
      <div
        role="progressbar"
        aria-label={t("practice.requiredProgress")}
        aria-valuemin={0}
        aria-valuenow={value}
        aria-valuemax={max}
        aria-valuetext={`${value}/${max}`}
        className="h-2 overflow-hidden rounded-full bg-muted"
      >
        <div className="h-full rounded-full bg-emerald-500" style={{ width: `${max ? (value / max) * 100 : 0}%` }} />
      </div>
    </div>
  );
}

const LEVELS: Record<string, { labelKey: TranslationKey; className: string }> = {
  easy: { labelKey: "level.easy", className: "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300" },
  medium: { labelKey: "level.medium", className: "bg-amber-50 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300" },
  hard: { labelKey: "level.hard", className: "bg-red-50 text-red-700 dark:bg-red-500/20 dark:text-red-300" },
};

export function LevelBadge({ level }: { level: string }) {
  const { t } = useLocale();
  const known = LEVELS[level];
  return (
    <span className={cn("shrink-0 rounded px-1.5 py-0.5 text-[11px] font-medium", known?.className ?? "bg-muted text-muted-foreground")}>
      {known ? t(known.labelKey) : level}
    </span>
  );
}
