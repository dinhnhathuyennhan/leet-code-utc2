"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Ban, Check, Loader2, Plus, Search, X } from "lucide-react";

import {
  ProblemLevelSelect,
  ProblemTagSelect,
  type ProblemLevelFilter,
} from "@/components/shared/problem-filter-selects";
import { ProblemReimportBadge, ProblemTagBadges } from "@/components/shared/problem-tags";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ProblemListItem } from "@/lib/api/endpoints/problems";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { useInfiniteProblems } from "@/lib/hooks/use-problems";
import { cn } from "@/lib/utils";
import { useLocale, type TranslationKey } from "@/lib/i18n";

const PAGE_SIZE = 20;

const LEVEL_LABEL: Record<string, TranslationKey> = { easy: "level.easy", medium: "level.medium", hard: "level.hard" };
const LEVEL_CLASS: Record<string, string> = {
  easy: "bg-emerald-50 text-emerald-700",
  medium: "bg-amber-50 text-amber-700",
  hard: "bg-red-50 text-red-700",
};

/** Bài đã chọn: chỉ giữ đủ thông tin để hiển thị chip, kể cả khi bài không còn nằm trong kết quả lọc. */
export interface PickedProblem {
  id: number;
  title: string;
  code: string | null;
}

interface ProblemBankPickerProps {
  /** Mã lớp học: nhóm "Bài trong lớp học này" lấy bài đã gắn vào các buổi của lớp. */
  courseId: string;
  enabled: boolean;
  selected: PickedProblem[];
  onToggle: (problem: PickedProblem) => void;
  deadlineLabel?: string;
  /** Nhãn buổi học của bài đã gắn (theo `lesson_id`), vd "Buổi 2". */
  lessonLabel?: (lessonId: number) => string | undefined;
  /** Trả lý do nếu bài không được chọn (vd đã có trong buổi), `null` nếu chọn được. */
  disabledReason?: (problem: ProblemListItem) => string | null;
  listClassName?: string;
}

