import Link from "next/link";
import { Bell } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { SessionDetailData } from "@/lib/types/course";
import type { SessionStatus } from "@/lib/helpers/session-status";
import { useLocale } from "@/lib/i18n";

type Props = {
  alert: SessionDetailData["alert"];
  status: SessionStatus;
  listHref: string;
};

export function SessionDeadlineAlert({ alert, status, listHref }: Props) {
  const { t } = useLocale();
  if (!alert || alert.missing_students <= 0 || status === "upcoming") return null;
  const open = status === "open";

  return (
    <section
      className={`flex flex-wrap items-center justify-between gap-4 rounded-2xl border p-5 shadow-xs ${
        open
          ? "border-amber-200 bg-[#fefce8] dark:border-amber-500/30 dark:bg-amber-500/10"
          : "bg-card"
      }`}
    >
      <div className="flex items-center gap-4">
        <div
          className={`flex size-12 shrink-0 items-center justify-center rounded-xl text-white shadow-sm ${
            open ? "bg-red-600" : "bg-slate-500"
          }`}
        >
          <Bell className="size-6" />
        </div>
        <div>
          <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">
            {open ? t("teacher.sessionDeadlineAlert.title") : t("teacher.sessionDeadlineAlert.closed")}
          </h3>
          <p className="text-sm text-slate-700 dark:text-slate-300">
            <strong>{alert.missing_students} {t("student.classDetail.students")}</strong>{" "}
            {open
              ? t("teacher.sessionDeadlineAlert.openDesc", { problem: alert.problem_name ?? "", deadline: alert.deadline_text ?? "" })
              : t("teacher.sessionDeadlineAlert.notSubmitted")}
          </p>
        </div>
      </div>
      <Button asChild variant="outline" className="h-10 bg-white font-semibold dark:bg-slate-800">
        <Link href={listHref}>{t("teacher.sessionDeadlineAlert.viewList")} {alert.missing_students} SV</Link>
      </Button>
    </section>
  );
}
