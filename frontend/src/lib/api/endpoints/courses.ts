import axiosInstance from "@/lib/axios";
import { wrapAxiosError } from "@/lib/api/client";
import { vnWeekRange } from "@/lib/helpers/datetime";
import type { ProblemSignature } from "@/lib/types/problem";
import type {
  ClassApiRecord,
  CourseApiRecord,
  CourseDetail,
  CourseLanguage,
  CourseListParams,
  CourseListResponse,
  CourseSession,
  CourseStudent,
  CourseTermsResponse,
  LessonMutationRequest,
  ProblemDetailData,
  ProblemUpdateRequest,
  SessionDetailData,
  StudentSearchResult,
} from "@/lib/types/course";

export interface CourseCreateRequest {
  course_id: string;
  course_name: string;
  avt_link: string;
  term: string;
  start_date: string;
  end_date: string;
}

export interface CourseUpdateRequest {
  course_name?: string;
  term?: string;
  avt_link?: string;
  start_date?: string;
  end_date?: string;
  /** Trọng số (%) điểm kiểm tra trong điểm tổng (0-100). */
  exam_weight_percent?: number;
}

export interface ProblemCreateRequest {
  title: string;
  report?: string | null;
  signature: ProblemSignature;
  tags?: string[];
  description: string;
  constraints: string;
  level: "easy" | "medium" | "hard";
  time_limit_seconds: number;
  start_datetime: string;
  end_datetime: string;
  hint?: string | null;
  complexity?: string | null;

  testcases: Array<{
    input: unknown[];
    expected_output: unknown;
    is_sample: boolean;
  }>;
}

/**
 * Tạo bài mới gắn thẳng vào buổi học (không tạo bản trong ngân hàng chung —
 * ngân hàng chỉ Admin được thêm). Lịch bài do backend lấy theo buổi học.
 */