/** Gọi `onVisible` khi phần tử cuối danh sách cuộn vào khung nhìn (cơ chế "kéo cuối trang để tải thêm"). */
function LoadMoreSentinel({ onVisible, root, disabled }: { onVisible: () => void; root: HTMLElement | null; disabled: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const callbackRef = useRef(onVisible);
  useEffect(() => { callbackRef.current = onVisible; }, [onVisible]);
  useEffect(() => {
    const node = ref.current;
    if (disabled || !node || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => { if (entries.some((entry) => entry.isIntersecting)) callbackRef.current(); },
      { root, rootMargin: "80px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [disabled, root]);
  return <div ref={ref} aria-hidden className="h-px" />;
}

/** Lỗi tải của một nhóm bài, kèm nút thử lại ngay tại nhóm đó. */
function GroupError({ label, retrying, onRetry }: { label: string; retrying: boolean; onRetry: () => void }) {
  const { t } = useLocale();
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
      <span>{t("teacher.problemBankPicker.loadFailed")} {label}.</span>
      <Button type="button" variant="ghost" size="sm" className="h-7 text-red-700" disabled={retrying} onClick={onRetry}>
        {retrying && <Loader2 className="size-3.5 animate-spin" />} {t("action.retry")}
      </Button>
    </div>
  );
}

export function ProblemBankPicker({
  courseId,
  enabled,
  selected,
  onToggle,
  deadlineLabel,
  lessonLabel,
  disabledReason,
  listClassName,
}: ProblemBankPickerProps) {
  const { t } = useLocale();
  const [query, setQuery] = useState("");
  const [level, setLevel] = useState<ProblemLevelFilter>("");
  const [tag, setTag] = useState("");
  const [scrollRoot, setScrollRoot] = useState<HTMLDivElement | null>(null);
  const debouncedQuery = useDebouncedValue(query, 300);

  const filters = {
    q: debouncedQuery.trim() || undefined,
    level: level || undefined,
    tag: tag ? [tag] : undefined,
    page_size: PAGE_SIZE,
  };
  // Bài đã gắn vào các buổi của lớp này (chọn lại sẽ được sao chép sang buổi mới) và bài trong ngân hàng.
  const courseProblems = useInfiniteProblems({ ...filters, course_id: courseId }, enabled);
  const bankProblems = useInfiniteProblems({ ...filters, bank_only: true, has_testcases: true }, enabled);

  const selectedIds = useMemo(() => new Set(selected.map((problem) => problem.id)), [selected]);

  const courseItems = courseProblems.data?.pages.flatMap((page) => page.items) ?? [];
  const bankItems = bankProblems.data?.pages.flatMap((page) => page.items) ?? [];
  const courseTotal = courseProblems.data?.pages[0]?.total ?? 0;
  const bankTotal = bankProblems.data?.pages[0]?.total ?? 0;
  const hasFilter = Boolean(filters.q || filters.level || filters.tag);

  // Tải lỗi (kể cả lỗi ở trang kế tiếp) thì `hasNextPage` vẫn là true. Coi nhóm đó như đã
  // dừng để nhóm còn lại vẫn hiện và tải tiếp được; nhóm lỗi có nút "Thử lại" riêng.
  const courseFailed = courseProblems.isError;
  const bankFailed = bankProblems.isError;
  const courseHasMore = Boolean(courseProblems.hasNextPage) && !courseFailed;
  const bankHasMore = Boolean(bankProblems.hasNextPage) && !bankFailed;

  // Tải hết bài của lớp trước rồi mới tới ngân hàng, vì hai nhóm nằm nối tiếp nhau trong cùng khung cuộn.
  const courseDone = !courseHasMore;
  function loadMore() {
    if (!courseDone) {
      if (!courseProblems.isFetchingNextPage) void courseProblems.fetchNextPage();
    } else if (bankHasMore && !bankProblems.isFetchingNextPage) {
      void bankProblems.fetchNextPage();
    }
  }
  const canLoadMore = courseHasMore || bankHasMore;
  const fetchingMore = courseProblems.isFetchingNextPage || bankProblems.isFetchingNextPage;
  const initialLoading = courseProblems.isPending || bankProblems.isPending;

  function renderItem(problem: ProblemListItem) {
    const isSelected = selectedIds.has(problem.id);
    // Bài chưa có testcase không gắn được vào buổi học (backend trả 422); đề cũ chưa có
    // chữ ký thì sinh viên không chạy/nộp được nên cũng không cho gắn.
    const blocked = isSelected
      ? null
      : problem.total_number_testcase === 0
        ? t("teacher.problemBankPicker.noTestcase")
        : !problem.supported_languages.length
          ? t("teacher.teacherBankProblemDetail.legacy")
          : disabledReason?.(problem) ?? null;
    const lessonText = problem.lesson_id !== null ? lessonLabel?.(problem.lesson_id) ?? t("teacher.problemBankPicker.otherSession") : null;
    return (
      <button
        type="button"
        key={problem.id}
        aria-pressed={isSelected}
        disabled={Boolean(blocked)}
        title={blocked ?? undefined}
        onClick={() => onToggle({ id: problem.id, title: problem.title, code: problem.code })}
        className={cn(
          "flex w-full min-w-0 items-center justify-between gap-3 rounded-lg border px-3 py-3 text-left transition",
          isSelected ? "border-indigo-300 bg-white" : "border-transparent bg-white/60 hover:bg-white",
          blocked && "cursor-not-allowed opacity-50 hover:bg-white/60",
        )}
      >
        <span className="min-w-0 flex-1 space-y-1">
          <span className="flex min-w-0 flex-wrap items-center gap-1.5">
            <span className="rounded bg-indigo-100 px-1.5 py-0.5 font-mono text-xs whitespace-nowrap text-indigo-800">{problem.code ?? t("teacher.problemBankPicker.problemId", { id: problem.id })}</span>
            <strong className="break-words">{problem.title}</strong>
          </span>
          <span className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
            <span className={cn("rounded px-1.5 py-0.5 font-medium", LEVEL_CLASS[problem.level] ?? "bg-slate-100 text-slate-700")}>{LEVEL_LABEL[problem.level] ? t(LEVEL_LABEL[problem.level]) : problem.level}</span>
            <ProblemReimportBadge supportedLanguages={problem.supported_languages} />
            <ProblemTagBadges tags={problem.tags} />
            {problem.in_roadmap && <span className="rounded bg-amber-50 px-1.5 py-0.5 font-medium text-amber-800">{t("adminRoadmap.inRoadmap")}</span>}
            {lessonText && <span className="rounded bg-violet-50 px-1.5 py-0.5 font-medium text-violet-700">{lessonText}</span>}
            <span className="break-words">{problem.total_number_testcase} test cases{deadlineLabel ? t("teacher.problemBankPicker.dueLabel", { deadlineLabel }) : ""}</span>
            {blocked && <span className="font-medium text-slate-600">· {blocked}</span>}
          </span>
        </span>
        {isSelected ? <Check className="size-4 shrink-0 text-emerald-600" /> : blocked ? <Ban className="size-4 shrink-0 text-slate-400" /> : <Plus className="size-4 shrink-0 text-slate-400" />}
      </button>
    );
  }

  /** Thử lại đúng request bị lỗi: trang kế tiếp nếu đã có dữ liệu, ngược lại tải lại từ đầu. */
  function retry(list: typeof courseProblems) {
    void (list.data ? list.fetchNextPage() : list.refetch());
  }

  const failed = courseFailed || bankFailed;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-0 flex-1 basis-56">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
          <Input value={query} onChange={(event) => setQuery(event.target.value)} className="h-9 pl-9" placeholder={t("teacher.problemBankPage.searchPlaceholder")} aria-label={t("student.assignments.searchLabel")} />
        </div>
        <ProblemLevelSelect value={level} onChange={setLevel} />
        <ProblemTagSelect value={tag} onChange={setTag} />
      </div>

      {selected.length > 0 && (
        <div className="flex flex-wrap gap-1.5" aria-label={t("teacher.problemBankPicker.selected")}>
          {selected.map((problem) => (
            <span key={problem.id} className="inline-flex max-w-full items-center gap-1 rounded-full bg-indigo-100 py-0.5 pr-1 pl-2.5 text-xs text-indigo-900">
              <span className="truncate">{problem.code ? `${problem.code} · ` : ""}{problem.title}</span>
              <button type="button" onClick={() => onToggle(problem)} className="rounded-full p-0.5 hover:bg-indigo-200" aria-label={t("teacher.problemBankPicker.unselect", { title: problem.title })}><X className="size-3" /></button>
            </span>
          ))}
        </div>
      )}

      <div ref={setScrollRoot} className={cn("max-h-[30vh] space-y-2 overflow-y-auto rounded-xl bg-indigo-50/70 p-3 sm:max-h-[360px]", listClassName)}>
        {initialLoading ? (
          <p className="py-6 text-center text-sm text-muted-foreground">{t("teacher.problemBankPicker.loading")}</p>
        ) : !courseItems.length && !bankItems.length && !failed ? (
          <p className="py-6 text-center text-sm text-muted-foreground">{hasFilter ? t("teacher.problemBankPicker.emptyFiltered") : t("teacher.problemBankPicker.emptyBank")}</p>
        ) : (
          <>
            {courseItems.length > 0 && (
              <>
                <p className="px-1 text-xs font-semibold text-muted-foreground uppercase">{t("teacher.problemBankPicker.inCourse")}{courseTotal})</p>
                {courseItems.map(renderItem)}
              </>
            )}
            {courseFailed && <GroupError label={t("teacher.problemBankPicker.inCourseCount")} retrying={courseProblems.isFetching} onRetry={() => retry(courseProblems)} />}
            {courseDone && bankItems.length > 0 && (
              <>
                <p className="px-1 pt-1 text-xs font-semibold text-muted-foreground uppercase">{t("teacher.problemBankPicker.bank")}{bankTotal})</p>
                {bankItems.map(renderItem)}
              </>
            )}
            {courseDone && bankFailed && <GroupError label={t("teacher.problemBankPicker.inBankCount")} retrying={bankProblems.isFetching} onRetry={() => retry(bankProblems)} />}
            {canLoadMore && (
              <>
                <LoadMoreSentinel onVisible={loadMore} root={scrollRoot} disabled={fetchingMore} />
                <div className="flex justify-center pt-1">
                  <Button type="button" variant="ghost" size="sm" disabled={fetchingMore} onClick={loadMore}>
                    {fetchingMore ? <><Loader2 className="size-4 animate-spin" /> {t("teacher.problemBankPicker.loadingMore")}</> : t("teacher.problemBankPicker.loadMore")}
                  </Button>
                </div>
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
