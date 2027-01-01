"use client";

import { type CSSProperties, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Check, Snowflake } from "lucide-react";

import styles from "@/components/student/practice/streak-effects.module.css";
import { Embers, type FlameTier, flameTier, isMilestone, SparkBurst, StreakFlame } from "@/components/student/practice/streak-flame";
import { streakDayLabel } from "@/components/student/practice/streak-calendar";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { practiceKeys } from "@/lib/hooks/use-practice";
import { useLocale } from "@/lib/i18n";
import type { CalendarDay, Today } from "@/lib/types/practice";
import { cn } from "@/lib/utils";

const WEEK = 7;
/** Thời gian dành cho cảnh tiến hoá, mọi hiệu ứng sau đó lùi lại chừng này. */
const EVOLVE_SECONDS = 1.7;
const delay = (seconds: number) => ({ "--delay": `${seconds}s` }) as CSSProperties;

/**
 * Màn nhóm lửa phủ kín màn hình, mở một lần khi vừa thắp lửa: ngọn lửa nguội rung lên rồi bùng
 * cháy, số ngày nhảy lên một, hôm nay được đánh dấu trong 7 ngày gần nhất. Đúng ngày chạm mốc thì
 * lửa bậc cũ cháy trước rồi tiến hoá sang màu mới.
 */
