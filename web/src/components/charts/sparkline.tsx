import * as React from "react";

/** Tiny dependency-free sparkline for table rows. Color is the tone of the trend, ending in a dot. */
export function Sparkline({
  data,
  width = 96,
  height = 28,
  tone = "var(--chart-1)",
  label,
}: {
  data: number[];
  width?: number;
  height?: number;
  tone?: string;
  label?: string;
}) {
  const id = React.useId().replace(/:/g, "");
  const min = Math.min(...data);
  const max = Math.max(...data);
  const pad = 3;
  const x = (i: number) => (i / (data.length - 1)) * (width - pad * 2) + pad;
  const y = (v: number) => height - pad - ((v - min) / (max - min || 1)) * (height - pad * 2);
  const line = data.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const area = `${line}L${x(data.length - 1)},${height}L${x(0)},${height}Z`;
  const last = data[data.length - 1];

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label} className="overflow-visible">
      <defs>
        <linearGradient id={`sp-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={tone} stopOpacity="0.28" />
          <stop offset="1" stopColor={tone} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#sp-${id})`} />
      <path d={line} fill="none" stroke={tone} strokeWidth="1.75" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(data.length - 1)} cy={y(last)} r="2.5" fill={tone} stroke="var(--bg-elevated)" strokeWidth="1.5" />
    </svg>
  );
}
