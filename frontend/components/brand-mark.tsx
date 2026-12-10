/** Two converging ticks: the price rail in miniature. */
export function BrandMark() {
  return (
    <svg aria-hidden viewBox="0 0 20 20" className="size-5">
      <rect width="20" height="20" rx="5" className="fill-primary" />
      <path d="M4 7h6M16 13h-6" className="stroke-primary-foreground" strokeWidth="2" strokeLinecap="round" />
      <circle cx="10" cy="10" r="1.6" className="fill-primary-foreground" />
    </svg>
  );
}
