"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { BookOpenCheck, Loader2, Plus, Route, TriangleAlert, Users } from "lucide-react";
import { toast } from "sonner";

import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { localizedField } from "@/lib/helpers/localized-field";
import {
  useAdminStages,
  useCreateStage,
  useDeleteStage,
  useReorderStages,
  useRoadmapHealth,
} from "@/lib/hooks/use-admin-roadmap";
import { useLocale } from "@/lib/i18n";
import { STAGE_SECTIONS, type AdminStage } from "@/lib/types/practice";
import { cn } from "@/lib/utils";
import { AdminConfirm, AdminDialog, AdminHeading, AdminLoading, AdminMetric, ADMIN_PRIMARY } from "../admin-ui";
import { MoveButtons, moveButtonId, moveItem, type MoveDirection } from "./move-buttons";
import { PublishIssueList, PublishReady, StagePublishButton, StageStatusBadge } from "./stage-publish";

function RoadmapHealthPanel() {
  const { t } = useLocale();
  const { data, error, refetch, isFetching } = useRoadmapHealth();
  if (error && !data) {
    return (
      <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-card p-4 text-sm">
        <span>{t("adminRoadmap.health.failed")}</span>
        <Button type="button" variant="outline" size="sm" disabled={isFetching} onClick={() => void refetch()}>
          {isFetching && <Loader2 className="size-4 animate-spin" />}{t("action.retry")}
        </Button>
      </div>
    );
  }
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <AdminMetric label={t("adminRoadmap.health.eligible")} value={data?.eligible_problems} icon={BookOpenCheck} detail={t("adminRoadmap.health.eligibleDesc")} />
      <AdminMetric label={t("adminRoadmap.health.low")} value={data?.low_problem_students} icon={Users} detail={t("adminRoadmap.health.lowDesc")} />
      <AdminMetric
        label={t("adminRoadmap.health.incomplete")}
        value={data?.stages.filter((stage) => stage.publish_issues.length > 0).length}
        icon={TriangleAlert}
        detail={data && t("adminRoadmap.health.incompleteDesc", { total: data.stages.length })}
      />
    </div>
  );
}

function CreateStageForm({ onBusyChange }: { onBusyChange: (busy: boolean) => void }) {
  const { t } = useLocale();
  const router = useRouter();
  const create = useCreateStage();
  // Tạo xong vẫn khoá form cho tới khi sang trang mới, để bấm lần nữa không tạo trùng chặng.
  const locked = create.isPending || create.isSuccess;
  const [titleVi, setTitleVi] = useState("");
  const [titleEn, setTitleEn] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (locked) return;
    const data = { title_vi: titleVi.trim(), title_en: titleEn.trim() };
    if (!data.title_vi || !data.title_en) {
      toast.error(t("adminRoadmap.titleRequired"));
      return;
    }
    onBusyChange(true);
    try {
      const stage = await create.mutateAsync(data);
      toast.success(t("adminRoadmap.created"));
      router.push(`/admin/roadmap/${stage.stage_id}`);
    } catch (error) {
      toast.error(getErrorMessage(error));
      onBusyChange(false);
    }
  }
  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-4">
      <fieldset disabled={locked} className="space-y-4">
        <label className="block space-y-2 text-sm font-medium">
          {t("adminRoadmap.field.title_vi")}
          <Input value={titleVi} onChange={(event) => setTitleVi(event.target.value)} required maxLength={255} />
        </label>
        <label className="block space-y-2 text-sm font-medium">
          {t("adminRoadmap.field.title_en")}
          <Input value={titleEn} onChange={(event) => setTitleEn(event.target.value)} required maxLength={255} />
        </label>
      </fieldset>
      <div className="flex justify-end">
        <Button type="submit" disabled={locked} className={ADMIN_PRIMARY}>
          {locked ? t("action.processing") : t("adminRoadmap.create")}
        </Button>
      </div>
    </form>
  );
}

function StageCard({ stage, first, last, reordering, onMove }: {
  stage: AdminStage;
  first: boolean;
  last: boolean;
  reordering: boolean;
  onMove: (direction: MoveDirection) => void;
}) {
  const { t, locale } = useLocale();
  const remove = useDeleteStage();
  const title = localizedField(stage, "title", locale);
  const summary = localizedField(stage, "summary", locale);
  const issuesId = `stage-${stage.stage_id}-issues`;
  return (
    <li className="space-y-4 rounded-2xl border bg-card p-4 shadow-sm sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-56 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-muted-foreground">{t("adminRoadmap.stageNumber", { position: stage.position })}</span>
            <StageStatusBadge status={stage.status} />
          </div>
          <h3 className="font-semibold break-words">{title}</h3>
          {summary && <p className="text-sm break-words text-muted-foreground">{summary}</p>}
          <p className="text-xs text-muted-foreground">
            {STAGE_SECTIONS.map((section) => `${t(`practice.section.${section}`)}: ${stage.items.filter((item) => item.section === section).length}`).join(" · ")}
          </p>
        </div>
        <MoveButtons idPrefix={`stage-${stage.stage_id}`} title={title} first={first} last={last} busy={reordering} onMove={onMove} />
      </div>
      {stage.publish_issues.length > 0 ? (
        <PublishIssueList id={issuesId} title={t("adminRoadmap.issuesTitle")} issues={stage.publish_issues} items={stage.items} />
      ) : (
        stage.status === "draft" && <PublishReady />
      )}
      <div className="flex flex-wrap gap-2">
        <Link href={`/admin/roadmap/${stage.stage_id}`} aria-label={`${t("adminRoadmap.edit")}: ${title}`} className={cn(buttonVariants({ variant: "outline", size: "sm" }))}>
          {t("adminRoadmap.edit")}
        </Link>
        <StagePublishButton stage={stage} issuesId={stage.publish_issues.length ? issuesId : undefined} />
        {/* Backend chỉ cho xoá chặng nháp; chặng công bố phải gỡ trước. */}
        {stage.status === "draft" && (
          <AdminConfirm
            label={t("adminRoadmap.delete")}
            ariaLabel={`${t("adminRoadmap.delete")}: ${title}`}
            title={t("adminRoadmap.deleteTitle", { title })}
            description={t("adminRoadmap.deleteDesc")}
            onConfirm={async () => {
              await remove.mutateAsync(stage.stage_id);
              toast.success(t("adminRoadmap.deleted"));
            }}
          />
        )}
      </div>
    </li>
  );
}

