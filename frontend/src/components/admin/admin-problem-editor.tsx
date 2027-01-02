"use client";

import { useState } from "react";
import { Plus, Save, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  ProblemSignatureEditor,
  defaultSignature,
  normalizeSignature,
} from "@/components/shared/problem-signature-editor";
import { ProblemTagPicker } from "@/components/shared/problem-tags";
import { getErrorMessage } from "@/lib/helpers/error-message";
import type { AdminProblem, AdminProblemPayload } from "@/lib/types/admin";
import type { ProblemSignature } from "@/lib/types/problem";
import { ADMIN_PRIMARY, ADMIN_SELECT } from "./admin-ui";
import { useLocale } from "@/lib/i18n";

function dateTimeInput(value: string) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(value));
  const p = Object.fromEntries(parts.map((item) => [item.type, item.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}:${p.second}`;
}
const withVietnamOffset = (value: string) =>
  `${value.length === 16 ? `${value}:00` : value}+07:00`;
const encodeJson = (value: unknown) => JSON.stringify(value, null, 2) ?? "null";
// Testcase luôn là JSON: input là mảng đối số theo đúng thứ tự tham số của chữ ký.
const draftTests = (problem?: AdminProblem) =>
  problem?.testcases.map((test) => ({
    input: encodeJson(test.input),
    expected: encodeJson(test.expected_output),
    sample: test.is_sample,
  })) ?? [{ input: "[]", expected: "null", sample: true }];

export function AdminProblemEditor({
  problem,
  onSave,
  onBusyChange,
  uploadTestcases,
  hideTestcases = false,
  defaultStart,
  defaultEnd,
}: {
  problem?: AdminProblem;
  onSave: (data: AdminProblemPayload) => Promise<unknown>;
  onBusyChange?: (busy: boolean) => void;
  uploadTestcases?: (file: File) => Promise<AdminProblem>;
  hideTestcases?: boolean;
  defaultStart?: string;
  defaultEnd?: string;
}) {
  const { t } = useLocale();
  const [title, setTitle] = useState(problem?.title ?? "");
  const [report, setReport] = useState(problem?.code ?? "");
  const [signature, setSignature] = useState<ProblemSignature>(
    problem?.signature ?? defaultSignature(),
  );
  const [tags, setTags] = useState<string[]>(
    problem?.tags.map((tag) => tag.slug) ?? [],
  );
  const [description, setDescription] = useState(problem?.description ?? "");
  const [constraints, setConstraints] = useState(problem?.constraints ?? "");
  const [level, setLevel] = useState<AdminProblemPayload["level"]>(
    (problem?.level as AdminProblemPayload["level"]) ?? "easy",
  );
  const [timeLimit, setTimeLimit] = useState(problem?.time_limit_seconds ?? 1);
  const [start, setStart] = useState(
    problem ? dateTimeInput(problem.start_datetime) : (defaultStart ?? ""),
  );
  const [end, setEnd] = useState(
    problem ? dateTimeInput(problem.end_datetime) : (defaultEnd ?? ""),
  );
  const [hint, setHint] = useState(problem?.hint ?? "");
  const [complexity, setComplexity] = useState(problem?.complexity ?? "");
  const [tests, setTests] = useState(() => draftTests(problem));
  const [busy, setBusy] = useState(false);

  function markBusy(next: boolean) {
    setBusy(next);
    onBusyChange?.(next);
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (!title.trim() || !signature.function_name.trim()) {
      toast.error(t("admin.adminProblemEditor.nameFnRequired"));
      return;
    }
    if (!start || !end || start >= end) {
      toast.error(t("admin.adminProblemEditor.openBeforeDue"));
      return;
    }
    let testcases: AdminProblemPayload["testcases"];
    try {
      testcases = tests.map((test, index) => {
        const input: unknown = JSON.parse(test.input);
        if (!Array.isArray(input))
          throw new Error(
            t("admin.adminProblemEditor.inputArray", { p0: index + 1 }),
          );
        return {
          input,
          expected_output: JSON.parse(test.expected) as unknown,
          is_sample: test.sample,
        };
      });
    } catch (error) {
      toast.error(
        error instanceof SyntaxError
          ? t("admin.adminProblemEditor.invalidJson")
          : getErrorMessage(error),
      );
      return;
    }
    // Ẩn phần testcase thì form không sửa và không gửi testcase: số lượng do nơi quản lý testcase lo,
    // còn bản trong form có thể đã cũ.
    if (!hideTestcases) {
      const sampleCount = testcases.filter((test) => test.is_sample).length;
      const hiddenCount = testcases.length - sampleCount;
      if (testcases.length < 10) {
        toast.error(t("admin.adminProblemEditor.minTotal"));
        return;
      }
      if (testcases.length > 50) {
        toast.error(t("admin.adminProblemEditor.maxTotal"));
        return;
      }
      if (sampleCount < 3) {
        toast.error(t("admin.adminProblemEditor.minSamples"));
        return;
      }
      if (hiddenCount < 5) {
        toast.error(t("admin.adminProblemEditor.minHidden"));
        return;
      }
    }
    markBusy(true);
    try {
      await onSave({
        title: title.trim(),
        report: report.trim() || null,
        signature: normalizeSignature(signature),
        tags,
        description: description.trim(),
        constraints: constraints.trim(),
        level,
        time_limit_seconds: timeLimit,
        start_datetime: withVietnamOffset(start),
        end_datetime: withVietnamOffset(end),
        hint: hint.trim() || null,
        complexity: complexity.trim() || null,
        testcases,
      });
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      markBusy(false);
    }
  }
  async function upload(file: File) {
    if (!uploadTestcases || busy) return;
    if (!/\.(json|zip)$/i.test(file.name) || file.size > 5 * 1024 * 1024) {
      toast.error(t("admin.adminProblemEditor.fileLimit"));
      return;
    }
    markBusy(true);
    try {
      const result = await uploadTestcases(file);
      if (result.testcases.length > 50) {
        toast.error(
          t("admin.adminProblemEditor.tooMany"),
        );
        return;
      }
      setTests(draftTests(result));
      toast.success(t("admin.adminProblemEditor.importedCount", { length: result.testcases.length }));
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      markBusy(false);
    }
  }
  return (
    <form onSubmit={(event) => void submit(event)} className="space-y-6">
      <fieldset disabled={busy} className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="space-y-2 text-sm font-medium">
            {t("teacher.sessionProblemEditor.title")}
            <Input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={255}
              required
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            {t("admin.adminProblemEditor.codeOptional")}
            <Input
              value={report}
              onChange={(event) => setReport(event.target.value)}
              maxLength={255}
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            {t("student.assignment.stat.level")}
            <select
              value={level}
              onChange={(event) => setLevel(event.target.value as typeof level)}
              className={`${ADMIN_SELECT} w-full`}
            >
              <option value="easy">{t("level.easy")}</option>
              <option value="medium">{t("level.medium")}</option>
              <option value="hard">{t("level.hard")}</option>
            </select>
          </label>
          <label className="space-y-2 text-sm font-medium">
            {t("teacher.sessionProblemEditor.timeLimitSec")}
            <Input
              type="number"
              min={1}
              step={1}
              value={timeLimit}
              onChange={(event) => setTimeLimit(Number(event.target.value))}
              required
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            {t("admin.adminProblemEditor.openVn")}
            <Input
              type="datetime-local"
              step={1}
              value={start}
              onChange={(event) => setStart(event.target.value)}
              required
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            {t("admin.adminProblemEditor.dueVn")}
            <Input
              type="datetime-local"
              step={1}
              value={end}
              min={start}
              onChange={(event) => setEnd(event.target.value)}
              required
            />
          </label>
        </div>
        <label className="block space-y-2 text-sm font-medium">
          {t("admin.adminProblemEditor.statement")}
          <Textarea
            rows={5}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            required
          />
        </label>
        <label className="block space-y-2 text-sm font-medium">
          {t("student.assignment.section.constraints")}
          <Textarea
            rows={3}
            value={constraints}
            onChange={(event) => setConstraints(event.target.value)}
            required
          />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="space-y-2 text-sm font-medium">
            {t("student.assignment.section.hint")}
            <Textarea
              value={hint}
              onChange={(event) => setHint(event.target.value)}
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            {t("teacher.sessionsProblems.complexity")}
            <Input
              value={complexity}
              onChange={(event) => setComplexity(event.target.value)}
              placeholder="O(n)"
            />
          </label>
        </div>
        <ProblemTagPicker value={tags} onChange={setTags} />
      </fieldset>
      <ProblemSignatureEditor
        value={signature}
        onChange={setSignature}
        disabled={busy}
        note={
          problem
            ? t("admin.adminProblemEditor.signatureHelp")
            : undefined
        }
      />
      <fieldset disabled={busy} className="space-y-5">
        {!hideTestcases && (
          <section className="space-y-4 rounded-xl border p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-semibold">Testcase ({tests.length})</h2>
              <div className="flex gap-2">
                {uploadTestcases && (
                  <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-xs">
                    <Upload className="size-4" />
                    {t("admin.adminProblemEditor.importJson")}
                    <input
                      type="file"
                      accept=".json,.zip"
                      disabled={busy}
                      className="hidden"
                      onChange={(event) => {
                        const file = event.target.files?.[0];
                        event.target.value = "";
                        if (file) void upload(file);
                      }}
                    />
                  </label>
                )}
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={tests.length >= 50}
                  onClick={() =>
                    setTests([
                      ...tests,
                      { input: "[]", expected: "null", sample: false },
                    ])
                  }
                >
                  <Plus className="size-4" />
                  {t("admin.adminProblemEditor.addTest")}
                </Button>
              </div>
            </div>
            <p className="text-xs text-muted-foreground">
              {t("admin.adminProblemEditor.inputHelp")}{" "}
              {t("admin.adminProblemEditor.outputHelp")}
              {" "}{t("admin.adminProblemEditor.rules")}
            </p>
            <p
              className={`text-xs font-medium ${tests.length >= 10 && tests.length <= 50 && tests.filter((test) => test.sample).length >= 3 && tests.filter((test) => !test.sample).length >= 5 ? "text-green-700" : "text-amber-700"}`}
            >
              {tests.length}{t("admin.adminProblemEditor.totalSep")}{" "}
              {tests.filter((test) => test.sample).length}{t("admin.adminProblemEditor.samplesMin")}{" "}
              {tests.filter((test) => !test.sample).length}{t("admin.adminProblemEditor.hiddenMin")}
            </p>
            {tests.map((test, index) => (
              <div key={index} className="space-y-3 rounded-lg bg-muted/50 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">Test #{index + 1}</span>
                  <div className="flex items-center gap-3">
                    <label className="flex items-center gap-2 text-xs">
                      <input
                        type="checkbox"
                        checked={test.sample}
                        onChange={(event) =>
                          setTests(
                            tests.map((item, i) =>
                              i === index
                                ? { ...item, sample: event.target.checked }
                                : item,
                            ),
                          )
                        }
                      />
                      {t("admin.adminProblemEditor.sampleTest")}
                    </label>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      disabled={tests.length <= 10}
                      onClick={() =>
                        setTests(tests.filter((_, i) => i !== index))
                      }
                      aria-label={t("admin.adminProblemEditor.removeTest", { p0: index + 1 })}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="space-y-1 text-xs font-medium">
                    {t("admin.adminProblemEditor.inputJson")}
                    <Textarea
                      rows={3}
                      value={test.input}
                      onChange={(event) =>
                        setTests(
                          tests.map((item, i) =>
                            i === index
                              ? { ...item, input: event.target.value }
                              : item,
                          ),
                        )
                      }
                      className="font-mono text-xs"
                    />
                  </label>
                  <label className="space-y-1 text-xs font-medium">
                    Output JSON
                    <Textarea
                      rows={3}
                      value={test.expected}
                      onChange={(event) =>
                        setTests(
                          tests.map((item, i) =>
                            i === index
                              ? { ...item, expected: event.target.value }
                              : item,
                          ),
                        )
                      }
                      className="font-mono text-xs"
                    />
                  </label>
                </div>
              </div>
            ))}
          </section>
        )}
      </fieldset>
      <div className="flex justify-end">
        <Button type="submit" disabled={busy} className={ADMIN_PRIMARY}>
          <Save className="size-4" />
          {busy
            ? t("action.processing")
            : problem
              ? t("teacher.sessionProblemEditor.save")
              : t("admin.adminProblemEditor.create")}
        </Button>
      </div>
    </form>
  );
}
