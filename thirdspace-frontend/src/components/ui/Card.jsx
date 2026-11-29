export default function Card({ className = '', ...props }) {
  return <div className={`rounded-[20px] border border-line bg-surface p-6 ${className}`} {...props} />;
}