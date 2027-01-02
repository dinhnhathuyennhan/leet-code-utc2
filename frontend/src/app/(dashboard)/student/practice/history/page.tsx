"use client";

import { useSearchParams } from "next/navigation";

import { BackLink } from "@/components/student/practice/practice-ui";
import { parseRouteId } from "@/components/student/practice/route-id";
import { PracticeSubmissionView } from "@/components/student/practice/submission-detail";
import { historyHref, PracticeSubmissionTable } from "@/components/student/practice/submission-list";
import { useLocale } from "@/lib/i18n";

/**
 * Lịch sử luyện tập. Trạng thái nằm trên URL để nút Quay lại của trình duyệt hoạt động:
 * `?page=` là trang của danh sách, `?submission=` mở chi tiết một bài nộp.
 */
export default function PracticeHistoryPage() {
  const { t } = useLocale();
  const params = useSearchParams();
  const page = parseRouteId(params.get("page")) ?? 1;
  const submission = params.get("submission");

  if (submission !== null) {
    return <PracticeSubmissionView key={submission} submissionId={parseRouteId(submission)} backHref={historyHref(page)} />;
  }

  return (
    <div className="space-y-5">
      <header>
        <BackLink href="/student/practice">{t("practice.backToRoadmap")}</BackLink>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">{t("practice.history")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("practice.history.desc")}</p>
      </header>
      <PracticeSubmissionTable page={page} />
    </div>
  );
}
