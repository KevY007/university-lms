import React from "react";
import { plural } from "../_lib/schedule";

type Props = {
  data: { day: string; count: number }[];
  today: string;
  noun?: string;
  nounPlural?: string;
};

/** Class sessions per weekday as ruled rows with a flat bar; today is marked in the accent colour. */
export default function DayLoad({ data, today, noun = "class", nounPlural = "classes" }: Props) {
  const max = Math.max(...data.map((d) => d.count), 1);
  const total = data.reduce((a, d) => a + d.count, 0);

  if (total === 0) {
    return <p className="py-6 text-sm text-gray-700">No timetabled classes yet.</p>;
  }

  return (
    <ol className="divide-y divide-gray-200 text-sm" aria-label={`${noun} sessions per weekday`}>
      {data.map(({ day, count }) => {
        const isToday = day === today;
        return (
          <li key={day} className="grid grid-cols-[3.25rem_1fr_5.5rem] items-center gap-3 py-2">
            <span className={isToday ? "font-semibold text-blue-700" : "text-gray-700"}>
              {day}
              {isToday && <span className="sr-only"> (today)</span>}
            </span>
            <span className="h-2 rounded-full bg-gray-100" aria-hidden="true">
              <span
                className={`block h-2 rounded-full ${isToday ? "bg-blue-600" : "bg-gray-400"}`}
                style={{ width: `${(count / max) * 100}%`, minWidth: count > 0 ? "0.5rem" : 0 }}
              />
            </span>
            <span className={`text-right tabular-nums ${count === 0 ? "text-gray-600" : "text-ink"}`}>
              {count === 0 ? "—" : plural(count, noun, nounPlural)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
