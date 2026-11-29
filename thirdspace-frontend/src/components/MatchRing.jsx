const R = 21;
const CIRC = 2 * Math.PI * R;

function tone(pct) {
  if (pct >= 70) return 'stroke-primary';
  if (pct >= 40) return 'stroke-accent-strong';
  return 'stroke-field';
}

export default function MatchRing({ percent }) {
  const pct = Math.max(0, Math.min(100, percent));

  return (
    <div role="img" aria-label={`${pct} percent match`} className="relative size-[52px] shrink-0">
      <svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true">
        <circle cx="26" cy="26" r={R} fill="none" strokeWidth="5" className="stroke-track" />
        <circle
          cx="26"
          cy="26"
          r={R}
          fill="none"
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={`${(pct / 100) * CIRC} ${CIRC}`}
          transform="rotate(-90 26 26)"
          className={tone(pct)}
        />
      </svg>
      <div className="absolute inset-0 flex items-center justify-center text-[13px] font-bold">{pct}%</div>
    </div>
  );
}