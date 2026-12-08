import type { CourseStatus, SessionStatus } from "@/lib/types/course";
import { translate, type TranslationKey } from "@/lib/i18n";

export type BadgeTone = "indigo" | "amber" | "green" | "blue" | "slate";

export const COURSE_STATUS: Record<CourseStatus, { label: string; labelKey: TranslationKey; tone: BadgeTone }> = {
  ongoing: { get label() { return translate(this.labelKey); }, labelKey: "status.ongoing", tone: "indigo" },
  upcoming: { get label() { return translate(this.labelKey); }, labelKey: "status.upcoming", tone: "amber" },
  closed: { get label() { return translate(this.labelKey); }, labelKey: "status.closed", tone: "slate" },
};

export const SESSION_STATUS: Record<SessionStatus, { label: string; labelKey: TranslationKey; tone: BadgeTone }> = {
  upcoming: { get label() { return translate(this.labelKey); }, labelKey: "status.sessionUpcoming", tone: "amber" },
  open: { get label() { return translate(this.labelKey); }, labelKey: "status.sessionOpen", tone: "green" },
  closed: { get label() { return translate(this.labelKey); }, labelKey: "status.sessionClosed", tone: "blue" },
};
