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
      toast.error("Nhập tên bài và tên hàm.");
      return;
    }
    if (!start || !end || start >= end) {
      toast.error("Thời gian mở đề phải trước hạn nộp.");
      return;
    }
    let testcases: AdminProblemPayload["testcases"];
    try {
      testcases = tests.map((test, index) => {
        const input: unknown = JSON.parse(test.input);
        if (!Array.isArray(input))
          throw new Error(
            `Input test #${index + 1} phải là mảng JSON các đối số.`,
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
          ? "Input/output testcase phải là JSON hợp lệ."
          : getErrorMessage(error),
      );
      return;
    }
    const sampleCount = testcases.filter((test) => test.is_sample).length;
    const hiddenCount = testcases.length - sampleCount;
    if (testcases.length < 10) {
      toast.error("Cần ít nhất 10 testcase tổng cộng.");
      return;
    }
    if (testcases.length > 50) {
      toast.error("Chỉ được có tối đa 50 testcase.");
      return;
    }
    if (sampleCount < 3) {
      toast.error("Cần ít nhất 3 testcase mẫu.");
      return;
    }
    if (hiddenCount < 5) {
      toast.error("Cần ít nhất 5 hidden testcase.");
      return;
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
      toast.error("Chọn file JSON/ZIP không vượt quá 5 MB.");
      return;
    }
    markBusy(true);
    try {
      const result = await uploadTestcases(file);
      if (result.testcases.length > 50) {
        toast.error(
          "File có quá 50 testcase. Hãy giảm số lượng trước khi tải lên.",
        );
        return;
      }
      setTests(draftTests(result));
      toast.success(`Đã nhập ${result.testcases.length} testcase.`);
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
            Tên bài tập
            <Input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={255}
              required
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            Mã bài (tùy chọn)
            <Input
              value={report}
              onChange={(event) => setReport(event.target.value)}
              maxLength={255}
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            Mức độ
            <select
              value={level}
              onChange={(event) => setLevel(event.target.value as typeof level)}
              className={`${ADMIN_SELECT} w-full`}
            >
              <option value="easy">Dễ</option>
              <option value="medium">Trung bình</option>
              <option value="hard">Khó</option>
            </select>
          </label>
          <label className="space-y-2 text-sm font-medium">
            Giới hạn thời gian (giây)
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
            Mở đề (giờ Việt Nam)
            <Input
              type="datetime-local"
              step={1}
              value={start}
              onChange={(event) => setStart(event.target.value)}
              required
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            Hạn nộp (giờ Việt Nam)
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
          Nội dung đề bài
          <Textarea
            rows={5}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            required
          />
        </label>
        <label className="block space-y-2 text-sm font-medium">
          Ràng buộc
          <Textarea
            rows={3}
            value={constraints}
            onChange={(event) => setConstraints(event.target.value)}
            required
          />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="space-y-2 text-sm font-medium">
            Gợi ý
            <Textarea
              value={hint}
              onChange={(event) => setHint(event.target.value)}
            />
          </label>
          <label className="space-y-2 text-sm font-medium">
            Độ phức tạp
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
            ? "Đổi chữ ký thì testcase đang lưu phải khớp chữ ký mới. Không đổi được khi bài đã có bài nộp."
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
                    Nhập JSON/ZIP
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
                  Thêm test
                </Button>
              </div>
            </div>
            <p className="text-xs text-muted-foreground">
              Input là mảng JSON đối số theo thứ tự tham số của chữ ký; output
              là giá trị JSON (hàm void: giá trị tham số đầu tiên sau khi gọi).
              Cần 10–50 testcase tổng cộng, ít nhất 3 mẫu và 5 hidden.
            </p>
            <p
              className={`text-xs font-medium ${tests.length >= 10 && tests.length <= 50 && tests.filter((test) => test.sample).length >= 3 && tests.filter((test) => !test.sample).length >= 5 ? "text-green-700" : "text-amber-700"}`}
            >
              {tests.length}/10–50 tổng cộng ·{" "}
              {tests.filter((test) => test.sample).length}/3 mẫu tối thiểu ·{" "}
              {tests.filter((test) => !test.sample).length}/5 hidden tối thiểu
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
                      Test mẫu
                    </label>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      disabled={tests.length <= 10}
                      onClick={() =>
                        setTests(tests.filter((_, i) => i !== index))
                      }
                      aria-label={`Xóa test ${index + 1}`}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="space-y-1 text-xs font-medium">
                    Input JSON (đối số hàm)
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
            ? "Đang xử lý..."
            : problem
              ? "Lưu bài tập"
              : "Tạo bài tập nguồn"}
        </Button>
      </div>
    </form>
  );
}
