"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useBreadcrumbLabel } from "@/components/shared/breadcrumb-context";
import { PendingSubmissionsPanel } from "@/components/teacher/pending-submissions-panel";
import { usePendingSubmissions } from "@/lib/hooks/use-dashboard";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import type { PendingFilter } from "@/lib/types/dashboard";
import { useLocale } from "@/lib/i18n";

export default function SubmissionsPage() {
  const { t } = useLocale();
  useBreadcrumbLabel(t("teacher.teacherSubmissions.title"));
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<PendingFilter>("all");
  const searchParams = useSearchParams();
  const debouncedSearch = useDebouncedValue(search, 300);

  // Chip lọc chỉ lọc trên dữ liệu đã tải: giữ filter "all" để đổi chip không phải gọi lại API,
  // và để số đếm trên từng chip luôn tính trên toàn bộ danh sách.
  const pending = usePendingSubmissions({ filter: "all", search: debouncedSearch.trim() || undefined, limit: 500, course: searchParams.get("course") ?? undefined, lesson_id: Number(searchParams.get("lesson_id")) || undefined, problem_id: Number(searchParams.get("problem_id")) || undefined });

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100 sm:text-3xl">
          {t("teacher.teacherSubmissions.subtitle")}
        </h1>
        <p className="text-muted-foreground">
          {t("teacher.teacherSubmissions.desc")}
        </p>
      </div>

      <PendingSubmissionsPanel
        data={pending.data}
        isLoading={pending.isPending}
        isFetching={pending.isFetching}
        error={pending.error}
        onRetry={() => void pending.refetch()}
        search={search}
        onSearchChange={setSearch}
        filter={filter}
        onFilterChange={setFilter}
      />
    </div>
  );
}
