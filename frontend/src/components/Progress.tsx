import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { HistoryEntry } from "../lib/types";
import { Note, Stamp } from "./Bits";

export function ProgressView({ sessions, streak }: { sessions: HistoryEntry[]; streak: number }) {
  const data = sessions.map((s) => ({
    date: new Date(s.started_at).toLocaleDateString(undefined, { month: "short", day: "numeric" }),
    score: s.overall,
  }));

  return (
    <Note title="Your line" tilt="tilt-l" className="w-full max-w-3xl" white>
      <div className="mb-3"><Stamp color="paper">{streak} day{streak === 1 ? "" : "s"} in a row</Stamp></div>
      {data.length < 2 ? (
        <div className="py-4 font-semibold">
          {data.length === 0 ? "Your first session starts the line." : "One more session and you'll see where it's going."}
        </div>
      ) : (
        <div className="h-44">
          <ResponsiveContainer>
            <LineChart data={data} margin={{ left: -24, right: 12, top: 8 }}>
              <XAxis dataKey="date" tick={{ fontSize: 12, fontWeight: 700, fill: "#0b0b0b" }} axisLine={{ stroke: "#0b0b0b", strokeWidth: 3 }} tickLine={false} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "#0b0b0b" }} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={{ border: "3px solid #0b0b0b", borderRadius: 0, fontWeight: 700 }} />
              <Line type="monotone" dataKey="score" stroke="#1d4ed8" strokeWidth={5} dot={{ r: 6, fill: "#f8e7a1", stroke: "#0b0b0b", strokeWidth: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </Note>
  );
}
