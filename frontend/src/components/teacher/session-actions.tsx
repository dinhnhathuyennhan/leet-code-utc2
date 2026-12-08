"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Copy, MoreHorizontal, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { deleteLesson, duplicateLesson } from "@/lib/api/endpoints/courses";
import { formatDate } from "@/lib/helpers/format";
import { translate, useLocale } from "@/lib/i18n";

/** Đổi lỗi API thành câu tiếng Việt. Giả định lỗi từ wrapAxiosError có thể mang `status`. */
function toMessage(error: unknown, fallback: string) {
  const status = (error as { status?: number })?.status;
  if (status === 409) return translate("teacher.sessionActions.hasProblems");
  if (status === 403) return translate("error.forbidden");
  if (status === 404) return translate("teacher.sessionActions.notFound");
  if (status === 422) return translate("teacher.sessionActions.invalidData");
  return fallback;
}

type Props = {
  courseId: string;
  sessionId: string;
  exerciseCount: number;
  /** Nếu có: gọi thay vì điều hướng về trang lớp (dùng khi đang ở sẵn trang lớp). */
  onDone?: () => void;
};

export function SessionActions({ courseId, sessionId, exerciseCount, onDone }: Props) {
  const { t } = useLocale();
  const router = useRouter();
  const [dialog, setDialog] = useState<"delete" | "duplicate" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ start: "", end: "", target: "" });

  const hasExercises = exerciseCount > 0;
  const bothDates = !!form.start && !!form.end;
  const dateError = !bothDates ? t("teacher.sessionActions.datesRequired") : form.start > form.end ? t("teacher.sessionActions.openAfterDue") : null;

  const close = () => { if (!busy) { setDialog(null); setError(null); } };

  async function run(task: () => Promise<string>, failMsg: string) {
    setBusy(true);
    setError(null);
    try {
      const nextCourseId = await task();
      if (onDone && nextCourseId === courseId) {
        setBusy(false);
        setDialog(null);
        onDone();
        return;
      }
      router.push(`/teacher/courses/${nextCourseId}`);
      router.refresh();
    } catch (e) {
      setError(toMessage(e, failMsg));
      setBusy(false);
    }
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" size="icon" className="size-10" aria-label={t("teacher.sessionActions.moreActions")}>
            <MoreHorizontal className="size-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          <DropdownMenuItem onSelect={() => setDialog("duplicate")}><Copy className="size-4" /> {t("teacher.sessionActions.duplicate")}</DropdownMenuItem>
          <DropdownMenuItem className="text-red-600" onSelect={() => setDialog("delete")}><Trash2 className="size-4" /> {t("teacher.sessionActions.delete")}</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Xóa */}
      <AlertDialog open={dialog === "delete"} onOpenChange={(o) => !o && close()}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{hasExercises ? t("teacher.sessionActions.cannotDelete") : t("teacher.sessionActions.deleteTitle")}</AlertDialogTitle>
            <AlertDialogDescription>
              {hasExercises
                ? t("teacher.sessionActions.stillHasProblems", { exerciseCount })
                : t("teacher.sessionActions.irreversible")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={busy}>{hasExercises ? t("action.close") : t("action.cancel")}</AlertDialogCancel>
            {!hasExercises && (
              <AlertDialogAction
                disabled={busy}
                className="bg-red-600 text-white hover:bg-red-700"
                onClick={() => run(async () => { await deleteLesson(courseId, sessionId); return courseId; }, t("teacher.sessionActions.deleteFailed"))}
              >
                {busy ? t("teacher.courseStudentsTable.removing") : t("teacher.sessionActions.delete")}
              </AlertDialogAction>
            )}
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Nhân bản */}
      <Dialog open={dialog === "duplicate"} onOpenChange={(o) => !o && close()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("teacher.sessionActions.duplicate")}</DialogTitle>
            <DialogDescription>{t("teacher.sessionActions.duplicateDesc")}</DialogDescription>
          </DialogHeader>

          <div className="grid grid-cols-2 gap-4">
            {([["start", t("teacher.sessionActions.openDate")], ["end", t("teacher.sessionCards.due")]] as const).map(([key, label]) => (
              <div key={key} className="space-y-1.5">
                <Label htmlFor={`dup-${key}`}>{label}</Label>
                <Input id={`dup-${key}`} type="date" value={form[key]} onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))} />
                <p className="h-4 text-xs text-muted-foreground">{form[key] ? formatDate(form[key]) : ""}</p>
              </div>
            ))}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="dup-target">{t("teacher.sessionActions.targetCourse")}</Label>
            <Input id="dup-target" maxLength={50} placeholder={t("teacher.sessionActions.targetHint", { courseId })} value={form.target} onChange={(e) => setForm((f) => ({ ...f, target: e.target.value }))} />
          </div>

          {(error || (bothDates && dateError)) && <p className="text-sm text-red-600">{error ?? dateError}</p>}

          <DialogFooter>
            <Button variant="outline" disabled={busy} onClick={close}>{t("action.cancel")}</Button>
            <Button
              disabled={busy || !!dateError}
              onClick={() =>
                run(async () => {
                  const target = form.target.trim() || null;
                  const course = await duplicateLesson(courseId, sessionId, { new_start_date: form.start, new_end_date: form.end, target_course_id: target });
                  return course.code || target || courseId;
                }, t("teacher.sessionActions.duplicateFailed"))
              }
            >
              {busy ? t("teacher.sessionActions.duplicating") : t("teacher.sessionActions.duplicateAction")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}