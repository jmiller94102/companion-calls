/**
 * JS mirror of the "Quiet Signal" colour tokens in src/theme.css, for SVG / Recharts props
 * (Recharts needs concrete colour strings, not CSS variables). Keep this in step with
 * theme.css — together they are the only two files allowed to hold hex literals.
 */
export const colors = {
  // Paper & ink
  canvas: "#F4F6F3",
  surface: "#FFFFFF",
  wash: "#EEF1ED",
  sunken: "#E9EDE8",
  ink: "#16211F",
  ink2: "#3B4744",
  muted: "#66726E",
  faint: "#96A19D",
  line: "#E2E7E2",
  lineStrong: "#C9D2CC",

  // Calm sage-teal accent
  signal: "#2E6F63",
  signalStrong: "#245A50",
  signalSoft: "#E3EFEB",
  signalLine: "#B8D6CD",
  chart2: "#7FA391",
  chart3: "#D6C29A",
  chart4: "#8B9AA3",

  // Status — semantic and exclusive
  urgent: "#C2410C",
  urgentStrong: "#A8370A",
  urgentSoft: "#FCEEE6",
  urgentLine: "#F2C3A8",
  drift: "#A9650F",
  driftSoft: "#FAF0DF",
  driftLine: "#EBD2A9",
  good: "#2C8A5E",
  goodSoft: "#E6F3EB",
  goodLine: "#B9DDC9",
  neutralStatus: "#5F6F7A",

  // Banner
  banner: "#16211F",
  sim: "#F59E0B",
  live: "#4ADE80",

  // Ambient ribbon stops
  sand: "#F6E7CF",
  periwinkle: "#E4E8F4",

  // Sequential 1–5 score ramp
  ramp1: "#E2E7E2",
  ramp2: "#C9D2CC",
  ramp3: "#96A19D",
  ramp4: "#3B4744",
  ramp5: "#16211F",
} as const;

export type ColorToken = keyof typeof colors;

// Named exports for direct imports: `import { ink, urgent } from "@/lib/theme"`.
export const {
  canvas,
  surface,
  wash,
  sunken,
  ink,
  ink2,
  muted,
  faint,
  line,
  lineStrong,
  signal,
  signalStrong,
  signalSoft,
  signalLine,
  chart2,
  chart3,
  chart4,
  urgent,
  urgentStrong,
  urgentSoft,
  urgentLine,
  drift,
  driftSoft,
  driftLine,
  good,
  goodSoft,
  goodLine,
  neutralStatus,
  banner,
  sim,
  live,
  sand,
  periwinkle,
  ramp1,
  ramp2,
  ramp3,
  ramp4,
  ramp5,
} = colors;
