/** Logo « le set » : trois vagues de plus en plus hautes. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg viewBox="0 0 96 48" width={size * 2} height={size} aria-hidden="true">
      <path
        d="M4 40 C12 40 14 32 22 32 C28 32 30 38 25 40 M32 40 C40 40 42 24 50 24 C56 24 58 30 53 32 M60 40 C68 40 70 14 78 14 C84 14 86 20 81 22"
        fill="none"
        stroke="currentColor"
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
