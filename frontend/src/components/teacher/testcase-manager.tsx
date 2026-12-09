"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Download, Loader2, Plus, Trash2, WandSparkles } from "lucide-react";
import { toast } from "sonner";
import {
  addTestcase,
  deleteTestcase,
  downloadTestcases,
  getTestcases,
  previewTestcases,
  updateTestcase,
  type Testcase,
} from "@/lib/api/endpoints/testcases";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { ErrorState } from "@/components/shared/page-state";
import {
  displayInput,
  displayOutput,
  parseInputText,
  parseOutputText,
} from "@/lib/helpers/testcases";
import { useLocale } from "@/lib/i18n";
type Filter = "all" | "sample" | "hidden";
export function TestcaseManager({
  courseId,
  lessonId,
  problemId,
  hasSubmissions = false,
}: {
  courseId: string;
  lessonId: string;
  problemId: string;
  hasSubmissions?: boolean;
}) {
  const { t } = useLocale();
  const args = useMemo(
    () => ({ courseId, lessonId, problemId }),
    [courseId, lessonId, problemId],
  );
  const [items, setItems] = useState<Testcase[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [input, setInput] = useState("");
  const [output, setOutput] = useState("0");
  const [sample, setSample] = useState(false);
  const [saving, setSaving] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<Testcase | null>(null);
  const [preview, setPreview] = useState<string[]>([]);
  const load = useCallback(async () => {
    try {
      const result = await getTestcases(args);
      setItems(result.testcases);
      setError(null);
    } catch (requestError) {
      setError(requestError);
    } finally {
      setLoading(false);
    }
  }, [args]);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [load]);
  const visible = useMemo(
    () =>
      filter === "all"
        ? items
        : items.filter((item) =>
            filter === "sample" ? item.is_sample : !item.is_sample,
          ),
    [filter, items],
  );
  const reset = () => {
    setEditing(null);
    setInput("");
    setOutput("0");
    setSample(false);
    setPreview([]);
  };
  const parse = () => ({
    input: parseInputText(input),
    expected_output: parseOutputText(output),
    is_sample: sample,
  });
  async function save() {
    if (saving || hasSubmissions) return;
    try {
      const data = parse();
      setSaving(true);
      if (editing === null || editing === -1) await addTestcase(args, data);
      else await updateTestcase({ ...args, testcaseId: editing }, data);
      toast.success(
        editing === -1 ? t("teacher.testcaseManager.added") : t("teacher.testcaseManager.updated"),
      );
      reset();
      await load();
    } catch (requestError) {
      toast.error(
        requestError instanceof Error
          ? requestError.message
          : t("teacher.testcaseManager.invalidOrSaveFailed"),
      );
    } finally {
      setSaving(false);
    }
  }
  async function remove() {
    if (!pendingDelete || saving || hasSubmissions) return;
    setSaving(true);
    try {
      await deleteTestcase({ ...args, testcaseId: pendingDelete.id });
      toast.success(t("teacher.testcaseManager.deleted"));
      setPendingDelete(null);
      await load();
    } catch (requestError) {
      toast.error(
        requestError instanceof Error
          ? requestError.message
          : t("teacher.testcaseManager.deleteFailed"),
      );
    } finally {
      setSaving(false);
    }
  }
  async function validateAll() {
    try {
      const result = await previewTestcases(
        args,
        items.map((item) => ({
          input: item.input,
          expected_output: item.expected_output,
          is_sample: item.is_sample,
        })),
      );
      setPreview(
        result.errors.map((item) => `Testcase #${item.index}: ${item.message}`),
      );
      if (result.valid)
        toast.success(t("teacher.testcaseManager.payloadOk", { count: result.count }));
    } catch (requestError) {
      toast.error(
        requestError instanceof Error
          ? requestError.message
          : t("teacher.testcaseManager.checkFailed"),
      );
    }
  }
  async function exportFile() {
    try {
      const blob = await downloadTestcases(args);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `testcases_${problemId}.json`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (requestError) {
      toast.error(
        requestError instanceof Error
          ? requestError.message
          : t("teacher.sessionProblemEditor.downloadFailed"),
      );
    }
  }
  if (loading)
    return (
      <div className="rounded-2xl border bg-card p-6 text-sm text-muted-foreground">
        {t("teacher.testcaseManager.loading")}
      </div>
    );
  if (error) return <ErrorState error={error} onRetry={() => void load()} />;
  return (
    <section className="space-y-4 rounded-2xl border bg-card p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-[#2f226b]">Testcase</h2>
          <p className="text-sm text-muted-foreground">
            {items.length}/50 testcase ·{" "}
            {items.filter((item) => item.is_sample).length} {t("teacher.testcaseManager.samplesSep")}{" "}
            {items.filter((item) => !item.is_sample).length} {t("teacher.testcaseManager.hiddenRange")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void validateAll()}
          >
            <WandSparkles className="size-4" /> {t("teacher.testcaseManager.check")}
          </Button>
          <Button variant="outline" size="sm" onClick={() => void exportFile()}>
            <Download className="size-4" /> JSON
          </Button>
          <Button
            size="sm"
            disabled={hasSubmissions || items.length >= 50}
            onClick={() => {
              reset();
              setEditing(-1);
            }}
            className="bg-[#2f226b] text-white"
          >
            <Plus className="size-4" /> {t("teacher.sessionProblemEditor.addTestcase")}
          </Button>
        </div>
      </div>
      {hasSubmissions && (
        <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-500/15 dark:text-amber-200">
          {t("teacher.testcaseManager.locked1")}
          {" "}{t("teacher.testcaseManager.locked2")}
        </p>
      )}
      <div className="flex gap-2">
        {(["all", "sample", "hidden"] as Filter[]).map((value) => (
          <Button
            key={value}
            size="sm"
            variant={filter === value ? "default" : "outline"}
            onClick={() => setFilter(value)}
          >
            {value === "all" ? t("filter.all") : value === "sample" ? t("teacher.sessionProblemEditor.sample") : t("teacher.testcaseManager.hidden")}
          </Button>
        ))}
      </div>
      {editing !== null && (
        <div className="grid gap-3 rounded-xl border bg-indigo-50/60 p-4">
          <h3 className="font-semibold">
            {editing === -1 ? t("teacher.sessionProblemEditor.addTestcase") : t("teacher.testcaseManager.editTitle", { editing })}
          </h3>
          <div className="grid gap-3 md:grid-cols-2">
            <label className="text-sm font-medium">
              {t("teacher.testcaseManager.inputValue")}
              <Textarea
                value={input}
                onChange={(event) => setInput(event.target.value)}
                rows={4}
                className="mt-1 font-mono text-xs"
                placeholder={t("teacher.testcaseManager.inputPlaceholder")}
              />
            </label>
            <label className="text-sm font-medium">
              {t("teacher.testcaseManager.outputValue")}
              <Textarea
                value={output}
                onChange={(event) => setOutput(event.target.value)}
                rows={4}
                className="mt-1 font-mono text-xs"
                placeholder={t("teacher.testcaseManager.outputPlaceholder")}
              />
            </label>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={sample}
              onChange={(event) => setSample(event.target.checked)}
            />{" "}
            {t("student.assignment.section.samples")}
          </label>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={reset}>
              {t("action.cancel")}
            </Button>
            <Button disabled={saving} onClick={() => void save()}>
              {saving && <Loader2 className="size-4 animate-spin" />}
              {saving ? t("action.saving") : t("teacher.testcaseManager.save")}
            </Button>
          </div>
        </div>
      )}
      {preview.length > 0 && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {preview.map((message) => (
            <p key={message}>{message}</p>
          ))}
        </div>
      )}
      <div className="grid gap-3">
        {visible.map((item, index) => (
          <article key={item.id} className="rounded-xl border p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0 text-sm">
                <p className="font-semibold">
                  Testcase #{index + 1}{" "}
                  {item.is_sample ? (
                    <span className="ml-2 rounded bg-emerald-100 px-2 py-0.5 text-xs text-emerald-700">
                      {t("teacher.sessionProblemEditor.sample")}
                    </span>
                  ) : (
                    <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                      {t("teacher.testcaseManager.hidden")}
                    </span>
                  )}
                </p>
                <div className="mt-2 grid gap-2 md:grid-cols-2">
                  <pre className="overflow-x-auto rounded bg-slate-50 p-2 text-xs">
                    Input: {displayInput(item.input)}
                  </pre>
                  <pre className="overflow-x-auto rounded bg-slate-50 p-2 text-xs">
                    Output: {displayOutput(item.expected_output)}
                  </pre>
                </div>
              </div>
              <div className="flex shrink-0 gap-1">
                <Button
                  size="icon"
                  variant="ghost"
                  disabled={hasSubmissions}
                  title={
                    hasSubmissions
                      ? t("teacher.testcaseManager.editLocked")
                      : t("teacher.testcaseManager.edit")
                  }
                  onClick={() => {
                    setEditing(item.id);
                    setInput(displayInput(item.input));
                    setOutput(displayOutput(item.expected_output));
                    setSample(item.is_sample);
                  }}
                  aria-label={t("teacher.testcaseManager.edit")}
                >
                  ✎
                </Button>
                <Button
                  size="icon"
                  variant="ghost"
                  disabled={hasSubmissions || items.length <= 10}
                  title={
                    hasSubmissions
                      ? t("teacher.sessionProblemEditor.deleteLocked")
                      : t("teacher.sessionProblemEditor.keepMin")
                  }
                  onClick={() => setPendingDelete(item)}
                  aria-label={t("teacher.testcaseManager.delete")}
                >
                  <Trash2 className="size-4 text-red-600" />
                </Button>
              </div>
            </div>
          </article>
        ))}
      </div>
      <AlertDialog
        open={Boolean(pendingDelete)}
        onOpenChange={(open) => {
          if (!open && !saving) setPendingDelete(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t("teacher.testcaseManager.deleteTitle")}</AlertDialogTitle>
            <AlertDialogDescription>
              {t("teacher.testcaseManager.deleteDesc")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={saving}>{t("action.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              disabled={saving}
              onClick={(event) => {
                event.preventDefault();
                void remove();
              }}
            >
              {saving && <Loader2 className="size-4 animate-spin" />} {t("teacher.testcaseManager.confirm")}
              {" "}{t("teacher.testcaseManager.deleteWord")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
