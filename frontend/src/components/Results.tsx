import { motion } from "framer-motion";
import { Bar, BarChart, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Results } from "../lib/types";
import { paceAnimal } from "../lib/animals";
import { Note, Stamp } from "./Bits";
import { Penguin } from "./Penguin";

/** The coach's one-liner about vocabulary, keyed off MTLD (the length-robust diversity score). */
function vocabCheer(mtld: number, goodMin: number): { mood: "happy" | "talking" | "idle"; line: string } {
  if (mtld >= goodMin + 15) return { mood: "happy", line: "Wow! That's a big vocabulary. You're doing great." };
  if (mtld >= goodMin) return { mood: "happy", line: "Nice range of words. Keep that up!" };
  if (mtld >= goodMin - 15) return { mood: "talking", line: "Solid. Push for one fresh word per idea tomorrow." };
  return { mood: "idle", line: "Keep pushing — you've got this. Swap a repeated word for a new one next time." };
}

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** One orchestrated moment: notes slap onto the board in sequence. */
const slap = {
  hidden: { opacity: 0, scale: 1.15, rotate: 0 },
  show: (i: number) => ({ opacity: 1, scale: 1, transition: { delay: 0.1 * i, type: "spring", stiffness: 500, damping: 28 } }),
};

function Slap({ i, children, className = "" }: { i: number; children: React.ReactNode; className?: string }) {
  return (
    <motion.div custom={i} variants={slap} initial="hidden" animate="show" className={className}>
      {children}
    </motion.div>
  );
}

function Check({ ok, label, text }: { ok: boolean; label: string; text: string }) {
  return (
    <div className="flex items-start gap-3 py-2">
      <div className={`display mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center border-[3px] border-ink text-lg ${ok ? "bg-mint" : "bg-white"}`}>
        {ok ? "✓" : ""}
      </div>
      <div>
        <div className="display text-xl">{label}</div>
        <div className="text-sm font-semibold leading-snug text-ink/75">{ok ? text : "Not there this time."}</div>
      </div>
    </div>
  );
}

function Gauge({ value, lo, hi, min, max, unit }: { value: number; lo: number; hi: number; min: number; max: number; unit: string }) {
  const pct = (v: number) => Math.min(100, Math.max(0, ((v - min) / (max - min)) * 100));
  const inZone = value >= lo && value <= hi;
  return (
    <div>
      <div className="relative h-5 w-full border-[3px] border-ink bg-white">
        <div className="absolute inset-y-0 bg-mint" style={{ left: `${pct(lo)}%`, width: `${pct(hi) - pct(lo)}%` }} />
        <div
          className={`absolute -top-2 h-8 w-4 -translate-x-1/2 border-[3px] border-ink ${inZone ? "bg-ink" : "bg-pop"}`}
          style={{ left: `${pct(value)}%`, transition: "left 800ms ease" }}
        />
      </div>
      <div className="mt-2 flex justify-between text-sm font-bold">
        <span>{min}</span>
        <span className="display text-xl">
          {value} {unit} {inZone ? "— in the zone" : value < lo ? "— a bit slow" : "— a bit fast"}
        </span>
        <span>{max}</span>
      </div>
    </div>
  );
}

