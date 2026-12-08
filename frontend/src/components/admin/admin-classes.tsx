"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Plus, Search, Users } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { createAdminClass, deleteAdminClass } from "@/lib/api/endpoints/admin-management";
import { listUsers } from "@/lib/api/endpoints/admin";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { adminKeys, useAdminClasses } from "@/lib/hooks/use-admin";
import { AdminConfirm, AdminDialog, AdminHeading, AdminMetric, ADMIN_PRIMARY } from "./admin-ui";
import { useLocale } from "@/lib/i18n";

export function AdminClasses() {
  const { t } = useLocale();
  const client = useQueryClient();
  const query = useAdminClasses();
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const rows = (query.data ?? []).filter((item) => `${item.class_id} ${item.department}`.toLowerCase().includes(search.trim().toLowerCase()));
  async function remove(id: string) {
    await deleteAdminClass(id);
    await client.invalidateQueries({ queryKey: adminKeys.classes });
    toast.success(t("admin.adminClasses.deleted"));
  }
  return <div className="space-y-6">
    <AdminHeading title={t("nav.adminClasses")} description={t("admin.adminClasses.desc")}
      actions={<Button onClick={() => setCreating(true)} className={ADMIN_PRIMARY}><Plus className="size-4" />{t("admin.adminClasses.create")}</Button>} />
    <div className="grid gap-4 sm:grid-cols-3">
      <AdminMetric label={t("nav.adminClasses")} value={query.data?.length} icon={BookOpen} />
      <AdminMetric label={t("admin.adminClasses.studentsInClass")} value={query.data?.reduce((total, item) => total + item.student_count, 0)} icon={Users} />
      <AdminMetric label={t("admin.adminClasses.major")} value={query.data ? new Set(query.data.map((item) => item.department)).size : undefined} icon={BookOpen} />
    </div>
    <section className="overflow-hidden rounded-2xl border bg-card shadow-sm">
      <div className="relative m-4 max-w-md"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" /><Input aria-label={t("admin.adminClasses.searchAria")} placeholder={t("admin.adminClasses.searchPlaceholder")} className="pl-9" value={search} onChange={(event) => setSearch(event.target.value)} /></div>
      {query.isPending ? <p className="p-10 text-center text-sm text-muted-foreground">{t("admin.adminClasses.loading")}</p> : query.error ? <ErrorState error={query.error} onRetry={() => void query.refetch()} /> : !rows.length ? <EmptyState title={t("admin.adminClasses.empty")} /> :
        <Table className="min-w-[680px]"><TableHeader><TableRow className="bg-[#352078] hover:bg-[#352078]">{[t("admin.adminClasses.classCode"), t("admin.adminClasses.program"), t("admin.adminClasses.cohort"), t("admin.adminClasses.majorShort"), t("layout.student"), t("teacher.pendingSubmissionsTable.actions")].map((label) => <TableHead key={label} className="text-white">{label}</TableHead>)}</TableRow></TableHeader>
          <TableBody>{rows.map((item) => <TableRow key={item.class_id}>
            <TableCell className="font-semibold">{item.class_id}</TableCell><TableCell>{item.type}</TableCell><TableCell>{item.course_number}</TableCell><TableCell>{item.department}</TableCell><TableCell>{item.student_count}</TableCell>
            <TableCell><div className="flex flex-wrap gap-2"><Button variant="outline" size="sm" onClick={() => setSelected(item.class_id)}>{t("admin.adminClasses.viewStudents")}</Button>
              <AdminConfirm label={t("admin.adminClasses.delete")} title={t("admin.adminClasses.deleteTitle", { class_id: item.class_id })} description={t("admin.adminClasses.deleteRule")} disabled={item.student_count > 0} onConfirm={() => remove(item.class_id)} /></div>
              {item.student_count > 0 && <p className="mt-1 text-xs text-muted-foreground">{t("admin.adminClasses.cannotDelete")} {item.student_count} {t("admin.adminClasses.studentsWord")}</p>}</TableCell>
          </TableRow>)}</TableBody></Table>}
    </section>
    {creating && <ClassForm onClose={() => setCreating(false)} />}
    {selected && <ClassRoster classId={selected} onClose={() => setSelected(null)} />}
  </div>;
}

