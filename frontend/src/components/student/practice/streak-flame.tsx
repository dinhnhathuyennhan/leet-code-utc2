import type { CSSProperties } from "react";
import { Flame } from "lucide-react";

import styles from "@/components/student/practice/streak-effects.module.css";
import { cn } from "@/lib/utils";

/** Ngọn lửa đang cháy, chỉ để trang trí. Đứng yên khi máy bật giảm chuyển động. */
export function BurningFlame({
  className, outerClassName, innerClassName,
}: { className?: string; outerClassName: string; innerClassName: string }) {
  return (
    <span aria-hidden className={cn("relative inline-block shrink-0", className)}>
      <Flame className={cn("size-full fill-current", styles.outer, outerClassName)} />
      <Flame className={cn("fill-current", styles.inner, innerClassName)} />
    </span>
  );
}

const SPARK_COLORS = ["#f97316", "#fbbf24", "#ef4444", "#fde047"];
/** Trên nền đỏ của cột mốc thì cam và đỏ bị chìm. */
const LIGHT_SPARK_COLORS = ["#fde047", "#ffffff", "#fcd34d", "#fef3c7"];

/**
 * Tia lửa bắn ra một lần, toả đều thành vòng. Vị trí tính sẵn thay vì ngẫu nhiên để không đổi
 * giữa các lần render. `spread`: rải điểm bắn khắp chiều ngang khung thay vì từ một chỗ.
 */
export function Sparks({ count, spread = false, light = false }: { count: number; spread?: boolean; light?: boolean }) {
  const colors = light ? LIGHT_SPARK_COLORS : SPARK_COLORS;
  return (
    <span aria-hidden data-testid="streak-sparks" className={cn("pointer-events-none absolute inset-0", styles.sparks)}>
      {Array.from({ length: count }, (_, index) => {
        const angle = (index / count) * 2 * Math.PI * (spread ? 5 : 1);
        const distance = 44 + (index % 3) * 16;
        const style = {
          "--x": `${Math.round(Math.cos(angle) * distance)}px`,
          "--y": `${Math.round(Math.sin(angle) * distance)}px`,
          // Bội của tỉ lệ vàng: rải đều mà nhìn không thành hàng.
          "--left": spread ? `${Math.round(((index * 0.618) % 1) * 100)}%` : "50%",
          "--top": spread ? `${Math.round(((index * 0.382 * 0.618) % 1) * 100)}%` : "50%",
          "--size": `${7 + (index % 3) * 3}px`,
          "--delay": `${0.25 + (spread ? (index % 6) * 0.2 : 0)}s`,
          "--color": colors[index % colors.length],
        } as CSSProperties;
        return <span key={index} className={styles.spark} style={style} />;
      })}
    </span>
  );
}
