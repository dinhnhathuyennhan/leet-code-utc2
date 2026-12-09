"use client";

import { useRef, useState } from "react";
import { Download, FileArchive, Plus, Save, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { deleteProblem, updateProblem } from "@/lib/api/endpoints/courses";
import { formatDate } from "@/lib/helpers/datetime";
import {
  downloadTestcases,
  previewTestcases,
} from "@/lib/api/endpoints/testcases";
import type { ProblemUpdateRequest, SessionExercise } from "@/lib/types/course";
import {
  displayInput,
  displayOutput,
  parseDraftTestcases,
  readTestcaseFile,
  type DraftTestcase,
  type TestcaseValidationErrors,
} from "@/lib/helpers/testcases";
import type { ProblemSignature } from "@/lib/types/problem";
import {
  ProblemSignatureEditor,
  normalizeSignature,
} from "@/components/shared/problem-signature-editor";
import { ProblemTagPicker } from "@/components/shared/problem-tags";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useLocale } from "@/lib/i18n";

/** Đề cũ chưa có chữ ký: bắt đầu từ chữ ký trống, giáo viên điền để chuyển sang định dạng mới. */
const EMPTY_SIGNATURE: ProblemSignature = { function_name: "", params: [], return_type: "int" };

interface Props {
  courseId: string;
  sessionId: string;
  exercise: SessionExercise;
  onSaved: (exercise: SessionExercise) => void;
  onDeleted: () => void;
  lessonStartDate: string;
  lessonEndDate: string;
}

type Draft = Pick<
  SessionExercise,
  "title" | "description" | "constraints" | "level" | "time_limit_seconds"
> & {
  hint: string;
  complexity: string;
  signature: ProblemSignature;
  tags: string[];
  testcases: DraftTestcase[];
};

function toDraft(exercise: SessionExercise): Draft {
  return {
    title: exercise.title,
    description: exercise.description,
    constraints: exercise.constraints,
    level: exercise.level,
    time_limit_seconds: exercise.time_limit_seconds,
    signature: exercise.signature ?? EMPTY_SIGNATURE,
    tags: (exercise.tags ?? []).map((tag) => tag.slug),
    hint: exercise.hint ?? "",
    complexity: exercise.complexity ?? "",
    testcases: (exercise.testcases ?? []).map((testcase) => ({
      id: testcase.id,
      input: displayInput(testcase.input),
      expected_output: displayOutput(testcase.expected_output),
      is_sample: testcase.is_sample,
      inputValue: Array.isArray(testcase.input) ? testcase.input : undefined,
      outputValue: testcase.expected_output,
    })),
  };
}

