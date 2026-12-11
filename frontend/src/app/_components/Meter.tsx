type Props = {
  /** 0–100 */
  value: number;
  label: string;
  tone?: "accent" | "moss" | "ochre" | "brick" | "umber";
  className?: string;
};

const TONES = { accent: "bg-blue-600", moss: "bg-green-600", ochre: "bg-yellow-600", brick: "bg-red-600", umber: "bg-gray-500" } as const;

/** A flat horizontal percentage bar. The text label carries the meaning; the bar is a visual aid. */
export default function Meter({ value, label, tone = "accent", className = "" }: Props) {
  const v = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  return (
    <div
      role="meter"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(v)}
      aria-label={label}
      className={`h-2 w-full overflow-hidden rounded-full bg-gray-200 ${className}`}
    >
      <div className={`h-full ${TONES[tone]}`} style={{ width: `${v}%` }} />
    </div>
  );
}
