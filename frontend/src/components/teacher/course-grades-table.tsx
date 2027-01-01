"use client";

import { useMemo, useState } from "react";
import { Download, Search } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { updateSubmission } from "@/lib/api/endpoints/dashboard";
import { downloadCourseGrades } from "@/lib/api/endpoints/courses";
import type { GradeExamColumn, GradeRow, GradeScoreValue, GradeSessionColumn } from "@/lib/types/course";
import { isOverriddenGrade, normalizeGradeScore } from "./grade-cell";
import { useLocale } from "@/lib/i18n";

const keyOf = (studentId: string, sessionId: string | number, problemId: string | number) => `${studentId}:${sessionId}:${problemId}`;
const scoreFor = (score: GradeScoreValue | undefined) => normalizeGradeScore(score) ?? 0;
// Điểm buổi và điểm tổng do backend tính (grade_service), cùng số với file xlsx. Không tự tính lại ở đây.
const formatTotal = (value: number | null | undefined) => (value === null || value === undefined ? "—" : value.toFixed(1));
const hasSubmitted = (score: GradeScoreValue | undefined) => score !== null && score !== undefined && (typeof score === "object" ? score.submitted === true : true);

/**
 * `readOnly`: chỉ xem và xuất bảng điểm, không ghi đè điểm (Admin chỉ xem lớp học phần).
 * `exams`: cột bài kiểm tra (điểm lượt cao nhất, backend tính), kèm cột tổng điểm kiểm tra.
 */
