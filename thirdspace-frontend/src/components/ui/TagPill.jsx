export default function TagPill({ children, shared = false }) {
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs ${
        shared ? 'bg-primary-soft text-primary-ink' : 'bg-track text-muted'
      }`}
    >
      #{children}
    </span>
  );
}