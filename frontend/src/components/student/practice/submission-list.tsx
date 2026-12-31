"use client";

import Link from "next/link";
import { Code2 } from "lucide-react";

import { OutlineLink, PrimaryLink } from "@/components/student/practice/practice-ui";
import { SubmissionStatusBadge } from "@/components/student/submission-status-badge";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/helpers/datetime";
import { findLanguageOption } from "@/lib/helpers/languages";
import { isGradingStatus } from "@/lib/helpers/submission-status";
import { usePracticeSubmissions } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";
import type { PracticeSubmissionItem } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 20;

/** URL của trang lịch sử; trang 1 thì bỏ tham số `page`. */
export function historyHref(page: number, submissionId?: number): string {
  const params = new URLSearchParams();
  if (page > 1) params.set("page", String(page));
  if (submissionId !== undefined) params.set("submission", String(submissionId));
  const query = params.toString();
  return `/student/practice/history${query ? `?${query}` : ""}`;
}

/** Danh sách bài đã nộp ở khu luyện tập, phân trang theo URL. */
export function PracticeSubmissionTable({ page }: { page: number }) {
  const { t } = useLocale();
  const query = usePracticeSubmissions({ page, page_size: PAGE_SIZE });

  if (query.isPending) {
    return (
      <div className="space-y-2" aria-busy="true" aria-label={t("history.loading")}>
        {[1, 2, 3, 4, 5].map((item) => <Skeleton key={item} className="h-16 w-full rounded-xl motion-reduce:animate-none" />)}
      </div>
    );
  }
  if (!query.data) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;

  const { items, total } = query.data;
  if (!total) {
    return (
      <EmptyState icon={Code2} title={t("practice.history.emptyTitle")} description={t("practice.history.emptyDesc")}>
        <PrimaryLink href="/student/practice" className="mt-3">{t("practice.history.openRoadmap")}</PrimaryLink>
      </EmptyState>
    );
  }
  if (!items.length) {
    return (
      <EmptyState icon={Code2} title={t("practice.history.emptyPage")}>
        <OutlineLink href={historyHref(1)} className="mt-3">{t("practice.history.firstPage")}</OutlineLink>
      </EmptyState>
    );
  }

  const totalPages = Math.ceil(total / PAGE_SIZE);
  return (
    <div className="space-y-4">
      <ul
        aria-busy={query.isPlaceholderData}
        className={cn("divide-y overflow-hidden rounded-2xl border bg-card", query.isPlaceholderData && "opacity-60")}
      >
        {items.map((item) => <SubmissionRow key={item.id} item={item} href={historyHref(page, item.id)} />)}
      </ul>
      {totalPages > 1 && (
        <nav aria-label={t("practice.history.pagination")} className="flex items-center justify-center gap-3 text-sm">
          {page > 1 && <OutlineLink href={historyHref(page - 1)}>{t("practice.history.prev")}</OutlineLink>}
          <span className="tabular-nums text-muted-foreground">{t("practice.history.page", { page, total: totalPages })}</span>
          {page < totalPages && <OutlineLink href={historyHref(page + 1)}>{t("practice.history.next")}</OutlineLink>}
        </nav>
      )}
    </div>
  );
}

function SubmissionRow({ item, href }: { item: PracticeSubmissionItem; href: string }) {
  const { t } = useLocale();
  return (
    <li>
      <Link
        href={href}
        className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3 outline-none transition-colors hover:bg-muted/40 focus-visible:ring-3 focus-visible:ring-indigo-500 focus-visible:ring-inset"
      >
        <span className="min-w-0 flex-1 basis-48">
          <span className="block truncate text-sm font-semibold">{item.problem_title}</span>
          <span className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-muted-foreground">
            <span>{findLanguageOption(item.language)?.label ?? item.language}</span>
            <span>{formatDateTime(item.submitted_datetime)}</span>
          </span>
        </span>
        <span className="flex items-center gap-3 text-xs text-muted-foreground">
          {!isGradingStatus(item.status) && item.status !== "internal_error" && (
            <span className="tabular-nums">{item.passed_count}/{item.total_testcases} {t("history.testSuffix")}</span>
          )}
          <SubmissionStatusBadge status={item.status} />
        </span>
      </Link>
    </li>
  );
}