export function CourseGradesTable({ courseId, rows, sessions, exams = [], onUpdated, readOnly = false }: { courseId: string; rows: GradeRow[]; sessions: GradeSessionColumn[]; exams?: GradeExamColumn[]; onUpdated?: () => void; readOnly?: boolean }) {
  const { t } = useLocale();
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<{ key: string; value: number; feedback: string; submissionId: number | null; label: string } | null>(null);
  const [input, setInput] = useState("");
  const [feedback, setFeedback] = useState("");
  const filteredRows = useMemo(() => query.trim() ? rows.filter((row) => `${row.student_code ?? ""} ${row.full_name} ${row.class_id ?? ""}`.toLowerCase().includes(query.toLowerCase())) : rows, [rows, query]);

  function openCell(row: GradeRow, session: GradeSessionColumn, problemIndex: number) {
    const problem = session.problems[problemIndex];
    const key = keyOf(row.student_id, session.id, problem.id);
    const source = row.session_scores?.[String(session.id)]?.[problemIndex];
    const savedFeedback = source && typeof source === "object" && source.manual_score != null ? source.feedback ?? "" : "";
    setSelected({ key, value: scoreFor(source), feedback: savedFeedback, submissionId: source && typeof source === "object" ? source.submission_id ?? null : null, label: `${row.full_name} · ${problem.code}` });
    setInput(String(scoreFor(source)));
    setFeedback(savedFeedback);
  }

  async function saveOverride() {
    if (!selected) return;
    const value = Number(input);
    if (!Number.isFinite(value) || value < 0 || value > 10) { toast.error(t("teacher.courseGradesTable.scoreRange")); return; }
    try {
      if (!selected.submissionId) { toast.error(t("teacher.courseGradesTable.noSubmission")); return; }
      await updateSubmission(selected.submissionId, { manual_score: value, feedback });
      setSelected(null);
      onUpdated?.();
      toast.success(t("teacher.courseGradesTable.overrideSaved"));
    } catch (error) { toast.error(error instanceof Error ? error.message : t("teacher.courseGradesTable.overrideFailed")); }
  }

  async function exportGrades() {
    try { await downloadCourseGrades(courseId); toast.success(t("teacher.courseGradesTable.exported")); }
    catch (error) { toast.error(error instanceof Error ? error.message : t("teacher.courseGradesTable.exportFailed")); }
  }

  return <section className="space-y-4 rounded-xl bg-card p-4 shadow-sm"><div className="flex flex-wrap items-center justify-between gap-3"><div className="relative w-full max-w-xs"><Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" /><Input value={query} onChange={(event) => setQuery(event.target.value)} className="h-9 pl-9" placeholder={t("teacher.courseGradesTable.searchPlaceholder")} /></div><Button variant="outline" onClick={() => void exportGrades()}><Download className="size-4" /> {t("teacher.courseGradesTable.export")}</Button></div>{!readOnly && <p className="text-xs text-muted-foreground">{t("teacher.courseGradesTable.dblClickDesc")}</p>}<div className="overflow-x-auto rounded-lg"><table className="min-w-[1180px] w-full border-separate border-spacing-0 text-xs"><thead><tr className="bg-indigo-100"><th colSpan={4} className="px-4 py-3 text-left">{t("teacher.courseGradesTable.studentInfo")}</th>{sessions.map((session) => <th key={session.id} colSpan={session.problems.length + 1} className="border-l px-2 py-3 text-center">{t("student.classDetail.sessionNo")} {session.order}: {session.title}</th>)}{exams.length > 0 && <th colSpan={exams.length + 1} className="border-l bg-amber-100 px-2 py-3 text-center dark:bg-amber-500/20">{t("exam.tab")}</th>}<th className="bg-[#36237b] px-3 py-3 text-white">{t("teacher.courseGradesTable.totalScore")}</th></tr><tr className="bg-indigo-50"><th colSpan={4} />{sessions.flatMap((session) => [...session.problems.map((problem) => <th key={`${session.id}-${problem.id}`} className="border-l px-3 py-2">{problem.code}</th>), <th key={`${session.id}-total`} className="border-l px-3 py-2">{t("teacher.courseGradesTable.total")}</th>])}{exams.map((exam) => <th key={`exam-${exam.id}`} className="border-l bg-amber-50 px-3 py-2 dark:bg-amber-500/10">{exam.title}</th>)}{exams.length > 0 && <th className="border-l bg-amber-50 px-3 py-2 dark:bg-amber-500/10">{t("teacher.courseGradesTable.total")}</th>}<th /></tr></thead><tbody>{filteredRows.map((row, index) => <tr key={row.student_id} className={`border-t ${!sessions.some((session) => (row.session_scores?.[String(session.id)] ?? []).some(hasSubmitted)) ? "bg-red-50" : ""}`}><td className="px-3 py-3">{index + 1}</td><td className="px-3 py-3 font-semibold">{row.student_code || "—"}</td><td className="px-3 py-3">{row.full_name}</td><td className="px-3 py-3">{row.class_id ?? "—"}</td>{sessions.flatMap((session) => { const scores = row.session_scores?.[String(session.id)] ?? []; return [...session.problems.map((problem, problemIndex) => { const key = keyOf(row.student_id, session.id, problem.id); const missing = !hasSubmitted(scores[problemIndex]); const value = scoreFor(scores[problemIndex]); const overridden = isOverriddenGrade(scores[problemIndex]); return <td key={key} className={`px-3 py-3 text-center ${missing ? "bg-red-100 text-red-700" : ""}`}>{readOnly ? <span className="px-2 py-1 font-semibold">{value.toFixed(1)}{overridden ? "*" : ""}</span> : <button type="button" onDoubleClick={() => openCell(row, session, problemIndex)} title={t("teacher.courseGradesTable.dblClickHint")} className="rounded px-2 py-1 font-semibold hover:bg-indigo-100">{value.toFixed(1)}{overridden ? "*" : ""}</button>}</td>; }), <td key={`${row.student_id}-${session.id}-total`} className="bg-indigo-50 px-3 py-3 text-center font-bold">{formatTotal(row.session_totals?.[String(session.id)])}</td>]; })}{exams.map((exam) => { const value = row.exam_scores?.[String(exam.id)]; return <td key={`${row.student_id}-exam-${exam.id}`} className={`px-3 py-3 text-center font-semibold ${value === null || value === undefined ? "bg-red-100 text-red-700" : ""}`}>{(value ?? 0).toFixed(1)}</td>; })}{exams.length > 0 && <td className="bg-amber-50 px-3 py-3 text-center font-bold dark:bg-amber-500/10">{formatTotal(row.exam_total)}</td>}<td className="bg-indigo-50 px-3 py-3 text-center font-bold">{formatTotal(row.overall_score)}</td></tr>)}</tbody></table></div>{selected && <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" onClick={() => setSelected(null)}><div className="w-full max-w-sm space-y-4 rounded-xl bg-card p-5 shadow-xl" onClick={(event) => event.stopPropagation()}><div><h2 className="font-semibold">{t("teacher.courseGradesTable.override")}</h2><p className="mt-1 text-sm text-muted-foreground">{selected.label}</p></div><label className="block text-sm font-medium">{t("student.classDetail.col.score")}<Input type="number" min={0} max={10} step={0.1} value={input} onChange={(event) => setInput(event.target.value)} className="mt-1" /></label><label className="block text-sm font-medium">{t("teacher.courseGradesTable.comment")}<Textarea value={feedback} onChange={(event) => setFeedback(event.target.value)} className="mt-1" placeholder={t("teacher.courseGradesTable.commentPlaceholder")} /></label><div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setSelected(null)}>{t("action.cancel")}</Button><Button onClick={() => void saveOverride()} className="bg-[#2f226b] text-white">{t("teacher.courseGradesTable.saveScore")}</Button></div></div></div>}</section>;
}
