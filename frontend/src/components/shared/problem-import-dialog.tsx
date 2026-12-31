"use client";

import { useRef, useState } from "react";
import { Download, FileUp, LoaderCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  importProblems,
  previewProblemImport,
  type ProblemImportPreviewResponse,
  type ProblemImportResponse,
} from "@/lib/api/endpoints/problems";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { ApiError } from "@/lib/api/error";
import { useLocale } from "@/lib/i18n";

const MAX_FILE_BYTES = 25 * 1024 * 1024;
// Cùng định dạng với docs/samples/problem-import-v2.json: chữ ký hàm chung + tag,
// starter code do hệ thống sinh nên không có trong file.
const TEMPLATE = {
  problems: [
    {
      title: "Sum Two Numbers",
      report: "EXAMPLE-001",
      signature: {
        function_name: "sumTwoNumbers",
        params: [
          { name: "a", type: "int" },
          { name: "b", type: "int" },
        ],
        return_type: "int",
      },
      tags: ["math"],
      description: "Write a function that returns the sum of two integers.",
      constraints: "-1000 <= a, b <= 1000",
      level: "easy",
      time_limit_seconds: 2,
      start_datetime: "2026-01-01T00:00:00+07:00",
      end_datetime: "2099-12-31T23:59:00+07:00",
      hint: null,
      complexity: "O(1)",
      testcases: [
        { input: [2, 3], expected_output: 5, is_sample: true },
        { input: [-1, 5], expected_output: 4, is_sample: true },
        { input: [0, 0], expected_output: 0, is_sample: true },
        { input: [1000, -1000], expected_output: 0, is_sample: false },
        { input: [999, 1], expected_output: 1000, is_sample: false },
        { input: [-1000, -1000], expected_output: -2000, is_sample: false },
        { input: [123, -23], expected_output: 100, is_sample: false },
        { input: [42, 58], expected_output: 100, is_sample: false },
        { input: [500, 500], expected_output: 1000, is_sample: false },
        { input: [-999, 999], expected_output: 0, is_sample: false },
      ],
    },
    {
      title: "Reverse Array In Place",
      report: "EXAMPLE-002",
      signature: {
        function_name: "reverseInPlace",
        params: [{ name: "nums", type: "int[]" }],
        return_type: "void",
      },
      tags: ["array", "two-pointers"],
      description:
        "Reverse nums in place. Hàm void được chấm theo giá trị của tham số đầu tiên sau khi gọi.",
      constraints: "1 <= nums.length <= 1000",
      level: "easy",
      time_limit_seconds: 2,
      start_datetime: "2026-01-01T00:00:00+07:00",
      end_datetime: "2099-12-31T23:59:00+07:00",
      hint: null,
      complexity: "O(n)",
      testcases: Array.from({ length: 10 }, (_, index) => {
        const nums = Array.from({ length: index + 1 }, (_, value) => value);
        return { input: [nums], expected_output: [...nums].reverse(), is_sample: index < 3 };
      }),
    },
  ],
};

