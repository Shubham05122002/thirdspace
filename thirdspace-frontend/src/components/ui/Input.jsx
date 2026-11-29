import { useId } from 'react';

export default function Input({ label, labelAction, className = '', ...props }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between">
        <label htmlFor={id} className="text-[13px] font-semibold text-ink">{label}</label>
        {labelAction}
      </div>
      <input
        id={id}
        className={`h-12 rounded-xl border border-field bg-surface px-3.5 text-base text-ink placeholder:text-muted focus-visible:outline-2 focus-visible:outline-primary ${className}`}
        {...props}
      />
    </div>
  );
}