export function SessionProblemEditor({
  courseId,
  sessionId,
  exercise,
  onSaved,
  onDeleted,
  lessonStartDate,
  lessonEndDate,
}: Props) {
  const { t } = useLocale();
  const [draft, setDraft] = useState<Draft>(() => toDraft(exercise));
  const [saving, setSaving] = useState(false);
  const [readingFile, setReadingFile] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [testcaseErrors, setTestcaseErrors] =
    useState<TestcaseValidationErrors>({});
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [importPreview, setImportPreview] = useState<{
    items: DraftTestcase[];
    errors: string[];
    warnings: string[];
  } | null>(null);
  const inputRefs = useRef<Record<number, HTMLTextAreaElement | null>>({});
  const outputRefs = useRef<Record<number, HTMLTextAreaElement | null>>({});
  const hasSubmissions = exercise.submitted_count > 0;
  // Đề cũ (chưa có chữ ký) chỉ được lưu chữ ký + testcase khi giáo viên đã điền tên hàm;
  // không điền thì chỉ lưu nội dung đề.
  const legacy = exercise.signature === null;
  const convertingLegacy = legacy && Boolean(draft.signature.function_name.trim());
  const gradingEditable = !hasSubmissions && (!legacy || convertingLegacy);

  function setField<K extends keyof Draft>(field: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [field]: value }));
  }

  function updateTestcase(
    index: number,
    field: "input" | "expected_output",
    value: string,
  ) {
    if (hasSubmissions) return;
    setDraft((current) => ({
      ...current,
      testcases: current.testcases.map((item, itemIndex) =>
        itemIndex === index
          ? {
              ...item,
              [field]: value,
              ...(field === "input"
                ? { inputValue: undefined }
                : { outputValue: undefined }),
            }
          : item,
      ),
    }));
    setTestcaseErrors((current) => ({
      ...current,
      [index]: {
        ...current[index],
        [field === "input" ? "input" : "output"]: undefined,
      },
    }));
  }

  function addTestcase() {
    if (hasSubmissions) return;
    if (draft.testcases.length >= 50) {
      toast.error(t("teacher.sessionProblemEditor.maxTestcases"));
      return;
    }
    setDraft((current) => ({
      ...current,
      testcases: [
        ...current.testcases,
        { id: -Date.now(), input: "[]", expected_output: "0", is_sample: false },
      ],
    }));
  }

  function removeTestcase(index: number) {
    if (hasSubmissions) return;
    if (draft.testcases.length <= 10) {
      toast.error(t("teacher.sessionProblemEditor.minTestcases"));
      return;
    }
    setDraft((current) =>
      current.testcases.length === 1
        ? {
            ...current,
            testcases: [
              { ...current.testcases[0], input: "", expected_output: "" },
            ],
          }
        : {
            ...current,
            testcases: current.testcases.filter(
              (_, itemIndex) => itemIndex !== index,
            ),
          },
    );
    setSelectedIds((current) =>
      current.filter((id) => id !== draft.testcases[index]?.id),
    );
    if (draft.testcases.length === 1)
      setTestcaseErrors({
        0: {
          input:
            t("teacher.sessionProblemEditor.noTestcases"),
        },
      });
  }

  function setSelectedSample(value: boolean) {
    if (hasSubmissions || !selectedIds.length) return;
    setDraft((current) => ({
      ...current,
      testcases: current.testcases.map((item) =>
        selectedIds.includes(item.id) ? { ...item, is_sample: value } : item,
      ),
    }));
    setSelectedIds([]);
  }

  function focusFirstTestcaseError(nextErrors: TestcaseValidationErrors) {
    const index = Number(Object.keys(nextErrors)[0]);
    if (!Number.isFinite(index)) return;
    window.setTimeout(
      () =>
        (nextErrors[index]?.input
          ? inputRefs.current[index]
          : outputRefs.current[index]
        )?.focus(),
      0,
    );
  }

  async function save() {
    const nextErrors: string[] = [];
    if (!draft.title.trim())
      nextErrors.push(t("teacher.sessionProblemEditor.titleRequired"));
    let testcases: ProblemUpdateRequest["testcases"];
    if (gradingEditable) {
      const sampleCount = draft.testcases.filter(
        (testcase) => testcase.is_sample,
      ).length;
      const hiddenCount = draft.testcases.length - sampleCount;
      if (draft.testcases.length < 10 || draft.testcases.length > 50)
        nextErrors.push(t("teacher.sessionProblemEditor.testcaseRange"));
      if (sampleCount < 3)
        nextErrors.push(t("teacher.sessionProblemEditor.minSamples"));
      if (hiddenCount < 5)
        nextErrors.push(t("teacher.sessionProblemEditor.minHidden"));
      // Testcase luôn là JSON: mảng đối số theo thứ tự tham số của chữ ký.
      const validation = parseDraftTestcases(draft.testcases);
      setTestcaseErrors(validation.errors);
      if (Object.keys(validation.errors).length) {
        setErrors([
          t("teacher.sessionProblemEditor.fixErrors"),
        ]);
        focusFirstTestcaseError(validation.errors);
        return;
      }
      testcases = validation.parsed;
    }
    setErrors(nextErrors);
    if (nextErrors.length) return;
    const payload: ProblemUpdateRequest = {
      title: draft.title.trim(),
      description: draft.description,
      constraints: draft.constraints,
      level: draft.level,
      hint: draft.hint || null,
      complexity: draft.complexity || null,
      // Tag không ảnh hưởng chấm nên sửa được cả khi đã có bài nộp.
      tags: draft.tags,
      // Chữ ký, testcase, giới hạn thời gian chỉ gửi khi bài chưa có bài nộp; backend chỉ
      // chặn khi giá trị thực sự khác giá trị đang lưu.
      ...(gradingEditable
        ? {
            time_limit_seconds: Number(draft.time_limit_seconds),
            signature: normalizeSignature(draft.signature),
            testcases,
          }
        : hasSubmissions || legacy
          ? {}
          : { time_limit_seconds: Number(draft.time_limit_seconds) }),
    };
    setSaving(true);
    try {
      const updated = await updateProblem(
        courseId,
        sessionId,
        exercise.id,
        payload,
      );
      onSaved({
        ...exercise,
        ...draft,
        signature: updated.signature,
        function_name: updated.function_name,
        tags: updated.tags,
        supported_languages: updated.supported_languages,
        starter_code: updated.starter_code,
        starter_codes: updated.starter_codes,
        hint: draft.hint || null,
        complexity: draft.complexity || null,
        total_number_testcase: updated.total_number_testcase,
        testcases: updated.testcases,
      });
      setImportPreview(null);
      toast.success(t("teacher.sessionProblemEditor.saved"));
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : t("teacher.sessionProblemEditor.saveFailed"),
      );
    } finally {
      setSaving(false);
    }
  }

  async function importTestcases(file: File) {
    if (hasSubmissions) {
      toast.error(t("teacher.sessionProblemEditor.lockedTestcases"));
      return;
    }
    setReadingFile(true);
    try {
      const result = await readTestcaseFile(file);
      if (result.errors.length) {
        setImportPreview({
          items: result.items,
          errors: result.errors,
          warnings: [],
        });
        return;
      }
      // Backend kiểm tra theo chữ ký đang lưu của bài (đề cũ chưa có chữ ký trả 409).
      const remote = await previewTestcases(
        { courseId, lessonId: sessionId, problemId: exercise.id },
        result.raw,
      );
      const remoteErrors = remote.errors.map(
        (item) => t("teacher.sessionProblemEditor.rowError", { index: item.index, message: item.message }),
      );
      const preview = {
        items: result.items,
        errors: remoteErrors,
        warnings: remote.warnings.map((item) => item.message),
      };
      setImportPreview(preview);
      if (!preview.errors.length && remote.valid) {
        setDraft((current) => ({ ...current, testcases: result.items }));
        setTestcaseErrors({});
        toast.success(
          t("teacher.sessionProblemEditor.draftLoaded"),
        );
      }
    } catch (error) {
      setImportPreview({
        items: [],
        errors: [
          error instanceof Error
            ? error.message
            : t("teacher.sessionProblemEditor.checkFailed"),
        ],
        warnings: [],
      });
    } finally {
      setReadingFile(false);
    }
  }

  async function exportTestcases(format: "json" | "zip") {
    if (
      !window.confirm(
        t("teacher.sessionProblemEditor.exportWarning"),
      )
    )
      return;
    try {
      const blob = await downloadTestcases(
        { courseId, lessonId: sessionId, problemId: exercise.id },
        format,
      );
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `testcases_${exercise.id}.${format}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : t("teacher.sessionProblemEditor.downloadFailed"),
      );
    }
  }

  async function removeProblem() {
    if (
      !window.confirm(
        t("teacher.sessionProblemEditor.deleteConfirm"),
      )
    )
      return;
    try {
      await deleteProblem(courseId, sessionId, exercise.id);
      onDeleted();
      toast.success(t("teacher.sessionProblemEditor.deleted"));
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : t("teacher.sessionProblemEditor.deleteFailed"),
      );
    }
  }

  return (
    <section className="space-y-4 rounded-xl border bg-card p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h2 className="font-bold text-[#2f226b]">
            {t("teacher.sessionProblemEditor.heading")} {exercise.order}
          </h2>
          <p className="text-xs text-muted-foreground">
            {t("teacher.sessionProblemEditor.headingDesc")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            onClick={() => void removeProblem()}
            className="text-red-600"
          >
            <Trash2 className="size-4" /> {t("teacher.sessionProblemEditor.delete")}
          </Button>
          <Button
            onClick={() => void save()}
            disabled={saving}
            className="bg-[#2f226b] text-white"
          >
            <Save className="size-4" /> {saving ? t("action.saving") : t("teacher.sessionProblemEditor.save")}
          </Button>
        </div>
      </div>
      {errors.length > 0 && (
        <div
          role="alert"
          className="space-y-1 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
        >
          {errors.map((error) => (
            <p key={error}>{error}</p>
          ))}
        </div>
      )}
      <label className="block space-y-1 text-xs font-semibold">
        {t("teacher.sessionProblemEditor.title")}
        <Input
          value={draft.title}
          onChange={(event) => setField("title", event.target.value)}
          className="bg-indigo-50/70"
        />
      </label>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1 text-xs font-semibold">
          {t("student.assignment.stat.level")}
          <select
            value={draft.level}
            onChange={(event) =>
              setField("level", event.target.value as Draft["level"])
            }
            className="mt-1 h-9 w-full rounded-lg border bg-indigo-50/70 px-2 text-sm"
          >
            <option value="easy">{t("level.easy")}</option>
            <option value="medium">{t("level.medium")}</option>
            <option value="hard">{t("level.hard")}</option>
          </select>
        </label>
        <label className="space-y-1 text-xs font-semibold">
          {t("teacher.sessionProblemEditor.timeLimitSec")}
          <Input
            disabled={hasSubmissions}
            type="number"
            value={draft.time_limit_seconds}
            onChange={(event) =>
              setField("time_limit_seconds", Number(event.target.value))
            }
            className="bg-indigo-50/70"
          />
        </label>
        <div className="space-y-1 text-xs font-semibold">
          <span>{t("teacher.sessionProblemEditor.maxScore")}</span>
          <div className="flex h-9 items-center rounded-lg bg-indigo-50/70 px-3 text-sm text-muted-foreground">
            Theo testcase
          </div>
        </div>
      </div>
      <div className="rounded-lg bg-indigo-50/70 px-3 py-2 text-xs">
        <span className="font-semibold">{t("teacher.sessionProblemEditor.scheduleBySession")} </span>
        {formatDate(lessonStartDate)} – {formatDate(lessonEndDate)}
      </div>
      <label className="block space-y-1 text-xs font-semibold">
        {t("teacher.sessionProblemEditor.description")}
        <Textarea
          value={draft.description}
          onChange={(event) => setField("description", event.target.value)}
          className="min-h-40 bg-indigo-50/70"
        />
      </label>
      <div className="grid gap-3 md:grid-cols-3">
        <label className="space-y-1 text-xs font-semibold">
          {t("student.assignment.section.constraints")}
          <textarea
            value={draft.constraints}
            onChange={(event) => setField("constraints", event.target.value)}
            className="mt-1 min-h-24 w-full rounded-lg border bg-indigo-50/70 p-2 text-sm"
          />
        </label>
        <label className="space-y-1 text-xs font-semibold">
          {t("teacher.sessionProblemEditor.hint")}
          <textarea
            value={draft.hint}
            onChange={(event) => setField("hint", event.target.value)}
            className="mt-1 min-h-24 w-full rounded-lg border bg-indigo-50/70 p-2 text-sm"
          />
        </label>
        <label className="space-y-1 text-xs font-semibold">
          {t("teacher.sessionsProblems.complexity")}
          <textarea
            value={draft.complexity}
            onChange={(event) => setField("complexity", event.target.value)}
            className="mt-1 min-h-24 w-full rounded-lg border bg-indigo-50/70 p-2 text-sm"
          />
        </label>
      </div>
      <ProblemTagPicker
        value={draft.tags}
        onChange={(tags) => setField("tags", tags)}
      />
      {legacy && (
        <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
          {t("teacher.sessionProblemEditor.legacy1")}
          {" "}{t("teacher.sessionProblemEditor.legacy2")}
          {" "}{t("teacher.sessionProblemEditor.legacy3")}
        </p>
      )}
      <ProblemSignatureEditor
        value={draft.signature}
        onChange={(signature) => setField("signature", signature)}
        disabled={hasSubmissions}
        note={
          hasSubmissions
            ? t("teacher.sessionProblemEditor.signatureLocked")
            : t("teacher.sessionProblemEditor.signatureHelp")
        }
      />
      {hasSubmissions && (
        <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
          {t("teacher.sessionProblemEditor.lockedNote")}
          {" "}{t("teacher.sessionProblemEditor.lockedNote2")}
        </p>
      )}
      <div className="space-y-3 border-t pt-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-bold text-[#2f226b]">
              {t("teacher.sessionProblemEditor.manageTestcases")}{draft.testcases.length}/50 TESTS)
            </h3>
            <p className="text-xs text-muted-foreground">
              {t("teacher.sessionProblemEditor.rules1")}
              {" "}{t("teacher.sessionProblemEditor.rules2")}
            </p>
            {draft.signature.function_name.trim() && (
              <p className="text-xs text-muted-foreground">
                {t("teacher.sessionProblemEditor.inputHelp")}{" "}
                <code>
                  [
                  {draft.signature.params
                    .map((param) => `${param.name}: ${param.type}`)
                    .join(", ")}
                  ]
                </code>
                {t("teacher.sessionProblemEditor.outputType")}{" "}
                <code>
                  {draft.signature.return_type === "void"
                    ? t("teacher.sessionProblemEditor.mutatedOutput", { p0: draft.signature.params[0]?.type ?? "?", p1: draft.signature.params[0]?.name ?? t("teacher.sessionProblemEditor.firstParam") })
                    : draft.signature.return_type}
                </code>
                .
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <label
              className={`inline-flex cursor-pointer items-center gap-1 rounded-md border px-3 py-2 text-xs font-medium ${readingFile || hasSubmissions ? "pointer-events-none opacity-60" : ""}`}
            >
              <FileArchive className="size-4" />{" "}
              {readingFile ? t("teacher.sessionProblemEditor.reading") : "Import ZIP/JSON"}
              <input
                disabled={readingFile || hasSubmissions}
                type="file"
                accept=".zip,.json,application/zip,application/json"
                className="hidden"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) void importTestcases(file);
                  event.currentTarget.value = "";
                }}
              />
            </label>
            <Button
              disabled={hasSubmissions || draft.testcases.length >= 50}
              variant="outline"
              size="sm"
              onClick={addTestcase}
            >
              <Plus className="size-4" /> {t("teacher.sessionProblemEditor.addTestcase")}
            </Button>
            <Button
              disabled={!draft.testcases.length}
              variant="outline"
              size="sm"
              onClick={() => void exportTestcases("json")}
            >
              <Download className="size-4" /> Export JSON
            </Button>
            <Button
              disabled={!draft.testcases.length}
              variant="outline"
              size="sm"
              onClick={() => void exportTestcases("zip")}
            >
              <FileArchive className="size-4" /> Export ZIP
            </Button>
          </div>
        </div>
        <div
          className="rounded-lg border-2 border-dashed border-indigo-200 bg-indigo-50 p-4 text-center text-xs text-muted-foreground"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            const file = event.dataTransfer.files[0];
            if (file && !hasSubmissions) void importTestcases(file);
          }}
        >
          <FileArchive className="mx-auto mb-1 size-6 text-indigo-700" />
          <p className="font-semibold text-indigo-900">
            {t("teacher.sessionProblemEditor.dropHint")}
          </p>
          <p>
            {t("teacher.sessionProblemEditor.jsonHint")}{" "}
            <code>testcases</code>.
          </p>
        </div>
        {importPreview && (
          <div
            className={`space-y-2 rounded-lg border p-3 text-xs ${importPreview.errors.length ? "border-red-200 bg-red-50 text-red-700" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`}
          >
            <p className="font-semibold">
              Preview payload import: {importPreview.items.length} testcase
            </p>
            {importPreview.errors.map((error) => (
              <p key={error}>• {error}</p>
            ))}
            {importPreview.warnings.map((warning) => (
              <p key={warning}>{t("teacher.sessionProblemEditor.warning")} {warning}</p>
            ))}
            {!importPreview.errors.length && (
              <p>
                {t("teacher.sessionProblemEditor.payloadReplaced")}{" "}
                {t("teacher.sessionProblemEditor.toSaveDb")}
              </p>
            )}
            {importPreview.items.slice(0, 5).map((item, index) => (
              <pre
                key={item.id}
                className="overflow-x-auto rounded bg-white/70 p-2"
              >
                {t("teacher.sessionProblemEditor.row")} {index + 1}: {item.input || t("teacher.sessionProblemEditor.emptyValue")} →{" "}
                {item.expected_output || t("teacher.sessionProblemEditor.emptyValue")} ·{" "}
                {item.is_sample ? t("result.sample") : t("teacher.sessionProblemEditor.hidden")}
              </pre>
            ))}
          </div>
        )}
        {selectedIds.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 rounded-lg bg-indigo-50 p-2 text-xs">
            <span>{t("teacher.sessionProblemEditor.selected")} {selectedIds.length} testcase</span>
            <Button
              disabled={hasSubmissions}
              size="sm"
              onClick={() => setSelectedSample(true)}
            >
              {t("teacher.sessionProblemEditor.markSample")}
            </Button>
            <Button
              disabled={hasSubmissions}
              size="sm"
              variant="outline"
              onClick={() => setSelectedSample(false)}
            >
              {t("teacher.sessionProblemEditor.markHidden")}
            </Button>
          </div>
        )}
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full min-w-[780px] text-xs">
            <thead className="bg-indigo-50 text-left">
              <tr>
                <th className="px-3 py-2">{t("teacher.sessionProblemEditor.select")}</th>
                <th className="px-3 py-2">Test #</th>
                <th className="px-3 py-2">Input testcase</th>
                <th className="px-3 py-2">{t("teacher.teacherBankProblemDetail.expectedOutput")}</th>
                <th className="px-3 py-2">{t("teacher.sessionProblemEditor.sample")}</th>
                <th className="px-3 py-2">{t("teacher.pendingSubmissionsTable.actions")}</th>
              </tr>
            </thead>
            <tbody>
              {draft.testcases.map((testcase, index) => {
                const fieldError = testcaseErrors[index];
                return (
                  <tr key={testcase.id} className="border-t align-top">
                    <td className="px-3 py-2">
                      <input
                        disabled={hasSubmissions}
                        type="checkbox"
                        checked={selectedIds.includes(testcase.id)}
                        onChange={(event) =>
                          setSelectedIds((current) =>
                            event.target.checked
                              ? [...current, testcase.id]
                              : current.filter((id) => id !== testcase.id),
                          )
                        }
                        aria-label={t("teacher.sessionProblemEditor.selectTestcase", { p0: index + 1 })}
                      />
                    </td>
                    <td className="px-3 py-2 font-semibold">#{index + 1}</td>
                    <td className="px-3 py-2">
                      <Textarea
                        ref={(element) => {
                          inputRefs.current[index] = element;
                        }}
                        aria-invalid={Boolean(fieldError?.input)}
                        disabled={hasSubmissions}
                        rows={3}
                        value={testcase.input}
                        onChange={(event) =>
                          updateTestcase(index, "input", event.target.value)
                        }
                        className={`min-w-48 resize-y whitespace-pre font-mono ${fieldError?.input ? "border-red-500" : ""}`}
                      />
                      {fieldError?.input && (
                        <p className="mt-1 text-red-600">{fieldError.input}</p>
                      )}
                    </td>
                    <td className="px-3 py-2">
                      <Textarea
                        ref={(element) => {
                          outputRefs.current[index] = element;
                        }}
                        aria-invalid={Boolean(fieldError?.output)}
                        disabled={hasSubmissions}
                        rows={3}
                        value={testcase.expected_output}
                        onChange={(event) =>
                          updateTestcase(
                            index,
                            "expected_output",
                            event.target.value,
                          )
                        }
                        className={`min-w-48 resize-y whitespace-pre font-mono ${fieldError?.output ? "border-red-500" : ""}`}
                      />
                      {fieldError?.output && (
                        <p className="mt-1 text-red-600">{fieldError.output}</p>
                      )}
                    </td>
                    <td className="px-3 py-2">
                      <input
                        disabled={hasSubmissions}
                        type="checkbox"
                        checked={testcase.is_sample}
                        onChange={(event) =>
                          setDraft((current) => ({
                            ...current,
                            testcases: current.testcases.map(
                              (item, itemIndex) =>
                                itemIndex === index
                                  ? { ...item, is_sample: event.target.checked }
                                  : item,
                            ),
                          }))
                        }
                        aria-label={t("teacher.sessionProblemEditor.isSample", { p0: index + 1 })}
                      />
                    </td>
                    <td className="px-3 py-2">
                      <Button
                        disabled={
                          hasSubmissions || draft.testcases.length <= 10
                        }
                        variant="ghost"
                        size="icon"
                        onClick={() => removeTestcase(index)}
                        title={
                          hasSubmissions
                            ? t("teacher.sessionProblemEditor.deleteLocked")
                            : t("teacher.sessionProblemEditor.keepMin")
                        }
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