function downloadTemplate() {
  const blob = new Blob([JSON.stringify(TEMPLATE, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "problem-import-template.json";
  link.click();
  URL.revokeObjectURL(url);
}

export function ProblemImportDialog({
  open,
  onClose,
  onImported,
  onImportOutcomeUncertain,
}: {
  open: boolean;
  onClose: () => void;
  onImported: (result: ProblemImportResponse) => void;
  onImportOutcomeUncertain: () => void;
}) {
  const { t } = useLocale();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<ProblemImportPreviewResponse | null>(
    null,
  );

  function close() {
    if (busy) return;
    setFile(null);
    setError("");
    setPreview(null);
    if (inputRef.current) inputRef.current.value = "";
    onClose();
  }

  async function previewFile() {
    if (!file || busy) return;
    if (!file.name.toLowerCase().endsWith(".json")) {
      setError(t("problemImportDialog.needJson"));
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setError(t("problemImportDialog.tooLarge"));
      return;
    }
    setBusy(true);
    setError("");
    try {
      setPreview(await previewProblemImport(file));
    } catch (requestError) {
      setError(
        requestError instanceof ApiError && requestError.isNetworkError
          ? t("problemImportDialog.timeout")
          : getErrorMessage(requestError),
      );
    } finally {
      setBusy(false);
    }
  }

  async function submit() {
    if (!file || !preview?.valid || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await importProblems(file);
      onImported(result);
      setFile(null);
      setPreview(null);
      if (inputRef.current) inputRef.current.value = "";
      onClose();
    } catch (requestError) {
      const outcomeMayBeUnknown =
        requestError instanceof ApiError &&
        (requestError.isNetworkError || requestError.status >= 500);
      if (outcomeMayBeUnknown) {
        setFile(null);
        setError("");
        setPreview(null);
        if (inputRef.current) inputRef.current.value = "";
        onClose();
        onImportOutcomeUncertain();
        return;
      }
      setError(getErrorMessage(requestError));
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) close();
      }}
    >
      <DialogContent showCloseButton={!busy} className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("problemImportDialog.title")}</DialogTitle>
          <DialogDescription>
            {t("problemImportDialog.desc1")}
            {" "}{t("problemImportDialog.desc2")}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="rounded-lg bg-muted/60 p-3 text-sm">
            <p className="font-medium">{t("problemImportDialog.structure")}</p>
            <p className="mt-1 text-muted-foreground">
              {t("problemImportDialog.struct1")}{" "}
              <code>problems</code>{t("problemImportDialog.struct2")} <code>signature</code>{" "}
              {t("problemImportDialog.struct3")}
              {" "}{t("problemImportDialog.struct4")}{" "}
              <code>tags</code> {t("problemImportDialog.struct5")}{" "}
              JSON: <code>input</code> {t("problemImportDialog.struct6")}
              {" "}{t("problemImportDialog.struct7")} <strong>10–50 testcase</strong>{t("problemImportDialog.struct8")}{" "}
              <strong>3 sample</strong> {t("problemImportDialog.and")} <strong>5 hidden</strong>. Testcase{" "}
              {t("problemImportDialog.struct9")}
            </p>
            <Button
              type="button"
              variant="link"
              className="mt-2 h-auto p-0"
              onClick={downloadTemplate}
            >
              <Download className="size-4" /> {t("problemImportDialog.downloadSample")}
            </Button>
          </div>
          <label className="block space-y-2 text-sm font-medium">
            {t("problemImportDialog.chooseFile")}
            <input
              ref={inputRef}
              type="file"
              accept=".json,application/json"
              disabled={busy}
              onChange={(event) => {
                setFile(event.target.files?.[0] ?? null);
                setError("");
                setPreview(null);
              }}
              className="block w-full rounded-lg border bg-background p-2 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-muted file:px-3 file:py-1.5"
            />
          </label>
          {file && (
            <p className="text-xs text-muted-foreground">
              {file.name} · {(file.size / (1024 * 1024)).toFixed(2)} MB
            </p>
          )}
          {preview && (
            <section
              className={`space-y-2 rounded-lg border p-3 text-sm ${preview.valid ? "border-green-300 bg-green-50 text-green-900" : "border-amber-300 bg-amber-50 text-amber-950"}`}
            >
              <p className="font-semibold">
                {preview.valid ? t("problemImportDialog.validCheck") : t("problemImportDialog.needsFix")}
              </p>
              <p>
                {preview.ready_problem_count}/{preview.problem_count} problem{" "}
                {t("problemImportDialog.validSep")} {preview.testcase_count} testcase ·{" "}
                {preview.sample_testcase_count} {t("teacher.testcaseManager.samplesSep")}{" "}
                {preview.hidden_testcase_count} hidden
              </p>
              {!!preview.issues.length && (
                <ul className="max-h-40 list-disc space-y-1 overflow-y-auto pl-5">
                  {preview.issues.map((item, index) => (
                    <li key={`${item.index ?? "file"}-${index}`}>
                      {item.message}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
          {error && (
            <p
              role="alert"
              className="rounded-lg bg-red-50 p-3 text-sm text-red-700"
            >
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={close}
            >
              {t("action.cancel")}
            </Button>
            {!preview?.valid ? (
              <Button
                type="button"
                disabled={!file || busy}
                onClick={() => void previewFile()}
              >
                {busy ? (
                  <LoaderCircle className="size-4 animate-spin" />
                ) : (
                  <FileUp className="size-4" />
                )}
                {busy ? t("problemImportDialog.checking") : t("problemImportDialog.checkFile")}
              </Button>
            ) : (
              <Button
                type="button"
                disabled={busy}
                onClick={() => void submit()}
              >
                {busy ? (
                  <LoaderCircle className="size-4 animate-spin" />
                ) : (
                  <FileUp className="size-4" />
                )}
                {busy
                  ? t("teacher.courseStudentsTable.importing")
                  : `Import ${preview.problem_count} problem`}
              </Button>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
