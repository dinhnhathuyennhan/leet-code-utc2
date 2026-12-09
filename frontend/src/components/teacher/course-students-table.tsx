"use client";

import { useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Download,
  FileSpreadsheet,
  Loader2,
  Pencil,
  Plus,
  Search,
  Trash2,
  UserPlus,
} from "lucide-react";
import { toast } from "sonner";
import {
  AccountLockButton,
  AccountLockDialog,
  AccountStatusBadge,
  EditAccountDialog,
  type ManagedAccount,
} from "@/components/shared/account-actions";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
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
import { Input } from "@/components/ui/input";
import {
  addClassToCourse,
  addStudentToCourse,
  deleteStudentFromCourse,
} from "@/lib/api/endpoints/courses";
import { importStudents } from "@/lib/api/endpoints/admin";
import { downloadCsv } from "@/lib/helpers/download";
import { useClassStudents, useClasses } from "@/lib/hooks/use-courses";
import type { CourseStudent } from "@/lib/types/course";
import { Role } from "@/lib/api/types";
import { useLocale } from "@/lib/i18n";

/** Dòng ghi danh → tài khoản đích cho thao tác sửa/khoá (`student_id` là UUID `user_id`). */
function toManagedAccount(student: CourseStudent): ManagedAccount {
  return {
    user_id: student.student_id,
    full_name: student.full_name,
    email: student.email,
    role_id: Role.STUDENT,
    student_code: student.student_code,
    class_id: student.class_id ?? null,
    is_active: student.is_active,
  };
}

