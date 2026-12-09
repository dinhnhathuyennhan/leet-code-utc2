"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpenCheck, FileUp, Plus, Search } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState, ErrorState } from "@/components/shared/page-state";
import { ProblemImportDialog } from "@/components/shared/problem-import-dialog";
import {
  ProblemLevelSelect,
  ProblemTagSelect,
  type ProblemLevelFilter,
} from "@/components/shared/problem-filter-selects";
import { ProblemReimportBadge, ProblemTagBadges } from "@/components/shared/problem-tags";
import {
  createAdminProblem,
  deleteAdminBankProblem,
  getAdminProblems,
} from "@/lib/api/endpoints/admin-management";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { adminKeys } from "@/lib/hooks/use-admin";
import { AdminProblemEditor } from "./admin-problem-editor";
import {
  AdminDialog,
  AdminHeading,
  ADMIN_PRIMARY,
} from "./admin-ui";
import { translate, useLocale } from "@/lib/i18n";

export const adminLevelLabel = (level: string) =>
  level === "easy" ? translate("level.easy") : level === "hard" ? translate("level.hard") : translate("level.medium");

export function AdminProblemBank() {
  const { t } = useLocale();
  const client = useQueryClient();
  const [search, setSearch] = useState("");
  const [level, setLevel] = useState<ProblemLevelFilter>("");
  const [tag, setTag] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [importing, setImporting] = useState(false);
  const [busy, setBusy] = useState(false);
  const debounced = useDebouncedValue(search, 300);
  const query = useQuery({
    queryKey: [...adminKeys.problems, debounced, level, tag, page],
    queryFn: () =>
      getAdminProblems({
        q: debounced.trim() || undefined,
        level: level || undefined,
        tag: tag ? [tag] : undefined,
        page,
        page_size: 20,
      }),
  });
  return (
    <div className="space-y-6">
      <AdminHeading
        title={t("nav.problemBank")}
        description={t("admin.adminProblemBank.desc")}
        actions={
          <>
            <Button variant="outline" onClick={() => setImporting(true)}>
              <FileUp className="size-4" />
              Import JSON
            </Button>
            <Button onClick={() => setCreating(true)} className={ADMIN_PRIMARY}>
              <Plus className="size-4" />
              {t("admin.adminProblemEditor.create")}
            </Button>
          </>
        }
      />
      <div className="flex flex-wrap gap-3 rounded-xl border bg-card p-4">
        <div className="relative min-w-0 flex-1">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="pl-9"
            placeholder={t("admin.adminProblemBank.searchPlaceholder")}
            aria-label={t("admin.adminProblemBank.searchAria")}
          />
        </div>
        <ProblemLevelSelect
          value={level}
          allLabel={t("admin.adminProblemBank.allLevels")}
          onChange={(next) => {
            setLevel(next);
            setPage(1);
          }}
        />
        <ProblemTagSelect
          value={tag}
          onChange={(next) => {
            setTag(next);
            setPage(1);
          }}
        />
      </div>
      {query.isPending ? (
        <p className="p-10 text-center text-sm text-muted-foreground">
          {t("admin.adminProblemBank.loading")}
        </p>
      ) : query.error ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : !query.data?.items.length ? (
        <EmptyState icon={BookOpenCheck} title={t("admin.adminProblemBank.empty")} />
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {query.data.items.map((problem) => (
              <article
                key={problem.id}
                className="space-y-3 rounded-xl border bg-card p-5 shadow-sm"
              >
                <div className="flex justify-between gap-2">
                  <p className="text-xs font-medium text-muted-foreground">
                    {problem.code || `#${problem.id}`}
                  </p>
                  <span className="rounded-md bg-indigo-50 px-2 py-1 text-xs text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">
                    {adminLevelLabel(problem.level)}
                  </span>
                </div>
                <h2 className="font-semibold">{problem.title}</h2>
                <p className="text-sm text-muted-foreground">
                  {problem.total_number_testcase} testcase
                </p>
                <ProblemReimportBadge supportedLanguages={problem.supported_languages} />
                <ProblemTagBadges tags={problem.tags} />
                <div className="flex gap-2">
                  <Button asChild size="sm" variant="outline">
                    <a href={`/admin/problem-bank/${problem.id}`}>
                      {t("teacher.exerciseList.viewDetail")}
                    </a>
                  </Button>
                  {problem.lesson_id === null && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={async () => {
                        if (!window.confirm(t("admin.adminProblemBank.deleteTitle"))) return;
                        try {
                          await deleteAdminBankProblem(problem.id);
                          await client.invalidateQueries({
                            queryKey: adminKeys.problems,
                          });
                          toast.success(t("admin.adminProblemBank.deleted"));
                        } catch (error) {
                          toast.error(String(error));
                        }
                      }}
                    >
                      {t("admin.adminProblemBank.delete")}
                    </Button>
                  )}
                </div>
              </article>
            ))}
          </div>
          <div className="flex items-center justify-between gap-3 text-sm text-muted-foreground">
            <span>{t("admin.adminProblemBank.total")} {query.data.total} {t("teacher.sessions.problemCount")}</span>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                disabled={page === 1}
                onClick={() => setPage(page - 1)}
              >
                {t("teacher.problemSubmissionsPanel.prev")}
              </Button>
              <span>Trang {page}</span>
              <Button
                variant="outline"
                disabled={page * 20 >= query.data.total}
                onClick={() => setPage(page + 1)}
              >
                Sau
              </Button>
            </div>
          </div>
        </>
      )}
      {creating && (
        <AdminDialog
          open
          title={t("admin.adminProblemEditor.create")}
          description={t("admin.adminProblemBank.createDesc")}
          onClose={() => setCreating(false)}
          busy={busy}
        >
          <AdminProblemEditor
            onBusyChange={setBusy}
            onSave={async (payload) => {
              await createAdminProblem(payload);
              void client.invalidateQueries({ queryKey: adminKeys.problems });
              toast.success(t("admin.adminProblemBank.created"));
              setCreating(false);
            }}
          />
        </AdminDialog>
      )}
      <ProblemImportDialog
        open={importing}
        onClose={() => setImporting(false)}
        onImported={(result) => {
          setImporting(false);
          setSearch("");
          setLevel("");
          setTag("");
          setPage(1);
          void client.invalidateQueries({ queryKey: adminKeys.problems });
          toast.success(t("admin.adminProblemBank.imported", { created_count: result.created_count }));
        }}
        onImportOutcomeUncertain={() => {
          setImporting(false);
          setSearch("");
          setLevel("");
          setTag("");
          setPage(1);
          void client.invalidateQueries({ queryKey: adminKeys.problems });
          toast.error(
            t("admin.adminProblemBank.importUnconfirmed"),
          );
        }}
      />
    </div>
  );
}
