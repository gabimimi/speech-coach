import { motion } from "framer-motion";

export type Mood = "idle" | "talking" | "listening" | "thinking" | "happy";

const INK = "#0b0b0b";
const BEAK = "#f8c84a";

/**
 * The coach: the original black-and-white pop-art penguin (thick outlines, round white eyes,
 * small yellow beak, yellow feet), with cartoon-strip expressions layered on:
 *   idle      — standing, blinks
 *   talking   — beak opens and flaps, brows up, bobbing
 *   listening — leans in, brows up, headphones on, attention marks
 *   thinking  — one brow up, eyes up-left, flipper to beak, floating "?"
 *   happy     — flippers wide, closed smiling eyes, big open grin, bouncing
 */
export function Penguin({ mood = "idle", size = 180 }: { mood?: Mood; size?: number }) {
  const bodyAnim =
    mood === "talking" ? { y: [0, -3, 0, -2, 0], rotate: [0, -1.5, 0, 1.5, 0] }
      : mood === "happy" ? { y: [0, -16, 0], rotate: [0, -5, 5, 0] }
        : mood === "listening" ? { rotate: [0, 5, 5, 0], x: [0, 3, 3, 0] }
          : mood === "thinking" ? { rotate: [0, -3, -3, 0] }
            : { y: [0, -2, 0] };
  const bodyT =
    mood === "talking" ? { repeat: Infinity, duration: 0.6 }
      : mood === "happy" ? { repeat: Infinity, duration: 0.8 }
        : mood === "listening" ? { repeat: Infinity, duration: 3, repeatDelay: 1 }
          : mood === "thinking" ? { repeat: Infinity, duration: 2.5, repeatDelay: 0.5 }
            : { repeat: Infinity, duration: 2.6 };

  const pupil =
    mood === "thinking" ? { x: -3, y: -4 } : mood === "listening" ? { x: 3, y: 1 } : { x: 0, y: 0 };

  // beak: the upper half is fixed, the lower half swings open
  const jawOpen =
    mood === "talking" ? [0, 22, 6, 18, 0] : mood === "happy" ? 26 : mood === "listening" ? 6 : 0;
  const mouthOpen = mood === "talking" || mood === "happy" || mood === "listening";

  return (
    <motion.svg
      width={size}
      height={size}
      viewBox="0 0 200 200"
      animate={bodyAnim}
      transition={bodyT}
      style={{ originX: "50%", originY: "100%" }}
      aria-label="Your coach, a penguin"
      role="img"
    >
      {/* feet */}
      <ellipse cx="78" cy="186" rx="22" ry="8" fill={BEAK} stroke={INK} strokeWidth="5" />
      <ellipse cx="122" cy="186" rx="22" ry="8" fill={BEAK} stroke={INK} strokeWidth="5" />
      {/* body */}
      <path d="M100 22 C 46 22, 38 78, 42 128 C 46 170, 70 184, 100 184 C 130 184, 154 170, 158 128 C 162 78, 154 22, 100 22 Z"
        fill={INK} stroke={INK} strokeWidth="5" />
      {/* belly */}
      <path d="M100 58 C 70 58, 62 96, 66 128 C 69 158, 84 168, 100 168 C 116 168, 131 158, 134 128 C 138 96, 130 58, 100 58 Z"
        fill="#fff" stroke={INK} strokeWidth="4" />
      {/* face patch */}
      <path d="M100 34 C 76 34, 66 50, 68 66 C 70 80, 84 88, 100 88 C 116 88, 130 80, 132 66 C 134 50, 124 34, 100 34 Z" fill="#fff" />

      {/* wings */}
      <motion.path
        d="M44 96 C 30 110, 26 136, 40 152 C 48 146, 54 128, 54 110 Z"
        fill={INK}
        animate={
          mood === "happy" ? { rotate: [-10, -80, -10] }
            : mood === "thinking" ? { rotate: -100, x: 34, y: -26 }
              : mood === "talking" ? { rotate: [0, -14, 0] }
                : mood === "listening" ? { rotate: -8 } : { rotate: 0 }
        }
        transition={mood === "thinking" || mood === "listening" ? { duration: 0.4 } : { repeat: Infinity, duration: 0.6 }}
        style={{ originX: "46px", originY: "98px" }}
      />
      <motion.path
        d="M156 96 C 170 110, 174 136, 160 152 C 152 146, 146 128, 146 110 Z"
        fill={INK}
        animate={mood === "happy" ? { rotate: [10, 80, 10] } : mood === "talking" ? { rotate: [0, 10, 0] } : { rotate: 0 }}
        transition={{ repeat: Infinity, duration: 0.6 }}
        style={{ originX: "154px", originY: "98px" }}
      />

      {/* eyes */}
      {mood === "happy" ? (
        <g fill="none" stroke={INK} strokeWidth="5" strokeLinecap="round">
          <path d="M74 64 C 79 55, 89 55, 94 64" />
          <path d="M106 64 C 111 55, 121 55, 126 64" />
        </g>
      ) : (
        <>
          <circle cx="84" cy="62" r="11" fill="#fff" stroke={INK} strokeWidth="4" />
          <circle cx="116" cy="62" r="11" fill="#fff" stroke={INK} strokeWidth="4" />
          <motion.g animate={pupil} transition={{ duration: 0.3 }}>
            <circle cx="86" cy="63" r="5" fill={INK} />
            <circle cx="118" cy="63" r="5" fill={INK} />
            <circle cx="88" cy="61" r="1.8" fill="#fff" />
            <circle cx="120" cy="61" r="1.8" fill="#fff" />
          </motion.g>
          {/* blink */}
          <motion.g
            initial={{ opacity: 0 }}
            animate={{ opacity: [0, 0, 1, 1, 0, 0] }}
            transition={{ repeat: Infinity, duration: 5, times: [0, 0.44, 0.46, 0.49, 0.51, 1] }}
          >
            <circle cx="84" cy="62" r="11.5" fill="#fff" />
            <circle cx="116" cy="62" r="11.5" fill="#fff" />
            <path d="M74 62 Q 84 68 94 62 M106 62 Q 116 68 126 62" fill="none" stroke={INK} strokeWidth="4" strokeLinecap="round" />
          </motion.g>
        </>
      )}

      {/* brows: the cartoon-strip part */}
      <g fill="none" stroke={INK} strokeWidth="5" strokeLinecap="round">
        {mood === "idle" && <><path d="M74 46 C 79 43, 88 43, 93 46" /><path d="M107 46 C 112 43, 121 43, 126 46" /></>}
        {mood === "talking" && <><path d="M74 44 C 79 39, 88 39, 93 44" /><path d="M107 44 C 112 39, 121 39, 126 44" /></>}
        {mood === "listening" && <><path d="M72 42 C 78 35, 88 37, 94 42" /><path d="M106 42 C 112 37, 122 35, 128 42" /></>}
        {mood === "thinking" && <><path d="M72 40 C 78 32, 88 34, 94 42" /><path d="M107 48 L 127 47" /></>}
        {mood === "happy" && <><path d="M74 44 C 79 38, 88 38, 93 44" /><path d="M107 44 C 112 38, 121 38, 126 44" /></>}
      </g>

      {/* beak: upper */}
      <path d="M84 76 L 116 76 L 100 86 Z" fill={BEAK} stroke={INK} strokeWidth="4" strokeLinejoin="round" />
      {/* beak: jaw, swings down from the corners */}
      <motion.g
        animate={{ rotate: jawOpen }}
        transition={mood === "talking" ? { repeat: Infinity, duration: 0.5 } : { duration: 0.3 }}
        style={{ originX: "100px", originY: "78px" }}
      >
        {mouthOpen && <path d="M86 78 L 114 78 L 100 94 Z" fill="#7a1a2e" />}
        <path d="M86 78 L 114 78 L 100 92 Z" fill={BEAK} stroke={INK} strokeWidth="4" strokeLinejoin="round" opacity={mouthOpen ? 1 : 0} />
        {mood === "happy" && <path d="M92 80 L 108 80" stroke="#fff" strokeWidth="4" strokeLinecap="round" />}
      </motion.g>
      {/* closed-mouth smile line */}
      {!mouthOpen && <path d="M90 92 Q 100 99 110 92" fill="none" stroke={INK} strokeWidth="3" strokeLinecap="round" />}

      {/* rosy cheeks when happy */}
      {mood === "happy" && (
        <>
          <circle cx="72" cy="78" r="5" fill="#ff3d8c" opacity="0.8" />
          <circle cx="128" cy="78" r="5" fill="#ff3d8c" opacity="0.8" />
        </>
      )}

      {/* headphones when listening */}
      {mood === "listening" && (
        <>
          <path d="M58 60 C 58 24, 142 24, 142 60" fill="none" stroke={INK} strokeWidth="6" strokeLinecap="round" />
          <rect x="48" y="52" width="18" height="28" rx="6" fill="#ff3d8c" stroke={INK} strokeWidth="4" />
          <rect x="134" y="52" width="18" height="28" rx="6" fill="#ff3d8c" stroke={INK} strokeWidth="4" />
          <motion.g animate={{ opacity: [0.4, 1, 0.4] }} transition={{ repeat: Infinity, duration: 1.4 }}
            stroke={INK} strokeWidth="4" strokeLinecap="round">
            <path d="M156 40 L 164 32" />
            <path d="M162 52 L 172 50" />
          </motion.g>
        </>
      )}

      {/* thinking: floating question mark */}
      {mood === "thinking" && (
        <motion.text
          x="148" y="40" fontFamily="Anton, Impact, sans-serif" fontSize="32" fill="#f8e7a1" stroke={INK} strokeWidth="2"
          animate={{ y: [40, 34, 40], opacity: [0.8, 1, 0.8] }} transition={{ repeat: Infinity, duration: 1.6 }}
        >
          ?
        </motion.text>
      )}

      {/* happy: sparkles */}
      {mood === "happy" && (
        <motion.g animate={{ opacity: [0.4, 1, 0.4], scale: [0.9, 1.1, 0.9] }} transition={{ repeat: Infinity, duration: 0.8 }}>
          <path d="M32 40 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3 z" fill="#f8e7a1" stroke={INK} strokeWidth="2" />
          <path d="M168 30 l2.5 6 6 2.5 -6 2.5 -2.5 6 -2.5 -6 -6 -2.5 6 -2.5 z" fill="#f8e7a1" stroke={INK} strokeWidth="2" />
        </motion.g>
      )}
    </motion.svg>
  );
}
