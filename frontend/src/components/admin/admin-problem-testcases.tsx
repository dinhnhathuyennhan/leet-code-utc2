"use client";

import { useState } from "react";
import { Plus, Save } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  addAdminTestcase,
  deleteAdminTestcase,
  updateAdminTestcase,
} from "@/lib/api/endpoints/admin-management";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { formatSignature } from "@/lib/helpers/signature";
import type {
  AdminProblem,
  AdminTestcase,
  AdminTestcasePayload,
} from "@/lib/types/admin";
import { AdminConfirm, ADMIN_PRIMARY } from "./admin-ui";
import { useLocale } from "@/lib/i18n";

const asText = (value: unknown) => JSON.stringify(value, null, 2) ?? "null";

function TestcaseForm({
  problem,
  testcase,
  onClose,
  onChanged,
}: {
  problem: AdminProblem;
  testcase?: AdminTestcase;
  onClose: () => void;
  onChanged: () => Promise<void>;
}) {
  const { t } = useLocale();
  const [input, setInput] = useState(
    testcase ? asText(testcase.input) : "[]",
  );
  const [output, setOutput] = useState(
    testcase ? asText(testcase.expected_output) : "null",
  );
  const [sample, setSample] = useState(testcase?.is_sample ?? false);
  const [busy, setBusy] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    let payload: AdminTestcasePayload;
    try {
      const parsedInput: unknown = JSON.parse(input);
      if (!Array.isArray(parsedInput))
        throw new Error(t("admin.adminProblemTestcases.inputArray"));
      payload = {
        input: parsedInput,
        expected_output: JSON.parse(output) as unknown,
        is_sample: sample,
        input_type: "json_args",
        expected_output_type: "json",
      };
    } catch (error) {
      toast.error(
        error instanceof SyntaxError
          ? t("admin.adminProblemTestcases.invalidJson")
          : getErrorMessage(error),
      );
      return;
    }
    setBusy(true);
    try {
      if (testcase) await updateAdminTestcase(problem.id, testcase.id, payload);
      else await addAdminTestcase(problem.id, payload);
      await onChanged();
      toast.success(testcase ? t("teacher.testcaseManager.updated") : t("teacher.testcaseManager.added"));
      onClose();
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      onSubmit={(event) => void save(event)}
      className="space-y-4 rounded-xl border bg-muted/30 p-4"
    >
      <p className="text-xs text-muted-foreground">
        {problem.signature
          ? t("admin.adminProblemTestcases.inputHelp", { p0: formatSignature(problem.signature) })
          : ""}
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block space-y-2 text-sm font-medium">
          {t("admin.adminProblemTestcases.inputLabel")}
          <Textarea
            rows={5}
            className="font-mono text-xs"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            disabled={busy}
          />
        </label>
        <label className="block space-y-2 text-sm font-medium">
          {t("admin.adminProblemTestcases.outputLabel")}
          <Textarea
            rows={5}
            className="font-mono text-xs"
            value={output}
            onChange={(event) => setOutput(event.target.value)}
            disabled={busy}
          />
        </label>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={sample}
          onChange={(event) => setSample(event.target.checked)}
          disabled={busy}
        />
        {t("admin.adminProblemTestcases.sampleLabel")}
      </label>
      <div className="flex justify-end gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={onClose}
          disabled={busy}
        >
          {t("action.cancel")}
        </Button>
        <Button type="submit" disabled={busy} className={ADMIN_PRIMARY}>
          <Save className="size-4" />
          {busy ? t("action.saving") : t("teacher.testcaseManager.save")}
        </Button>
      </div>
    </form>
  );
}

export function AdminProblemTestcases({
  problem,
  onChanged,
}: {
  problem: AdminProblem;
  onChanged: () => Promise<void>;
}) {
  const { t } = useLocale();
  const [editing, setEditing] = useState<number | "new" | null>(null);
  // Đề cũ chưa có chữ ký: backend trả 409 cho mọi thao tác testcase, cần import lại.
  const locked = problem.signature === null;
  return (
    <section className="space-y-4 rounded-2xl border bg-card p-4 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-bold">Testcase ({problem.testcases.length})</h2>
          <p className="text-xs text-muted-foreground">
            {locked
              ? t("admin.adminProblemTestcases.legacy")
              : t("admin.adminProblemTestcases.savedNow")}
          </p>
        </div>
        <Button
          variant="outline"
          onClick={() => setEditing("new")}
          disabled={locked || editing !== null}
        >
          <Plus className="size-4" />
          {t("teacher.sessionProblemEditor.addTestcase")}
        </Button>
      </div>
      {editing === "new" && (
        <TestcaseForm
          problem={problem}
          onClose={() => setEditing(null)}
          onChanged={onChanged}
        />
      )}
      {problem.testcases.map((testcase, index) => (
        <div key={testcase.id} className="space-y-3 rounded-xl border p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold">
              Test #{index + 1} {testcase.is_sample ? t("admin.adminProblemTestcases.sampleSep") : t("admin.adminProblemTestcases.hiddenSep")}
            </p>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={locked || editing !== null}
                onClick={() => setEditing(testcase.id)}
              >
                {t("action.edit")}
              </Button>
              <AdminConfirm
                label={t("admin.adminProblemBank.delete")}
                title={t("teacher.testcaseManager.deleteTitle")}
                description={t("admin.adminProblemTestcases.deleteRule")}
                disabled={
                  locked || editing !== null || problem.testcases.length <= 10
                }
                onConfirm={async () => {
                  await deleteAdminTestcase(problem.id, testcase.id);
                  await onChanged();
                  toast.success(t("teacher.testcaseManager.deleted"));
                }}
              />
            </div>
          </div>
          {editing === testcase.id ? (
            <TestcaseForm
              problem={problem}
              testcase={testcase}
              onClose={() => setEditing(null)}
              onChanged={onChanged}
            />
          ) : (
            <div className="grid gap-3 text-xs sm:grid-cols-2">
              <div>
                <p className="mb-1 text-muted-foreground">Input</p>
                <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded bg-muted p-3">
                  {asText(testcase.input)}
                </pre>
              </div>
              <div>
                <p className="mb-1 text-muted-foreground">{t("teacher.teacherBankProblemDetail.expectedOutput")}</p>
                <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded bg-muted p-3">
                  {asText(testcase.expected_output)}
                </pre>
              </div>
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
