import { Penguin, type Mood } from "../components/Penguin";

/** ?mock=sheet — all penguin moods on one page, for design review. */
export function PenguinSheet() {
  const moods: Mood[] = ["idle", "talking", "listening", "thinking", "happy"];
  return (
    <div className="flex flex-wrap items-end justify-center gap-6">
      {moods.map((m) => (
        <div key={m} className="note note-white flex flex-col items-center p-4">
          <Penguin mood={m} size={150} />
          <div className="display mt-2 text-xl">{m}</div>
        </div>
      ))}
    </div>
  );
}
