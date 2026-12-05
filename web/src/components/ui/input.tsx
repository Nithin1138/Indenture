import * as React from "react";
import { cn } from "@/lib/utils";

export interface FieldWrapperProps {
  id: string;
  label: string;
  helperText?: string;
  error?: string;
  required?: boolean;
  unitLabel?: string;
  children: React.ReactNode;
}

export function FieldWrapper({
  id,
  label,
  helperText,
  error,
  required,
  unitLabel,
  children,
}: FieldWrapperProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-xs font-medium text-[var(--text-primary)]">
          {label}
          {required && (
            <span className="text-[var(--status-error-ink)] ml-0.5" aria-hidden="true">
              *
            </span>
          )}
        </label>
        {unitLabel && (
          <span className="text-[11px] font-mono text-[var(--text-muted)]">{unitLabel}</span>
        )}
      </div>
      {children}
      {helperText && !error && (
        <p id={`${id}-hint`} className="text-xs text-[var(--text-muted)]">
          {helperText}
        </p>
      )}
      {error && (
        <p id={`${id}-err`} role="alert" className="text-xs font-medium text-[var(--status-error-ink)]">
          {error}
        </p>
      )}
    </div>
  );
}

export interface TextInputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  id: string;
  label: string;
  helperText?: string;
  error?: string;
  unitLabel?: string;
  monospace?: boolean;
}

export const TextInput = React.forwardRef<HTMLInputElement, TextInputProps>(function TextInput(
  { id, label, helperText, error, required, unitLabel, monospace = false, className, ...props },
  ref
) {
  const describedBy = error ? `${id}-err` : helperText ? `${id}-hint` : undefined;
  return (
    <FieldWrapper
      id={id}
      label={label}
      helperText={helperText}
      error={error}
      required={required}
      unitLabel={unitLabel}
    >
      <input
        ref={ref}
        id={id}
        required={required}
        aria-invalid={Boolean(error) || undefined}
        aria-describedby={describedBy}
        className={cn(
          "h-9 w-full rounded-[6px] bg-[var(--bg-surface)] px-3 text-[13px] text-[var(--text-primary)] border transition-colors placeholder:text-[var(--text-muted)] disabled:bg-[var(--bg-subtle)] disabled:cursor-not-allowed",
          error
            ? "border-[var(--status-error-graphic)]"
            : "border-[var(--border-control)] hover:border-[var(--text-primary)]",
          monospace && "tabular-nums-mono",
          className
        )}
        {...props}
      />
    </FieldWrapper>
  );
});

export const DecimalInput = React.forwardRef<HTMLInputElement, Omit<TextInputProps, "type" | "monospace">>(
  function DecimalInput(props, ref) {
    return (
      <TextInput
        ref={ref}
        type="text"
        inputMode="decimal"
        autoComplete="off"
        spellCheck={false}
        monospace
        className="text-right"
        {...props}
      />
    );
  }
);

export const DateInput = React.forwardRef<HTMLInputElement, Omit<TextInputProps, "monospace">>(
  function DateInput(props, ref) {
    return <TextInput ref={ref} monospace placeholder="YYYY-MM-DD" {...props} />;
  }
);

export interface CheckboxFieldProps
  extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "type"> {
  id: string;
  label: string;
  description?: string;
}

export function CheckboxField({ id, label, description, className, ...props }: CheckboxFieldProps) {
  return (
    <label
      htmlFor={id}
      className={cn(
        "flex items-start gap-2.5 text-sm text-[var(--text-primary)] cursor-pointer select-none",
        props.disabled && "opacity-60 cursor-not-allowed",
        className
      )}
    >
      <input
        id={id}
        type="checkbox"
        className="mt-0.5 h-4 w-4 rounded border-[var(--border-control)] accent-[var(--accent-primary)]"
        {...props}
      />
      <span className="flex flex-col">
        <span className="text-[13px] font-medium leading-4">{label}</span>
        {description && (
          <span className="text-xs text-[var(--text-muted)] mt-1 leading-4">{description}</span>
        )}
      </span>
    </label>
  );
}
