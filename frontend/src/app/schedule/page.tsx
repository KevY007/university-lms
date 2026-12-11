"use client";

import Link from "next/link";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import CardBox from "../_components/CardBox";
import { useEffect, useState } from "react";
import { 
  fetchUser, 
  fetchMyCourses, 
  fetchCourses, 
  Course, 
  User, 
  ApiError 
} from "@/lib/api";
import EmptyState from "../_components/EmptyState";
import { SkeletonRows } from "../_components/Skeleton";
import { todayAbbrev } from "../_lib/schedule";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

const DAY_NORMALIZE: Record<string, string> = {
  Monday: "Mon", Tuesday: "Tue", Wednesday: "Wed",
  Thursday: "Thu", Friday: "Fri", Saturday: "Sat", Sunday: "Sun",
};
const normalizeDay = (d: string) => DAY_NORMALIZE[d] ?? d;

interface ScheduledEvent {
  course: Course;
  day: string;
  startMinutes: number;
  endMinutes: number;
  startTimeStr: string;
  endTimeStr: string;
  room: string | null;   // this day's room (per-day)
  // For overlap handling
  col?: number;
  colSpan?: number;
}

export default function SchedulePage() {
  const [events, setEvents] = useState<ScheduledEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [hours, setHours] = useState<number[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        setLoading(true);
        const userData = await fetchUser();
        setUser(userData);

        let myCourses: Course[] = [];
        if (userData.role === "Student") {
          const registered = await fetchMyCourses(1, 100);
          myCourses = registered.map(r => r.course).filter((c): c is Course => !!c && c.is_active);
        } else if (userData.role === "Faculty") {
          const allCourses = await fetchCourses(1, 100);
          myCourses = allCourses.items.filter(c => c.instructor_id === userData.id && c.is_active);
        } else {
          const allCourses = await fetchCourses(1, 100);
          myCourses = allCourses.items.filter(c => c.is_active);
        }

        const parsedEvents: ScheduledEvent[] = [];
        myCourses.forEach(course => {
          // Per-day slots (source of truth); fall back to legacy days × single time.
          const slots = (course.schedules && course.schedules.length > 0)
            ? course.schedules
            : (course.schedule_days && course.schedule_time
                ? (() => {
                    try {
                      const d = JSON.parse(course.schedule_days as string);
                      return (Array.isArray(d) ? d : []).map((day: string) => ({
                        day,
                        schedule_time: course.schedule_time as string,
                        room_number: course.room_number,
                      }));
                    } catch { return []; }
                  })()
                : []);

          slots.forEach((slot) => {
            const day = normalizeDay(slot.day);
            if (!DAYS.includes(day)) return;
            const timeMatch = (slot.schedule_time || "").match(/(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})/);
            if (!timeMatch) return;
            const [, startStr, endStr] = timeMatch;
            parsedEvents.push({
              course,
              day,
              startMinutes: timeToMinutes(startStr),
              endMinutes: timeToMinutes(endStr),
              startTimeStr: startStr,
              endTimeStr: endStr,
              room: slot.room_number ?? null,
            });
          });
        });

        setEvents(parsedEvents);

        // Dynamic hour range: 8 AM to max(endMinutes) + 1 hour padding, min 5 PM
        const maxMinutes = parsedEvents.length > 0 
          ? Math.max(...parsedEvents.map(e => e.endMinutes)) 
          : 540; // Default padding if empty
        const lastHour = Math.max(17, Math.ceil(maxMinutes / 60) + 1);
        const dynamicHours = Array.from({ length: (lastHour - 8) + 1 }, (_, i) => i + 8);
        setHours(dynamicHours);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load schedule");
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, []);

  const timeToMinutes = (timeStr: string) => {
    const [h, m] = timeStr.split(":").map(Number);
    return h * 60 + m;
  };

  const getEventStyle = (event: ScheduledEvent) => {
    const startOffset = event.startMinutes - 8 * 60; // Minutes from 8:00 AM
    const duration = event.endMinutes - event.startMinutes;
    
    // Each hour is 80px high in our grid
    const top = (startOffset / 60) * 80;
    const height = (duration / 60) * 80;

    // Overlap handling
    const col = event.col || 0;
    const colSpan = event.colSpan || 1;
    const width = 100 / colSpan;
    const left = col * width;

    return {
      top: `${top}px`,
      height: `${height}px`,
      width: `${width}%`,
      left: `${left}%`,
    };
  };

  const processEvents = (rawEvents: ScheduledEvent[]) => {
    const eventsByDay: { [day: string]: ScheduledEvent[] } = {};
    DAYS.forEach(day => {
      eventsByDay[day] = rawEvents.filter(e => e.day === day).sort((a, b) => a.startMinutes - b.startMinutes);
      
      const dayEvents = eventsByDay[day];
      if (dayEvents.length === 0) return;

      // Group into "Conflict Blocks" (overlapping sets)
      const blocks: ScheduledEvent[][] = [];
      let currentBlock: ScheduledEvent[] = [];
      let blockEnd = 0;

      dayEvents.forEach(event => {
        if (event.startMinutes >= blockEnd) {
          if (currentBlock.length > 0) blocks.push(currentBlock);
          currentBlock = [event];
          blockEnd = event.endMinutes;
        } else {
          currentBlock.push(event);
          blockEnd = Math.max(blockEnd, event.endMinutes);
        }
      });
      if (currentBlock.length > 0) blocks.push(currentBlock);

      // For each block, assign columns
      blocks.forEach(block => {
        const columns: number[] = []; // Stores the endMinutes of the last event in each column
        
        block.forEach(event => {
          let placed = false;
          for (let i = 0; i < columns.length; i++) {
            if (event.startMinutes >= columns[i]) {
              event.col = i;
              columns[i] = event.endMinutes;
              placed = true;
              break;
            }
          }
          if (!placed) {
            event.col = columns.length;
            columns.push(event.endMinutes);
          }
        });

        // Set colSpan for all events in the block to the total columns used
        block.forEach(event => {
          event.colSpan = columns.length;
        });
      });
    });
    
    return rawEvents;
  };

  if (loading) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Timetable" main />
        <CardBox>
          <SkeletonRows rows={6} />
        </CardBox>
      </SectionMain>
    );
  }

  const today = todayAbbrev();
  const hourLabel = (hour: number) => (hour === 12 ? "12 PM" : hour > 12 ? `${hour - 12} PM` : `${hour} AM`);
  const roleNote =
    user?.role === "Student" ? "Your classes this semester." : user?.role === "Faculty" ? "Classes you teach this semester." : "All active classes this semester.";

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Timetable" description={roleNote} main />

      {error && (
        <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {events.length === 0 && !error ? (
        <EmptyState title="Nothing is timetabled yet">
          Classes appear here once a course has days, times and a room.
        </EmptyState>
      ) : (
        <>
          {/* Week grid (large screens) */}
          <CardBox className="hidden overflow-x-auto lg:flex">
            <div className="relative min-w-[800px]">
              <div className="grid grid-cols-[80px_repeat(6,1fr)] border-b border-gray-200">
                <div className="p-3" />
                {DAYS.map((day) => (
                  <div
                    key={day}
                    className={`p-3 text-center text-sm font-semibold uppercase tracking-wide ${day === today ? "text-blue-700" : "text-gray-700"}`}
                  >
                    {day}
                    {day === today && <span className="sr-only"> (today)</span>}
                    {day === today && <span aria-hidden="true" className="mx-auto mt-1 block h-0.5 w-8 bg-blue-600" />}
                  </div>
                ))}
              </div>

              <div className="relative">
                {hours.map((hour) => (
                  <div key={hour} className="grid h-[80px] grid-cols-[80px_repeat(6,1fr)] items-start border-b border-gray-200 last:border-0">
                    <div className="h-full border-r border-gray-200 pr-3 pt-1 text-right text-xs font-medium text-gray-700">
                      {hourLabel(hour)}
                    </div>
                    {DAYS.map((day) => (
                      <div
                        key={`${day}-${hour}`}
                        className={`relative h-full border-r border-gray-200 last:border-0 ${day === today ? "bg-gray-50" : ""}`}
                      />
                    ))}
                  </div>
                ))}

                <div className="pointer-events-none absolute inset-0 grid grid-cols-[80px_repeat(6,1fr)]">
                  <div className="col-start-1" />
                  {DAYS.map((day) => (
                    <div key={`event-col-${day}`} className="relative h-full">
                      {processEvents(events.filter((e) => e.day === day)).map((event, eventIdx) => (
                        <Link
                          key={`${event.course.id}-${eventIdx}`}
                          href={`/courses/${event.course.id}`}
                          className="pointer-events-auto absolute overflow-hidden rounded-md border border-blue-200 bg-blue-50 p-1.5 transition-colors hover:border-blue-400 hover:bg-blue-100"
                          style={getEventStyle(event)}
                          title={`${event.course.name}, ${event.startTimeStr}–${event.endTimeStr}${event.room ? `, ${event.room}` : ""}`}
                        >
                          <span className="block text-xs font-semibold text-blue-800">
                            {event.startTimeStr}&ndash;{event.endTimeStr}
                          </span>
                          <span className="mt-0.5 block text-[13px] font-medium leading-tight text-ink [overflow-wrap:anywhere]">{event.course.name}</span>
                          {event.room && <span className="mt-0.5 block truncate text-xs text-gray-700">{event.room}</span>}
                        </Link>
                      ))}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </CardBox>

          {/* Day-by-day agenda (small screens) */}
          <div className="space-y-6 lg:hidden">
            {DAYS.map((day) => {
              const dayEvents = events.filter((e) => e.day === day).sort((a, b) => a.startMinutes - b.startMinutes);
              if (dayEvents.length === 0) return null;
              return (
                <section key={`agenda-${day}`} aria-label={day}>
                  <h2 className={`mb-1 border-b border-gray-300 pb-1 text-base font-semibold ${day === today ? "text-blue-700" : "text-gray-800"}`}>
                    {day}
                    {day === today && <span className="ml-2 text-sm font-normal">today</span>}
                  </h2>
                  <ul className="divide-y divide-gray-200">
                    {dayEvents.map((e, idx) => (
                      <li key={idx}>
                        <Link href={`/courses/${e.course.id}`} className="grid min-h-11 grid-cols-[6.5rem_1fr] gap-3 py-3">
                          <span className="text-sm font-semibold text-blue-800">
                            {e.startTimeStr}&ndash;{e.endTimeStr}
                          </span>
                          <span>
                            <span className="block font-medium text-ink">{e.course.name}</span>
                            <span className="block text-sm text-gray-700">
                              {[e.room, e.course.instructor?.last_name && `${e.course.instructor.first_name ?? ""} ${e.course.instructor.last_name}`.trim()]
                                .filter(Boolean)
                                .join(" \u00b7 ")}
                            </span>
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              );
            })}
          </div>
        </>
      )}
    </SectionMain>
  );
}
