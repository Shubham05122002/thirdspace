export default function Logo({ className = '' }) {
  return (
    <svg className={className} width="120" height="76" viewBox="0 0 120 76" aria-hidden="true">
      <defs>
        <clipPath id="logo-clip"><circle cx="38" cy="38" r="30" /></clipPath>
      </defs>
      <circle cx="38" cy="38" r="30" className="fill-primary" />
      <circle cx="82" cy="38" r="30" className="fill-accent" />
      <circle cx="82" cy="38" r="30" className="fill-ink" clipPath="url(#logo-clip)" />
    </svg>
  );
}