import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { fetchConfig, fetchHistory, getUserId } from "./lib/api";
import type { HistoryEntry, ServerConfig } from "./lib/types";
import { useCoachCall, type CoachState } from "./lib/useCoachCall";
import { mockState } from "./lib/mock";
import { Button, CoachBubble, InspiredBy, Note, Stamp, ThoughtBubble, TopicPicker } from "./components/Bits";
import { Countdown } from "./components/Countdown";
import { Waveform } from "./components/Waveform";
import { ResultsView } from "./components/Results";
import { ProgressView } from "./components/Progress";
import { Penguin, type Mood } from "./components/Penguin";
import { PenguinSheet } from "./lib/sheet";

const swap = { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 }, transition: { duration: 0.18 } };

function moodFor(s: CoachState): Mood {
  if (s.phase === "speaking") return s.waitingForClock ? "talking" : "listening";
  if (s.phase === "thinking" || s.phase === "reviewing") return "thinking";
  if (s.phase === "ended") return "happy";
  if (s.phase === "briefing" || s.phase === "narrating") return "talking";
  return "idle";
}

/** Penguin on the left, its bubble on the right. The anchor of every screen. */
function Stage({ mood, children, size = 170 }: { mood: Mood; children: React.ReactNode; size?: number }) {
  return (
    <div className="flex w-full max-w-3xl flex-col items-center gap-6 sm:flex-row sm:items-end">
      <div className="shrink-0"><Penguin mood={mood} size={size} /></div>
      <div className="mb-6 flex-1">{children}</div>
    </div>
  );
}

