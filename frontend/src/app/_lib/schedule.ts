import type { Course, CourseScheduleSlot } from "@/lib/api";

export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

export function plural(n: number, one: string, many?: string): string {
  return `${n} ${n === 1 ? one : (many ?? `${one}s`)}`;
}

function legacyDays(daysJson?: string | null): string[] {
  if (!daysJson) return [];
  try {
    const parsed = JSON.parse(daysJson);
    return Array.isArray(parsed) ? parsed : String(parsed).split(",").map((d) => d.trim());
  } catch {
    return daysJson.split(",").map((d) => d.trim()).filter(Boolean);
  }
}

/** Days a course meets, from the per-day schedule when present, else the legacy day list. */
export function courseDays(course: Pick<Course, "schedules" | "schedule_days">): string[] {
  if (course.schedules && course.schedules.length > 0) return course.schedules.map((s) => s.day);
  return legacyDays(course.schedule_days);
}

/** Number of class sessions on each weekday across the given courses. */
export function weekdayCounts(courses: Pick<Course, "schedules" | "schedule_days">[]): { day: string; count: number }[] {
  const counts: Record<string, number> = Object.fromEntries(WEEKDAYS.map((d) => [d, 0]));
  courses.forEach((c) => courseDays(c).forEach((d) => { if (counts[d] !== undefined) counts[d]++; }));
  return WEEKDAYS.map((day) => ({ day, count: counts[day] }));
}

function formatRange(range: string): string {
  return range.replace("-", "–");
}

/** "Mon, Wed 09:00–10:30 · R-102", or per-day times when they differ. */
export function scheduleSummary(course: Pick<Course, "schedules" | "schedule_days" | "schedule_time" | "room_number">): string {
  const slots: CourseScheduleSlot[] = course.schedules ?? [];
  if (slots.length > 0) {
    const byTime = new Map<string, string[]>();
    slots.forEach((s) => {
      const key = `${s.schedule_time}|${s.room_number ?? ""}`;
      byTime.set(key, [...(byTime.get(key) ?? []), s.day]);
    });
    return [...byTime.entries()]
      .map(([key, days]) => {
        const [time, room] = key.split("|");
        return `${days.join(", ")} ${formatRange(time)}${room ? ` · ${room}` : ""}`;
      })
      .join("  |  ");
  }
  const days = legacyDays(course.schedule_days).join(", ");
  const parts = [days, course.schedule_time ? formatRange(course.schedule_time) : "", course.room_number ?? ""].filter(Boolean);
  return parts.length ? parts.join(" · ") : "No timetable set";
}

export function todayAbbrev(): string {
  return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][new Date().getDay()];
}
