// BrandMark — crisp Spenday geometric SVG emblem (replaces overlapping CSS circles).
export default function BrandMark({ className = 'logo-mark' }) {
  return (
    <span className={className} aria-hidden="true">
      <svg width="36" height="36" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg">
        <rect x="1" y="1" width="34" height="34" rx="10" fill="#1F2328" />
        <circle cx="14.5" cy="18" r="6.5" stroke="#FFFFFF" strokeWidth="2.4" />
        <circle cx="21.5" cy="18" r="6.5" fill="#FFFFFF" fillOpacity="0.22" stroke="#FFFFFF" strokeWidth="2.4" />
      </svg>
    </span>
  );
}
