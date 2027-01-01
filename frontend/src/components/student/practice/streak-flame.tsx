import type { CSSProperties } from "react";

import styles from "@/components/student/practice/streak-effects.module.css";
import { cn } from "@/lib/utils";

const OUTER = "M52 6C56 2 62 4 65 9C72 22 76 34 80 46L86 39C90 34 96 35 99 41C107 56 112 72 112 90C112 124 89 148 60 148C31 148 8 124 8 92C8 60 34 44 48 14C49 11 50 8 52 6Z";
const INNER = "M56 73C60 69 65 71 68 76C77 89 87 99 87 114C87 131 76 141 60 141C44 141 33 131 33 115C33 98 48 87 53 77C54 75 55 74 56 73Z";

export interface FlameTier {
  /** Chuỗi từ bao nhiêu ngày thì lửa lên bậc này. */
  from: number;
  outer: string;
  inner: string;
  /** Màu số ngày và dấu tick, đủ tương phản trên cả nền sáng lẫn nền tối. */
  accent: string;
  button: string;
  /** Nền khi vừa lên bậc, và màu viền số trên nền đó. */
  celebration: string;
  outline: string;
  banner: string;
}

/** Lửa tiến hoá theo độ dài chuỗi, bậc thấp → cao. */
const TIERS: FlameTier[] = [
  {
    from: 0, outer: "#ff7a1a", inner: "#ffcb3d", accent: "#f2600c",
    button: "border-orange-900 bg-orange-700 hover:bg-orange-800",
    celebration: "from-orange-700 to-red-900", outline: "#a8320f",
    banner: "border-orange-200 bg-orange-50 text-orange-950 dark:border-orange-500/30 dark:bg-orange-500/10 dark:text-orange-100",
  },
  {
    from: 7, outer: "#2f8fff", inner: "#a8e6ff", accent: "#1d74f0",
    button: "border-blue-900 bg-blue-700 hover:bg-blue-800",
    celebration: "from-blue-800 to-indigo-950", outline: "#152a80",
    banner: "border-blue-200 bg-blue-50 text-blue-950 dark:border-blue-500/30 dark:bg-blue-500/10 dark:text-blue-100",
  },
  {
    from: 30, outer: "#a24dff", inner: "#f0c9ff", accent: "#8a3ffc",
    button: "border-purple-900 bg-purple-700 hover:bg-purple-800",
    celebration: "from-purple-800 to-violet-950", outline: "#4a1590",
    banner: "border-purple-200 bg-purple-50 text-purple-950 dark:border-purple-500/30 dark:bg-purple-500/10 dark:text-purple-100",
  },
  {
    from: 100, outer: "#12c48b", inner: "#fff2a8", accent: "#059669",
    button: "border-emerald-900 bg-emerald-700 hover:bg-emerald-800",
    celebration: "from-emerald-800 to-teal-950", outline: "#064e3b",
    banner: "border-emerald-200 bg-emerald-50 text-emerald-950 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-100",
  },
];

export const flameTier = (days: number) => TIERS.findLast((tier) => days >= tier.from) ?? TIERS[0];

/** Đúng ngày chuỗi chạm mốc thì lửa lên bậc mới. */
export const isMilestone = (days: number) => flameTier(days) !== flameTier(days - 1);

const COLD = { outer: "#c9ccd6", inner: "#e4e6ec" };

/** Ngọn lửa của khu luyện tập, chỉ để trang trí. Lửa nguội (không có `tier`) và máy giảm chuyển động thì đứng yên. */
export function StreakFlame({ tier, className }: { tier?: FlameTier; className?: string }) {
  const { outer, inner } = tier ?? COLD;
  return (
    <svg aria-hidden viewBox="0 0 120 152" className={cn("shrink-0 overflow-visible", tier && styles.burning, className)}>
      <path className={styles.outer} d={OUTER} fill={outer} />
      <path className={styles.inner} d={INNER} fill={inner} />
    </svg>
  );
}

const sparkColor = (index: number, { outer, inner, accent }: FlameTier) => [outer, inner, accent][index % 3];

/** Tia lửa bắn ra một lần, toả thành vòng quanh ngọn lửa. Vị trí tính sẵn để không đổi khi render lại. */
export function SparkBurst({ count, tier }: { count: number; tier: FlameTier }) {
  return Array.from({ length: count }, (_, index) => {
    const angle = (index / count) * 2 * Math.PI;
    const distance = 120 + (index % 3) * 34;
    const style = {
      "--x": `${Math.round(Math.cos(angle) * distance)}px`,
      "--y": `${Math.round(Math.sin(angle) * distance)}px`,
      "--size": `${12 + (index % 3) * 5}px`,
      background: sparkColor(index, tier),
    } as CSSProperties;
    return <span key={index} className={styles.spark} style={style} />;
  });
}

/** Tàn lửa bay lên liên tục từ cạnh dưới của khung cha. */
export function Embers({ count, tier }: { count: number; tier: FlameTier }) {
  return Array.from({ length: count }, (_, index) => {
    const style = {
      // Bội của tỉ lệ vàng: rải đều mà nhìn không thành hàng.
      left: `${Math.round(((index * 0.618) % 1) * 100)}%`,
      "--size": `${5 + (index % 4) * 3}px`,
      "--drift": `${((index % 5) - 2) * 18}px`,
      "--duration": `${3.2 + (index % 4) * 0.7}s`,
      "--delay": `${1 + ((index * 0.755) % 1) * 3}s`,
      background: sparkColor(index, tier),
    } as CSSProperties;
    return <span key={index} className={styles.ember} style={style} />;
  });
}