function StageList({ stages, onReorderFailed }: { stages: AdminStage[]; onReorderFailed: () => void }) {
  const { t, locale } = useLocale();
  const reorder = useReorderStages();
  const [announcement, setAnnouncement] = useState("");
  /** Lượt đổi chỗ đang chờ xác nhận. */
  const [swap, setSwap] = useState<{ stage: AdminStage; other: AdminStage; direction: MoveDirection; next: AdminStage[] } | null>(null);
  const pendingFocus = useRef<{ buttonId: string; order: string } | null>(null);

  // Dòng đổi chỗ trong DOM thì nút vừa bấm bị mất focus: trả lại khi thứ tự mới đã hiện ra,
  // trừ khi người dùng đã chuyển sang chỗ khác.
  useEffect(() => {
    const pending = pendingFocus.current;
    if (!pending || stages.map((stage) => stage.stage_id).join() !== pending.order) return;
    pendingFocus.current = null;
    if (document.activeElement === document.body) document.getElementById(pending.buttonId)?.focus();
  }, [stages]);

  function move(index: number, direction: MoveDirection) {
    if (reorder.isPending) return;
    const stage = stages[index];
    const other = stages[index + (direction === "up" ? -1 : 1)];
    const next = moveItem(stages, index, direction);
    // Chỉ khi cả hai đang công bố thì thứ tự sinh viên thấy mới đổi, và có thể mở chặng không khoá lại được.
    if (stage.status === "published" && other.status === "published") setSwap({ stage, other, direction, next });
    else submit(stage, direction, next);
  }

  function submit(stage: AdminStage, direction: MoveDirection, next: AdminStage[]) {
    const order = next.map((item) => item.stage_id);
    pendingFocus.current = { buttonId: moveButtonId(`stage-${stage.stage_id}`, direction), order: order.join() };
    setAnnouncement("");
    reorder.mutate(order, {
      onSuccess: () =>
        setAnnouncement(t("adminRoadmap.moved", { title: localizedField(stage, "title", locale), position: next.indexOf(stage) + 1 })),
      onError: (error) => {
        pendingFocus.current = null;
        toast.error(getErrorMessage(error));
        // Có thể Admin khác vừa thêm hoặc xoá chặng.
        onReorderFailed();
      },
    });
  }

  return (
    <section className="space-y-4" aria-labelledby="roadmap-stages-title">
      <h2 id="roadmap-stages-title" className="text-lg font-bold">{t("adminRoadmap.stagesTitle")}</h2>
      <p role="status" className="sr-only">{announcement}</p>
      <ol className="space-y-4">
        {stages.map((stage, index) => (
          <StageCard
            key={stage.stage_id}
            stage={stage}
            first={index === 0}
            last={index === stages.length - 1}
            reordering={reorder.isPending}
            onMove={(direction) => move(index, direction)}
          />
        ))}
      </ol>
      <AdminDialog
        title={swap ? t("adminRoadmap.reorderTitle", { title: localizedField(swap.stage, "title", locale), other: localizedField(swap.other, "title", locale) }) : ""}
        description={t("adminRoadmap.reorderDesc")}
        open={swap !== null}
        onClose={() => setSwap(null)}
      >
        <div className="flex justify-end gap-2 pt-3">
          <Button type="button" variant="outline" onClick={() => setSwap(null)}>{t("action.cancel")}</Button>
          <Button
            type="button"
            className={ADMIN_PRIMARY}
            onClick={() => {
              if (!swap) return;
              // Đóng hộp trước để focus về lại nút lên/xuống, rồi đi tiếp như lượt đổi chỗ thường.
              setSwap(null);
              submit(swap.stage, swap.direction, swap.next);
            }}
          >
            {t("adminRoadmap.reorderConfirm")}
          </Button>
        </div>
      </AdminDialog>
    </section>
  );
}

export function AdminRoadmap() {
  const { t } = useLocale();
  const stages = useAdminStages();
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);

  return (
    <div className="space-y-6">
      <AdminHeading
        title={t("nav.roadmap")}
        description={t("adminRoadmap.desc")}
        actions={
          <Button onClick={() => setCreating(true)} disabled={!stages.data} className={ADMIN_PRIMARY}>
            <Plus className="size-4" />{t("adminRoadmap.create")}
          </Button>
        }
      />
      {stages.data ? (
        <>
          <RoadmapHealthPanel />
          {stages.data.length ? (
            <StageList stages={stages.data} onReorderFailed={() => void stages.refetch()} />
          ) : (
            <EmptyState icon={Route} title={t("adminRoadmap.empty")} description={t("adminRoadmap.emptyDesc")} />
          )}
        </>
      ) : stages.error ? (
        <ErrorState error={stages.error} onRetry={() => void stages.refetch()} />
      ) : (
        <AdminLoading />
      )}
      <AdminDialog title={t("adminRoadmap.create")} description={t("adminRoadmap.createDesc")} open={creating} onClose={() => setCreating(false)} busy={busy}>
        <CreateStageForm onBusyChange={setBusy} />
      </AdminDialog>
    </div>
  );
}
