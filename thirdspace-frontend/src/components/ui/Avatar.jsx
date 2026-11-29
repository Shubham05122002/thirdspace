export default function Avatar({ name = '?', size = 48 }) {
  const initials =
    name.split(/[\s._-]+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('') || '?';
  const warm = name.charCodeAt(0) % 2 === 0;

  return (
    <div
      aria-hidden="true"
      style={{ width: size, height: size }}
      className={`flex shrink-0 items-center justify-center rounded-full font-bold ${
        warm ? 'bg-accent-soft text-accent-ink' : 'bg-primary-soft text-primary-ink'
      }`}
    >
      {initials}
    </div>
  );
}