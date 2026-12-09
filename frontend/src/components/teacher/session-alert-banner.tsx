import { CircleAlert, CircleCheck } from "lucide-react";

import { formatDeadline } from "@/lib/helpers/format";
import type { CourseSession } from "@/lib/types/course";
import { useLocale } from "@/lib/i18n";

/** Banner vàng tóm tắt tiến độ của buổi đang mở. */
export function SessionAlertBanner({ session, studentCount }: { session: CourseSession; studentCount: number }) {
  const { t } = useLocale();
  const progress = session.progress;
  if (!progress) return null;

  return (
    <div className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-amber-200 bg-amber-50 p-5 shadow-sm dark:border-amber-500/30 dark:bg-amber-500/10">
      <div className="space-y-2">
        <h3 className="text-lg font-semibold">
          {t("teacher.alert.running", { order: session.order, submitted: progress.students_submitted, total: studentCount })}
        </h3>
        <p className="flex items-center gap-2 text-sm font-medium text-emerald-700 dark:text-emerald-400">
          <CircleCheck className="size-4" /> {t("teacher.alert.completed", { count: progress.completed_count })}
        </p>
        {progress.compile_error_count > 0 && (
          <p className="flex items-center gap-2 text-sm font-medium text-amber-700 dark:text-amber-400">
            <CircleAlert className="size-4" /> {t("teacher.alert.needHelp", { count: progress.compile_error_count })}
          </p>
        )}
      </div>
      <div className="flex flex-col items-end gap-2">
        <p className="text-xs text-muted-foreground">{t("teacher.sessionAlertBanner.deadline")} {formatDeadline(session.deadline)}</p>
      </div>
    </div>
  );
}
