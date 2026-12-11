export function formatDate(d: Date | string): string {
  const date = typeof d === "string" ? new Date(d) : d;
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function formatDateTime(d: Date | string): string {
  const date = typeof d === "string" ? new Date(d) : d;
  return date.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", hour12: true });
}

export function formatMarks(marks: number | string | null | undefined): string {
  if (marks === null || marks === undefined || marks === "") return "—";
  const n = typeof marks === "string" ? parseFloat(marks) : marks;
  if (Number.isNaN(n)) return String(marks);
  return n % 1 === 0 ? n.toString() : n.toFixed(2);
}

/** "in 3 days", "2 hours ago", "just now". */
export function relativeTime(d: Date | string, now: Date = new Date()): string {
  const date = typeof d === "string" ? new Date(d) : d;
  const diffMs = date.getTime() - now.getTime();
  const abs = Math.abs(diffMs);
  const min = 60_000, hour = 60 * min, day = 24 * hour;
  const fmt = (n: number, unit: string) => `${n} ${unit}${n === 1 ? "" : "s"}`;
  let text: string;
  if (abs < min) return "just now";
  if (abs < hour) text = fmt(Math.round(abs / min), "minute");
  else if (abs < day) text = fmt(Math.round(abs / hour), "hour");
  else if (abs < 14 * day) text = fmt(Math.round(abs / day), "day");
  else return formatDate(date);
  return diffMs < 0 ? `${text} ago` : `in ${text}`;
}

export function personName(p: { first_name?: string | null; last_name?: string | null; email?: string } | null | undefined): string {
  if (!p) return "Unknown";
  const n = `${p.first_name ?? ""} ${p.last_name ?? ""}`.trim();
  return n || p.email || "Unknown";
}
