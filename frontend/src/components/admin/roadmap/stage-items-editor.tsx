"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Plus, Save, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import type { ProblemListItem } from "@/lib/api/endpoints/problems";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { useReplaceStageItems } from "@/lib/hooks/use-admin-roadmap";
import { useLocale } from "@/lib/i18n";
import { STAGE_SECTIONS, type AdminStage, type AdminStageItem, type StageSection } from "@/lib/types/practice";
import { adminLevelLabel } from "../admin-problem-bank";
import { AdminDialog, ADMIN_PRIMARY, ADMIN_SELECT } from "../admin-ui";
import { MoveButtons, moveButtonId, moveItem, type MoveDirection } from "./move-buttons";
import { publishIssues, sortBySection } from "./publish-rules";
import { StageProblemPicker } from "./stage-problem-picker";
import { PublishIssueList } from "./stage-publish";

const rowId = (problemId: number) => `stage-item-${problemId}`;
const addButtonId = (section: StageSection) => `stage-add-${section}`;

/**
 * Danh sách bài của chặng, chia theo ba nhóm. `items` là danh sách đang sửa do trang giữ;
 * chỉ ghi lên server (toàn bộ danh sách) khi bấm lưu.
 */
export function StageItemsEditor({ stage, items, dirty, onChange, onSaved }: {
  stage: AdminStage;
  items: AdminStageItem[];
  dirty: boolean;
  onChange: (items: AdminStageItem[]) => void;
  onSaved: () => void;
}) {
  const { t } = useLocale();
  const save = useReplaceStageItems();
  const [picking, setPicking] = useState<StageSection | null>(null);
  const focusTarget = useRef<string | null>(null);

  // Đổi chỗ, đổi nhóm hoặc bỏ bài làm mất phần tử đang focus: trả focus sau khi danh sách mới hiện ra.
  useEffect(() => {
    if (!focusTarget.current) return;
    document.getElementById(focusTarget.current)?.focus();
    focusTarget.current = null;
  }, [items]);

  // Backend xét danh sách mới cùng bài đọc ĐÃ LƯU của chặng.
  const blocking = dirty && stage.status === "published" ? publishIssues({ ...stage, items }) : [];

  function update(next: AdminStageItem[], focusId?: string) {
    focusTarget.current = focusId ?? null;
    onChange(sortBySection(next));
  }
  function move(section: StageSection, index: number, direction: MoveDirection) {
    const group = items.filter((item) => item.section === section);
    update(
      [...items.filter((item) => item.section !== section), ...moveItem(group, index, direction)],
      moveButtonId(rowId(group[index].problem_id), direction),
    );
  }
  function toggle(problem: ProblemListItem, section: StageSection) {
    if (items.some((item) => item.problem_id === problem.id)) {
      update(items.filter((item) => item.problem_id !== problem.id));
      return;
    }
    update([...items, {
      problem_id: problem.id,
      title: problem.title,
      level: problem.level,
      section,
      practice_enabled: problem.practice_enabled !== false,
      total_number_testcase: problem.total_number_testcase,
    }]);
  }
  async function submit() {
    if (save.isPending || blocking.length) return;
    try {
      await save.mutateAsync({
        stageId: stage.stage_id,
        items: items.map(({ problem_id, section }) => ({ problem_id, section })),
      });
      onSaved();
      toast.success(t("adminRoadmap.itemsSaved"));
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  }

  return (
    <section className="space-y-5 rounded-2xl border bg-card p-4 shadow-sm sm:p-6" aria-labelledby="stage-items-title">
      <div>
        <h2 id="stage-items-title" className="font-bold">{t("adminRoadmap.itemsTitle")} ({items.length})</h2>
        <p className="text-xs text-muted-foreground">{t("adminRoadmap.itemsHelp")}</p>
      </div>
      <fieldset disabled={save.isPending} className="min-w-0 space-y-5">
        {STAGE_SECTIONS.map((section) => {
          const group = items.filter((item) => item.section === section);
          const label = t(`practice.section.${section}`);
          return (
            <div key={section} role="group" aria-label={label} className="space-y-3 rounded-xl border p-3 sm:p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold">{label} ({group.length})</h3>
                <Button id={addButtonId(section)} type="button" variant="outline" size="sm" disabled={save.isPending} onClick={() => setPicking(section)}>
                  <Plus className="size-4" />{t("adminRoadmap.addTo", { section: label })}
                </Button>
              </div>
              {!group.length && <p className="text-sm text-muted-foreground">{t("adminRoadmap.sectionEmpty")}</p>}
              <ol className="space-y-2">
                {group.map((item, index) => (
                  <li key={item.problem_id} className="flex flex-wrap items-center gap-3 rounded-lg bg-muted/50 p-3">
                    <div className="min-w-0 flex-1 basis-48 space-y-1">
                      <p className="text-sm font-medium break-words">
                        {index + 1}.{" "}
                        <Link href={`/admin/problem-bank/${item.problem_id}`} className="hover:underline">{item.title}</Link>
                      </p>
                      <p className="flex flex-wrap gap-x-2 text-xs text-muted-foreground">
                        <span>{adminLevelLabel(item.level)} · {t("adminRoadmap.testcaseCount", { count: item.total_number_testcase })}</span>
                        {!item.practice_enabled && <span className="font-medium text-amber-700 dark:text-amber-300">{t("adminRoadmap.practiceOff")}</span>}
                        {!item.total_number_testcase && <span className="font-medium text-amber-700 dark:text-amber-300">{t("adminRoadmap.noTestcase")}</span>}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        id={`${rowId(item.problem_id)}-section`}
                        value={item.section}
                        aria-label={t("adminRoadmap.changeSection", { title: item.title })}
                        className={ADMIN_SELECT}
                        onChange={(event) =>
                          // Bài chuyển sang cuối nhóm mới.
                          update(
                            [...items.filter((other) => other.problem_id !== item.problem_id), { ...item, section: event.target.value as StageSection }],
                            `${rowId(item.problem_id)}-section`,
                          )
                        }
                      >
                        {STAGE_SECTIONS.map((option) => <option key={option} value={option}>{t(`practice.section.${option}`)}</option>)}
                      </select>
                      <MoveButtons
                        idPrefix={rowId(item.problem_id)}
                        title={item.title}
                        first={index === 0}
                        last={index === group.length - 1}
                        busy={save.isPending}
                        onMove={(direction) => move(section, index, direction)}
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        disabled={save.isPending}
                        aria-label={t("adminRoadmap.removeItem", { title: item.title })}
                        onClick={() => update(items.filter((other) => other.problem_id !== item.problem_id), addButtonId(section))}
                      >
                        <X className="size-4" />
                      </Button>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          );
        })}
      </fieldset>
      <div role="status">
        <PublishIssueList id="stage-items-blocked" title={t("adminRoadmap.blockedTitle")} issues={blocking} items={items} />
      </div>
      <div className="flex flex-wrap items-center justify-end gap-3">
        {dirty && <span className="text-xs font-medium text-amber-700 dark:text-amber-300">{t("adminRoadmap.unsaved")}</span>}
        <Button
          type="button"
          className={ADMIN_PRIMARY}
          disabled={!dirty || save.isPending || blocking.length > 0}
          aria-describedby={blocking.length ? "stage-items-blocked" : undefined}
          onClick={() => void submit()}
        >
          <Save className="size-4" />{save.isPending ? t("action.saving") : t("adminRoadmap.saveItems")}
        </Button>
      </div>
      <AdminDialog
        title={picking ? t("adminRoadmap.addTo", { section: t(`practice.section.${picking}`) }) : ""}
        description={t("adminRoadmap.addToDesc")}
        open={picking !== null}
        onClose={() => setPicking(null)}
      >
        {picking && (
          <>
            <StageProblemPicker stageId={stage.stage_id} section={picking} items={items} onToggle={(problem) => toggle(problem, picking)} />
            <div className="flex justify-end">
              <Button type="button" className={ADMIN_PRIMARY} onClick={() => setPicking(null)}>{t("adminRoadmap.picker.done")}</Button>
            </div>
          </>
        )}
      </AdminDialog>
    </section>
  );
}
