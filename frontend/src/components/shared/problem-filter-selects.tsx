"use client";

import { Gauge, Tags } from "lucide-react";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useTags } from "@/lib/hooks/use-problems";
import { useLocale, type TranslationKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export type ProblemLevelFilter = "" | "easy" | "medium" | "hard";

/** base-ui Select không nhận value rỗng: dùng giá trị đại diện cho "Tất cả". */
const ALL = "__all__";

const TRIGGER =
  "h-9 min-w-[168px] gap-2 rounded-lg border-input bg-background px-3 text-sm font-medium shadow-xs hover:bg-accent/40 data-popup-open:border-indigo-300 data-popup-open:ring-3 data-popup-open:ring-indigo-100";
const CONTENT = "min-w-[200px] rounded-xl p-1.5 shadow-lg";
const ITEM = "rounded-lg py-2 pr-8 pl-2.5";

const LEVEL_OPTIONS: Array<{ value: Exclude<ProblemLevelFilter, "">; labelKey: TranslationKey }> = [
  { value: "easy", labelKey: "level.easy" },
  { value: "medium", labelKey: "level.medium" },
  { value: "hard", labelKey: "level.hard" },
];

export function ProblemLevelSelect({
  value,
  onChange,
  className,
  allLabel,
}: {
  value: ProblemLevelFilter;
  onChange: (value: ProblemLevelFilter) => void;
  className?: string;
  allLabel?: string;
}) {
  const { t } = useLocale();
  const current = LEVEL_OPTIONS.find((option) => option.value === value);
  const allText = allLabel ?? t("level.allLevels");
  return (
    <Select value={value || ALL} onValueChange={(next) => onChange(next === ALL || !next ? "" : (next as ProblemLevelFilter))}>
      <SelectTrigger aria-label={t("filter.levelAria")} className={cn(TRIGGER, className)}>
        <SelectValue>
          <Gauge className={cn("size-4", current ? "text-indigo-600" : "text-muted-foreground")} />
          {current ? t(current.labelKey) : allText}
        </SelectValue>
      </SelectTrigger>
      <SelectContent className={CONTENT}>
        <SelectItem value={ALL} className={ITEM}>{allText}</SelectItem>
        {LEVEL_OPTIONS.map((option) => (
          <SelectItem key={option.value} value={option.value} className={ITEM}>
            {t(option.labelKey)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** Lọc theo một tag (backend nhận nhiều `?tag=`, UI chọn một cho gọn). */
export function ProblemTagSelect({
  value,
  onChange,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  className?: string;
}) {
  const { t, locale } = useLocale();
  const tags = useTags();
  const current = tags.data?.find((tag) => tag.slug === value);
  return (
    <Select value={value || ALL} onValueChange={(next) => onChange(next === ALL || !next ? "" : String(next))}>
      <SelectTrigger aria-label={t("filter.tagAria")} className={cn(TRIGGER, className)}>
        <SelectValue>
          <Tags className={cn("size-4", current ? "text-indigo-600" : "text-muted-foreground")} />
          {current ? (locale === "en" ? current.name_en : current.name_vi) : t("filter.allTags")}
        </SelectValue>
      </SelectTrigger>
      <SelectContent className={CONTENT}>
        <SelectItem value={ALL} className={ITEM}>{t("filter.allTags")}</SelectItem>
        {(tags.data ?? []).map((tag) => (
          <SelectItem key={tag.slug} value={tag.slug} className={ITEM}>
            {locale === "en" ? tag.name_en : tag.name_vi}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
