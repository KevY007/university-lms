"use client";

import { mdiCalendarClock, mdiChevronLeft, mdiChevronRight } from "@mdi/js";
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
import Icon from "../_components/Icon";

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

  if (loading) return <SectionMain><p>Loading schedule...</p></SectionMain>;

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiCalendarClock} title="Academic Schedule" main />

      {error && (
        <div className="mb-4 bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded">
          {error}
        </div>
      )}

      <CardBox className="overflow-x-auto">
        <div className="min-w-[800px] relative">
          {/* Header row with Days */}
          <div className="grid grid-cols-[80px_1fr_1fr_1fr_1fr_1fr_1fr] border-b dark:border-slate-700">
            <div className="p-4"></div>
            {DAYS.map(day => (
              <div key={day} className="p-4 text-center font-bold text-sm uppercase tracking-wider text-gray-500">
                {day}
              </div>
            ))}
          </div>

          {/* Time Grid */}
          <div className="relative">
            {hours.map(hour => (
              <div key={hour} className="grid grid-cols-[80px_1fr_1fr_1fr_1fr_1fr_1fr] h-[80px] border-b dark:border-slate-700 last:border-0 items-start">
                <div className="text-right pr-4 pt-1 text-xs text-gray-400 font-medium h-full border-r dark:border-slate-700">
                  {hour === 12 ? '12 PM' : hour > 12 ? `${hour - 12} PM` : `${hour} AM`}
                </div>
                {DAYS.map(day => (
                  <div key={`${day}-${hour}`} className="h-full border-r dark:border-slate-700 last:border-0 relative bg-gray-50/30 dark:bg-slate-800/20">
                    {/* Vertical lines and background shading */}
                  </div>
                ))}
              </div>
            ))}

            {/* Overlay Events */}
            <div className="absolute inset-0 grid grid-cols-[80px_1fr_1fr_1fr_1fr_1fr_1fr] pointer-events-none">
              <div className="col-start-1"></div>
              {DAYS.map((day, dayIdx) => (
                <div key={`event-col-${day}`} className="relative h-full">
                    {processEvents(events.filter(e => e.day === day)).map((event, eventIdx) => {
                      const isEven = dayIdx % 2 === 0;
                      return (
                        <div
                          key={`${event.course.id}-${eventIdx}`}
                          className={`absolute rounded-lg border p-2 shadow-sm pointer-events-auto cursor-pointer hover:shadow-md transition-all overflow-hidden ${
                            isEven 
                              ? "border-blue-200 dark:border-blue-800 bg-blue-100/90 dark:bg-blue-900/80" 
                              : "border-indigo-200 dark:border-indigo-800 bg-indigo-100/90 dark:bg-indigo-900/80"
                          }`}
                          style={getEventStyle(event)}
                          onClick={() => window.location.href = `/courses/${event.course.id}`}
                        >
                          <div className={`text-[10px] font-bold uppercase mb-0.5 truncate ${
                            isEven ? "text-blue-600 dark:text-blue-300" : "text-indigo-600 dark:text-indigo-300"
                          }`}>
                            {event.startTimeStr} - {event.endTimeStr}
                          </div>
                          <div className="text-xs font-black text-gray-800 dark:text-gray-100 leading-tight">
                            {event.course.name}
                          </div>
                          <div className="text-[10px] text-gray-500 dark:text-gray-400 mt-1 flex flex-col gap-0.5">
                            <div className="flex items-center gap-1">
                              <span className="bg-white/50 dark:bg-black/20 px-1 rounded truncate max-w-[60px]">{event.room || 'N/A'}</span>
                            </div>
                            <div className="font-mono text-[9px] opacity-70">ID: {event.course.id}</div>
                          </div>
                        </div>
                      );
                    })}
                </div>
              ))}
            </div>
          </div>
        </div>
      </CardBox>

      {/* Mobile Friendly View List (Optional but good) */}
      <div className="mt-8 lg:hidden">
         <h3 className="text-lg font-bold mb-4 px-4">Daily Agenda</h3>
         {DAYS.map(day => {
            const dayEvents = events.filter(e => e.day === day).sort((a,b) => a.startMinutes - b.startMinutes);
            if (dayEvents.length === 0) return null;
            return (
              <div key={`agenda-${day}`} className="mb-6 px-4">
                <h4 className="font-bold text-blue-500 border-b pb-1 mb-3">{day}</h4>
                <div className="space-y-3">
                  {dayEvents.map((e, idx) => (
                    <CardBox key={idx} className="!p-3 border-l-4 border-l-blue-500" onClick={() => window.location.href = `/courses/${e.course.id}`}>
                      <div className="flex justify-between items-center">
                        <span className="font-black text-sm">{e.course.name}</span>
                        <span className="text-xs font-mono bg-gray-100 dark:bg-slate-700 px-2 py-1 rounded">{e.startTimeStr}</span>
                      </div>
                      <div className="text-xs text-gray-500 mt-1">Room: {e.room || 'N/A'} · Prof. {e.course.instructor?.last_name}</div>
                    </CardBox>
                  ))}
                </div>
              </div>
            )
         })}
      </div>
    </SectionMain>
  );
}
