const VARIANTS = {
  primary: 'bg-primary text-white hover:bg-primary-hover',
  ghost: 'border border-field text-ink hover:bg-primary-soft',
};

export default function Button({ variant = 'primary', className = '', type = 'button', ...props }) {
  return (
    <button
      type={type}
      className={`h-13 rounded-2xl px-5 text-base font-semibold transition-colors disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  );
}