export function ResultsView({ r }: { r: Results }) {
  const m = r.metrics;
  const fillerData = Object.entries(m.fillers.breakdown).map(([word, count]) => ({ word, count }));
  const timelineData = (m.fillers.timeline ?? []).map((b) => ({ t: mmss(b.start_s), count: b.count }));
  const rub = r.rubric;
  const dips = rub?.confidence_dips ?? [];
  const animal = paceAnimal(m.wpm);
  const cheer = vocabCheer(m.vocabulary.mtld, m.benchmarks.mtld_good_min);

  return (
    <div className="mx-auto w-full max-w-5xl">
      {/* hero: the score as a poster number */}
      <Slap i={0} className="mb-8 flex flex-col items-center text-center">
        <div className="halftone-pink note rotate-[-2deg] px-10 py-4 text-white">
          <div className="display text-[7rem] leading-none md:text-[9rem]">{r.overall}</div>
        </div>
        <div className="display mt-5 text-4xl text-white drop-shadow-[3px_3px_0_#0b0b0b]">{r.tier}</div>
        {r.flags.caps && r.flags.caps.length > 0 && (
          <div className="mt-3"><Stamp>Capped: {r.flags.caps.join(", ")}</Stamp></div>
        )}
        {!r.flags.rubric_available && (
          <div className="note note-white mt-4 max-w-xl p-3 text-left text-xs">
            <div className="display text-lg text-pop">Content review failed — this score is delivery only.</div>
            {r.flags.rubric_error && <code className="mt-1 block break-all">{r.flags.rubric_error}</code>}
          </div>
        )}
      </Slap>

      <div className="flex flex-col gap-6 md:flex-row md:items-start">
      <div className="flex flex-1 flex-col gap-6">
        {rub && (
          <Slap i={1}>
            <Note title="Did it have the parts?" tilt="tilt-l">
              <Check ok={rub.checklist.thesis.present} label="A position" text={rub.checklist.thesis.text} />
              <Check ok={rub.checklist.justification.present} label="Reasons" text={rub.checklist.justification.text} />
              <Check ok={rub.checklist.example.present} label="An example" text={rub.checklist.example.text} />
              <Check ok={rub.checklist.closing.present} label="A landing" text={rub.checklist.closing.text} />
            </Note>
          </Slap>
        )}

        <Slap i={3}>
          <Note title="Pace">
            <Gauge value={Math.round(m.wpm)} lo={m.benchmarks.wpm_ok_range[0]} hi={m.benchmarks.wpm_ok_range[1]} min={60} max={240} unit="wpm" />
            <div className="mt-4 border-[3px] border-ink bg-white p-3 text-sm font-semibold leading-snug">
              If words were metres, you were moving at <span className="display text-xl">{animal.mps} m/s</span> — about the speed of {animal.name}, {animal.verb}.
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <Stamp color="paper">{m.words} words</Stamp>
              <Stamp color="paper">{Math.round(m.speaking_seconds)} seconds</Stamp>
              <Stamp color={m.pauses.long_pause_count <= 2 ? "mint" : "pop"}>{m.pauses.long_pause_count} long pauses</Stamp>
            </div>
          </Note>
        </Slap>

        <Slap i={4}>
          <Note title="Vocabulary" tilt="tilt-l" white>
            <div className="flex flex-wrap items-end gap-6">
              <div>
                <div className="display text-6xl">{m.vocabulary.mtld}</div>
                <div className="text-sm font-bold">variety (MTLD)</div>
              </div>
              <div>
                <div className="display text-4xl">{m.vocabulary.unique_words}</div>
                <div className="text-sm font-bold">different words</div>
              </div>
            </div>
            {m.vocabulary.top_repeated.length > 0 && (
              <div className="mt-3 text-sm font-semibold">
                Leaned on:{" "}
                {m.vocabulary.top_repeated.map((t) => (
                  <span key={t.word} className="mr-2 inline-block border-2 border-ink bg-paper px-2 py-0.5">
                    {t.word} ×{t.count}
                  </span>
                ))}
              </div>
            )}
            <div className="mt-4 flex items-end gap-3">
              <Penguin mood={cheer.mood} size={96} />
              <div className="bubble bubble-notail flex-1 px-4 py-3">
                <div className="display text-xl leading-tight">{cheer.line}</div>
              </div>
            </div>
          </Note>
        </Slap>
      </div>
      <div className="flex flex-1 flex-col gap-6">
        <Slap i={2}>
          <Note title="Filler words" tilt="tilt-r" white>
            <div className="mb-2 flex items-baseline gap-3">
              <span className="display text-6xl">{m.fillers.total}</span>
              <Stamp color={m.fillers.per_100_words <= 2 ? "mint" : m.fillers.per_100_words <= 5 ? "paper" : "pop"}>
                {m.fillers.per_100_words} per 100 words
              </Stamp>
            </div>
            {fillerData.length > 0 ? (
              <div className="h-36">
                <ResponsiveContainer>
                  <BarChart data={fillerData} margin={{ left: -24, right: 8 }}>
                    <XAxis dataKey="word" tick={{ fontSize: 13, fontWeight: 700, fill: "#0b0b0b" }} axisLine={{ stroke: "#0b0b0b", strokeWidth: 3 }} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#0b0b0b" }} axisLine={false} tickLine={false} />
                    <Bar dataKey="count" fill="#1d4ed8" stroke="#0b0b0b" strokeWidth={3} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="font-semibold">None. Clean as a whistle.</div>
            )}
            {timelineData.length > 1 && m.fillers.total > 0 && (
              <>
                <div className="display mt-4 text-xl">When they showed up</div>
                <div className="h-36">
                  <ResponsiveContainer>
                    <LineChart data={timelineData} margin={{ left: -28, right: 12, top: 8 }}>
                      <XAxis dataKey="t" tick={{ fontSize: 11, fontWeight: 700, fill: "#0b0b0b" }} axisLine={{ stroke: "#0b0b0b", strokeWidth: 3 }} tickLine={false} interval="preserveStartEnd" />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#0b0b0b" }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ border: "3px solid #0b0b0b", borderRadius: 0, fontWeight: 700 }} />
                      <Line type="monotone" dataKey="count" name="fillers" stroke="#ff3d8c" strokeWidth={5} dot={{ r: 6, fill: "#f8e7a1", stroke: "#0b0b0b", strokeWidth: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </>
            )}
            {rub?.confidence_note && <p className="mt-3 text-sm font-semibold leading-snug">{rub.confidence_note}</p>}
            {dips.length > 0 && (
              <div className="mt-3 flex flex-col gap-2">
                {dips.map((d, i) => (
                  <div key={i} className="border-[3px] border-ink bg-paper p-3 text-sm">
                    <div className="display text-lg">{d.window} — {d.topic}</div>
                    <div className="font-semibold text-ink/75">{d.why}</div>
                    <div className="mt-1 font-bold">Prep: {d.tip}</div>
                  </div>
                ))}
              </div>
            )}
            <div className="mt-2 text-xs font-semibold text-ink/60">
              Everyday speech runs about 2–3 per 100 words.
              {m.transcript_source && m.transcript_source !== "guava-live" ? " Counted from your recording." : " Counted from the live transcript."}
            </div>
          </Note>
        </Slap>

      </div>
      </div>

      <div className="mt-6 grid gap-6">

        {rub && (
          <Slap i={5}>
            <Note title="What the coach heard" tilt="tilt-r">
              <p className="mb-4 text-lg font-semibold leading-snug">{rub.summary}</p>
              <div className="grid gap-3 sm:grid-cols-4 md:grid-cols-7">
                {Object.entries(rub.dimensions).map(([k, d]) => (
                  <div key={k} className="border-[3px] border-ink bg-white p-2">
                    <div className="text-xs font-bold">{k}</div>
                    <div className="display text-3xl">{d.score}<span className="text-base">/5</span></div>
                    <div className="text-[11px] font-semibold leading-tight text-ink/70">{d.note}</div>
                  </div>
                ))}
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                <div className="border-[3px] border-ink bg-mint p-3"><div className="display text-xl">Keep doing</div><div className="text-sm font-semibold">{r.voice.strength}</div></div>
                <div className="border-[3px] border-ink bg-pop p-3 text-white"><div className="display text-xl">Fix next</div><div className="text-sm font-semibold">{r.voice.fix}</div></div>
                <div className="border-[3px] border-ink bg-white p-3"><div className="display text-xl">Tomorrow</div><div className="text-sm font-semibold">{r.voice.tip}</div></div>
              </div>
              {rub.rewrites.length > 0 && (
                <div className="mt-4">
                  <div className="display mb-2 text-xl">Say it stronger</div>
                  {rub.rewrites.map((w, i) => (
                    <div key={i} className="mb-2 border-[3px] border-ink bg-white p-3 text-sm">
                      <div className="font-semibold text-ink/60">“{w.you_said}”</div>
                      <div className="display text-lg">“{w.try_this}”</div>
                      <div className="text-xs font-semibold text-ink/60">{w.why}</div>
                    </div>
                  ))}
                </div>
              )}
            </Note>
          </Slap>
        )}

      </div>
    </div>
  );
}
