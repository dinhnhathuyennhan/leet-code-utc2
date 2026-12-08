import { CheckSquare, Star } from "lucide-react";
import type { ReactNode } from "react";
import type { SessionDetailData } from "@/lib/types/course";
import { useLocale } from "@/lib/i18n";

type Props = Pick<SessionDetailData, "stats" | "total_students" | "submitted_students">;

function StatCard({ title, value, icon, note, tone }: { title: string; value: ReactNode; icon: ReactNode; note: ReactNode; tone: string }) {
  return (
    <div className="rounded-2xl border bg-card p-5 shadow-xs">
      <p className="text-sm font-medium text-muted-foreground">{title}</p>
      <p className="my-2 text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{value}</p>
      <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
        <span className={`flex size-7 items-center justify-center rounded-md ${tone}`}>{icon}</span>
        <span className="font-medium">{note}</span>
      </div>
    </div>
  );
}

export function SessionStats({ stats, total_students, submitted_students }: Props) {
  const { t } = useLocale();
  // Chưa ai nộp thì không có điểm để tính trung bình → hiện "—" thay vì số giả.
  const hasScores = submitted_students > 0 && stats.avg_score != null;

  return (
    <div className="grid gap-5 md:grid-cols-2">
      <StatCard
        title={t("teacher.sessionStats.submitRate")}
        value={`${stats.submission_rate}%`}
        icon={<CheckSquare className="size-4" />}
        note={t("teacher.sessionStats.fullScoreStudents", { completed_students: stats.completed_students, total_students })}
        tone="bg-indigo-100 text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300"
      />
      <StatCard
        title={t("teacher.sessionStats.avgScore")}
        value={
          <>
            {hasScores ? stats.avg_score : "—"}
            {hasScores && <span className="text-lg font-normal text-muted-foreground"> / 10</span>}
          </>
        }
        icon={<Star className="size-4 fill-amber-500 text-amber-500" />}
        note={hasScores ? t("teacher.sessionStats.avgScoreDesc") : t("teacher.sessionStats.noScoreYet")}
        tone="bg-amber-100 text-amber-700 dark:bg-amber-500/20"
      />
    </div>
  );
}