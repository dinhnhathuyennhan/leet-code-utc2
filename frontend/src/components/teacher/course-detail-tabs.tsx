"use client";

import type { ReactNode } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useLocale } from "@/lib/i18n";

export type CourseTab = "sessions" | "exams" | "students" | "grades";
const TRIGGER = "rounded-none border-b-2 border-transparent bg-transparent px-5 py-3 text-base shadow-none data-[state=active]:border-indigo-600 data-[state=active]:bg-transparent data-[state=active]:font-semibold data-[state=active]:text-indigo-700 data-[state=active]:shadow-none";

interface CourseDetailTabsProps {
  value: CourseTab;
  onValueChange: (value: CourseTab) => void;
  sessions: ReactNode;
  /** Tab "Bài kiểm tra"; bỏ trống thì không hiện tab. */
  exams?: ReactNode;
  students: ReactNode;
  grades: ReactNode;
}

export function CourseDetailTabs({ value, onValueChange, sessions, exams, students, grades }: CourseDetailTabsProps) {
  const { t } = useLocale();
  return <Tabs value={value} onValueChange={(next) => onValueChange(next as CourseTab)} className="min-w-0 rounded-2xl bg-card p-2 shadow-sm sm:p-4"><div className="overflow-x-auto border-b"><TabsList className="h-auto min-w-max gap-1 rounded-none bg-transparent p-0"><TabsTrigger value="sessions" className={TRIGGER}>{t("teacher.tabs.sessions")}</TabsTrigger>{exams !== undefined && <TabsTrigger value="exams" className={TRIGGER}>{t("exam.tab")}</TabsTrigger>}<TabsTrigger value="students" className={TRIGGER}>{t("layout.student")}</TabsTrigger><TabsTrigger value="grades" className={TRIGGER}>{t("teacher.tabs.grades")}</TabsTrigger></TabsList></div><TabsContent value="sessions" className="mt-5 min-w-0">{sessions}</TabsContent>{exams !== undefined && <TabsContent value="exams" className="mt-5 min-w-0">{exams}</TabsContent>}<TabsContent value="students" className="mt-5 min-w-0">{students}</TabsContent><TabsContent value="grades" className="mt-5 min-w-0">{grades}</TabsContent></Tabs>;
}