export async function createLessonProblem(
  courseId: string,
  lessonId: string | number,
  data: ProblemCreateRequest,
): Promise<ProblemDetailData> {
  try {
    const response = await axiosInstance.post<ProblemDetailData>(
      `/courses/${courseId}/lessons/${lessonId}/problems/new`,
      data,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function downloadCourseGrades(courseId: string): Promise<void> {
  try {
    const response = await axiosInstance.get(`/courses/${encodeURIComponent(courseId)}/grades/export`, {
      responseType: "blob",
    });
    const url = URL.createObjectURL(response.data as Blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `bang-diem-${courseId}.xlsx`;
    anchor.click();
    URL.revokeObjectURL(url);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function attachProblemsToLesson(
  courseId: string,
  lessonId: string | number,
  problemIds: number[],
): Promise<void> {
  try {
    await axiosInstance.post(
      `/courses/${courseId}/lessons/${lessonId}/problems`,
      { problem_ids: problemIds },
    );
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function createCourse(
  data: CourseCreateRequest,
): Promise<CourseApiRecord> {
  try {
    const response = await axiosInstance.post<CourseApiRecord>(
      "/courses",
      data,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function updateCourse(
  courseId: string,
  data: CourseUpdateRequest,
): Promise<CourseApiRecord> {
  try {
    const response = await axiosInstance.patch<CourseApiRecord>(
      `/courses/${courseId}`,
      data,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

function languageFromCover(
  cover: string | null,
  ...fallbacks: string[]
): CourseLanguage {
  const value = [cover ?? "", ...fallbacks].join(" ").toLowerCase();
  if (value.includes("python")) return "python";
  if (
    value.includes("javascript") ||
    value.includes("background-js") ||
    value === "js"
  )
    return "javascript";
  if (value.includes("cpp") || value.includes("c++")) return "cpp";
  if (/(^|[^a-z])c([^a-z]|$)/.test(value) || value.includes("background-c"))
    return "c";
  return "java";
}

function statusFromDates(start: string, end: string): CourseDetail["status"] {
  const now = Date.now();
  if (now < new Date(start).getTime()) return "upcoming";
  if (now > new Date(end).getTime()) return "closed";
  return "ongoing";
}

function parseTerm(term: string): { semester: number; academicYear: string } {
  const normalized = term.trim();
  const semesterMatch = normalized.match(/(?:HK|HỌC KỲ|SEMESTER)\s*([1-3])/i);
  const yearMatch = normalized.match(/(\d{4}\s*[-/]\s*\d{4})/);
  return {
    semester: Number(semesterMatch?.[1] ?? 1),
    academicYear: yearMatch?.[1].replace(/\s+/g, "") ?? normalized,
  };
}

function isDueThisWeek(deadline: string, now = new Date()): boolean {
  const date = new Date(deadline);
  if (Number.isNaN(date.getTime())) return false;
  // F2: Tính khoảng tuần theo lịch VN để tránh lệch khi browser ở múi giờ khác.
  const [startOfWeek, endOfWeek] = vnWeekRange(now);
  return date >= startOfWeek && date < endOfWeek;
}

function toSummary(record: CourseApiRecord) {
  const { semester, academicYear } = parseTerm(record.term);
  return {
    id: record.course_id,
    code: record.course_id,
    name: record.course_name,
    language: languageFromCover(
      record.avt_link,
      record.course_id,
      record.course_name,
    ),
    status: statusFromDates(record.start_date, record.end_date),
    teacher_name: record.teacher_name ?? "",
    semester,
    academic_year: academicYear,
    group: 1,
    sessions: record.sessions ?? [],
    start_date: record.start_date,
  };
}

// SỬA: Giữ số liệu AC do backend tính; chỉ dùng giá trị 0 cho dữ liệu API cũ.
// `student_id` là UUID (khoá/gọi API), `student_code` là MSSV (hiển thị cho người dùng).
function toStudent(record: {
  enrollment_id: number;
  student_id: string;
  student_code?: string | null;
  full_name: string;
  email: string;
  class_id?: string | null;
  is_active?: boolean | null;
  submitted_lessons?: number;
  accepted_problems?: number;
  total_lessons?: number;
  progress_percent?: number;
}): CourseStudent {
  return {
    ...record,
    student_code: record.student_code ?? null,
    submitted_lessons:
      record.submitted_lessons ?? record.accepted_problems ?? 0,
    accepted_problems:
      record.accepted_problems ?? record.submitted_lessons ?? 0,
    total_lessons: record.total_lessons ?? 0,
    progress_percent: record.progress_percent ?? 0,
    submission_history: [],
  };
}

export async function getCourses(
  params: CourseListParams = {},
): Promise<CourseListResponse> {
  try {
    const response = await axiosInstance.get<CourseApiRecord[]>("/courses");
    const allItems = response.data.map(toSummary);
    let items = allItems;
    if (params.search) {
      const query = params.search.toLowerCase();
      items = items.filter((course) =>
        `${course.code} ${course.name}`.toLowerCase().includes(query),
      );
    }
    if (params.semester)
      items = items.filter((course) => course.semester === params.semester);
    if (params.academic_year)
      items = items.filter(
        (course) => course.academic_year === params.academic_year,
      );

    const statsItems = allItems.filter((course) => {
      if (params.semester && course.semester !== params.semester) return false;
      if (params.academic_year && course.academic_year !== params.academic_year)
        return false;
      return true;
    });
    const dueThisWeek = statsItems.reduce(
      (total, course) =>
        total +
        (course.sessions ?? []).filter((session) =>
          isDueThisWeek(session.deadline),
        ).length,
      0,
    );
    return {
      items,
      stats: {
        course_count: statsItems.length,
        active_course_count: statsItems.filter(
          (course) => course.status === "ongoing",
        ).length,
        upcoming_courses: statsItems.filter(
          (course) => course.status === "upcoming",
        ).length,
        due_this_week: dueThisWeek,
      },
    };
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function getCourseTerms(): Promise<CourseTermsResponse> {
  try {
    const response =
      await axiosInstance.get<CourseTermsResponse>("/courses/terms");
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function getCourseEnrollments(
  courseId: string,
): Promise<CourseStudent[]> {
  try {
    const response = await axiosInstance.get<Array<{ 
      enrollment_id: number; 
      student_id: string; 
      student_code?: string | null; 
      full_name: string; 
      email: string; 
      class_id?: string | null; 
      is_active?: boolean | null;
      submitted_lessons?: number;
      accepted_problems?: number;
      total_lessons?: number; 
      progress_percent?: number 
    }>>(`/courses/${courseId}/enrollments`);
    const students = response.data.map(toStudent);
    const course = await getCourseById(courseId);
    const totalProblems = course.sessions.reduce(
      (total, session) => total + session.problems.length,
      0,
    );
    if (!totalProblems) return students;
    const gradeByStudent = new Map(
      (course.grades ?? []).map((row) => [row.student_id, row]),
    );
    return students.map((student) => {
      const grade = gradeByStudent.get(student.student_id);
      const submitted = grade
        ? Object.values(grade.session_scores ?? {})
            .flat()
            .filter(
              (score) =>
                score !== null &&
                (typeof score === "object" ? score.submitted : true),
            ).length
        : 0;
      const progressPercent = Math.round((submitted / totalProblems) * 100);
      return {
        ...student,
        submitted_lessons: submitted,
        accepted_problems: submitted,
        total_lessons: totalProblems,
        progress_percent: progressPercent,
      };
    });
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

/** Requires backend GET /students?email=...&class_id=.... */
export async function searchStudents(params: {
  email?: string;
  classId?: string;
}): Promise<StudentSearchResult[]> {
  try {
    const response = await axiosInstance.get<StudentSearchResult[]>(
      "/students",
      {
        params: {
          email: params.email || undefined,
          class_id: params.classId || undefined,
        },
      },
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

/** Requires backend GET /classes. */
export async function getClasses(): Promise<ClassApiRecord[]> {
  try {
    const response = await axiosInstance.get<ClassApiRecord[]>("/classes");
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

/** Requires backend GET /classes/{classId}/students. */
export async function getClassStudents(
  classId: string,
): Promise<StudentSearchResult[]> {
  try {
    const response = await axiosInstance.get<StudentSearchResult[]>(
      `/classes/${classId}/students`,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

/**
 * Thêm một sinh viên vào lớp học.
 *
 * Truyền `studentCode` (MSSV) khi biết MSSV — backend tra theo `student_code`.
 * `studentId` là UUID `user_id`, dùng khi chỉ có khoá nội bộ (ví dụ import Excel).
 */
export async function addStudentToCourse(
  courseId: string,
  studentId: string | null,
  studentCode: string | null = null,
): Promise<void> {
  try {
    const payload = studentCode
      ? { student_code: studentCode }
      : { student_id: studentId ?? "" };
    await axiosInstance.post(`/courses/${courseId}/enrollments`, payload);

  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function addClassToCourse(
  courseId: string,
  classId: string,
): Promise<{ added_count: number; skipped_count: number }> {
  try {
    const response = await axiosInstance.post<{
      added_count: number;
      skipped_count: number;
    }>(`/courses/${courseId}/enrollments/class`, { class_id: classId });
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function deleteStudentFromCourse(
  courseId: string,
  studentId: string,
): Promise<void> {
  try {
    await axiosInstance.delete(`/courses/${courseId}/enrollments/${studentId}`);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function getSessionDetail(
  courseId: string,
  lessonId: string | number,
): Promise<SessionDetailData> {
  try {
    const response = await axiosInstance.get<SessionDetailData>(
      `/courses/${courseId}/lessons/${lessonId}`,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function getProblemDetail(
  courseId: string,
  lessonId: string | number,
  problemId: string | number,
): Promise<ProblemDetailData> {
  try {
    const response = await axiosInstance.get<ProblemDetailData>(
      `/courses/${courseId}/lessons/${lessonId}/problems/${problemId}`,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

// SỬA: Gọi API cập nhật đúng bài tập đang được chọn trong trang Soạn bài tập.
export async function updateProblem(
  courseId: string,
  lessonId: string | number,
  problemId: string | number,
  data: ProblemUpdateRequest,
): Promise<ProblemDetailData> {
  try {
    const response = await axiosInstance.patch<ProblemDetailData>(
      `/courses/${courseId}/lessons/${lessonId}/problems/${problemId}`,
      data,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function deleteProblem(
  courseId: string,
  lessonId: string | number,
  problemId: string | number,
): Promise<void> {
  try {
    await axiosInstance.delete(
      `/courses/${courseId}/lessons/${lessonId}/problems/${problemId}`,
    );
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function getCourseById(
  courseId: number | string,
): Promise<CourseDetail> {
  try {
    const response = await axiosInstance.get<CourseApiRecord>(
      `/courses/${courseId}`,
    );
    return toCourseDetail(response.data);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function createLesson(
  courseId: string,
  data: LessonMutationRequest,
): Promise<CourseDetail> {
  try {
    const response = await axiosInstance.post<CourseApiRecord>(
      `/courses/${courseId}/lessons`,
      data,
    );
    return toCourseDetail(response.data);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export async function updateLesson(
  courseId: string,
  lessonId: number,
  data: LessonMutationRequest,
): Promise<CourseDetail> {
  try {
    const response = await axiosInstance.patch<CourseApiRecord>(
      `/courses/${courseId}/lessons/${lessonId}`,
      data,
    );
    return toCourseDetail(response.data);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

export function isCourseSessionDataAvailable(
  sessions: CourseSession[],
): boolean {
  return sessions.length > 0;
}

/** Tạo bài tập mới thủ công trong một buổi học */
export async function createProblem(
  courseId: string,
  lessonId: string | number,
  data: ProblemUpdateRequest,
): Promise<ProblemDetailData> {
  try {
    const response = await axiosInstance.post<ProblemDetailData>(
      `/courses/${courseId}/lessons/${lessonId}/problems`,
      data,
    );
    return response.data;
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

function toCourseDetail(data: CourseApiRecord): CourseDetail {
  return {
    ...toSummary(data),
    room: "",
    end_date: data.end_date,
    student_count: data.total_number_student,
    updated_at: data.updated_at ?? null,
    sessions: data.sessions ?? [],
    grades: data.grades ?? [],
  };
}

/** 204. 409 nếu buổi còn bài tập. */
export async function deleteLesson(
  courseId: string,
  lessonId: string | number,
): Promise<void> {
  try {
    await axiosInstance.delete(`/courses/${courseId}/lessons/${lessonId}`);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

/** 201, trả Course đích. 403/404/422 theo tài liệu. */
export async function duplicateLesson(
  courseId: string,
  lessonId: string | number,
  body: {
    new_start_date: string;
    new_end_date: string;
    target_course_id?: string | null;
  },
): Promise<CourseDetail> {
  try {
    const response = await axiosInstance.post<CourseApiRecord>(
      `/courses/${courseId}/lessons/${lessonId}/duplicate`,
      body,
    );
    return toCourseDetail(response.data);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

/** Dùng cho tab Buổi học (kéo thả). `order` phải chứa đủ mọi lesson_id, không trùng. */
export async function reorderLessons(
  courseId: string,
  order: number[],
): Promise<CourseDetail> {
  try {
    const response = await axiosInstance.patch<CourseApiRecord>(
      `/courses/${courseId}/lessons/reorder`,
      { order },
    );
    return toCourseDetail(response.data);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}

/**
 * Xoá lớp học phần (Admin hoặc giáo viên chủ lớp).
 *
 * Backend xoá kèm buổi học, bài tập trong lớp, testcase và ghi danh; trả 409
 * nếu lớp đã có bài nộp của sinh viên.
 */
export async function deleteCourse(courseId: string): Promise<void> {
  try {
    await axiosInstance.delete(`/courses/${courseId}`);
  } catch (error) {
    throw wrapAxiosError(error);
  }
}
