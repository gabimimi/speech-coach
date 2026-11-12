/** wpm -> words/second -> "metres per second" -> the animal that moves about that fast. */
const ANIMALS: { mps: number; name: string; verb: string }[] = [
  { mps: 0.05, name: "a garden snail", verb: "sliding" },
  { mps: 0.3, name: "a giant tortoise", verb: "plodding" },
  { mps: 0.7, name: "a penguin on land", verb: "waddling" },
  { mps: 1.0, name: "a duck on a mission", verb: "waddling" },
  { mps: 1.4, name: "a person out for a stroll", verb: "strolling" },
  { mps: 1.8, name: "a cat who heard the can opener", verb: "trotting" },
  { mps: 2.2, name: "a penguin underwater", verb: "swimming" },
  { mps: 2.7, name: "a person jogging", verb: "jogging" },
  { mps: 3.2, name: "a goat on a hillside", verb: "scrambling" },
  { mps: 3.8, name: "a chicken who means it", verb: "sprinting" },
  { mps: 4.5, name: "a squirrel with a plan", verb: "darting" },
  { mps: 5.5, name: "an elephant in a hurry", verb: "charging" },
];

export function paceAnimal(wpm: number): { mps: number; name: string; verb: string } {
  const mps = wpm / 60;
  const pick = ANIMALS.reduce((best, a) => (Math.abs(a.mps - mps) < Math.abs(best.mps - mps) ? a : best), ANIMALS[0]);
  return { ...pick, mps: Math.round(mps * 10) / 10 };
}