export function CourseStudentsTable({
  students,
  courseId,
  onChanged,
}: {
  students: CourseStudent[];
  courseId: string;
  onChanged?: () => void;
}) {
  const { t } = useLocale();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"class" | "individual">("class");
  const [query, setQuery] = useState("");
  /** MSSV (mã sinh viên 10 chữ số) — KHÔNG phải UUID `user_id`. */
  const [studentCode, setStudentCode] = useState("");
  const [classId, setClassId] = useState("");
  const classes = useClasses(open && mode === "class");
  const classStudents = useClassStudents(classId, open && mode === "class");
  const enrolled = useMemo(
    () => new Set(students.map((s) => s.student_id)),
    [students],
  );
  const candidates = (classStudents.data ?? []).filter(
    (s) => !enrolled.has(s.user_id),
  );
  const rows = students.filter((s) =>
    `${s.student_code ?? ""} ${s.full_name} ${s.email}`
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  const [importing, setImporting] = useState(false);
  const [adding, setAdding] = useState(false);
  const addingRef = useRef(false);
  const [pendingDelete, setPendingDelete] = useState<CourseStudent | null>(
    null,
  );
  const [deleting, setDeleting] = useState(false);
  // Trang này chỉ mở được với lớp do chính GV tạo (backend trả 403 nếu không),
  // nên mọi SV trong danh sách đều thuộc phạm vi GV được sửa/khoá; backend vẫn kiểm tra lại.
  const [lockTarget, setLockTarget] = useState<ManagedAccount | null>(null);
  const [editTarget, setEditTarget] = useState<ManagedAccount | null>(null);
  async function importFile(file: File) {
    setImporting(true);
    try {
      const result = await importStudents(file);
      const importedStudentIds = [
        ...result.created.map((student) => student.student_code),
        ...result.skipped.map((student) => student.student_code),
      ];
      const results = await Promise.allSettled(
        importedStudentIds.map((studentCode) =>
          addStudentToCourse(courseId, null, studentCode),
        ),
      );
      const addedCount = results.filter(
        (result) => result.status === "fulfilled",
      ).length;
      const skippedCount = results.length - addedCount;
      await refresh();
      toast.success(
        t("teacher.courseStudentsTable.importPartial", { addedCount, skippedCount }),
      );
      if (result.errors.length)
        toast.warning(t("teacher.courseStudentsTable.invalidRows", { length: result.errors.length }));
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : t("teacher.courseStudentsTable.importFailed"),
      );
    } finally {
      setImporting(false);
    }
  }
  async function refresh() {
    await queryClient.invalidateQueries({ queryKey: ["courses"] });
    onChanged?.();
  }
  async function add() {
    if (addingRef.current) return;
    addingRef.current = true;
    setAdding(true);
    try {
      if (mode === "class") {
        const result = await addClassToCourse(courseId, classId);
        toast.success(t("teacher.courseStudentsTable.addedCount", { added_count: result.added_count }));
      } else {
        await addStudentToCourse(courseId, null, studentCode.trim());
        toast.success(t("teacher.courseStudentsTable.added"));
      }
      await refresh();
      setOpen(false);
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : t("teacher.courseStudentsTable.addFailed"),
      );
    } finally {
      addingRef.current = false;
      setAdding(false);
    }
  }
  async function remove(student: CourseStudent) {
    setPendingDelete(student);
  }
  async function confirmRemove() {
    if (!pendingDelete || deleting) return;
    setDeleting(true);
    try {
      await deleteStudentFromCourse(courseId, pendingDelete.student_id);
      await refresh();
      toast.success(t("teacher.courseStudentsTable.removed"));
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : t("teacher.courseStudentsTable.removeFailed"),
      );
    } finally {
      setDeleting(false);
      setPendingDelete(null);
    }
  }
  return (
    <section className="space-y-4 rounded-xl bg-card p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="h-9 pl-9"
            placeholder={t("teacher.courseStudentsTable.searchPlaceholder")}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            className="hidden"
            id={`student-import-${courseId}`}
            type="file"
            accept=".xls,.xlsx"
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = "";
              if (file) void importFile(file);
            }}
          />
          <Button
            variant="outline"
            disabled={importing}
            onClick={() =>
              document.getElementById(`student-import-${courseId}`)?.click()
            }
          >
            <FileSpreadsheet className="size-4" />{" "}
            {importing ? t("teacher.courseStudentsTable.importing") : t("teacher.courseStudentsTable.import")}
          </Button>
          <Button
            variant="outline"
            onClick={() =>
              downloadCsv(`sinh-vien-${courseId}.csv`, [
                ["MSSV", t("table.fullName"), "Email", t("teacher.courseStudentsTable.progressPct")],
                ...students.map((s) => [
                  s.student_code ?? "",
                  s.full_name,
                  s.email,
                  s.progress_percent,
                ]),
              ])
            }
          >
            <Download className="size-4" /> {t("teacher.courseStudentsTable.export")}
          </Button>
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger
              render={
                <Button className="bg-[#34227a] text-white">
                  <UserPlus className="size-4" /> {t("teacher.courseStudentsTable.add")}
                </Button>
              }
            />
            <DialogContent>
              <DialogHeader>
                <DialogTitle>{t("teacher.courseStudentsTable.addTitle")}</DialogTitle>
                <DialogDescription>
                  {t("teacher.courseStudentsTable.addDesc")}
                </DialogDescription>
              </DialogHeader>
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    variant={mode === "class" ? "default" : "outline"}
                    onClick={() => setMode("class")}
                  >
                    {t("teacher.courseStudentsTable.byClass")}
                  </Button>
                  <Button
                    variant={mode === "individual" ? "default" : "outline"}
                    onClick={() => setMode("individual")}
                  >
                    {t("teacher.courseStudentsTable.byId")}
                  </Button>
                </div>
                {mode === "class" ? (
                  <>
                    <select
                      value={classId}
                      onChange={(e) => setClassId(e.target.value)}
                      className="h-10 w-full rounded-md border px-3"
                    >
                      <option value="">{t("teacher.courseStudentsTable.pickClass")}</option>
                      {(classes.data ?? []).map((item) => (
                        <option key={item.class_id} value={item.class_id}>
                          {item.class_id} — {item.department}
                        </option>
                      ))}
                    </select>
                    {classes.error && (
                      <p className="text-sm text-red-600">
                        {t("teacher.courseStudentsTable.classesFailed")}
                      </p>
                    )}
                    {classId && classStudents.error && (
                      <p className="text-sm text-red-600">
                        {t("teacher.courseStudentsTable.classStudentsFailed")}
                      </p>
                    )}
                    <div className="max-h-56 overflow-auto rounded border p-2">
                      {classStudents.isPending
                        ? t("teacher.courseStudentsTable.loading")
                        : candidates.map((s) => (
                            <div
                              key={s.user_id}
                              className="border-b p-2 text-sm"
                            >
                              <strong>{s.full_name}</strong>
                              <span className="ml-2 text-muted-foreground">
                                {s.student_code ?? t("teacher.courseStudentsTable.noId")} · {s.email}
                              </span>
                            </div>
                          ))}
                      {classId &&
                        !classStudents.isPending &&
                        !candidates.length && (
                          <p className="p-3 text-sm text-muted-foreground">
                            {t("teacher.courseStudentsTable.noNew")}
                          </p>
                        )}
                    </div>
                  </>
                ) : (
                  <Input
                    value={studentCode}
                    onChange={(e) => setStudentCode(e.target.value.replace(/\D/g, ""))}
                    inputMode="numeric"
                    maxLength={10}
                    placeholder={t("teacher.courseStudentsTable.idPlaceholder")}
                    aria-label={t("teacher.courseStudentsTable.idAria")}
                  />
                )}
              </div>
              <div className="flex justify-end">
                <Button
                  disabled={adding || (mode === "class" ? !classId || classStudents.isPending || !candidates.length : !/^\d{10}$/.test(studentCode.trim()))}
                  onClick={() => void add()}
                  className="bg-[#34227a] text-white"
                >
                  {adding ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <Plus className="size-4" />
                  )}{" "}
                  {adding ? t("teacher.sessionEditPage.adding") : t("teacher.courseStudentsTable.addShort")}
                </Button>
              </div>
            </DialogContent>
          </Dialog>
        </div>
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full min-w-[780px] text-sm">
          <thead className="bg-indigo-50 text-left text-xs font-semibold">
            <tr>
              <th className="px-4 py-3">STT</th>
              <th className="px-4 py-3">MSSV</th>
              <th className="px-4 py-3">{t("teacher.courseStudentsTable.nameCol")}</th>
              <th className="px-4 py-3">{t("teacher.courseStudentsTable.progressCol")}</th>
              <th className="px-4 py-3 text-right">{t("teacher.courseStudentsTable.actionsCol")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((student, index) => (
              <tr key={student.student_id} className="border-t">
                <td className="px-4 py-3">{index + 1}</td>
                <td className="px-4 py-3 font-semibold">
                  {student.student_code ?? "—"}
                </td>
                <td className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2 font-semibold">
                    {student.full_name}
                    <AccountStatusBadge isActive={student.is_active} />
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {student.email}
                  </div>
                </td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <div className="h-2 w-32 rounded-full bg-indigo-100">
                      <div
                        className="h-full rounded-full bg-indigo-800"
                        style={{ width: `${student.progress_percent}%` }}
                      />
                    </div>
                    <span className="text-xs">{student.progress_percent}%</span>
                  </div>
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="flex justify-end gap-1">
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={() => setEditTarget(toManagedAccount(student))}
                      aria-label={t("teacher.courseStudentsTable.editAccount", { full_name: student.full_name })}
                      title={t("teacher.courseStudentsTable.editInfo")}
                    >
                      <Pencil className="size-4" />
                    </Button>
                    <AccountLockButton
                      account={toManagedAccount(student)}
                      size="icon-sm"
                      onClick={() => setLockTarget(toManagedAccount(student))}
                    />
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      onClick={() => void remove(student)}
                      aria-label={t("teacher.courseStudentsTable.removeAria", { full_name: student.full_name })}
                      title={t("teacher.courseStudentsTable.removeFromCourse")}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <AccountLockDialog
        account={lockTarget}
        onClose={() => setLockTarget(null)}
        onChanged={() => void refresh()}
      />
      <EditAccountDialog
        account={editTarget}
        onClose={() => setEditTarget(null)}
        onSaved={() => void refresh()}
      />
      <AlertDialog
        open={Boolean(pendingDelete)}
        onOpenChange={(next) => {
          if (!next && !deleting) setPendingDelete(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{t("teacher.courseStudentsTable.removeTitle")}</AlertDialogTitle>
            <AlertDialogDescription>
              {t("teacher.courseStudentsTable.removeConfirm1")}{" "}
              <strong>{pendingDelete?.full_name}</strong> (
              {pendingDelete?.student_code ?? t("teacher.courseStudentsTable.noIdShort")}{t("teacher.courseStudentsTable.removeConfirm2")}
              {t("teacher.courseStudentsTable.removeConfirm3")}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={deleting}>{t("action.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              disabled={deleting}
              onClick={(event) => {
                event.preventDefault();
                void confirmRemove();
              }}
            >
              {deleting && <Loader2 className="size-4 animate-spin" />}{" "}
              {deleting ? t("teacher.courseStudentsTable.removing") : t("teacher.courseStudentsTable.confirmRemove")}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
