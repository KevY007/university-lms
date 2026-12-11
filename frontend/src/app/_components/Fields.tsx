"use client";

import React, { ReactNode, useId, useState } from "react";

const inputBase =
  "block w-full min-h-11 rounded-md border border-gray-400 bg-white px-3 py-2 text-ink placeholder:text-gray-500 focus:border-accent disabled:cursor-not-allowed disabled:bg-gray-100 disabled:text-gray-600";

type BaseProps = {
  label: string;
  help?: string;
  error?: string | null;
  className?: string;
};

type TextProps = BaseProps &
  Omit<React.InputHTMLAttributes<HTMLInputElement>, "onChange" | "value" | "className"> & {
    value: string;
    onChange: (value: string) => void;
  };

export function TextField({ label, help, error, className = "", value, onChange, id, ...rest }: TextProps) {
  const auto = useId();
  const fieldId = id ?? auto;
  return (
    <div className={`mb-4 ${className}`}>
      <label htmlFor={fieldId} className="mb-1 block text-sm font-medium text-ink">
        {label}
        {rest.required && <span className="text-red-700" aria-hidden="true"> *</span>}
      </label>
      <input
        id={fieldId}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={!!error}
        aria-describedby={help || error ? `${fieldId}-note` : undefined}
        className={`${inputBase} ${error ? "border-red-600" : ""}`}
        {...rest}
      />
      {(error || help) && (
        <p id={`${fieldId}-note`} className={`mt-1 text-sm ${error ? "text-red-700" : "text-gray-700"}`}>
          {error || help}
        </p>
      )}
    </div>
  );
}

type SelectProps = BaseProps & {
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
  id?: string;
  disabled?: boolean;
};

export function SelectField({ label, help, error, className = "", value, onChange, options, id, disabled }: SelectProps) {
  const auto = useId();
  const fieldId = id ?? auto;
  return (
    <div className={`mb-4 ${className}`}>
      <label htmlFor={fieldId} className="mb-1 block text-sm font-medium text-ink">
        {label}
      </label>
      <select
        id={fieldId}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={!!error}
        className={`${inputBase} pr-9 ${error ? "border-red-600" : ""}`}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {(error || help) && <p className={`mt-1 text-sm ${error ? "text-red-700" : "text-gray-700"}`}>{error || help}</p>}
    </div>
  );
}

type SwitchProps = {
  label: string;
  help?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
};

/** An on/off setting that is applied by a separate Save, so it reads as a form control, not an instant action. */
export function SwitchField({ label, help, checked, onChange, disabled }: SwitchProps) {
  const id = useId();
  return (
    <div className="mb-4 flex items-start gap-3">
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-labelledby={`${id}-label`}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 inline-flex h-7 w-12 shrink-0 items-center rounded-full border transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60 ${
          checked ? "border-accent bg-accent" : "border-gray-400 bg-gray-200"
        }`}
      >
        <span
          aria-hidden="true"
          className={`inline-block h-5 w-5 rounded-full bg-white transition-transform duration-150 ${
            checked ? "translate-x-6" : "translate-x-1"
          }`}
        />
      </button>
      <div>
        <p id={`${id}-label`} className="text-sm font-medium text-ink">
          {label} <span className="font-normal text-gray-700">({checked ? "on" : "off"})</span>
        </p>
        {help && <p className="mt-0.5 text-sm text-gray-700">{help}</p>}
      </div>
    </div>
  );
}

type NoticeProps = { kind?: "error" | "success" | "info" | "warning"; children: ReactNode; className?: string };

const noticeStyles: Record<NonNullable<NoticeProps["kind"]>, string> = {
  error: "border-red-200 bg-red-50 text-red-900",
  success: "border-green-200 bg-green-50 text-green-900",
  info: "border-gray-300 bg-gray-100 text-ink",
  warning: "border-yellow-200 bg-yellow-50 text-yellow-900",
};

export function Notice({ kind = "info", children, className = "mb-4" }: NoticeProps) {
  return (
    <div
      role={kind === "error" ? "alert" : "status"}
      className={`rounded-md border px-4 py-3 text-sm ${noticeStyles[kind]} ${className}`}
    >
      {children}
    </div>
  );
}

type CopyBoxProps = { label: string; value: string; note?: string; mono?: boolean };

/** A read-only value with a Copy button, for one-time passwords and invite links. */
export function CopyBox({ label, value, note, mono = true }: CopyBoxProps) {
  const [copied, setCopied] = useState(false);
  const id = useId();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      const el = document.getElementById(id) as HTMLInputElement | null;
      el?.select();
    }
  };
  return (
    <div className="mb-4">
      <label htmlFor={id} className="mb-1 block text-sm font-medium text-ink">
        {label}
      </label>
      <div className="flex gap-2">
        <input
          id={id}
          readOnly
          value={value}
          onFocus={(e) => e.currentTarget.select()}
          className={`${inputBase} ${mono ? "font-mono text-sm" : ""}`}
        />
        <button
          type="button"
          onClick={copy}
          className="min-h-11 shrink-0 rounded-md border border-gray-300 bg-white px-4 text-sm font-medium text-ink hover:bg-gray-100"
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <span className="sr-only" role="status">{copied ? "Copied to clipboard" : ""}</span>
      {note && <p className="mt-1 text-sm text-gray-700">{note}</p>}
    </div>
  );
}

/** Section wrapper for settings-style pages: a heading, an explanation and the controls. */
export function FormSection({
  title,
  description,
  children,
  id,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  id?: string;
}) {
  return (
    <section id={id} className="grid gap-4 border-t border-gray-200 py-6 first:border-t-0 first:pt-0 lg:grid-cols-[16rem_1fr] lg:gap-10">
      <div>
        <h2 className="text-xl font-semibold text-ink">{title}</h2>
        {description && <p className="mt-1 text-sm text-gray-700">{description}</p>}
      </div>
      <div className="max-w-xl">{children}</div>
    </section>
  );
}
