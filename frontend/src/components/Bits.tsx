import { motion } from "framer-motion";
import type { Prompt, Utterance } from "../lib/types";

export function Button({
  label,
  onClick,
  color = "paper",
  disabled,
  size = "lg",
}: {
  label: string;
  onClick: () => void;
  color?: "paper" | "pop" | "mint" | "white";
  disabled?: boolean;
  size?: "lg" | "md";
}) {
  const bg = { paper: "bg-paper", pop: "bg-pop text-white", mint: "bg-mint", white: "bg-white" }[color];
  const pad = size === "lg" ? "px-10 py-4 text-3xl" : "px-5 py-2 text-xl";
  return (
    <button onClick={onClick} disabled={disabled} className={`btn ${bg} ${pad}`}>
      {label}
    </button>
  );
}

/** The coach's speech bubble. Anchors to the penguin on its left. */
export function CoachBubble({ children, tone = "white", footnote }: { children: React.ReactNode; tone?: "white" | "paper"; footnote?: React.ReactNode }) {
  return (
    <div className={`bubble ${tone === "paper" ? "bubble-paper" : ""} max-w-xl px-7 py-5 text-left`}>
      <div className="display text-3xl leading-tight md:text-4xl">{children}</div>
      {footnote && <div className="mt-3 text-sm font-semibold text-ink/60">{footnote}</div>}
    </div>
  );
}

export function InspiredBy({ prompt }: { prompt: Prompt }) {
  if (!prompt.source?.title) return null;
  return (
    <>
      inspired by today's news:{" "}
      <a className="underline" href={prompt.source.url ?? "#"} target="_blank" rel="noreferrer">{prompt.source.title}</a>
    </>
  );
}

export function ThoughtBubble({ children }: { children: React.ReactNode }) {
  return (
    <div className="thought max-w-xl px-7 py-5 text-left">
      <div className="display text-3xl leading-tight">{children}</div>
    </div>
  );
}

export function TopicPicker({ topics, onPick }: { topics: Prompt[]; onPick: (t: Prompt) => void }) {
  const tilts = ["tilt-l", "", "tilt-r"];
  return (
    <div className="grid w-full max-w-3xl gap-5 sm:grid-cols-3">
      {topics.map((t, i) => (
        <motion.button
          key={t.id}
          whileHover={{ y: -4, rotate: 0 }}
          whileTap={{ y: 3 }}
          onClick={() => onPick(t)}
          className={`note ${tilts[i % 3]} flex flex-col gap-3 p-5 text-left`}
        >
          <span className="display text-3xl">{t.label}</span>
          <span className="text-base font-semibold leading-snug text-ink/80">{t.text}</span>
          {t.source?.title && (
            <span className="mt-1 text-xs font-semibold text-ink/55">inspired by today's news: “{t.source.title}”</span>
          )}
        </motion.button>
      ))}
    </div>
  );
}

/** The user's own words, as they say them: their bubble, tail on the right. */
export function Transcript({ utterances, round }: { utterances: Utterance[]; round: number }) {
  const shown = utterances.filter((u) => u.round === round);
  return (
    <div className="bubble bubble-right bubble-paper mx-auto max-h-52 w-full max-w-2xl overflow-y-auto px-6 py-4 text-left text-lg font-semibold leading-relaxed">
      {shown.length === 0 ? (
        <span className="text-ink/40">Your words show up here as you say them.</span>
      ) : (
        shown.map((u, i) => (
          <span key={u.id} className={i === shown.length - 1 ? "text-ink" : "text-ink/60"}>
            {u.text}{" "}
          </span>
        ))
      )}
    </div>
  );
}

/** A yellow paper note with a hand-set title. The building block of the results board. */
export function Note({
  title,
  children,
  tilt = "",
  className = "",
  white = false,
}: {
  title?: string;
  children: React.ReactNode;
  tilt?: "" | "tilt-l" | "tilt-r";
  className?: string;
  white?: boolean;
}) {
  return (
    <div className={`note ${white ? "note-white" : ""} ${tilt} p-5 ${className}`}>
      {title && <div className="display mb-3 text-2xl">{title}</div>}
      {children}
    </div>
  );
}

export function Stamp({ children, color = "pop" }: { children: React.ReactNode; color?: "pop" | "mint" | "paper" | "sky" }) {
  const bg = { pop: "bg-pop text-white", mint: "bg-mint", paper: "bg-paper", sky: "bg-sky" }[color];
  return (
    <span className={`display inline-block rotate-[-3deg] border-[3px] border-ink px-3 py-1 text-lg ${bg}`}>
      {children}
    </span>
  );
}
