"use client";

import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { useRejudgeProblem, useSetPracticeEnabled } from "@/lib/hooks/use-admin-roadmap";
import { useLocale } from "@/lib/i18n";
import type { AdminProblem } from "@/lib/types/admin";
import { AdminConfirm } from "../admin-ui";

/** Bật/tắt luyện tập và chấm lại bài nộp chưa đạt của một bài ngân hàng. */
export function ProblemPracticeCard({ problem, onUpdated }: { problem: AdminProblem; onUpdated: (problem: AdminProblem) => void }) {
  const { t } = useLocale();
  const setEnabled = useSetPracticeEnabled(problem.id);
  const rejudge = useRejudgeProblem();
  const enabled = problem.practice_enabled === true;
  const locked = enabled && problem.in_roadmap === true;
  return (
    <section className="space-y-3 rounded-2xl border bg-card p-4 shadow-sm sm:p-6">
      <h2 className="font-semibold">{t("adminRoadmap.practice.title")}</h2>
      <p id="practice-state" className="text-sm text-muted-foreground">
        {t(enabled ? "adminRoadmap.practice.on" : "adminRoadmap.practice.off")}
        {locked && <> {t("adminRoadmap.practice.lockedByStage")}</>}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          aria-describedby="practice-state"
          disabled={setEnabled.isPending || locked}
          onClick={() =>
            setEnabled.mutate(!enabled, {
              onSuccess: (updated) => {
                onUpdated(updated);
                toast.success(t(enabled ? "adminRoadmap.practice.turnedOff" : "adminRoadmap.practice.turnedOn"));
              },
              onError: (error) => toast.error(getErrorMessage(error)),
            })
          }
        >
          {setEnabled.isPending && <Loader2 className="size-4 animate-spin" />}
          {t(enabled ? "adminRoadmap.practice.turnOff" : "adminRoadmap.practice.turnOn")}
        </Button>
        <AdminConfirm
          label={t("adminRoadmap.rejudge")}
          title={t("adminRoadmap.rejudgeTitle")}
          description={t("adminRoadmap.rejudgeDesc")}
          disabled={problem.total_number_testcase === 0}
          onConfirm={async () => {
            const { queued } = await rejudge.mutateAsync(problem.id);
            toast.success(queued ? t("adminRoadmap.rejudgeQueued", { count: queued }) : t("adminRoadmap.rejudgeNone"));
          }}
        />
      </div>
    </section>
  );
}