function ClassForm({ onClose }: { onClose: () => void }) {
  const { t } = useLocale();
  const client = useQueryClient();
  const [form, setForm] = useState({ type: "CQ", course_number: "", department: "" });
  const [busy, setBusy] = useState(false);
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (!form.type.trim() || !form.department.trim() || !Number.isInteger(Number(form.course_number)) || Number(form.course_number) <= 0) { toast.error(t("admin.adminClasses.invalidInput")); return; }
    setBusy(true);
    try {
      await createAdminClass({ type: form.type.trim(), department: form.department.trim().normalize("NFC"), course_number: Number(form.course_number) });
      await client.invalidateQueries({ queryKey: adminKeys.classes });
      toast.success(t("admin.adminClasses.created")); onClose();
    } catch (error) { toast.error(getErrorMessage(error)); } finally { setBusy(false); }
  }
  return <AdminDialog open title={t("admin.adminClasses.create")} description={t("admin.adminClasses.codeRule")} onClose={onClose} busy={busy}>
    <form onSubmit={(event) => void submit(event)} className="space-y-4">
      <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-3">
        <label className="space-y-2 text-sm font-medium">{t("admin.adminClasses.programLong")}<Input value={form.type} onChange={(event) => setForm({ ...form, type: event.target.value })} placeholder="CQ" required /></label>
        <label className="space-y-2 text-sm font-medium">{t("admin.adminClasses.cohort")}<Input type="number" min={1} step={1} value={form.course_number} onChange={(event) => setForm({ ...form, course_number: event.target.value })} placeholder="67" required /></label>
        <label className="space-y-2 text-sm font-medium">{t("admin.adminClasses.majorShort")}<Input value={form.department} onChange={(event) => setForm({ ...form, department: event.target.value })} placeholder="CNTT" required /></label>
      </fieldset>
      <p className="rounded-lg bg-muted p-3 text-sm">{t("admin.adminClasses.codePreview")} <strong>{form.type.trim() || "…"}.{form.course_number || "…"}.{form.department.trim() || "…"}</strong></p>
      <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose} disabled={busy}>{t("action.cancel")}</Button><Button type="submit" className={ADMIN_PRIMARY} disabled={busy}>{busy ? t("teacher.courseCreateDialog.creating") : t("admin.adminClasses.createShort")}</Button></div>
    </form>
  </AdminDialog>;
}

function ClassRoster({ classId, onClose }: { classId: string; onClose: () => void }) {
  const { t } = useLocale();
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: [...adminKeys.classes, classId, "students", page], queryFn: () => listUsers({ class_id: classId, role_id: 3, page, page_size: 20 }) });
  return <AdminDialog open title={t("admin.adminClasses.classStudents", { classId })} description={t("admin.adminClasses.classStudentsDesc")} onClose={onClose}>
    {query.isPending ? <p>{t("admin.adminClasses.loadingStudents")}</p> : query.error ? <ErrorState error={query.error} onRetry={() => void query.refetch()} /> : !query.data?.items.length ? <EmptyState title={t("admin.adminClasses.noStudents")} /> :
      <><Table><TableHeader><TableRow><TableHead>MSSV</TableHead><TableHead>{t("table.fullName")}</TableHead><TableHead>Email</TableHead></TableRow></TableHeader><TableBody>{query.data.items.map((user) => <TableRow key={user.user_id}><TableCell>{user.student_code || "—"}</TableCell><TableCell>{user.full_name}</TableCell><TableCell>{user.email}</TableCell></TableRow>)}</TableBody></Table>
        <div className="flex items-center justify-between gap-2 text-sm"><Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>{t("teacher.problemSubmissionsPanel.prev")}</Button><span>Trang {page} {t("admin.adminClasses.totalSep")} {query.data.total} {t("student.classDetail.students")}</span><Button variant="outline" disabled={page * 20 >= query.data.total} onClick={() => setPage(page + 1)}>Sau</Button></div></>}
  </AdminDialog>;
}
