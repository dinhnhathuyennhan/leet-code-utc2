"use client";

import { useState, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { createExam, updateExam } from "@/lib/api/endpoints/exams";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { fromDateTimeInput, toDateTimeInput } from "@/lib/helpers/datetime";
import { useLocale } from "@/lib/i18n";
import type { Exam, ExamMutationRequest } from "@/lib/types/exam";

type FieldName = "title" | "openAt" | "closeAt" | "duration" | "maxAttempts";

/** Tạo (`exam` null) hoặc sửa bài kiểm tra. */
export function ExamFormDialog({
  courseId,
  exam,
  open,
  onOpenChange,
  onSaved,
}: {
  courseId: string;
  exam: Exam | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: (exam: Exam) => void;
}) {
  const { t } = useLocale();
  const [title, setTitle] = useState(exam?.title ?? "");
  const [description, setDescription] = useState(exam?.description ?? "");
  const [openAt, setOpenAt] = useState(exam ? toDateTimeInput(exam.open_at) : "");
  const [closeAt, setCloseAt] = useState(exam ? toDateTimeInput(exam.close_at) : "");
  const [duration, setDuration] = useState(String(exam?.duration_minutes ?? 60));
  const [maxAttempts, setMaxAttempts] = useState(String(exam?.max_attempts ?? 1));
  const [errors, setErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [saving, setSaving] = useState(false);

  async function submit() {
    const next: Partial<Record<FieldName, string>> = {};
    const durationValue = Number(duration);
    const attemptsValue = Number(maxAttempts);
    if (!title.trim()) next.title = t("exam.teacher.titleRequired");
    if (!openAt) next.openAt = t("exam.teacher.required");
    if (!closeAt) next.closeAt = t("exam.teacher.required");
    if (openAt && closeAt && openAt >= closeAt) next.closeAt = t("exam.teacher.windowOrder");
    if (!Number.isInteger(durationValue) || durationValue < 1 || durationValue > 600) next.duration = t("exam.teacher.durationRange");
    if (openAt && closeAt && openAt < closeAt && !next.duration) {
      const windowMs = new Date(fromDateTimeInput(closeAt)).getTime() - new Date(fromDateTimeInput(openAt)).getTime();
      if (durationValue * 60_000 > windowMs) next.duration = t("exam.teacher.durationOverWindow", { n: windowMs / 60_000 });
    }
    if (!Number.isInteger(attemptsValue) || attemptsValue < 1 || attemptsValue > 20) next.maxAttempts = t("exam.teacher.attemptsRange");
    setErrors(next);
    if (Object.keys(next).length) return;

    const payload: ExamMutationRequest = {
      title: title.trim(),
      description: description.trim() || null,
      open_at: fromDateTimeInput(openAt),
      close_at: fromDateTimeInput(closeAt),
      duration_minutes: durationValue,
      max_attempts: attemptsValue,
    };
    setSaving(true);
    try {
      const saved = exam ? await updateExam(courseId, exam.exam_id, payload) : await createExam(courseId, payload);
      toast.success(t(exam ? "exam.teacher.saved" : "exam.teacher.created"));
      onOpenChange(false);
      onSaved(saved);
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t(exam ? "exam.teacher.edit" : "exam.teacher.create")}</DialogTitle>
          <DialogDescription>{t("exam.teacher.formDesc")}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("exam.field.title")} error={errors.title} className="sm:col-span-2">
            <Input maxLength={255} value={title} onChange={(event) => setTitle(event.target.value)} aria-invalid={Boolean(errors.title)} />
          </Field>
          <Field label={t("exam.field.description")} className="sm:col-span-2">
            <Textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={3} />
          </Field>
          <Field label={t("exam.field.openAt")} error={errors.openAt}>
            <Input type="datetime-local" value={openAt} onChange={(event) => setOpenAt(event.target.value)} aria-invalid={Boolean(errors.openAt)} />
          </Field>
          <Field label={t("exam.field.closeAt")} error={errors.closeAt}>
            <Input type="datetime-local" value={closeAt} onChange={(event) => setCloseAt(event.target.value)} aria-invalid={Boolean(errors.closeAt)} />
          </Field>
          <Field label={t("exam.field.durationMinutes")} error={errors.duration}>
            <Input type="number" min={1} max={600} value={duration} onChange={(event) => setDuration(event.target.value)} aria-invalid={Boolean(errors.duration)} />
          </Field>
          <Field label={t("exam.field.maxAttempts")} error={errors.maxAttempts}>
            <Input type="number" min={1} max={20} value={maxAttempts} onChange={(event) => setMaxAttempts(event.target.value)} aria-invalid={Boolean(errors.maxAttempts)} />
          </Field>
        </div>
        <p className="text-xs text-muted-foreground">{t("exam.teacher.windowHint")}</p>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button variant="outline" disabled={saving} onClick={() => onOpenChange(false)}>{t("action.cancel")}</Button>
          <Button disabled={saving} onClick={() => void submit()} className="bg-[#2f226b] text-white">
            {saving && <Loader2 className="size-4 animate-spin" />}
            {saving ? t("action.saving") : t("action.saveChanges")}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function Field({ label, error, className, children }: { label: string; error?: string; className?: string; children: ReactNode }) {
  return (
    <label className={`text-sm font-semibold ${className ?? ""}`}>
      {label}
      <div className="mt-1">{children}</div>
      {error && <p className="mt-1 text-xs font-normal text-red-600">{error}</p>}
    </label>
  );
}
