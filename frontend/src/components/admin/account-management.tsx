"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Copy,
  Download,
  KeyRound,
  Loader2,
  Pencil,
  Plus,
  Search,
  Upload,
  Users,
  X,
} from "lucide-react";
import { toast } from "sonner";

import {
  AccountLockButton,
  AccountLockDialog,
  AccountStatusBadge,
  EditAccountDialog,
  adminCanManage,
} from "@/components/shared/account-actions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/lib/api/error";
import {
  createStudent,
  createTeacher,
  listUsers,
  resetUserPassword,
} from "@/lib/api/endpoints/admin";
import type { AccountResponse, Role } from "@/lib/api/types";
import { accountsQueryKey } from "@/lib/query-client";
import { useAuth } from "@/context/auth-context";
import { translate, useLocale, type TranslationKey } from "@/lib/i18n";

const PAGE_SIZE = 20;
const ACCOUNT_EMAIL_PATTERN = /^[a-zA-Z0-9._%+-]+@st\.utc2\.edu\.vn$/i;
const ACCOUNT_EMAIL_MESSAGE: TranslationKey = "admin.accountManagement.emailDomain";

type RoleFilter = "all" | "student" | "teacher";

function roleLabel(roleId: Role): string {
  return roleId === 2 ? translate("layout.teacher") : roleId === 3 ? translate("layout.student") : "Admin";
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.detail : fallback;
}

async function copyPassword(password: string) {
  try {
    await navigator.clipboard.writeText(password);
    toast.success(translate("admin.accountManagement.copied"));
  } catch {
    toast.error(
      translate("admin.accountManagement.copyFailed"),
    );
  }
}

