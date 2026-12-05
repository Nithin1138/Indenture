import * as React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { FieldWrapper } from "./input";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  id: string;
  label: string;
  options: SelectOption[];
  placeholder?: string;
  helperText?: string;
  error?: string;
}

export const Select = React.forwardRef<HTMLSelectElement, SelectProps>(function Select(
  {
    id,
    label,
    options,
    placeholder = "Select explicit value...",
    helperText,
    error,
    required,
    className,
    ...props
  },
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
    >
      <div className="relative">
        <select
          ref={ref}
          id={id}
          required={required}
          aria-invalid={Boolean(error) || undefined}
          aria-describedby={describedBy}
          className={cn(
            "h-9 w-full appearance-none rounded-[6px] bg-[var(--bg-surface)] pl-3 pr-8 text-[13px] text-[var(--text-primary)] border transition-colors disabled:bg-[var(--bg-subtle)] disabled:cursor-not-allowed",
            error
              ? "border-[var(--status-error-graphic)]"
              : "border-[var(--border-control)] hover:border-[var(--text-primary)]",
            className
          )}
          {...props}
        >
          <option value="">{placeholder}</option>
          {options.map((opt) => (
            <option key={opt.value} value={opt.value} disabled={opt.disabled}>
              {opt.label}
            </option>
          ))}
        </select>
        <ChevronDown
          className="pointer-events-none absolute right-2.5 top-2.5 h-4 w-4 text-[var(--text-secondary)]"
          aria-hidden="true"
        />
      </div>
    </FieldWrapper>
  );
});
