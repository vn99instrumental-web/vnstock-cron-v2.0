/** Nét vẽ của giao diện "Bàn giao dịch" (ADR-067): một màu, theo màu chữ đứng cạnh. */
const LINES = {
  buy: [20, "m3 13 4.5-4.5 3 3L17 5M12.5 5H17v4.5"],
  analysis: [20, "M4 16V9M10 16V4M16 16v-5"],
  today: [20, "M4 5h12M4 10h12M4 15h12"],
  history: [20, "M10 6v4l2.8 1.8M10 3a7 7 0 1 1 0 14 7 7 0 0 1 0-14Z"],
  ic: [20, "M3 4v13h14M7 13l3-4 3 2 3-5"],
  library: [20, "M10 5.5C8.5 4.3 6 4 3 4v11c3 0 5.5.3 7 1.5 1.5-1.2 4-1.5 7-1.5V4c-3 0-5.5.3-7 1.5Zm0 0v11"],
  config: [20, "M3 6h8M15 6h2M13 4v4M3 14h2M9 14h8M7 12v4"],
  account: [18, "M9 3a3.2 3.2 0 1 1 0 6.4A3.2 3.2 0 0 1 9 3ZM2.8 15.6c.9-3 3.3-4.6 6.2-4.6s5.3 1.6 6.2 4.6"],
  filter: [16, "M2 4h12M4.5 8h7M7 12h2"],
  hide: [16, "M10 3 5 8l5 5"],
  show: [16, "m6 3 5 5-5 5"],
  close: [16, "m3.5 3.5 9 9m0-9-9 9"],
  check: [14, "m2.5 7.5 3 3 6-7"],
  minus: [14, "M2 7h10"],
  plus: [14, "M2 7h10M7 2v10"],
} as const;

export type IconName = keyof typeof LINES;

export function Icon({ name }: { name: IconName }) {
  const [size, path] = LINES[name];
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} fill="none" stroke="currentColor" strokeWidth={1.7}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={path} />
    </svg>
  );
}

/** Hình tròn nửa sáng nửa tối. */
export function ThemeIcon() {
  return (
    <svg width={18} height={18} viewBox="0 0 18 18" aria-hidden="true">
      <circle cx={9} cy={9} r={6.5} fill="none" stroke="currentColor" strokeWidth={1.6} />
      <path d="M9 2.5a6.5 6.5 0 0 1 0 13Z" fill="currentColor" />
    </svg>
  );
}