function AccountModal({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: () => void;
}) {
  const { t } = useLocale();
  const [roleId, setRoleId] = useState<2 | 3>(3);
  const [form, setForm] = useState({
    student_code: "",
    full_name: "",
    email: "",
    class_id: "",
  });
  const [emailError, setEmailError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [created, setCreated] = useState<{
    account: AccountResponse;
    temporaryPassword: string;
  } | null>(null);

  function update(name: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [name]: value }));
    if (name === "email") setEmailError("");
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting || created) return;
    const payload = {
      student_code: form.student_code.trim(),
      full_name: form.full_name.trim().replace(/\s+/g, " "),
      email: form.email.trim(),
      class_id: form.class_id.trim(),
    };

    if (!payload.full_name) {
      toast.error(t("admin.accountManagement.nameRequired"));
      return;
    }
    if (roleId === 3 && !/^[0-9]{10}$/.test(payload.student_code)) {
      toast.error(t("account.studentCodeInvalid"));
      return;
    }
    if (!ACCOUNT_EMAIL_PATTERN.test(payload.email)) {
      setEmailError(t(ACCOUNT_EMAIL_MESSAGE));
      return;
    }

    setIsSubmitting(true);
    try {
      const account =
        roleId === 2
          ? await createTeacher({
              full_name: payload.full_name,
              email: payload.email,
            })
          : await createStudent(payload);

      // Match backend account creation: student password = MSSV; teacher password = email.
      const temporaryPassword =
        roleId === 3 ? payload.student_code : account.email;
      setCreated({ account, temporaryPassword });
      onCreated();
      toast.success(t("admin.accountManagement.created", { p0: roleLabel(roleId).toLowerCase() }));
    } catch (error) {
      toast.error(errorMessage(error, t("admin.accountManagement.createFailed")));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t("admin.accountManagement.provision")}
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/45 p-4 backdrop-blur-sm"
    >
      <div className="my-auto w-full max-w-xl rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900">
        <div className="mb-5 flex items-start justify-between gap-4">
          <div>
            <p className="text-lg font-bold text-slate-900 dark:text-white">
              {t("admin.accountManagement.provision")}
            </p>
            <p className="text-sm text-slate-500">
              {t("admin.accountManagement.tempRule")}
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label={t("action.close")}
          >
            <X className="size-5" />
          </Button>
        </div>

        {created ? (
          <div>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              {t("admin.accountManagement.createdFor")} {created.account.full_name} (
              {created.account.student_code || created.account.email}{t("admin.accountManagement.saveThe")}
              {" "}{t("admin.accountManagement.beforeClose")}
            </p>
            <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-amber-800">
                {t("admin.accountManagement.tempOnce")}
              </p>
              <div className="mt-3 flex items-center gap-2">
                <code className="min-w-0 flex-1 select-all overflow-x-auto rounded-lg bg-white px-3 py-2 text-lg font-bold text-slate-900">
                  {created.temporaryPassword}
                </code>
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  onClick={() => void copyPassword(created.temporaryPassword)}
                  aria-label={t("admin.accountManagement.copyTemp")}
                >
                  <Copy className="size-4" />
                </Button>
              </div>
            </div>
            <div className="mt-6 flex justify-end">
              <Button onClick={onClose}>{t("action.close")}</Button>
            </div>
          </div>
        ) : (
          <>
            <div className="mb-5 grid grid-cols-2 gap-2 rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
              {[
                { id: 3 as const, label: t("layout.student") },
                { id: 2 as const, label: t("layout.teacher") },
              ].map((item) => (
                <button
                  key={item.id}
                  type="button"
                  disabled={isSubmitting}
                  onClick={() => setRoleId(item.id)}
                  className={`rounded-lg px-3 py-2 text-sm font-semibold transition ${roleId === item.id ? "bg-white text-indigo-800 shadow-sm dark:bg-slate-700 dark:text-white" : "text-slate-500"}`}
                >
                  {item.label}
                </button>
              ))}
            </div>
            <form
              onSubmit={(event) => void submit(event)}
              className="grid gap-4 sm:grid-cols-2"
            >
              {roleId === 3 && (
                <div className="grid gap-1.5">
                  <Label htmlFor="account-student-code">
                    {t("account.studentCode")}
                  </Label>
                  <Input
                    id="account-student-code"
                    value={form.student_code}
                    onChange={(event) =>
                      update("student_code", event.target.value)
                    }
                    inputMode="numeric"
                    pattern="[0-9]{10}"
                    maxLength={10}
                    title={t("account.studentCodeInvalid")}
                    disabled={isSubmitting}
                    required
                  />
                </div>
              )}
              <div className="grid gap-1.5">
                <Label htmlFor="account-name">{t("student.roster.col.name")}</Label>
                <Input
                  id="account-name"
                  value={form.full_name}
                  onChange={(event) => update("full_name", event.target.value)}
                  disabled={isSubmitting}
                  required
                />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="account-email">Email UTC2</Label>
                <Input
                  id="account-email"
                  type="email"
                  value={form.email}
                  onChange={(event) => update("email", event.target.value)}
                  onInvalid={() => setEmailError(t(ACCOUNT_EMAIL_MESSAGE))}
                  pattern={
                    "[a-zA-Z0-9._%+\\-]+@[sS][tT][.][uU][tT][cC]2[.][eE][dD][uU][.][vV][nN]"
                  }
                  title={t(ACCOUNT_EMAIL_MESSAGE)}
                  placeholder="ten@st.utc2.edu.vn"
                  aria-invalid={Boolean(emailError)}
                  aria-describedby={
                    emailError ? "account-email-error" : undefined
                  }
                  disabled={isSubmitting}
                  required
                />
                {emailError && (
                  <p
                    id="account-email-error"
                    role="alert"
                    className="text-xs text-red-600"
                  >
                    {emailError}
                  </p>
                )}
              </div>
              {roleId === 3 && (
                <div className="grid gap-1.5 sm:col-span-2">
                  <Label htmlFor="account-class">{t("account.classCode")}</Label>
                  <Input
                    id="account-class"
                    placeholder="VD: CQ.64.CNTT"
                    value={form.class_id}
                    onChange={(event) => update("class_id", event.target.value)}
                    disabled={isSubmitting}
                    required
                  />
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2 sm:col-span-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={onClose}
                  disabled={isSubmitting}
                >
                  {t("action.cancel")}
                </Button>
                <Button
                  type="submit"
                  disabled={isSubmitting}
                  className="bg-[#352078] hover:bg-[#29175f]"
                >
                  <Plus className="size-4" />
                  {isSubmitting ? t("teacher.courseCreateDialog.creating") : t("admin.accountManagement.provision")}
                </Button>
              </div>
            </form>
          </>
        )}
      </div>
    </div>
  );
}

function ResetPasswordModal({
  account,
  onClose,
  onReset,
}: {
  account: AccountResponse;
  onClose: () => void;
  onReset: () => void;
}) {
  const { t } = useLocale();
  const [password, setPassword] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function reset() {
    if (isSubmitting || password) return;
    setIsSubmitting(true);
    try {
      const result = await resetUserPassword(account.user_id);
      setPassword(result.temporary_password);
      onReset();
      toast.success(t("admin.accountManagement.resetOk"));
    } catch (error) {
      toast.error(errorMessage(error, t("admin.accountManagement.resetFailed")));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t("admin.accountManagement.reset")}
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/45 p-4 backdrop-blur-sm"
    >
      <div className="my-auto w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl dark:bg-slate-900">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-lg font-bold">{t("admin.accountManagement.reset")}</p>
            <p className="text-sm text-slate-500">
              {account.full_name}
              {account.student_code ? ` · ${account.student_code}` : ""} ·{" "}
              {account.email}
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={onClose}
            disabled={isSubmitting}
            aria-label={t("action.close")}
          >
            <X className="size-5" />
          </Button>
        </div>
        {password ? (
          <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-amber-800">
              {t("admin.accountManagement.tempOnce")}
            </p>
            <div className="mt-3 flex items-center gap-2">
              <code className="min-w-0 flex-1 select-all overflow-x-auto rounded-lg bg-white px-3 py-2 text-lg font-bold text-slate-900">
                {password}
              </code>
              <Button
                type="button"
                variant="outline"
                size="icon"
                onClick={() => void copyPassword(password)}
                aria-label={t("admin.accountManagement.copyTemp")}
              >
                <Copy className="size-4" />
              </Button>
            </div>
          </div>
        ) : (
          <p className="mt-5 rounded-xl bg-slate-50 p-4 text-sm text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            {t("admin.accountManagement.resetWarn1")}
            {" "}{t("admin.accountManagement.resetWarn2")}
          </p>
        )}
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="outline" onClick={onClose} disabled={isSubmitting}>
            {password ? t("action.close") : t("action.cancel")}
          </Button>
          {!password && (
            <Button
              onClick={() => void reset()}
              disabled={isSubmitting}
              className="bg-[#352078] hover:bg-[#29175f]"
            >
              <KeyRound className="size-4" />
              {isSubmitting ? t("action.processing") : t("admin.accountManagement.confirmReset")}
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

export function AccountManagement() {
  const { t } = useLocale();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState<RoleFilter>("all");
  const [page, setPage] = useState(1);
  const [accountModalOpen, setAccountModalOpen] = useState(false);
  const [resetAccount, setResetAccount] = useState<AccountResponse | null>(
    null,
  );
  const [lockAccount, setLockAccount] = useState<AccountResponse | null>(null);
  const [editAccount, setEditAccount] = useState<AccountResponse | null>(null);
  const auth = useAuth();
  const currentUserId = auth.status === "authenticated" ? auth.user.user_id : undefined;
  const roleId =
    roleFilter === "student" ? 3 : roleFilter === "teacher" ? 2 : undefined;

  const accountsQuery = useQuery({
    queryKey: [...accountsQueryKey, "list", roleId, page],
    queryFn: () => listUsers({ role_id: roleId, page, page_size: PAGE_SIZE }),
  });
  const totalQuery = useQuery({
    queryKey: [...accountsQueryKey, "count", "all"],
    queryFn: async () => (await listUsers({ page: 1, page_size: 1 })).total,
  });
  const teacherCountQuery = useQuery({
    queryKey: [...accountsQueryKey, "count", "teacher"],
    queryFn: async () =>
      (await listUsers({ role_id: 2, page: 1, page_size: 1 })).total,
  });
  const studentCountQuery = useQuery({
    queryKey: [...accountsQueryKey, "count", "student"],
    queryFn: async () =>
      (await listUsers({ role_id: 3, page: 1, page_size: 1 })).total,
  });

  const accounts = accountsQuery.isError
    ? undefined
    : accountsQuery.data?.items;
  const filteredAccounts = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return (accounts ?? []).filter((account) =>
      `${account.full_name} ${account.student_code ?? ""} ${account.email}`
        .toLowerCase()
        .includes(normalizedQuery),
    );
  }, [accounts, query]);
  const totalPages = Math.max(
    1,
    Math.ceil((accountsQuery.data?.total ?? 0) / PAGE_SIZE),
  );

  function refreshAccounts() {
    void queryClient.invalidateQueries({ queryKey: accountsQueryKey });
  }

  // Admin vừa tự sửa mình: header, trang /login... đọc user từ AuthContext/profile cache,
  // không phải từ bảng, nên phải đồng bộ cả hai.
  function handleAccountSaved(updated: AccountResponse) {
    auth.updateCurrentUser(updated.user_id, {
      full_name: updated.full_name,
      email: updated.email,
    });
    refreshAccounts();
  }

  function changeRoleFilter(next: RoleFilter) {
    setRoleFilter(next);
    setPage(1);
    setQuery("");
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
        <div>
          <p className="text-sm font-medium text-indigo-700">
            {t("layout.admin")}
          </p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
            {t("admin.accountManagement.title")}
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            {t("admin.accountManagement.desc1")}
            {" "}{t("admin.accountManagement.desc2")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setAccountModalOpen(true)}>
            <Plus className="size-4" />
            {t("admin.accountManagement.provisionShort")}
          </Button>
          <Button asChild className="bg-[#352078] hover:bg-[#29175f]">
            <Link href="/admin/accounts/import">
              <Upload className="size-4" />
              {t("admin.accountManagement.importExcel")}
            </Link>
          </Button>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <StatCard
          label={t("admin.accountManagement.total")}
          value={totalQuery.data}
          icon={<Users className="size-5" />}
          tone="indigo"
        />
        <StatCard
          label={t("layout.student")}
          value={studentCountQuery.data}
          icon={<Users className="size-5" />}
          tone="blue"
        />
        <StatCard
          label={t("layout.teacher")}
          value={teacherCountQuery.data}
          icon={<KeyRound className="size-5" />}
          tone="amber"
        />
      </div>
      {(totalQuery.isError ||
        teacherCountQuery.isError ||
        studentCountQuery.isError) && (
        <p role="alert" className="text-sm text-rose-700">
          {t("admin.accountManagement.statsFailed")}{" "}
          <button
            type="button"
            className="underline"
            onClick={() =>
              void queryClient.invalidateQueries({
                queryKey: [...accountsQueryKey, "count"],
              })
            }
          >
            {t("action.retry")}
          </button>
        </p>
      )}

      <section className="overflow-hidden rounded-2xl border bg-white shadow-sm dark:bg-slate-900">
        <div className="flex flex-col gap-3 border-b p-4 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("admin.accountManagement.searchPlaceholder")}
              className="pl-9"
              aria-label={t("admin.accountManagement.searchAria")}
            />
          </div>
          <select
            value={roleFilter}
            onChange={(event) =>
              changeRoleFilter(event.target.value as RoleFilter)
            }
            className="h-9 rounded-lg border bg-white px-3 text-sm text-slate-700 dark:bg-slate-900"
            aria-label={t("admin.accountManagement.roleFilter")}
          >
            <option value="all">{t("admin.accountManagement.allRoles")}</option>
            <option value="student">{t("layout.student")}</option>
            <option value="teacher">{t("layout.teacher")}</option>
          </select>
          <Button
            variant="outline"
            size="sm"
            disabled
            title={t("admin.accountManagement.exportUnsupported")}
          >
            <Download className="size-4" />
            {t("teacher.courseStudentsTable.export")}
          </Button>
        </div>
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow className="bg-[#352078] hover:bg-[#352078]">
                <TableHead className="text-white">STT</TableHead>
                <TableHead className="text-white">{t("student.roster.col.name")}</TableHead>
                <TableHead className="text-white">Email UTC2</TableHead>
                <TableHead className="text-white">{t("admin.accountManagement.role")}</TableHead>
                <TableHead className="text-white">{t("student.classDetail.col.status")}</TableHead>
                <TableHead className="text-white">{t("admin.accountManagement.class")}</TableHead>
                <TableHead className="text-white">MSSV</TableHead>
                <TableHead className="text-right text-white">
                  {t("teacher.pendingSubmissionsTable.actions")}
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {accountsQuery.isPending ? (
                <TableRow>
                  <TableCell
                    colSpan={8}
                    className="py-8 text-center text-slate-500"
                  >
                    <Loader2 className="mr-2 inline size-4 animate-spin" />
                    {t("admin.accountManagement.loading")}
                  </TableCell>
                </TableRow>
              ) : accountsQuery.isError ? (
                <TableRow>
                  <TableCell
                    colSpan={8}
                    className="py-8 text-center text-rose-700"
                  >
                    {errorMessage(
                      accountsQuery.error,
                      t("admin.accountManagement.loadFailed"),
                    )}{" "}
                    <button
                      type="button"
                      className="underline"
                      onClick={() => void accountsQuery.refetch()}
                    >
                      {t("action.retry")}
                    </button>
                  </TableCell>
                </TableRow>
              ) : filteredAccounts.length === 0 ? (
                <TableRow>
                  <TableCell
                    colSpan={8}
                    className="py-8 text-center text-slate-500"
                  >
                    {!accounts?.length
                      ? t("admin.accountManagement.empty")
                      : t("admin.accountManagement.emptyPage")}
                  </TableCell>
                </TableRow>
              ) : (
                filteredAccounts.map((account, index) => (
                  <TableRow key={account.user_id}>
                    <TableCell className="text-slate-400">
                      {String((page - 1) * PAGE_SIZE + index + 1).padStart(
                        2,
                        "0",
                      )}
                    </TableCell>
                    <TableCell>
                      <p className="font-semibold text-slate-800 dark:text-slate-100">
                        {account.full_name}
                      </p>
                    </TableCell>
                    <TableCell className="text-sm break-all text-slate-600 dark:text-slate-300">
                      {account.email}
                    </TableCell>
                    <TableCell>
                      <span
                        className={`rounded-md px-2 py-1 text-xs font-semibold ${account.role_id === 2 ? "bg-indigo-100 text-indigo-700" : account.role_id === 3 ? "bg-purple-100 text-purple-700" : "bg-slate-100 text-slate-700"}`}
                      >
                        {roleLabel(account.role_id)}
                      </span>
                    </TableCell>
                    <TableCell>
                      <AccountStatusBadge isActive={account.is_active} showActive />
                    </TableCell>
                    <TableCell>{account.class_id || "—"}</TableCell>
                    <TableCell>{account.student_code || "—"}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex flex-wrap justify-end gap-2">
                        {/* Admin sửa GV/SV và chính mình; khoá chỉ GV/SV, không tự khoá, không đụng Admin khác. */}
                        {(adminCanManage(account, currentUserId) ||
                          account.user_id === currentUserId) && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setEditAccount(account)}
                            aria-label={t("teacher.courseStudentsTable.editAccount", { full_name: account.full_name })}
                          >
                            <Pencil className="size-3.5" />
                            {t("action.edit")}
                          </Button>
                        )}
                        {adminCanManage(account, currentUserId) && (
                          <AccountLockButton
                            account={account}
                            onClick={() => setLockAccount(account)}
                          />
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setResetAccount(account)}
                        >
                          <KeyRound className="size-3.5" />
                          {t("admin.accountManagement.resetShort")}
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t px-4 py-3 text-sm text-slate-500">
          <span>
            {t("teacher.pendingSubmissionsPanel.showing")} {filteredAccounts.length} {t("admin.accountManagement.onPage")} {page};
            {t("admin.accountManagement.totalWord")} {accountsQuery.data?.total ?? "—"}.
            {query.trim() && t("admin.accountManagement.searchNote")}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1 || accountsQuery.isPending}
              onClick={() => {
                setPage((current) => current - 1);
                setQuery("");
              }}
            >
              {t("teacher.problemSubmissionsPanel.prev")}
            </Button>
            <span>
              Trang {page} /{" "}
              {accountsQuery.isPending || accountsQuery.isError
                ? "—"
                : totalPages}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={
                accountsQuery.isPending ||
                accountsQuery.isError ||
                page >= totalPages
              }
              onClick={() => {
                setPage((current) => current + 1);
                setQuery("");
              }}
            >
              Sau
            </Button>
          </div>
        </div>
      </section>
      {accountModalOpen && (
        <AccountModal
          onClose={() => setAccountModalOpen(false)}
          onCreated={refreshAccounts}
        />
      )}
      <AccountLockDialog
        account={lockAccount}
        onClose={() => setLockAccount(null)}
        onChanged={refreshAccounts}
      />
      <EditAccountDialog
        account={editAccount}
        onClose={() => setEditAccount(null)}
        onSaved={handleAccountSaved}
      />
      {resetAccount && (
        <ResetPasswordModal
          account={resetAccount}
          onClose={() => setResetAccount(null)}
          onReset={refreshAccounts}
        />
      )}
    </div>
  );
}

function StatCard({
  label,
  value,
  icon,
  tone,
}: {
  label: string;
  value: number | undefined;
  icon: React.ReactNode;
  tone: "indigo" | "blue" | "amber";
}) {
  const { t } = useLocale();
  const styles = {
    indigo: "bg-indigo-50 text-indigo-700",
    blue: "bg-blue-50 text-blue-700",
    amber: "bg-amber-50 text-amber-700",
  };
  return (
    <div className="rounded-2xl border bg-white p-5 shadow-sm dark:bg-slate-900">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-bold uppercase tracking-wide text-slate-400">
            {label}
          </p>
          <p className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">
            {value ?? "—"}
          </p>
        </div>
        <span
          className={`flex size-10 items-center justify-center rounded-xl ${styles[tone]}`}
        >
          {icon}
        </span>
      </div>
      <p className="mt-3 text-xs text-slate-500">{t("admin.accountManagement.systemData")}</p>
    </div>
  );
}
