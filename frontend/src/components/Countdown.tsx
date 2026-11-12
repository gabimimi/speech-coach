import { useEffect, useState } from "react";
import { motion } from "framer-motion";

interface Props {
  startedAt: number | null; // ms epoch
  totalSeconds: number;
  ended: boolean;
  size?: number;
  children?: React.ReactNode;
}

/** A comic clock: thick black ring on paper that drains, and goes pink when it's nearly out. */
export function Countdown({ startedAt, totalSeconds, ended, size = 260, children }: Props) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!startedAt || ended) return;
    const id = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(id);
  }, [startedAt, ended]);

  const elapsed = startedAt ? (now - startedAt) / 1000 : 0;
  const remaining = Math.max(0, totalSeconds - elapsed);
  const frac = totalSeconds > 0 ? remaining / totalSeconds : 1;
  const armed = startedAt !== null;
  const urgent = remaining <= 15 && !ended && armed;
  // grey while the coach is still talking; blue once the clock is running; pink at the end
  const color = ended ? "#0b0b0b" : !armed ? "#b8b8b8" : urgent ? "#ff3d8c" : "#1d4ed8";
  const face = armed ? "#f8e7a1" : "#ececec";

  const stroke = 16;
  const r = (size - stroke) / 2 - 6;
  const c = 2 * Math.PI * r;
  const mm = Math.floor(remaining / 60);
  const ss = Math.floor(remaining % 60).toString().padStart(2, "0");

  return (
    <motion.div
      className="relative"
      style={{ width: size, height: size }}
      animate={urgent ? { scale: [1, 1.05, 1], rotate: [0, -1.5, 1.5, 0] } : { scale: 1, rotate: 0 }}
      transition={urgent ? { repeat: Infinity, duration: 0.7 } : {}}
    >
      <svg width={size} height={size} className="-rotate-90">
        {/* paper face with black outline and hard shadow */}
        <circle cx={size / 2 + 6} cy={size / 2 + 6} r={size / 2 - 4} fill="#0b0b0b" />
        <circle cx={size / 2} cy={size / 2} r={size / 2 - 4} fill={face} stroke="#0b0b0b" strokeWidth={4} style={{ transition: "fill 400ms ease" }} />
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#ffffff" strokeWidth={stroke} fill="none" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke={color}
          strokeWidth={stroke}
          fill="none"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - frac)}
          style={{ transition: "stroke 400ms ease, stroke-dashoffset 120ms linear" }}
        />
        <circle cx={size / 2} cy={size / 2} r={r - stroke / 2} stroke="#0b0b0b" strokeWidth={3} fill="none" />
        <circle cx={size / 2} cy={size / 2} r={r + stroke / 2} stroke="#0b0b0b" strokeWidth={3} fill="none" />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-1">
        {children}
        <div className="display tabular-nums" style={{ fontSize: size * 0.22, color }}>
          {ended ? "TIME!" : `${mm}:${ss}`}
        </div>
        {!armed && !ended && <div className="display text-lg" style={{ color }}>listen…</div>}
      </div>
    </motion.div>
  );
}
