// Small line drawings echo the layered brand mark.
export function Paper({ note = false }: { note?: boolean }) {
  return (
    <svg
      viewBox="0 0 110 96"
      width="100"
      height="88"
      fill="none"
      className="transition-transform duration-300 group-hover:-translate-y-1"
      aria-hidden
    >
      <g
        transform="translate(55 49) rotate(15) skewY(-6)"
        stroke="currentColor"
        strokeWidth="1.35"
      >
        {[-22, -11, 0].map((x, i) => (
          <rect
            key={i}
            x={x - 18}
            y={-32 + i * 3}
            rx="5"
            width="52"
            height="64"
            opacity={(i + 1) / 3}
            fill="var(--color-panel)"
          />
        ))}
        {note ? (
          <>
            <path d="M-7-10H19M-7 0h18M-7 10H6" strokeLinecap="round" />
            <path
              fill="var(--color-panel)"
              d="m8 28 3-10L38-9q2-2 4 0l4 4q2 2 0 4L19 26zM34-5l8 8m-31 15 8 8"
            />
          </>
        ) : (
          <>
            <path d="M-6-13H21M-6-5H14" strokeLinecap="round" />
            <rect
              x="-6"
              y="6"
              width="52"
              height="22"
              rx="4"
              fill="var(--color-panel)"
            />
            <text
              x="20"
              y="21"
              stroke="none"
              fontSize="13"
              fontWeight="600"
              textAnchor="middle"
              fill="currentColor"
            >
              PDF
            </text>
          </>
        )}
      </g>
    </svg>
  );
}
