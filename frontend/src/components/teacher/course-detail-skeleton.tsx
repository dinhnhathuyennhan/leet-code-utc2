import { Skeleton } from "@/components/ui/skeleton";
import { useLocale } from "@/lib/i18n";

export function CourseDetailSkeleton() {
  const { t } = useLocale();
  return (
    <div className="space-y-6" aria-busy aria-label={t("teacher.courseDetailSkeleton.loading")}>
      <Skeleton className="h-48 w-full rounded-2xl" />
      <Skeleton className="h-14 w-full rounded-xl" />
      <Skeleton className="h-28 w-full rounded-xl" />
      <Skeleton className="h-72 w-full rounded-xl" />
      <Skeleton className="h-28 w-full rounded-xl" />
    </div>
  );
}
