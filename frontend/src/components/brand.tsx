export function Brand() {
  return (
    <div className="flex items-center gap-2.5 text-[18px] font-semibold tracking-[-.045em] whitespace-nowrap">
      <svg
        aria-hidden
        width="30"
        height="30"
        viewBox="0 0 32 32"
        fill="currentColor"
        className="text-accent"
      >
        <path d="M2 10 16 2l14 8-14 8z" />
        <path d="M2 16l3.6-2.1L16 20l10.4-6.1L30 16l-14 8z" opacity=".8" />
        <path d="M2 22l3.6-2.1L16 26l10.4-6.1L30 22l-14 8z" opacity=".55" />
      </svg>
      <span>SecondBrain</span>
    </div>
  );
}

// A stack of cross-sections, drawn once on the server.
export function Sculpture() {
  return (
    <svg
      viewBox="0 0 560 480"
      className="w-full max-h-[53vh]"
      fill="none"
      aria-hidden
    >
      <defs>
        <linearGradient id="edge" x2="1" y2=".35">
          <stop stopColor="var(--color-ink)" />
          <stop offset=".38" stopColor="var(--color-accent)" />
          <stop offset=".72" stopColor="var(--color-edge)" />
          <stop offset="1" stopColor="var(--color-hover)" />
        </linearGradient>
      </defs>
      <g stroke="var(--color-subtle)" opacity=".6">
        <circle cx="280" cy="240" r="216" strokeDasharray="2 6" />
        <circle cx="280" cy="240" r="178" opacity=".45" />
        {[45, 135, 225, 315].map((a) => (
          <path
            key={a}
            transform={"rotate(" + a + " 280 240)"}
            d="M280 8V40M273 24h14"
          />
        ))}
      </g>
      {Array.from({ length: 64 }, (_, i) => {
        const t = i / 63;
        return (
          <rect
            key={i}
            width="265"
            height="265"
            x="-132.5"
            y="-132.5"
            rx="46"
            transform={
              "translate(280 " +
              (350 - 220 * t) +
              ") scale(1 .5) rotate(" +
              (45 + 115 * t) +
              ")"
            }
            fill="var(--color-panel)"
            fillOpacity=".83"
            stroke="url(#edge)"
            strokeWidth="1.3"
          />
        );
      })}
    </svg>
  );
}
