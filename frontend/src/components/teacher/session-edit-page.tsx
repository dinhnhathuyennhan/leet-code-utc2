"use client";

import { useState } from "react";
import {
  CalendarDays,
  Check,
  Clock3,
  FileCode2,
  FlaskConical,
  Plus,
  Save,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";

import {
  attachProblemsToLesson,
  getSessionDetail,
  updateLesson,
} from "@/lib/api/endpoints/courses";
import type { ProblemListItem } from "@/lib/api/endpoints/problems";
import { courseKeys } from "@/lib/hooks/use-courses";
import { toDateInput } from "@/lib/helpers/datetime";
import type { SessionDetailData, SessionExercise } from "@/lib/types/course";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SessionProblemEditor } from "./session-problem-editor";
import { ProblemBankPicker, type PickedProblem } from "./problem-bank-picker";
import { NewProblemModal as CompleteNewProblemModal } from "./new-problem-modal";

export function SessionEditPage({
  courseId,
  sessionId,
  data,
  onSaved,
}: {
  courseId: string;
  sessionId: string;
  data: SessionDetailData;
  onSaved?: () => Promise<void> | void;
}) {
  const router = useRouter();
  const queryClient = useQueryClient();
  // F4: Dùng toDateInput để lấy ngày theo giờ VN từ ISO string có offset
  const [title, setTitle] = useState(data.title);
  const [startDate, setStartDate] = useState(
    data.start_date ? toDateInput(data.start_date) : data.start_date,
  );
  const [endDate, setEndDate] = useState(
    data.end_date ? toDateInput(data.end_date) : data.end_date,
  );
  const [exercises, setExercises] = useState(data.exercises);
  const [selectedId, setSelectedId] = useState<number | null>(
    data.exercises[0]?.id ?? null,
  );
  const [saving, setSaving] = useState(false);
  const [showNewProblem, setShowNewProblem] = useState(false);
  const [dateErrors, setDateErrors] = useState<{
    start?: string;
    end?: string;
  }>({});
  const [bankPickerOpen, setBankPickerOpen] = useState(false);
  const [selectedBankProblems, setSelectedBankProblems] = useState<PickedProblem[]>([]);
  const [bankSaving, setBankSaving] = useState(false);
  const selectedExercise =
    exercises.find((exercise) => exercise.id === selectedId) ?? exercises[0];

  async function saveSession() {
    const nextErrors: typeof dateErrors = {};
    if (!startDate) nextErrors.start = "Vui lòng chọn thời gian mở.";
    if (!endDate) nextErrors.end = "Vui lòng chọn hạn nộp.";
    if (startDate && endDate && startDate > endDate)
      nextErrors.end = "Hạn nộp phải sau hoặc bằng thời gian mở.";
    setDateErrors(nextErrors);
    if (!title.trim() || Object.keys(nextErrors).length) {
      if (!title.trim()) toast.error("Tên buổi học không được để trống.");
      return;
    }
    if (
      data.exercises.some((exercise) => exercise.submitted_count > 0) &&
      startDate !== toDateInput(data.start_date)
    ) {
      toast.error(
        "Buổi học đã có bài nộp, không thể thay đổi thời gian bắt đầu.",
      );
      return;
    }
    setSaving(true);
    try {
      // PATCH lesson chỉ cập nhật thông tin buổi. Các bài đã được attach/copy
      // trước đó không được gửi lại, tránh tạo bản sao trùng khi lưu lần nữa.
      const updatedCourse = await updateLesson(courseId, Number(sessionId), {
        lesson_name: title.trim(),
        start_date: startDate,
        end_date: endDate,
        problem_ids: [],
      });
      queryClient.setQueryData(courseKeys.detail(courseId), updatedCourse);
      void queryClient.invalidateQueries({
        queryKey: courseKeys.detail(courseId),
      });
      toast.success("Đã lưu thay đổi buổi học.");
      await onSaved?.();
      router.push(`/teacher/courses/${courseId}/sessions/${sessionId}`);
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Không thể lưu buổi học.";
      if (/start|bắt đầu|mở/i.test(message)) setDateErrors({ start: message });
      else if (/end|hạn|kết thúc|nộp/i.test(message))
        setDateErrors({ end: message });
      else toast.error(message);
    } finally {
      setSaving(false);
    }
  }

  function replaceExercise(updated: SessionExercise) {
    setExercises((current) =>
      current.map((exercise) =>
        exercise.id === updated.id ? updated : exercise,
      ),
    );
  }

  function addNewExercise(exercise: SessionExercise) {
    const withOrder = { ...exercise, order: exercises.length + 1 };
    setExercises((current) => [...current, withOrder]);
    setSelectedId(exercise.id);
  }

  function removeExercise(problemId: number) {
    setExercises((current) =>
      current
        .filter((exercise) => exercise.id !== problemId)
        .map((exercise, index) => ({ ...exercise, order: index + 1 })),
    );
    setSelectedId((current) => (current === problemId ? null : current));
  }

  function openBankPicker() {
    setSelectedBankProblems([]);
    setBankPickerOpen(true);
  }

  async function attachSelectedBankProblems() {
    if (!selectedBankProblems.length) return;
    setBankSaving(true);
    try {
      await attachProblemsToLesson(courseId, sessionId, selectedBankProblems.map((problem) => problem.id));
      const refreshed = await getSessionDetail(courseId, sessionId);
      setExercises(refreshed.exercises);
      setSelectedId(refreshed.exercises.at(-1)?.id ?? null);
      setBankPickerOpen(false);
      toast.success("Đã sao chép bài vào buổi học.");
    } catch (error) {
      toast.error(
        error instanceof Error
          ? error.message
          : "Không thể thêm bài vào buổi học.",
      );
    } finally {
      setBankSaving(false);
    }
  }

  return (
    <div className="space-y-5">
      {showNewProblem && (
        <CompleteNewProblemModal
          courseId={courseId}
          sessionId={sessionId}
          startDate={startDate}
          endDate={endDate}
          onCreated={addNewExercise}
          onClose={() => setShowNewProblem(false)}
          existingTitles={exercises.map((exercise) => exercise.title)}
        />
      )}

      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Buổi {data.order}: {title} trong {data.course_name}
          </h1>
          <p className="text-xs text-muted-foreground">
            Mở - đóng: {startDate} → {endDate} · Sĩ số nộp:{" "}
            <strong>
              {data.submitted_students}/{data.total_students} SV
            </strong>
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => router.back()}>
            <X className="size-4" /> Hủy bỏ
          </Button>
          <Button
            onClick={() => void saveSession()}
            disabled={saving}
            className="bg-[#2f226b] text-white"
          >
            <Save className="size-4" />{" "}
            {saving ? "Đang lưu..." : "Lưu buổi học"}
          </Button>
        </div>
      </header>

      <div className="grid gap-4 md:grid-cols-4">
        <InfoCard
          icon={<FileCode2 />}
          label="BÀI TẬP SẴN SÀNG"
          value={`${exercises.length} bài`}
          hint="Không tính assignment"
        />
        <InfoCard
          icon={<FlaskConical />}
          label="TỔNG TEST CASES"
          value={`${exercises.reduce((sum, item) => sum + item.total_number_testcase, 0)} test cases`}
          hint="Theo các bài đã chọn"
        />
        <InfoCard
          icon={<Clock3 />}
          label="ĐIỂM TỔNG BUỔI HỌC"
          value="Theo testcase"
          hint="Mỗi bài thang 10, tính theo tỉ lệ testcase đạt"
        />
        <InfoCard
          icon={<Check />}
          label="SỐ NGƯỜI ĐÃ NỘP"
          value={`${data.submitted_students} người thực hiện`}
          hint={`${startDate} → ${endDate}`}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-[270px_minmax(0,1fr)]">
        <aside className="h-fit space-y-4 rounded-xl border bg-card p-4 shadow-sm">
          <h2 className="font-bold text-[#2f226b]">CẤU HÌNH BUỔI HỌC</h2>
          <label className="block space-y-1 text-xs font-semibold">
            Tên buổi học
            <Input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              className="bg-indigo-50/70"
            />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1 text-xs font-semibold">
              Thời gian mở
              <div className="relative">
                <CalendarDays className="pointer-events-none absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-indigo-600" />
                <Input
                  aria-invalid={Boolean(dateErrors.start)}
                  disabled={data.exercises.some(
                    (exercise) => exercise.submitted_count > 0,
                  )}
                  type="date"
                  value={startDate}
                  onChange={(event) => {
                    setStartDate(event.target.value);
                    setDateErrors((current) => ({
                      ...current,
                      start: undefined,
                      end: undefined,
                    }));
                  }}
                  className="bg-indigo-50/70 pl-7"
                />
              </div>
              {dateErrors.start && (
                <p className="text-xs font-normal text-red-600">
                  {dateErrors.start}
                </p>
              )}
              {data.exercises.some(
                (exercise) => exercise.submitted_count > 0,
              ) && (
                <p className="text-xs font-normal text-amber-700">
                  Đã có bài nộp: chỉ được thay đổi hạn nộp.
                </p>
              )}
            </label>
            <label className="space-y-1 text-xs font-semibold">
              Hạn nộp
              <Input
                aria-invalid={Boolean(dateErrors.end)}
                type="date"
                value={endDate}
                onChange={(event) => {
                  setEndDate(event.target.value);
                  setDateErrors((current) => ({ ...current, end: undefined }));
                }}
                className="bg-indigo-50/70"
              />
              {dateErrors.end && (
                <p className="text-xs font-normal text-red-600">
                  {dateErrors.end}
                </p>
              )}
            </label>
          </div>
          <div className="rounded-lg bg-indigo-50 p-3 text-xs text-muted-foreground">
            Thời gian mở và hạn nộp của mọi bài tập trong buổi đi theo buổi học.
          </div>
          <div className="rounded-lg bg-red-50 p-3 text-xs leading-5 text-red-700">
            Các thay đổi về thời gian sẽ áp dụng cho tất cả sinh viên sau khi
            lưu.
          </div>
        </aside>

        <main className="space-y-5">
          <section className="space-y-3 rounded-xl border bg-card p-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-bold text-[#2f226b]">
                  DANH SÁCH BÀI TẬP TRONG BUỔI
                </h2>
                <p className="text-xs text-muted-foreground">
                  Bấm một bài tập để chỉnh nội dung phía dưới.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded bg-[#2f226b] px-2 py-1 text-xs text-white">
                  Ngân hàng đề UTC2
                </span>
                <Button
                  size="sm"
                  onClick={() => setShowNewProblem(true)}
                  className="gap-1 bg-emerald-600 text-white hover:bg-emerald-700"
                >
                  <Plus className="size-3.5" /> Thêm bài tập mới
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={openBankPicker}
                >
                  <Plus className="size-3.5" /> Thêm từ ngân hàng
                </Button>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              {exercises.map((exercise) => (
                <button
                  type="button"
                  key={exercise.id}
                  onClick={() => setSelectedId(exercise.id)}
                  className={`rounded-lg border p-3 text-left transition ${selectedId === exercise.id ? "border-[#2f226b] bg-[#2f226b] text-white shadow-md" : "border-indigo-200 bg-indigo-50/70 text-slate-900"}`}
                >
                  <p className="text-[10px] opacity-70">BÀI {exercise.order}</p>
                  <p className="font-semibold">{exercise.title}</p>
                  <p className="mt-2 text-xs opacity-70">
                    {exercise.total_number_testcase} test cases ·{" "}
                    {exercise.level}
                  </p>
                  <span className="mt-2 inline-flex items-center gap-1 text-xs font-semibold">
                    <Check className="size-3" /> Đang dùng
                  </span>
                </button>
              ))}
              {exercises.length === 0 && (
                <div className="col-span-3 rounded-lg border-2 border-dashed border-indigo-200 p-6 text-center text-sm text-muted-foreground">
                  Chưa có bài tập nào. Nhấn &ldquo;Thêm bài tập mới&rdquo; để
                  bắt đầu.
                </div>
              )}
            </div>
          </section>

          {selectedExercise ? (
            <SessionProblemEditor
              key={selectedExercise.id}
              courseId={courseId}
              sessionId={sessionId}
              exercise={selectedExercise}
              lessonStartDate={startDate}
              lessonEndDate={endDate}
              onSaved={replaceExercise}
              onDeleted={() => removeExercise(selectedExercise.id)}
            />
          ) : (
            <section className="rounded-xl border bg-card p-6 text-sm text-muted-foreground">
              Chọn một bài tập để bắt đầu chỉnh sửa.
            </section>
          )}
        </main>
      </div>
      {bankPickerOpen && (
        <BankPicker
          courseId={courseId}
          lessonId={Number(sessionId)}
          existingTitles={exercises.map((exercise) => exercise.title)}
          selected={selectedBankProblems}
          saving={bankSaving}
          onToggle={(problem) =>
            setSelectedBankProblems((current) =>
              current.some((item) => item.id === problem.id)
                ? current.filter((item) => item.id !== problem.id)
                : [...current, problem],
            )
          }
          onClose={() => setBankPickerOpen(false)}
          onConfirm={() => void attachSelectedBankProblems()}
        />
      )}
    </div>
  );
}

