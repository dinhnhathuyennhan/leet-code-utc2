"use client";

import { Gauge, Tags } from "lucide-react";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useTags } from "@/lib/hooks/use-problems";
import { cn } from "@/lib/utils";

export type ProblemLevelFilter = "" | "easy" | "medium" | "hard";

/** base-ui Select không nhận value rỗng: dùng giá trị đại diện cho "Tất cả". */
const ALL = "__all__";

const TRIGGER =
  "h-9 min-w-[168px] gap-2 rounded-lg border-input bg-background px-3 text-sm font-medium shadow-xs hover:bg-accent/40 data-popup-open:border-indigo-300 data-popup-open:ring-3 data-popup-open:ring-indigo-100";
const CONTENT = "min-w-[200px] rounded-xl p-1.5 shadow-lg";
const ITEM = "rounded-lg py-2 pr-8 pl-2.5";

const LEVEL_OPTIONS: Array<{ value: Exclude<ProblemLevelFilter, "">; label: string }> = [
  { value: "easy", label: "Dễ" },
  { value: "medium", label: "Trung bình" },
  { value: "hard", label: "Khó" },
];

export function ProblemLevelSelect({
  value,
  onChange,
  className,
  allLabel = "Tất cả mức độ",
}: {
  value: ProblemLevelFilter;
  onChange: (value: ProblemLevelFilter) => void;
  className?: string;
  allLabel?: string;
}) {
  const current = LEVEL_OPTIONS.find((option) => option.value === value);
  return (
    <Select value={value || ALL} onValueChange={(next) => onChange(next === ALL || !next ? "" : (next as ProblemLevelFilter))}>
      <SelectTrigger aria-label="Lọc mức độ" className={cn(TRIGGER, className)}>
        <SelectValue>
          <Gauge className={cn("size-4", current ? "text-indigo-600" : "text-muted-foreground")} />
          {current?.label ?? allLabel}
        </SelectValue>
      </SelectTrigger>
      <SelectContent className={CONTENT}>
        <SelectItem value={ALL} className={ITEM}>{allLabel}</SelectItem>
        {LEVEL_OPTIONS.map((option) => (
          <SelectItem key={option.value} value={option.value} className={ITEM}>
            {option.label}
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
  const tags = useTags();
  const current = tags.data?.find((tag) => tag.slug === value);
  return (
    <Select value={value || ALL} onValueChange={(next) => onChange(next === ALL || !next ? "" : String(next))}>
      <SelectTrigger aria-label="Lọc theo tag" className={cn(TRIGGER, className)}>
        <SelectValue>
          <Tags className={cn("size-4", current ? "text-indigo-600" : "text-muted-foreground")} />
          {current?.name_vi ?? "Tất cả tag"}
        </SelectValue>
      </SelectTrigger>
      <SelectContent className={CONTENT}>
        <SelectItem value={ALL} className={ITEM}>Tất cả tag</SelectItem>
        {(tags.data ?? []).map((tag) => (
          <SelectItem key={tag.slug} value={tag.slug} className={ITEM}>
            {tag.name_vi}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
