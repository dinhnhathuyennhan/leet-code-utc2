"use client";

import { useState } from "react";
import { Eye, Pencil, Save } from "lucide-react";
import { toast } from "sonner";

import { Markdown } from "@/components/shared/markdown";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { useUpdateStage } from "@/lib/hooks/use-admin-roadmap";
import { LOCALE_LABELS, LOCALES, useLocale, type Locale } from "@/lib/i18n";
import type { AdminStage, StageCreatePayload, StageUpdatePayload } from "@/lib/types/practice";
import { ADMIN_PRIMARY } from "../admin-ui";
import { readingIssues } from "./publish-rules";
import { PublishIssueList } from "./stage-publish";

export type StageInfo = Required<StageCreatePayload>;

function ReadingField({ locale, value, onChange }: { locale: Locale; value: string; onChange: (value: string) => void }) {
  const { t } = useLocale();
  const [preview, setPreview] = useState(false);
  const id = `stage-reading-${locale}`;
  const label = t(`adminRoadmap.field.reading_${locale}`);
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {preview ? <p className="text-sm font-medium">{label}</p> : <label htmlFor={id} className="text-sm font-medium">{label}</label>}
        <Button type="button" variant="outline" size="sm" aria-label={`${preview ? t("adminRoadmap.write") : t("adminRoadmap.preview")}: ${label}`} onClick={() => setPreview(!preview)}>
          {preview ? <Pencil className="size-4" /> : <Eye className="size-4" />}
          {preview ? t("adminRoadmap.write") : t("adminRoadmap.preview")}
        </Button>
      </div>
      {preview ? (
        <div role="region" aria-label={`${t("adminRoadmap.preview")}: ${label}`} tabIndex={0} className="h-96 overflow-y-auto rounded-lg border p-4">
          {value.trim() ? <Markdown>{value}</Markdown> : <p className="text-sm text-muted-foreground">{t("adminRoadmap.previewEmpty")}</p>}
        </div>
      ) : (
        <Textarea id={id} value={value} onChange={(event) => onChange(event.target.value)} className="h-96 resize-y font-mono text-xs" />
      )}
    </div>
  );
}

/**
 * Thông tin hai ngôn ngữ và bài đọc. `values` là bản đang sửa do trang giữ; `changes` chỉ gồm field
 * khác bản đã lưu, nên lưu không ghi đè field mà Admin khác vừa sửa.
 */
export function StageInfoForm({ stage, values, changes, onChange, onSaved }: {
  stage: AdminStage;
  values: StageInfo;
  changes: StageUpdatePayload;
  onChange: (field: keyof StageInfo, value: string) => void;
  onSaved: () => void;
}) {
  const { t } = useLocale();
  const save = useUpdateStage();
  const dirty = Object.keys(changes).length > 0;
  const blocking = dirty && stage.status === "published" ? readingIssues(values) : [];

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (save.isPending || !dirty || blocking.length) return;
    if (!values.title_vi.trim() || !values.title_en.trim()) {
      toast.error(t("adminRoadmap.titleRequired"));
      return;
    }
    try {
      await save.mutateAsync({ stageId: stage.stage_id, data: changes });
      onSaved();
      toast.success(t("adminRoadmap.infoSaved"));
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-5 rounded-2xl border bg-card p-4 shadow-sm sm:p-6" aria-labelledby="stage-info-title">
      <div>
        <h2 id="stage-info-title" className="font-bold">{t("adminRoadmap.infoTitle")}</h2>
        <p className="text-xs text-muted-foreground">{t("adminRoadmap.readingHelp")}</p>
      </div>
      <fieldset disabled={save.isPending} className="grid min-w-0 gap-6 lg:grid-cols-2">
        {LOCALES.map((locale) => (
          <div key={locale} role="group" aria-label={LOCALE_LABELS[locale]} className="min-w-0 space-y-4">
            <label className="block space-y-2 text-sm font-medium">
              {t(`adminRoadmap.field.title_${locale}`)}
              <Input value={values[`title_${locale}`]} onChange={(event) => onChange(`title_${locale}`, event.target.value)} required maxLength={255} />
            </label>
            <label className="block space-y-2 text-sm font-medium">
              {t(`adminRoadmap.field.summary_${locale}`)}
              <Textarea rows={2} value={values[`summary_${locale}`]} onChange={(event) => onChange(`summary_${locale}`, event.target.value)} />
            </label>
            <ReadingField locale={locale} value={values[`reading_${locale}`]} onChange={(value) => onChange(`reading_${locale}`, value)} />
          </div>
        ))}
      </fieldset>
      <div role="status">
        <PublishIssueList id="stage-info-blocked" title={t("adminRoadmap.blockedTitle")} issues={blocking} items={stage.items} />
      </div>
      <div className="flex flex-wrap items-center justify-end gap-3">
        {dirty && <span className="text-xs font-medium text-amber-700 dark:text-amber-300">{t("adminRoadmap.unsaved")}</span>}
        <Button type="submit" className={ADMIN_PRIMARY} disabled={!dirty || save.isPending || blocking.length > 0} aria-describedby={blocking.length ? "stage-info-blocked" : undefined}>
          <Save className="size-4" />{save.isPending ? t("action.saving") : t("adminRoadmap.saveInfo")}
        </Button>
      </div>
    </form>
  );
}