function BankPicker({
  courseId,
  lessonId,
  existingTitles,
  selected,
  saving,
  onToggle,
  onClose,
  onConfirm,
}: {
  courseId: string;
  lessonId: number;
  existingTitles: string[];
  selected: PickedProblem[];
  saving: boolean;
  onToggle: (problem: PickedProblem) => void;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const titles = new Set(existingTitles.map((title) => title.trim().toLocaleLowerCase()));
  // Bài đã ở buổi này hoặc trùng tên bài đang có thì không sao chép thêm được.
  const disabledReason = (problem: ProblemListItem) => {
    if (problem.lesson_id === lessonId) return "Đang dùng trong buổi này";
    if (titles.has(problem.title.trim().toLocaleLowerCase())) return "Trùng tên bài đã có";
    return null;
  };
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-2xl space-y-4 rounded-2xl bg-card p-6">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <h2 className="min-w-0 flex-1 break-words text-xl font-bold">
            Thêm bài từ ngân hàng/lesson khác
          </h2>
          <Button variant="ghost" size="icon" className="shrink-0" onClick={onClose}>
            <X className="size-4" />
          </Button>
        </div>
        <p className="text-sm text-muted-foreground">
          Bài được chọn sẽ được sao chép thành bản riêng của buổi học. Không thể
          chọn nội dung trùng bài đã có. Cuộn xuống cuối danh sách để tải thêm.
        </p>
        <ProblemBankPicker
          courseId={courseId}
          enabled
          selected={selected}
          onToggle={onToggle}
          disabledReason={disabledReason}
          listClassName="max-h-[45vh] sm:max-h-[45vh]"
        />
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            Hủy
          </Button>
          <Button disabled={!selected.length || saving} onClick={onConfirm}>
            {saving ? "Đang thêm..." : `Xác nhận thêm (${selected.length})`}
          </Button>
        </div>
      </div>
    </div>
  );
}

function InfoCard({
  icon,
  label,
  value,
  hint,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  hint: string;
}) {
  return (
    <div className="min-w-0 rounded-xl border bg-card p-4 shadow-sm">
      <div className="flex min-w-0 items-center justify-between gap-2 text-indigo-700">
        <span className="min-w-0 flex-1 truncate text-[10px] font-bold tracking-wide">{label}</span>
        <span className="shrink-0">{icon}</span>
      </div>
      <p className="mt-2 break-words text-xl font-bold text-[#2f226b]">{value}</p>
      <p className="break-words text-[11px] text-muted-foreground">{hint}</p>
    </div>
  );
}
