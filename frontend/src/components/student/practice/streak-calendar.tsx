"use client";

import { Clock, Dot, Flame, Snowflake, type LucideIcon } from "lucide-react";

import { useLocale, type Locale } from "@/lib/i18n";
import type { CalendarDay, CalendarStatus } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

// Mỗi trạng thái khác cả hình lẫn viền, để phân biệt được khi không nhìn màu.
const CELLS: Record<CalendarStatus, { icon: LucideIcon; className: string }> = {
  lit: { icon: Flame, className: "border-amber-500 bg-amber-400 text-amber-950 [&_svg]:fill-current" },
  frozen: { icon: Snowflake, className: "border-sky-400 bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:text-sky-200" },
  pending: { icon: Clock, className: "border-dashed border-indigo-500 text-indigo-700 dark:text-indigo-300" },
  none: { icon: Dot, className: "border-transparent bg-muted text-muted-foreground" },
};

const STATUSES = Object.keys(CELLS) as CalendarStatus[];

/** "YYYY-MM-DD" → "15/1" hoặc "Jan 15". Đọc và in đều theo UTC nên không lệch ngày. */
function shortDate(day: string, locale: Locale) {
  return new Intl.DateTimeFormat(locale === "en" ? "en-US" : "vi-VN", {
    day: "numeric",
    month: locale === "en" ? "short" : "numeric",
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
}

/** Câu đọc của một ngày, ví dụ "15/1: Có lửa". */
export function streakDayLabel(
  t: ReturnType<typeof useLocale>["t"], locale: Locale, { day, status }: CalendarDay, today: boolean,
) {
  return t("practice.streak.calendarDay", {
    date: today ? t("practice.streak.calendarToday") : shortDate(day, locale),
    // Hôm nay chưa hết ngày nên chưa gọi là "không có lửa".
    status: t(today && status === "none" ? "practice.streak.unlit" : `practice.streak.status.${status}`),
  });
}

/** Lịch 30 ngày, cũ → mới, ô cuối là hôm nay (có vòng viền ngoài). */
export function StreakCalendar({ calendar }: { calendar: CalendarDay[] }) {
  const { t, locale } = useLocale();

  return (
    <div className="space-y-2">
      <h3 id="streak-calendar-title" className="text-xs font-semibold text-muted-foreground">
        {t("practice.streak.calendar")}
      </h3>
      <ol aria-labelledby="streak-calendar-title" className="grid max-w-sm grid-cols-10 gap-1">
        {calendar.map(({ day, status }, index) => {
          const today = index === calendar.length - 1;
          const { icon: Icon, className } = CELLS[status];
          const label = streakDayLabel(t, locale, { day, status }, today);
          return (
            <li key={day}>
              <span
                role="img"
                aria-label={label}
                title={label}
                className={cn(
                  "flex aspect-square items-center justify-center rounded-md border",
                  className,
                  today && "ring-2 ring-foreground/70 ring-offset-1 ring-offset-card",
                )}
              >
                <Icon className="size-3.5" aria-hidden />
              </span>
            </li>
          );
        })}
      </ol>
      <ul aria-hidden className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
        {STATUSES.map((status) => {
          const { icon: Icon, className } = CELLS[status];
          return (
            <li key={status} className="inline-flex items-center gap-1.5">
              <span className={cn("flex size-4 items-center justify-center rounded border", className)}>
                <Icon className="size-3" />
              </span>
              {t(`practice.streak.status.${status}`)}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
