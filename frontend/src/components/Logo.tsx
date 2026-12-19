export function Logo({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="#16181c" stroke="#31353c" />
      <path d="M9 10 23 16 11 23" stroke="#e5a13a" strokeWidth="1.8" fill="none" />
      <circle cx="9" cy="10" r="3" fill="#e5a13a" />
      <circle cx="23" cy="16" r="3" fill="#e7e8ea" />
      <circle cx="11" cy="23" r="3" fill="#e7e8ea" />
    </svg>
  )
}
