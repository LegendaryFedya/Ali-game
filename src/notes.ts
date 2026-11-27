export const LANES = 4;
export const LEAD_TIME = 2.0;
export const HIT_WINDOW = 0.15;
export const HOLD_MIN_DURATION = 0.1;
export const HOLD_RELEASE_WINDOW = 0.18;
export const SCORE_PER_HIT = 100;
export const SCORE_PER_RELEASE = 100;
export const COMBO_X2 = 10;
export const COMBO_X3 = 20;
export const MAX_HP = 100;
export const START_HP = 100;
export const HP_MISS = -10;
export const HP_HIT = 2;

export const LANE_KEYS = ["ArrowLeft", "ArrowDown", "ArrowUp", "ArrowRight"] as const;
export const LANE_DIRECTIONS: Array<[number, number]> = [
  [-1, 0],
  [0, 1],
  [0, -1],
  [1, 0],
];
export const LANE_COLORS = ["#f3727f", "#539df5", "#1ed760", "#ffa42b"];

export interface Note {
  time: number;
  lane: number;
  duration: number;
  hit: boolean;
  missed: boolean;
  holding: boolean;
  released: boolean;
  holdBroken: boolean;
}

const freshFlags = (): Pick<Note, "hit" | "missed" | "holding" | "released" | "holdBroken"> => ({
  hit: false,
  missed: false,
  holding: false,
  released: false,
  holdBroken: false,
});

export function noteIsHold(note: Note): boolean {
  return note.duration > HOLD_MIN_DURATION;
}

export function noteEnd(note: Note): number {
  return note.time + Math.max(0, note.duration);
}

export function parseNotes(text: string): Note[] {
  const notes: Note[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const parts = line.split(/\s+/);
    if (parts.length < 2) continue;
    const time = Number(parts[0]);
    const lane = Number.parseInt(parts[1], 10);
    if (!Number.isFinite(time) || !Number.isFinite(lane)) continue;
    const duration = parts.length >= 3 ? Math.max(0, Number(parts[2]) || 0) : 0;
    notes.push({
      time,
      lane: Math.max(0, Math.min(LANES - 1, lane)),
      duration,
      ...freshFlags(),
    });
  }
  notes.sort((a, b) => a.time - b.time);
  return notes;
}
