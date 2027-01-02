"use client";

import { Check } from "lucide-react";

import { findLanguageOption } from "@/lib/helpers/languages";
import { useTags } from "@/lib/hooks/use-problems";
import { useLocale } from "@/lib/i18n";
import { MAX_PROBLEM_TAGS, type ProblemTag } from "@/lib/types/problem";
import { cn } from "@/lib/utils";

/** Chọn tối đa 5 tag trong danh sách cố định. */
export function ProblemTagPicker({
  value,
  onChange,
  disabled = false,
}: {
  value: string[];
  onChange: (value: string[]) => void;
  disabled?: boolean;
}) {
  const { t, locale } = useLocale();
  const tags = useTags();
  const full = value.length >= MAX_PROBLEM_TAGS;
  return (
    <fieldset disabled={disabled} className="space-y-2">
      <legend className="text-sm font-medium">
        Tag ({value.length}/{MAX_PROBLEM_TAGS})
      </legend>
      {tags.isError && <p className="text-xs text-red-600">{t("tags.loadFailed")}</p>}
      <div className="flex flex-wrap gap-1.5">
        {(tags.data ?? []).map((tag) => {
          const selected = value.includes(tag.slug);
          return (
            <button
              key={tag.slug}
              type="button"
              aria-pressed={selected}
              disabled={disabled || (!selected && full)}
              onClick={() =>
                onChange(selected ? value.filter((slug) => slug !== tag.slug) : [...value, tag.slug])
              }
              className={cn(
                "inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-50",
                selected
                  ? "border-indigo-300 bg-indigo-50 font-medium text-indigo-800 dark:border-indigo-500/50 dark:bg-indigo-500/20 dark:text-indigo-200"
                  : "bg-background hover:bg-accent/40",
              )}
            >
              {selected && <Check className="size-3" />}
              {locale === "en" ? tag.name_en : tag.name_vi}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export function ProblemTagBadges({ tags, className }: { tags: ProblemTag[]; className?: string }) {
  const { locale } = useLocale();
  if (!tags.length) return null;
  return (
    <span className={cn("inline-flex flex-wrap gap-1", className)}>
      {tags.map((tag) => (
        <span key={tag.slug} className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] font-medium text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">
          {locale === "en" ? tag.name_en : tag.name_vi}
        </span>
      ))}
    </span>
  );
}

/** Card problem chỉ hiện tag; badge này chỉ cảnh báo đề cũ chưa có chữ ký (không chạy/nộp được). */
export function ProblemReimportBadge({ supportedLanguages, className }: { supportedLanguages: string[]; className?: string }) {
  const { t } = useLocale();
  if (supportedLanguages.length) return null;
  return (
    <span className={cn("rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-500/20 dark:text-amber-300", className)}>
      {t("problem.needsReimport")}
    </span>
  );
}

/** Ngôn ngữ bài chấm được; đề cũ chưa có chữ ký thì báo cần import lại. */
export function ProblemLanguageBadges({ languages, className }: { languages: string[]; className?: string }) {
  const { t } = useLocale();
  if (!languages.length) {
    return (
      <span className={cn("rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-500/20 dark:text-amber-300", className)}>
        {t("problem.needsReimport")}
      </span>
    );
  }
  return (
    <span className={cn("inline-flex flex-wrap gap-1", className)}>
      {languages.map((language) => (
        <span key={language} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700 dark:bg-slate-500/20 dark:text-slate-300">
          {findLanguageOption(language)?.label ?? language}
        </span>
      ))}
    </span>
  );
}