export default function App() {
  const userId = useMemo(getUserId, []);
  const mock = useMemo(() => new URLSearchParams(location.search).get("mock"), []);
  const [config, setConfig] = useState<ServerConfig | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [streak, setStreak] = useState(0);

  const live = useCoachCall(config?.webrtc_code ?? null, userId);
  const state: CoachState = mock ? { ...live.state, ...mockState(mock) } : live.state;
  const { start, send, reset } = live;
  const { phase } = state;
  const mood = moodFor(state);

  const loadHistory = () =>
    fetchHistory(userId).then((h) => { setHistory(h.sessions); setStreak(h.streak_days); }).catch(() => {});

  useEffect(() => {
    fetchConfig().then(setConfig).catch((e) => setConfigError(String(e)));
    loadHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { if (phase === "ended") loadHistory(); /* eslint-disable-line */ }, [phase]);

  if (mock === "sheet") return <div className="p-8"><PenguinSheet /></div>;

  return (
    <div className="min-h-full px-4 py-5 md:px-8">
      <header className="mx-auto mb-8 flex max-w-5xl items-center justify-between">
        <div className="display text-4xl text-paper drop-shadow-[3px_3px_0_#0b0b0b]">Say It</div>
        <div className="flex items-center gap-3">
          {phase === "idle" && <Stamp color="paper">Mic + sound on for the full thing</Stamp>}
        </div>
      </header>

      {configError && !mock && (
        <div className="note note-white mx-auto mb-6 max-w-xl p-4 font-semibold">
          Can't reach the coach. Start the backend with <code>uv run main.py</code> in <code>backend/</code>, then reload.
        </div>
      )}
      {state.error && (
        <div className="note note-white mx-auto mb-6 max-w-xl p-4 font-semibold">{state.error}</div>
      )}

      <AnimatePresence mode="wait">
        {phase === "idle" && (
          <motion.section key="idle" {...swap} className="flex flex-col items-center gap-10">
            <Stage mood="idle" size={220}>
              <CoachBubble>
                Get better quality yapping by practicing 3 minutes per day!
              </CoachBubble>
            </Stage>
            <Button label="Start today's session" color="pop" onClick={start} disabled={!config && !mock} />
            <ProgressView sessions={history} streak={streak} />
          </motion.section>
        )}

        {phase === "connecting" && (
          <motion.section key="connecting" {...swap} className="flex flex-col items-center gap-6">
            <Stage mood="idle"><CoachBubble>Ringing…</CoachBubble></Stage>
          </motion.section>
        )}

        {phase === "briefing" && !state.prompt && (
          <motion.section key="topics" {...swap} className="flex flex-col items-center gap-8">
            <Stage mood={mood}><CoachBubble>What do you feel like talking about today?</CoachBubble></Stage>
            {state.topics.length > 0 ? (
              <TopicPicker topics={state.topics} onPick={(t) => send("choose", { label: t.label })} />
            ) : (
              <div className="font-semibold text-white">Listening…</div>
            )}
            <div className="text-sm font-semibold text-white/80">Say the topic, or tap a note.</div>
          </motion.section>
        )}

        {phase === "briefing" && state.prompt && (
          <motion.section key="briefing" {...swap} className="flex flex-col items-center gap-8">
            <Stage mood={mood}>
              <CoachBubble tone="paper" footnote={<InspiredBy prompt={state.prompt} />}>
                <span className="block text-xl text-ink/60">{state.prompt.framing}</span>
                {state.prompt.text}
              </CoachBubble>
            </Stage>
            <div className="text-sm font-semibold text-white/80">Say “ready” when you are — or press it.</div>
            <Button label="Ready" color="mint" onClick={() => send("ready")} />
          </motion.section>
        )}

        {phase === "speaking" && (
          <motion.section key={`speaking-${state.round}`} {...swap} className="flex flex-col items-center gap-7">
            <Stage mood={mood} size={140}>
              {state.round === 2 && state.followup ? (
                <ThoughtBubble>{state.followup}</ThoughtBubble>
              ) : (
                <CoachBubble tone="paper" footnote={state.prompt && <InspiredBy prompt={state.prompt} />}>{state.prompt?.text}</CoachBubble>
              )}
            </Stage>

            <Countdown startedAt={state.waitingForClock ? null : state.timerStartedAt} totalSeconds={state.speakingSeconds} ended={state.timerEnded}>
              <Waveform
                stream={state.waitingForClock ? state.remoteStream : state.micStream}
                color={state.waitingForClock ? "#b8b8b8" : "#0b0b0b"}
                width={140} height={36} bars={16}
              />
            </Countdown>

            {!state.waitingForClock && !state.timerEnded && (
              <div className="flex flex-col items-center gap-3">
                <Button label="I'm done" size="md" onClick={() => send("done")} />
                <div className="text-sm font-semibold text-white/80">Or just say “I'm done”.</div>
              </div>
            )}
            {state.timerEnded && (
              <div className="display text-2xl text-white drop-shadow-[2px_2px_0_#0b0b0b]">Land the sentence — mic closes in a moment.</div>
            )}
          </motion.section>
        )}

        {phase === "thinking" && (
          <motion.section key="thinking" {...swap} className="flex flex-col items-center gap-6">
            <Stage mood="thinking" size={220}>
              <ThoughtBubble>Hm. The most interesting thing you said was…</ThoughtBubble>
            </Stage>
          </motion.section>
        )}

        {phase === "reviewing" && (
          <motion.section key="reviewing" {...swap} className="flex flex-col items-center gap-6">
            <Stage mood="thinking" size={220}>
              <ThoughtBubble>Counting every um. Checking for a point. Timing your pauses.</ThoughtBubble>
            </Stage>
          </motion.section>
        )}

        {(phase === "narrating" || phase === "ended") && (
          <motion.section key="results" {...swap} className="flex flex-col items-center gap-8">
            <Stage mood={mood} size={140}>
              <CoachBubble>
                {phase === "narrating" ? (state.results?.voice.summary ?? "Here's what I heard.") : "Same time tomorrow."}
              </CoachBubble>
            </Stage>
            {state.results ? <ResultsView r={state.results} /> : <div className="font-semibold text-white">Waiting for the board…</div>}
            <ProgressView sessions={history} streak={streak} />
            {phase === "ended" && <Button label="Go again" color="pop" onClick={reset} />}
          </motion.section>
        )}
      </AnimatePresence>

      {mock && (
        <Note white className="fixed bottom-4 right-4 p-2 text-xs font-bold">
          mock: {mock} — try ?mock=topics|briefing|waiting|speaking|thinking|followup|reviewing|results
        </Note>
      )}
    </div>
  );
}
