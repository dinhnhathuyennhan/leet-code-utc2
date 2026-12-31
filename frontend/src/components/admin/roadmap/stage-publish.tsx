"use client";

import { CheckCircle2, Loader2, TriangleAlert } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { localizedField } from "@/lib/helpers/localized-field";
import { usePublishStage, useUnpublishStage } from "@/lib/hooks/use-admin-roadmap";
import { useLocale } from "@/lib/i18n";
import type { AdminStage, AdminStageItem, PublishIssue } from "@/lib/types/practice";
import { cn } from "@/lib/utils";
import { AdminConfirm, ADMIN_PRIMARY } from "../admin-ui";

export function StageStatusBadge({ status }: { status: AdminStage["status"] }) {
  const { t } = useLocale();
  return (
    <span
      className={cn(
        "rounded-md px-2 py-1 text-xs font-medium",
        status === "published"
          ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"
          : "bg-muted text-muted-foreground",
      )}
    >
      {t(`adminRoadmap.status.${status}`)}
    </span>
  );
}

/** Danh sách điều kiện công bố còn thiếu, kèm tiêu đề. Không hiện gì khi đã đủ. */
export function PublishIssueList({ id, title, issues, items }: {
  id?: string;
  title: string;
  issues: PublishIssue[];
  /** Để tra tên bài theo `problem_id`. */
  items: AdminStageItem[];
}) {
  const { t } = useLocale();
  if (!issues.length) return null;
  return (
    <div id={id} className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
      <p className="flex items-center gap-2 font-medium"><TriangleAlert className="size-4 shrink-0" aria-hidden />{title}</p>
      <ul className="mt-2 list-disc space-y-1 pl-9 break-words">
        {issues.map((issue) => (
          <li key={`${issue.code}-${issue.problem_id}`}>
            {t(`adminRoadmap.issue.${issue.code}`, {
              current: issue.current ?? 0,
              required: issue.required ?? 0,
              problem: items.find((item) => item.problem_id === issue.problem_id)?.title ?? `#${issue.problem_id}`,
            })}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function PublishReady() {
  const { t } = useLocale();
  return (
    <p className="flex items-center gap-2 text-sm text-emerald-700 dark:text-emerald-300">
      <CheckCircle2 className="size-4 shrink-0" aria-hidden />{t("adminRoadmap.ready")}
    </p>
  );
}

/** Nút công bố hoặc gỡ công bố. `dirty`: còn thay đổi chưa lưu, vì công bố chỉ dùng bản đã lưu. */
export function StagePublishButton({ stage, dirty = false, issuesId }: { stage: AdminStage; dirty?: boolean; issuesId?: string }) {
  const { t, locale } = useLocale();
  const publish = usePublishStage();
  const unpublish = useUnpublishStage();
  const title = localizedField(stage, "title", locale);

  if (stage.status === "published") {
    return (
      <AdminConfirm
        label={t("adminRoadmap.unpublish")}
        ariaLabel={`${t("adminRoadmap.unpublish")}: ${title}`}
        title={t("adminRoadmap.unpublishTitle", { title })}
        description={t("adminRoadmap.unpublishDesc")}
        onConfirm={async () => {
          await unpublish.mutateAsync(stage.stage_id);
          toast.success(t("adminRoadmap.unpublishedDone", { title }));
        }}
      />
    );
  }
  return (
    <Button
      type="button"
      size="sm"
      className={ADMIN_PRIMARY}
      disabled={publish.isPending || dirty || stage.publish_issues.length > 0}
      aria-label={`${t("adminRoadmap.publish")}: ${title}`}
      aria-describedby={issuesId}
      onClick={() =>
        publish.mutate(stage.stage_id, {
          onSuccess: () => toast.success(t("adminRoadmap.publishedDone", { title })),
          onError: (error) => toast.error(getErrorMessage(error)),
        })
      }
    >
      {publish.isPending && <Loader2 className="size-4 animate-spin" />}
      {t("adminRoadmap.publish")}
    </Button>
  );
}
