"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, Route } from "lucide-react";

import { useBreadcrumbLabels } from "@/components/shared/breadcrumb-context";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { localizedField } from "@/lib/helpers/localized-field";
import { useAdminStage } from "@/lib/hooks/use-admin-roadmap";
import { useLocale } from "@/lib/i18n";
import type { AdminStage, AdminStageItem } from "@/lib/types/practice";
import { AdminHeading, AdminLoading } from "../admin-ui";
import { publishIssues, sortBySection } from "./publish-rules";
import { StageInfoForm, type StageInfo } from "./stage-info-form";
import { StageItemsEditor } from "./stage-items-editor";
import { PublishIssueList, PublishReady, StagePublishButton, StageStatusBadge } from "./stage-publish";
import { useUnsavedGuard } from "./use-unsaved-guard";

const INFO_FIELDS = ["title_vi", "title_en", "summary_vi", "summary_en", "reading_vi", "reading_en"] as const satisfies readonly (keyof StageInfo)[];

/** Backend tự cắt khoảng trắng hai đầu của tên chặng. */
const normalize = (field: keyof StageInfo, value: string) => (field.startsWith("title") ? value.trim() : value);

const itemsKey = (items: AdminStageItem[]) => items.map((item) => `${item.problem_id}:${item.section}`).join();

function StageForms({ stage, removed }: { stage: AdminStage; removed: boolean }) {
  const { t, locale } = useLocale();
  // Chỉ giữ phần đang sửa. Danh sách chặng tải lại ngầm chỉ cập nhật những chỗ chưa đụng tới.
  const [infoDraft, setInfoDraft] = useState<Partial<StageInfo>>({});
  const [itemsDraft, setItemsDraft] = useState<AdminStageItem[] | null>(null);

  const values = Object.fromEntries(INFO_FIELDS.map((field) => [field, infoDraft[field] ?? stage[field]])) as unknown as StageInfo;
  const changes = Object.fromEntries(
    INFO_FIELDS.filter((field) => normalize(field, values[field]) !== stage[field]).map((field) => [field, normalize(field, values[field])]),
  );
  const savedItems = sortBySection(stage.items);
  const items = itemsDraft
    ? itemsDraft.map((item) => {
        // Tình trạng bài (bật luyện tập, số testcase) luôn theo bản mới nhất.
        const saved = stage.items.find((other) => other.problem_id === item.problem_id);
        return saved ? { ...saved, section: item.section } : item;
      })
    : savedItems;
  const infoDirty = Object.keys(changes).length > 0;
  const itemsDirty = itemsKey(items) !== itemsKey(savedItems);
  const dirty = infoDirty || itemsDirty;
  const issues = dirty ? publishIssues({ ...values, items }) : stage.publish_issues;
  const title = localizedField(stage, "title", locale);

  useBreadcrumbLabels(null, null, title);
  useUnsavedGuard(dirty, t("adminRoadmap.leaveConfirm"));

  return (
    <>
      <AdminHeading
        title={title}
        description={t("adminRoadmap.stageNumber", { position: stage.position })}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <StageStatusBadge status={stage.status} />
            <StagePublishButton stage={stage} dirty={dirty} issuesId="stage-publish-state" />
          </div>
        }
      />
      {removed && (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {t("adminRoadmap.removedWhileEditing")}
        </p>
      )}
      {stage.status === "draft" && (
        <div id="stage-publish-state" className="space-y-2">
          {issues.length ? <PublishIssueList title={t("adminRoadmap.issuesTitle")} issues={issues} items={items} /> : <PublishReady />}
          {dirty && <p className="text-sm text-muted-foreground">{t("adminRoadmap.saveFirst")}</p>}
        </div>
      )}
      <StageInfoForm
        stage={stage}
        values={values}
        changes={changes}
        onChange={(field, value) => setInfoDraft((draft) => ({ ...draft, [field]: value === stage[field] ? undefined : value }))}
        onSaved={() => setInfoDraft({})}
      />
      <StageItemsEditor
        stage={stage}
        items={items}
        dirty={itemsDirty}
        // Sửa rồi trả lại như cũ thì bỏ bản nháp, để danh sách lại đi theo server.
        onChange={(next) => setItemsDraft(itemsKey(next) === itemsKey(savedItems) ? null : next)}
        onSaved={() => setItemsDraft(null)}
      />
    </>
  );
}

/** Trang sửa một chặng: thông tin và bài đọc lưu riêng với danh sách bài, vì là hai API. */
export function AdminStageEditor({ id }: { id: number }) {
  const { t } = useLocale();
  const query = useAdminStage(id);
  // Giữ bản cuối cùng để không mất nội dung đang sửa khi chặng bị Admin khác xoá.
  const [lastStage, setLastStage] = useState<AdminStage | null>(null);
  if (query.data && query.data !== lastStage) setLastStage(query.data);
  const stage = query.data ?? lastStage;

  return (
    <div className="space-y-6">
      <Link href="/admin/roadmap" className="inline-flex items-center gap-2 text-sm text-indigo-700 dark:text-indigo-300">
        <ArrowLeft className="size-4" />{t("adminRoadmap.back")}
      </Link>
      {stage ? (
        <StageForms stage={stage} removed={query.data === null} />
      ) : query.isPending ? (
        <AdminLoading />
      ) : query.error ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <EmptyState icon={Route} title={t("adminRoadmap.notFound")} description={t("adminRoadmap.notFoundDesc")} />
      )}
    </div>
  );
}