export function StreakCelebration({ days }: { days: number }) {
  const tier = flameTier(days);
  const milestone = isMilestone(days);
  const { t } = useLocale();
  const queryClient = useQueryClient();
  // Chụp dữ liệu vừa báo thắp lửa; dùng `useToday` ở đây sẽ tải lại thêm một lần.
  const [week] = useState(() => queryClient.getQueryData<Today>(practiceKeys.today())?.streak.calendar.slice(-WEEK) ?? []);
  const [open, setOpen] = useState(true);
  const scroller = useRef<HTMLDivElement>(null);
  const message = milestone
    ? t("practice.streakLit.milestone", { count: days })
    : t(days === 1 ? "practice.streakLit.firstDay" : "practice.streakLit.keepGoing");

  const numberStyle = (milestone ? { color: "#fff", "--outline": tier.outline } : { color: tier.accent }) as CSSProperties;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent
        // Không đặt focus vào nút: sinh viên đang gõ dở mà Enter hay dấu cách sẽ đóng mất.
        initialFocus={scroller}
        showCloseButton={false}
        data-milestone={milestone}
        className={cn(
          "top-0 left-0 block h-dvh max-w-none translate-x-0 translate-y-0 overflow-hidden rounded-none p-0 text-center ring-0 duration-200 sm:max-w-none data-open:zoom-in-100 data-closed:zoom-out-100",
          "bg-background [--outline:var(--background)]",
          milestone && "text-white",
        )}
        style={milestone ? ({ "--shift": `${EVOLVE_SECONDS}s` } as CSSProperties) : undefined}
      >
        <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
          {milestone && <span className={cn("absolute inset-0 bg-gradient-to-b", tier.celebration, styles.reveal)} />}
          <Embers count={milestone ? 36 : 12} tier={tier} />
        </div>

        {/* Chỉ phần này cuộn, để nền luôn phủ kín màn hình thấp. */}
        <div ref={scroller} tabIndex={-1} className={cn("relative flex size-full flex-col items-center overflow-x-hidden overflow-y-auto p-6 outline-none", styles.content)}>
          <div className="relative my-auto flex w-full max-w-sm flex-col items-center">
            <div aria-hidden className={cn("relative flex h-52 w-44 items-end justify-center sm:h-60", styles.stage)}>
              <span
                className={cn("absolute -inset-16 rounded-full", styles.glow)}
                style={{ background: `radial-gradient(closest-side, ${tier.outer}${milestone ? "80" : "48"}, transparent)` }}
              />
              {[0, 1].map((ring) => (
                <span key={ring} className={cn("absolute inset-x-0 top-6 aspect-square rounded-full border-8", styles.ring)} style={{ borderColor: milestone ? tier.inner : tier.outer }} />
              ))}
              <SparkBurst count={milestone ? 26 : 18} tier={tier} />
              <span className={cn("absolute inset-0", styles.cold)}><StreakFlame className="size-full" /></span>
              {milestone && <span className={cn("absolute inset-0", styles.before)}><StreakFlame tier={flameTier(days - 1)} className="size-full" /></span>}
              <span className={cn("absolute inset-0", styles.hot)}><StreakFlame tier={tier} className="size-full" /></span>
              {milestone && (
                <span
                  className={cn("absolute -inset-10 rounded-full", styles.flash)}
                  style={{ background: `radial-gradient(closest-side, #fff 35%, ${tier.inner} 60%, transparent)` }}
                />
              )}
            </div>

            <DialogTitle className="relative -mt-12 font-sans leading-none">
              <span aria-hidden className="grid justify-items-center text-8xl font-black tabular-nums sm:text-9xl [&>*]:[grid-area:1/1]">
                <span data-text={days - 1} className={cn(styles.number, styles.previous, "text-[#9a9eac]")}>{days - 1}</span>
                <span data-text={days} className={cn(styles.number, styles.next)} style={numberStyle}>{days}</span>
              </span>
              <span aria-hidden className={cn("mt-2 block text-2xl font-extrabold", styles.rise)} style={{ ...delay(1.6), color: milestone ? undefined : tier.accent }}>
                {t("practice.streakLit.label")}
              </span>
              <span className="sr-only">
                {t("practice.streakLit.title")} {t(days === 1 ? "practice.streakLit.days.one" : "practice.streakLit.days.other", { count: days })}
              </span>
            </DialogTitle>

            <div
              className={cn("mt-6 w-full space-y-4 rounded-2xl border-2 p-4", milestone ? "border-white/30 bg-black/15" : "bg-card", styles.block, styles.rise)}
              style={delay(1.9)}
            >
              <WeekRow week={week} tier={tier} milestone={milestone} />
              <DialogDescription className={cn("text-base font-medium", milestone && "text-white")}>{message}</DialogDescription>
            </div>

            <div className={cn("mt-6 w-full", styles.block, styles.rise)} style={delay(2.9)}>
              <DialogClose
                render={
                  <Button
                    size="lg"
                    className={cn(
                      "h-12 w-full rounded-2xl border-0 border-b-4 text-base font-bold active:translate-y-0.5 active:border-b-2",
                      milestone
                        ? "border-black/20 bg-white text-slate-900 hover:bg-slate-100"
                        : cn("text-white", tier.button),
                    )}
                  />
                }
              >
                {t("practice.streakLit.continue")}
              </DialogClose>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function WeekRow({ week, tier, milestone }: { week: CalendarDay[]; tier: FlameTier; milestone: boolean }) {
  const { t, locale } = useLocale();
  // "T6" / "Fri"
  const weekday = new Intl.DateTimeFormat(locale === "en" ? "en-US" : "vi-VN", {
    weekday: locale === "en" ? "short" : "narrow",
    timeZone: "UTC",
  });

  return (
    <ol className="grid grid-cols-7 gap-1">
      {week.map(({ day, status }, index) => {
        const today = index === week.length - 1;
        return (
          <li key={day} className="flex flex-col items-center gap-1.5">
            <span className="sr-only">{streakDayLabel(t, locale, { day, status }, today)}</span>
            <span aria-hidden className={cn("text-xs font-bold", milestone ? "text-white" : today ? "text-foreground" : "text-muted-foreground")}>
              {weekday.format(new Date(`${day}T00:00:00Z`))}
            </span>
            <span aria-hidden className={cn("relative size-8 rounded-full", milestone ? "bg-white/25" : "bg-muted")}>
              {(status === "lit" || status === "frozen") && (
                <span
                  className={cn(
                    "absolute inset-0 flex items-center justify-center rounded-full",
                    status === "frozen" ? "bg-sky-200 text-sky-800" : milestone ? "text-slate-900" : "text-white",
                    styles.pop,
                  )}
                  // Hôm nay hiện sau cùng, cách một nhịp.
                  style={{ ...delay(today ? 2.65 : 2.05 + index * 0.06), background: status === "lit" ? (milestone ? tier.inner : tier.accent) : undefined }}
                >
                  {status === "frozen" ? <Snowflake className="size-4" /> : <Check className="size-5" strokeWidth={4} />}
                </span>
              )}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
