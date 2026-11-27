import { AudioEngine } from "./audio";
import {
  COMBO_X2,
  COMBO_X3,
  HIT_WINDOW,
  HOLD_RELEASE_WINDOW,
  HP_HIT,
  HP_MISS,
  LANE_COLORS,
  LANE_DIRECTIONS,
  LANE_KEYS,
  LEAD_TIME,
  MAX_HP,
  Note,
  SCORE_PER_HIT,
  SCORE_PER_RELEASE,
  START_HP,
  noteEnd,
  noteIsHold,
  parseNotes,
} from "./notes";
import { Background3D } from "./three-bg";

const W = 1280;
const H = 720;
const LANE_AREA_WIDTH = 600;
const LANE_WIDTH = 150;
const LANE_LEFT = 340;
const HIT_LINE_Y = 590;
const SPAWN_Y = -60;
const NOTE_SIZE = 46;
const FLASH_TIME = 0.2;
const PERFECT_WINDOW = 0.05;
const PERFECT_COLOR = "#ffd75a";

const FPS_OPTIONS = [30, 60, 90, 120, 144, 165, 240, 0];
const BG_MODES = ["full", "half", "off"] as const;
type BgMode = (typeof BG_MODES)[number];
const BG_LABELS: Record<BgMode, string> = {
  full: "60 FPS",
  half: "30 FPS",
  off: "ВЫКЛ",
};

type State =
  | "menu"
  | "songs"
  | "scores"
  | "settings"
  | "playing"
  | "paused"
  | "pausedSettings"
  | "gameover"
  | "end";

interface RippleWave {
  x: number;
  y: number;
  h: number;
  s: number;
  v: number;
  radius: number;
  maxRadius: number;
  lifetime: number;
  life: number;
  width: number;
}

const $ = <T extends HTMLElement = HTMLElement>(id: string): T => document.getElementById(id) as T;

function hexToRgb(hex: string): [number, number, number] {
  const value = hex.replace("#", "");
  return [
    parseInt(value.slice(0, 2), 16),
    parseInt(value.slice(2, 4), 16),
    parseInt(value.slice(4, 6), 16),
  ];
}

function rgba(hex: string, alpha: number): string {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function brighten(hex: string, factor: number): string {
  const [r, g, b] = hexToRgb(hex).map((c) => Math.max(0, Math.min(255, Math.round(c * factor))));
  return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b
    .toString(16)
    .padStart(2, "0")}`;
}

function rgbToHsv(r: number, g: number, b: number): [number, number, number] {
  r /= 255;
  g /= 255;
  b /= 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const d = max - min;
  let h = 0;
  if (d !== 0) {
    if (max === r) h = ((g - b) / d) % 6;
    else if (max === g) h = (b - r) / d + 2;
    else h = (r - g) / d + 4;
    h /= 6;
    if (h < 0) h += 1;
  }
  return [h, max === 0 ? 0 : d / max, max];
}

function drawArrow(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  size: number,
  color: string,
  direction: [number, number],
  alpha = 1,
): void {
  const [dx, dy] = direction;
  const nx = -dy;
  const ny = dx;
  const shift = 0.225;
  const pt = (along: number, across: number): [number, number] => {
    const a = along - shift * size;
    return [cx + dx * a + nx * across, cy + dy * a + ny * across];
  };
  const polygon = [
    pt(size, 0),
    pt(size * 0.25, size * 0.55),
    pt(size * 0.25, size * 0.22),
    pt(-size * 0.55, size * 0.22),
    pt(-size * 0.55, -size * 0.22),
    pt(size * 0.25, -size * 0.22),
    pt(size * 0.25, -size * 0.55),
  ];
  ctx.beginPath();
  ctx.moveTo(polygon[0][0], polygon[0][1]);
  for (let i = 1; i < polygon.length; i++) ctx.lineTo(polygon[i][0], polygon[i][1]);
  ctx.closePath();
  ctx.fillStyle = rgba(color, alpha);
  ctx.fill();
  ctx.lineWidth = 1;
  ctx.strokeStyle = rgba(brighten(color, 1.2), alpha);
  ctx.stroke();
}

export interface GameOptions {
  field: HTMLCanvasElement;
  bg: Background3D;
  onQuit: () => void;
}

export class Game {
  readonly audio: AudioEngine;
  fpsLimit = 144;
  bgMode: BgMode = "full";
  noHp = true;
  musicVolume = 0.7;
  sfxVolume = 0.7;
  showFps = false;

  private readonly fieldCtx: CanvasRenderingContext2D;
  private readonly laneCache: HTMLCanvasElement;
  private readonly bg: Background3D;
  private readonly onQuit: () => void;

  private state: State = "menu";
  private songs: string[] = [];
  private menuIndex = 0;
  private menuSongIndex = 0;
  private settingsIndex = 0;
  private bestScore = 0;

  private notes: Note[] = [];
  private active: Note[] = [];
  private nextIndex = 0;
  private score = 0;
  private combo = 0;
  private hp = START_HP;
  private flash = [0, 0, 0, 0];
  private waves: RippleWave[] = [];
  private held = new Set<number>();
  private songTime = 0;
  private lastNoteTime = 0;
  private useAudio = false;
  private fallbackStart = 0;
  private fallbackElapsed = 0;
  private fallbackPaused = false;
  private loading = false;

  private bgAccum = 0;
  private fpsValue = 0;
  private fpsFrames = 0;
  private fpsWindowStart = 0;
  private hudScore = -1;
  private hudCombo = -1;
  private hudHp = -1;
  private hudMult = -1;

  private readonly screens: Record<string, HTMLElement> = {
    menu: $("screen-menu"),
    songs: $("screen-songs"),
    scores: $("screen-scores"),
    settings: $("screen-settings"),
    pause: $("screen-pause"),
    end: $("screen-end"),
  };
  private readonly menuButtons: HTMLButtonElement[] = [];
  private readonly settingsRows: HTMLElement[] = Array.from(
    document.querySelectorAll<HTMLElement>(".setting-row"),
  );

  private readonly scoreEl = $("score-value");
  private readonly comboCountEl = $("combo-count");
  private readonly comboMultEl = $("combo-mult");
  private readonly hpNormalEl = $("hp-normal");
  private readonly hpValueEl = $("hp-value");
  private readonly hpFillEl = $("hp-fill");
  private readonly noHpBadgeEl = $("no-hp-badge");
  private readonly songListEl = $("song-list");
  private readonly songCurrentEl = $("song-current");
  private readonly bestScoreEl = $("best-score");
  private readonly endTitleEl = $("end-title");
  private readonly endLinesEl = $("end-lines");
  private readonly settingsBackEl = $("settings-back");
  private readonly fpsEl = $("fps");
  private readonly fpsValueEl = $("fps-value");
  private readonly loadingEl = $("loading");
  private readonly loadingTextEl = $("loading-text");
  private readonly toastEl = $("toast");
  private readonly musicVolumeEl = $<HTMLInputElement>("music-volume");
  private readonly sfxVolumeEl = $<HTMLInputElement>("sfx-volume");
  private readonly musicVolumeTextEl = $("music-volume-text");
  private readonly sfxVolumeTextEl = $("sfx-volume-text");
  private readonly fpsSelect = $<HTMLSelectElement>("fps-select");
  private readonly bgSelect = $<HTMLSelectElement>("bg-select");
  private readonly modeToggle = $<HTMLButtonElement>("mode-toggle");
  private toastTimer = 0;

  constructor(opts: GameOptions) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    opts.field.width = Math.round(W * dpr);
    opts.field.height = Math.round(H * dpr);
    const fieldCtx = opts.field.getContext("2d") as CanvasRenderingContext2D;
    fieldCtx.scale(dpr, dpr);
    this.fieldCtx = fieldCtx;
    this.bg = opts.bg;
    this.onQuit = opts.onQuit;
    this.laneCache = this.buildLaneCache();
    this.audio = new AudioEngine();
    this.loadSettings();
    this.bestScore = Number(localStorage.getItem("alistar.bestScore") ?? 0) || 0;
    this.audio.setMusicVolume(this.musicVolume);
    this.audio.setSfxVolume(this.sfxVolume);
    void this.audio.loadHit("/assets/hit.wav");
    this.initDom();
    this.applyBgMode();
    this.setState("menu");
    void this.loadSongs();
    document.addEventListener("pointerdown", () => void this.audio.unlock(), { once: true });
  }

  // ---------------------------------------------------------------- settings

  private loadSettings(): void {
    try {
      const raw = localStorage.getItem("alistar.settings");
      if (raw) {
        const s = JSON.parse(raw) as Record<string, unknown>;
        if (typeof s.fpsLimit === "number" && FPS_OPTIONS.includes(s.fpsLimit)) {
          this.fpsLimit = s.fpsLimit;
        }
        if (typeof s.bgMode === "string" && (BG_MODES as readonly string[]).includes(s.bgMode)) {
          this.bgMode = s.bgMode as BgMode;
        }
        if (typeof s.noHp === "boolean") this.noHp = s.noHp;
        if (typeof s.musicVolume === "number") this.musicVolume = Math.max(0, Math.min(1, s.musicVolume));
        if (typeof s.sfxVolume === "number") this.sfxVolume = Math.max(0, Math.min(1, s.sfxVolume));
      }
    } catch {
      /* defaults */
    }
  }

  private saveSettings(): void {
    localStorage.setItem(
      "alistar.settings",
      JSON.stringify({
        fpsLimit: this.fpsLimit,
        bgMode: this.bgMode,
        noHp: this.noHp,
        musicVolume: this.musicVolume,
        sfxVolume: this.sfxVolume,
      }),
    );
  }

  // --------------------------------------------------------------------- DOM

  private initDom(): void {
    document.querySelectorAll<HTMLButtonElement>(".menu-btn").forEach((btn) => {
      this.menuButtons.push(btn);
      btn.addEventListener("click", () => {
        this.menuIndex = Number(btn.dataset.menuIndex ?? 0);
        this.updateMenuSelection();
        this.activateMenu();
      });
    });

    this.fpsSelect.innerHTML = "";
    for (const value of FPS_OPTIONS) {
      const option = document.createElement("option");
      option.value = String(value);
      option.textContent = value === 0 ? "Без лимита" : `${value} FPS`;
      this.fpsSelect.append(option);
    }
    this.fpsSelect.addEventListener("change", () => {
      this.fpsLimit = Number(this.fpsSelect.value);
      this.saveSettings();
    });

    this.bgSelect.innerHTML = "";
    for (const mode of BG_MODES) {
      const option = document.createElement("option");
      option.value = mode;
      option.textContent = BG_LABELS[mode];
      this.bgSelect.append(option);
    }
    this.bgSelect.addEventListener("change", () => {
      this.bgMode = this.bgSelect.value as BgMode;
      this.applyBgMode();
      this.saveSettings();
    });

    this.modeToggle.addEventListener("click", () => {
      this.noHp = !this.noHp;
      this.updateSettingsUI();
      this.updateHud(true);
      this.saveSettings();
    });

    this.musicVolumeEl.addEventListener("input", () => {
      this.setMusicVolume(Number(this.musicVolumeEl.value) / 100);
    });
    this.sfxVolumeEl.addEventListener("input", () => {
      this.setSfxVolume(Number(this.sfxVolumeEl.value) / 100);
    });

    for (const row of this.settingsRows) {
      row.addEventListener("click", () => {
        this.settingsIndex = Number(row.dataset.row ?? 0);
        this.updateSettingsFocus();
      });
    }

    $("pause-settings").addEventListener("click", () => this.openSettings(true));
    $("pause-menu").addEventListener("click", () => this.backToMenu());

    document.addEventListener("keydown", (e) => this.onKeyDown(e));
    document.addEventListener("keyup", (e) => this.onKeyUp(e));
    document.addEventListener("contextmenu", (e) => e.preventDefault());
    this.fpsEl.classList.toggle("hidden", !this.showFps);
  }

  private setMusicVolume(value: number): void {
    this.musicVolume = Math.max(0, Math.min(1, value));
    this.audio.setMusicVolume(this.musicVolume);
    this.musicVolumeEl.value = String(Math.round(this.musicVolume * 100));
    this.musicVolumeTextEl.textContent = `${Math.round(this.musicVolume * 100)}%`;
    this.paintSlider(this.musicVolumeEl);
    this.saveSettings();
  }

  private setSfxVolume(value: number): void {
    this.sfxVolume = Math.max(0, Math.min(1, value));
    this.audio.setSfxVolume(this.sfxVolume);
    this.sfxVolumeEl.value = String(Math.round(this.sfxVolume * 100));
    this.sfxVolumeTextEl.textContent = `${Math.round(this.sfxVolume * 100)}%`;
    this.paintSlider(this.sfxVolumeEl);
    this.saveSettings();
  }

  private paintSlider(slider: HTMLInputElement): void {
    const pct = Number(slider.value);
    slider.style.background = `linear-gradient(to right, var(--accent) 0%, var(--accent) ${pct}%, var(--surface) ${pct}%, var(--surface) 100%)`;
  }

  private openSettings(fromPause: boolean): void {
    this.settingsIndex = 0;
    this.setState(fromPause ? "pausedSettings" : "settings");
  }

  // ------------------------------------------------------------------ screens

  private setState(state: State): void {
    this.state = state;
    if (document.activeElement instanceof HTMLElement && document.activeElement.tagName === "BUTTON") {
      document.activeElement.blur();
    }
    const screenId: Record<State, string | null> = {
      menu: "menu",
      songs: "songs",
      scores: "scores",
      settings: "settings",
      playing: null,
      paused: "pause",
      pausedSettings: "settings",
      gameover: "end",
      end: "end",
    };
    for (const [id, element] of Object.entries(this.screens)) {
      element.classList.toggle("active", id === screenId[state]);
    }
    if (state === "menu") this.updateMenuSelection();
    if (state === "songs") this.updateSongSelection();
    if (state === "scores") this.bestScoreEl.textContent = String(this.bestScore);
    if (state === "settings" || state === "pausedSettings") {
      this.settingsBackEl.textContent =
        state === "pausedSettings" ? "ESC — НАЗАД К ПАУЗЕ" : "ESC — НАЗАД";
      this.updateSettingsUI();
    }
    if (state === "gameover" || state === "end") this.updateEndScreen();
  }

  private updateMenuSelection(): void {
    this.menuButtons.forEach((btn, i) => btn.classList.toggle("selected", i === this.menuIndex));
  }

  private updateSongSelection(): void {
    const rows = Array.from(this.songListEl.children) as HTMLElement[];
    rows.forEach((row, i) => row.classList.toggle("selected", i === this.menuSongIndex));
    const total = this.songs.length;
    if (total === 0) {
      this.songCurrentEl.textContent = "Песни не найдены в assets/";
      return;
    }
    const idx = this.menuSongIndex % total;
    this.songCurrentEl.textContent = `ВЫБРАНО: ${this.songs[idx]}   (${idx + 1}/${total})`;
    rows[idx]?.scrollIntoView({ block: "nearest" });
  }

  private updateSettingsFocus(): void {
    this.settingsRows.forEach((row) => {
      row.classList.toggle("focused", Number(row.dataset.row ?? 0) === this.settingsIndex);
    });
  }

  private updateSettingsUI(): void {
    this.fpsSelect.value = String(this.fpsLimit);
    this.bgSelect.value = this.bgMode;
    this.modeToggle.textContent = this.noHp ? "БЕЗ HP" : "С HP";
    this.musicVolumeEl.value = String(Math.round(this.musicVolume * 100));
    this.sfxVolumeEl.value = String(Math.round(this.sfxVolume * 100));
    this.musicVolumeTextEl.textContent = `${Math.round(this.musicVolume * 100)}%`;
    this.sfxVolumeTextEl.textContent = `${Math.round(this.sfxVolume * 100)}%`;
    this.paintSlider(this.musicVolumeEl);
    this.paintSlider(this.sfxVolumeEl);
    this.updateSettingsFocus();
  }

  private updateEndScreen(): void {
    const over = this.state === "gameover";
    this.endTitleEl.textContent = over ? "GAME OVER" : "ПЕСНЯ ЗАКОНЧИЛАСЬ";
    this.endTitleEl.className = `title ${over ? "game-over" : "song-end"}`;
    this.endLinesEl.innerHTML = `<div>Счёт: ${this.score}&nbsp;&nbsp;&nbsp;Рекорд: ${this.bestScore}</div>`;
  }

  // -------------------------------------------------------------------- songs

  private async loadSongs(): Promise<void> {
    try {
      const response = await fetch("/songs.json");
      if (!response.ok) throw new Error(`songs ${response.status}`);
      const data = (await response.json()) as Array<{ file?: string }>;
      this.songs = data.map((s) => s.file).filter((f): f is string => !!f);
    } catch {
      this.songs = ["music.mp3"];
    }

    this.songListEl.innerHTML = "";
    this.songs.forEach((file, index) => {
      const row = document.createElement("div");
      row.className = "song-row";
      const dot = document.createElement("span");
      dot.className = "dot";
      const name = document.createElement("span");
      name.textContent = file;
      row.append(dot, name);
      row.addEventListener("click", () => {
        this.menuSongIndex = index;
        this.updateSongSelection();
      });
      this.songListEl.append(row);
    });
    this.updateSongSelection();
  }

  private selectedSong(): string {
    return this.songs[this.menuSongIndex % Math.max(1, this.songs.length)] ?? "music.mp3";
  }

  private async loadChart(songFile: string): Promise<Note[]> {
    const stem = songFile.replace(/\.[^.]+$/, "");
    const urls = [`/${encodeURIComponent(stem)}.txt`, "/notes.txt"];
    for (const url of urls) {
      try {
        const response = await fetch(url);
        if (!response.ok) continue;
        const text = await response.text();
        if (!text || /^\s*<!doctype/i.test(text) || /^\s*<html/i.test(text)) continue;
        return parseNotes(text);
      } catch {
        /* try next */
      }
    }
    return [];
  }

  // ------------------------------------------------------------------ control

  private async startGame(): Promise<void> {
    if (this.loading) return;
    this.loading = true;
    this.showLoading("ЗАГРУЗКА…");
    const song = this.selectedSong();
    await this.audio.unlock();
    let chart: Note[] = [];
    try {
      chart = await this.loadChart(song);
    } catch {
      chart = [];
    }
    let buffer: AudioBuffer | null = null;
    try {
      buffer = await this.audio.load(`/assets/${encodeURIComponent(song)}`);
    } catch {
      this.notify("Не удалось загрузить музыку");
    }
    this.allNotesReady(chart);
    this.useAudio = !!buffer;
    this.fallbackElapsed = 0;
    this.fallbackPaused = false;
    this.fallbackStart = performance.now();
    this.audio.stop();
    if (buffer) this.audio.play(buffer, 0);
    this.hideLoading();
    this.loading = false;
    this.setState("playing");
  }

  private allNotesReady(chart: Note[]): void {
    this.notes = chart.map((n) => ({ ...n }));
    this.active = [];
    this.nextIndex = 0;
    this.score = 0;
    this.combo = 0;
    this.hp = START_HP;
    this.flash = [0, 0, 0, 0];
    this.waves = [];
    this.held.clear();
    this.songTime = 0;
    this.lastNoteTime = this.notes.length
      ? Math.max(...this.notes.map(noteEnd))
      : Math.max(0, this.audio.duration());
    this.updateHud(true);
  }

  private pause(): void {
    if (this.state !== "playing") return;
    if (this.useAudio) this.audio.pause();
    else {
      this.fallbackElapsed += (performance.now() - this.fallbackStart) / 1000;
      this.fallbackPaused = true;
    }
    this.setState("paused");
  }

  private resume(): void {
    if (this.state !== "paused") return;
    if (this.useAudio) this.audio.resume();
    else {
      this.fallbackStart = performance.now();
      this.fallbackPaused = false;
    }
    this.setState("playing");
  }

  private togglePause(): void {
    if (this.state === "playing") this.pause();
    else if (this.state === "paused") this.resume();
  }

  private backToMenu(): void {
    this.audio.stop();
    this.useAudio = false;
    this.notes = [];
    this.active = [];
    this.waves = [];
    this.setState("menu");
  }

  private endGame(kind: "gameover" | "end"): void {
    if (this.state !== "playing") return;
    this.audio.stop();
    this.useAudio = false;
    if (this.score > this.bestScore) {
      this.bestScore = this.score;
      localStorage.setItem("alistar.bestScore", String(this.bestScore));
    }
    this.setState(kind);
  }

  private activateMenu(): void {
    switch (this.menuIndex) {
      case 0:
        void this.startGame();
        break;
      case 1:
        this.setState("songs");
        break;
      case 2:
        this.bestScoreEl.textContent = String(this.bestScore);
        this.setState("scores");
        break;
      case 3:
        this.openSettings(false);
        break;
    }
  }

  // -------------------------------------------------------------------- input

  private onKeyDown(e: KeyboardEvent): void {
    void this.audio.unlock();
    if (e.repeat) return;
    const tag = (e.target as HTMLElement | null)?.tagName;
    const isForm = tag === "INPUT" || tag === "SELECT";

    if (e.ctrlKey && e.key.toLowerCase() === "f") {
      e.preventDefault();
      this.showFps = !this.showFps;
      this.fpsEl.classList.toggle("hidden", !this.showFps);
      return;
    }

    // Нативным полям не мешаем: они сами обрабатывают Enter/Space/стрелки.
    if (isForm && [" ", "Enter", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) {
      return;
    }

    if (e.key === "Escape") {
      e.preventDefault();
      this.handleEscape();
      return;
    }

    if (e.key === " " || e.key === "Enter") {
      e.preventDefault();
      this.handleConfirm();
      return;
    }

    if (e.key === "PageUp" && this.state === "songs") {
      e.preventDefault();
      this.selectSong(-5);
      return;
    }
    if (e.key === "PageDown" && this.state === "songs") {
      e.preventDefault();
      this.selectSong(5);
      return;
    }

    if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) {
      if (isForm) return;
      e.preventDefault();
      this.handleArrow(e.key);
      return;
    }

    if (this.state === "settings" || this.state === "pausedSettings") {
      if (e.key === "[") this.setMusicVolume(this.musicVolume - 0.05);
      else if (e.key === "]") this.setMusicVolume(this.musicVolume + 0.05);
      else if (e.key === "-") this.setSfxVolume(this.sfxVolume - 0.05);
      else if (e.key === "=") this.setSfxVolume(this.sfxVolume + 0.05);
      return;
    }

    if (this.state === "paused") {
      if (e.key.toLowerCase() === "s") this.openSettings(true);
      else if (e.key.toLowerCase() === "m") this.backToMenu();
    }
  }

  private onKeyUp(e: KeyboardEvent): void {
    if (this.state === "playing") {
      const index = LANE_KEYS.indexOf(e.key as (typeof LANE_KEYS)[number]);
      if (index >= 0) this.releaseLane(index);
    } else {
      const index = LANE_KEYS.indexOf(e.key as (typeof LANE_KEYS)[number]);
      if (index >= 0) this.held.delete(index);
    }
  }

  private handleEscape(): void {
    if (document.activeElement instanceof HTMLSelectElement) {
      document.activeElement.blur();
      return;
    }
    switch (this.state) {
      case "pausedSettings":
        this.setState("paused");
        break;
      case "playing":
      case "paused":
        this.togglePause();
        break;
      case "gameover":
      case "end":
        this.backToMenu();
        break;
      case "songs":
      case "scores":
      case "settings":
        this.setState("menu");
        break;
      case "menu":
        this.onQuit();
        break;
    }
  }

  private handleConfirm(): void {
    switch (this.state) {
      case "menu":
        this.activateMenu();
        break;
      case "songs":
        void this.startGame();
        break;
      case "paused":
        this.resume();
        break;
      case "playing":
        void this.startGame();
        break;
      case "gameover":
      case "end":
        void this.startGame();
        break;
      case "settings":
      case "pausedSettings":
        if (this.settingsIndex === 0) this.showPicker(this.fpsSelect);
        else if (this.settingsIndex === 1) this.showPicker(this.bgSelect);
        else if (this.settingsIndex === 2) {
          this.noHp = !this.noHp;
          this.updateSettingsUI();
          this.updateHud(true);
          this.saveSettings();
        }
        break;
    }
  }

  private showPicker(select: HTMLSelectElement): void {
    try {
      (select as HTMLSelectElement & { showPicker?: () => void }).showPicker?.();
    } catch {
      select.focus();
    }
  }

  private handleArrow(key: string): void {
    const isDown = key === "ArrowDown";
    const isUp = key === "ArrowUp";
    const isLeft = key === "ArrowLeft";
    const isRight = key === "ArrowRight";

    if (this.state === "playing") {
      const index = LANE_KEYS.indexOf(key as (typeof LANE_KEYS)[number]);
      if (index >= 0) this.pressLane(index);
      return;
    }

    if (this.state === "menu") {
      if (isUp || isDown) {
        this.menuIndex = (this.menuIndex + (isDown ? 1 : -1) + this.menuButtons.length) %
          this.menuButtons.length;
        this.updateMenuSelection();
      } else if (isLeft || isRight) {
        this.noHp = !this.noHp;
        this.saveSettings();
      }
      return;
    }

    if (this.state === "songs") {
      if (isUp || isDown) this.selectSong(isDown ? 1 : -1);
      return;
    }

    if (this.state === "settings" || this.state === "pausedSettings") {
      if (isUp || isDown) {
        this.settingsIndex = (this.settingsIndex + (isDown ? 1 : -1) + this.settingsRows.length) %
          this.settingsRows.length;
        this.updateSettingsFocus();
      } else {
        this.adjustSetting(isRight ? 1 : -1);
      }
    }
  }

  private selectSong(delta: number): void {
    if (!this.songs.length) return;
    this.menuSongIndex = (this.menuSongIndex + delta) % this.songs.length;
    if (this.menuSongIndex < 0) this.menuSongIndex += this.songs.length;
    this.updateSongSelection();
  }

  private adjustSetting(delta: number): void {
    switch (this.settingsIndex) {
      case 0: {
        const index = FPS_OPTIONS.indexOf(this.fpsLimit);
        this.fpsLimit = FPS_OPTIONS[(index + delta + FPS_OPTIONS.length) % FPS_OPTIONS.length];
        this.fpsSelect.value = String(this.fpsLimit);
        this.saveSettings();
        break;
      }
      case 1: {
        const index = BG_MODES.indexOf(this.bgMode);
        this.bgMode = BG_MODES[(index + delta + BG_MODES.length) % BG_MODES.length];
        this.bgSelect.value = this.bgMode;
        this.applyBgMode();
        this.saveSettings();
        break;
      }
      case 2:
        this.noHp = !this.noHp;
        this.updateSettingsUI();
        this.updateHud(true);
        this.saveSettings();
        break;
      case 3:
        this.setMusicVolume(this.musicVolume + delta * 0.05);
        break;
      case 4:
        this.setSfxVolume(this.sfxVolume + delta * 0.05);
        break;
    }
  }

  private applyBgMode(): void {
    this.bgAccum = 0;
    this.bg.setVisible(this.bgMode !== "off");
  }

  private pressLane(lane: number): void {
    if (this.state !== "playing") return;
    this.held.add(lane);
    this.flash[lane] = FLASH_TIME;
    const t = this.songTime;
    const candidates = this.active.filter(
      (n) =>
        !n.hit &&
        !n.missed &&
        n.lane === lane &&
        Math.abs(t - n.time) <= HIT_WINDOW,
    );
    let perfect = false;
    if (candidates.length) {
      const note = candidates.reduce((a, b) => (Math.abs(t - a.time) <= Math.abs(t - b.time) ? a : b));
      perfect = Math.abs(t - note.time) <= PERFECT_WINDOW;
      note.hit = true;
      this.combo += 1;
      this.score += SCORE_PER_HIT * this.multiplier();
      if (!this.noHp) this.hp = Math.min(MAX_HP, this.hp + HP_HIT);
      this.flash[lane] = FLASH_TIME;
      if (noteIsHold(note)) note.holding = true;
      this.audio.playHit();
    } else {
      this.registerMiss();
    }
    this.spawnWave(lane, perfect);
  }

  private releaseLane(lane: number): void {
    if (this.state !== "playing") {
      this.held.delete(lane);
      return;
    }
    this.held.delete(lane);
    this.flash[lane] = FLASH_TIME;
    const t = this.songTime;
    const candidates = this.active.filter(
      (n) => noteIsHold(n) && n.lane === lane && n.hit && n.holding && !n.released && !n.holdBroken,
    );
    if (!candidates.length) return;
    const note = candidates.reduce((a, b) =>
      Math.abs(t - noteEnd(a)) <= Math.abs(t - noteEnd(b)) ? a : b,
    );
    note.holding = false;
    if (Math.abs(t - noteEnd(note)) <= HOLD_RELEASE_WINDOW) {
      note.released = true;
      this.combo += 1;
      this.score += SCORE_PER_RELEASE * this.multiplier();
      if (!this.noHp) this.hp = Math.min(MAX_HP, this.hp + HP_HIT);
      this.audio.playHit();
    } else {
      note.holdBroken = true;
      note.missed = true;
      this.registerMiss();
    }
  }

  private registerMiss(): void {
    this.combo = 0;
    if (this.noHp) return;
    this.hp = Math.max(0, this.hp + HP_MISS);
    if (this.hp <= 0 && this.state === "playing") this.endGame("gameover");
  }

  private multiplier(): number {
    if (this.combo >= COMBO_X3) return 3;
    if (this.combo >= COMBO_X2) return 2;
    return 1;
  }

  // ------------------------------------------------------------------- update

  private currentSongTime(): number {
    if (this.useAudio) return this.audio.time();
    if (this.fallbackPaused) return this.fallbackElapsed;
    return this.fallbackElapsed + (performance.now() - this.fallbackStart) / 1000;
  }

  private update(dt: number): void {
    this.updateEffects(dt);
    if (this.state !== "playing") return;
    const t = this.currentSongTime();
    this.songTime = t;

    while (this.nextIndex < this.notes.length && this.notes[this.nextIndex].time - LEAD_TIME <= t) {
      this.active.push(this.notes[this.nextIndex]);
      this.nextIndex += 1;
    }

    const stillActive: Note[] = [];
    for (const note of this.active) {
      if (noteIsHold(note)) {
        const start = note.time;
        const end = noteEnd(note);
        if (!note.hit && !note.missed && t > start + HIT_WINDOW) {
          note.missed = true;
          this.registerMiss();
          if (this.state !== "playing") break;
        }
        if (note.hit && note.holding && !note.released && t > end + HOLD_RELEASE_WINDOW) {
          note.holding = false;
          note.holdBroken = true;
          note.missed = true;
          this.registerMiss();
          if (this.state !== "playing") break;
        }
        if (t > end + LEAD_TIME) continue;
        stillActive.push(note);
        continue;
      }

      if (note.hit) continue;
      if (!note.missed && t > note.time + HIT_WINDOW) {
        note.missed = true;
        this.registerMiss();
        if (this.state !== "playing") break;
      }
      if (t > note.time + LEAD_TIME) continue;
      stillActive.push(note);
    }
    this.active = stillActive;

    if (this.state === "playing" && this.nextIndex >= this.notes.length && this.active.length === 0) {
      const audioBusy = this.useAudio && this.audio.isPlaying() && t < this.audio.duration() - 0.05;
      if (!audioBusy && t >= this.lastNoteTime + 0.5) this.endGame("end");
    }
  }

  private updateEffects(dt: number): void {
    for (let i = 0; i < this.flash.length; i++) {
      if (this.flash[i] > 0) this.flash[i] = Math.max(0, this.flash[i] - dt);
    }
    for (const wave of this.waves) {
      wave.life += dt;
      const p = Math.min(1, wave.life / wave.lifetime);
      wave.radius = 10 + (wave.maxRadius - 10) * (1 - (1 - p) ** 2);
    }
    this.waves = this.waves.filter((w) => w.life < w.lifetime);
  }

  // -------------------------------------------------------------------- waves

  private spawnWave(lane: number, perfect: boolean): void {
    const x = LANE_LEFT + lane * LANE_WIDTH + LANE_WIDTH / 2;
    const color = perfect ? PERFECT_COLOR : LANE_COLORS[lane];
    const [r, g, b] = hexToRgb(color);
    const [h, s, v] = rgbToHsv(r, g, b);
    const scale = perfect ? 1.35 : 1;
    this.waves.push({
      x,
      y: HIT_LINE_Y,
      h,
      s,
      v,
      radius: 10,
      maxRadius: 170 * scale,
      lifetime: 0.72,
      life: 0,
      width: 3,
    });
    this.waves.push({
      x,
      y: HIT_LINE_Y,
      h,
      s,
      v,
      radius: 10,
      maxRadius: 170 * 0.65 * scale,
      lifetime: 0.48,
      life: 0,
      width: 5,
    });
  }

  private drawWaves(ctx: CanvasRenderingContext2D): void {
    for (const wave of this.waves) {
      const t = Math.min(1, wave.life / wave.lifetime);
      const alpha = 230 * (1 - t) ** 1.5;
      if (alpha <= 0) continue;
      for (let i = 0; i < 3; i++) {
        const radius = wave.radius - i * (4 + wave.radius * 0.08);
        const a = alpha - i * 70;
        if (radius <= 0 || a <= 0) continue;
        const hue = (wave.h + i * 0.05 + 0.2 * t) % 1;
        ctx.beginPath();
        ctx.arc(wave.x, wave.y, radius, 0, Math.PI * 2);
        ctx.lineWidth = wave.width;
        ctx.strokeStyle = `hsla(${hue * 360}, ${wave.s * 100}%, ${wave.v * 100}%, ${a / 255})`;
        ctx.stroke();
      }
    }
  }

  // --------------------------------------------------------------------- draw

  private buildLaneCache(): HTMLCanvasElement {
    const cache = document.createElement("canvas");
    cache.width = W;
    cache.height = H;
    const ctx = cache.getContext("2d") as CanvasRenderingContext2D;
    ctx.fillStyle = "rgba(24, 24, 24, 0.72)";
    ctx.fillRect(LANE_LEFT, 0, LANE_AREA_WIDTH, H);
    for (let lane = 0; lane < 4; lane++) {
      const x = LANE_LEFT + lane * LANE_WIDTH;
      ctx.fillStyle = rgba(LANE_COLORS[lane], 0.04);
      ctx.fillRect(x, 0, LANE_WIDTH, H);
      ctx.strokeStyle = rgba(LANE_COLORS[lane], 0.16);
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x + 0.5, 0);
      ctx.lineTo(x + 0.5, H);
      ctx.stroke();
    }
    ctx.strokeStyle = "rgba(24, 24, 24, 0.8)";
    ctx.beginPath();
    ctx.moveTo(LANE_LEFT + LANE_AREA_WIDTH - 0.5, 0);
    ctx.lineTo(LANE_LEFT + LANE_AREA_WIDTH - 0.5, H);
    ctx.stroke();

    ctx.strokeStyle = "rgba(255, 255, 255, 0.16)";
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.moveTo(LANE_LEFT, HIT_LINE_Y);
    ctx.lineTo(LANE_LEFT + LANE_AREA_WIDTH, HIT_LINE_Y);
    ctx.stroke();
    ctx.strokeStyle = "rgba(255, 255, 255, 0.86)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(LANE_LEFT, HIT_LINE_Y);
    ctx.lineTo(LANE_LEFT + LANE_AREA_WIDTH, HIT_LINE_Y);
    ctx.stroke();
    return cache;
  }

  private drawField(): void {
    const ctx = this.fieldCtx;
    ctx.clearRect(0, 0, W, H);
    ctx.drawImage(this.laneCache, 0, 0);

    // flashes
    for (let lane = 0; lane < 4; lane++) {
      const f = this.flash[lane];
      if (f <= 0) continue;
      const ratio = f / FLASH_TIME;
      const x = LANE_LEFT + lane * LANE_WIDTH;
      ctx.fillStyle = rgba(LANE_COLORS[lane], 0.3 * ratio);
      ctx.fillRect(x, 0, LANE_WIDTH, H);
      ctx.fillStyle = rgba(LANE_COLORS[lane], 0.6 * ratio);
      ctx.fillRect(x, HIT_LINE_Y - 8, LANE_WIDTH, 16);
    }

    // receptors
    for (let lane = 0; lane < 4; lane++) {
      const x = LANE_LEFT + lane * LANE_WIDTH + LANE_WIDTH / 2;
      const flash = this.flash[lane];
      const color =
        flash > 0
          ? brighten(LANE_COLORS[lane], 0.5 + 0.5 * (flash / FLASH_TIME))
          : brighten(LANE_COLORS[lane], 0.35);
      ctx.beginPath();
      ctx.arc(x, HIT_LINE_Y, NOTE_SIZE / 2 + 4, 0, Math.PI * 2);
      ctx.lineWidth = 3;
      ctx.strokeStyle = rgba(color, 0.86);
      ctx.stroke();
      drawArrow(ctx, x, HIT_LINE_Y, NOTE_SIZE * 0.62, color, LANE_DIRECTIONS[lane] as [number, number], 0.8);
    }

    this.drawWaves(ctx);

    // notes
    for (const note of this.active) {
      const x = LANE_LEFT + note.lane * LANE_WIDTH + LANE_WIDTH / 2;
      const color = LANE_COLORS[note.lane];
      const headProgress = (this.songTime - (note.time - LEAD_TIME)) / LEAD_TIME;
      const headY = SPAWN_Y + headProgress * (HIT_LINE_Y - SPAWN_Y);

      if (noteIsHold(note)) {
        if (note.released || note.holdBroken) continue;
        if (note.missed && !note.holding) continue;
        const tailProgress = (this.songTime - (noteEnd(note) - LEAD_TIME)) / LEAD_TIME;
        const tailY = SPAWN_Y + tailProgress * (HIT_LINE_Y - SPAWN_Y);
        const top = Math.min(headY, tailY);
        const bottom = Math.max(headY, tailY);
        const barW = (NOTE_SIZE * 2) / 3;
        ctx.fillStyle = rgba(color, 0.47);
        ctx.fillRect(x - barW / 2, top, barW, Math.max(2, bottom - top));
        ctx.strokeStyle = rgba(color, 0.78);
        ctx.lineWidth = 2;
        ctx.strokeRect(x - barW / 2, top, barW, Math.max(2, bottom - top));
        if (!note.released) {
          ctx.beginPath();
          ctx.arc(x, tailY, NOTE_SIZE / 2, 0, Math.PI * 2);
          ctx.fillStyle = rgba(color, 0.9);
          ctx.fill();
          ctx.strokeStyle = "rgba(255, 255, 255, 0.8)";
          ctx.lineWidth = 2;
          ctx.stroke();
        }
        if (note.holding) {
          ctx.fillStyle = rgba(color, 0.35);
          ctx.fillRect(x - NOTE_SIZE, HIT_LINE_Y - 10, NOTE_SIZE * 2, 20);
        }
        if (!note.hit) {
          if (headY < -NOTE_SIZE || headY > H + NOTE_SIZE) continue;
          ctx.beginPath();
          ctx.arc(x, headY, NOTE_SIZE, 0, Math.PI * 2);
          ctx.fillStyle = rgba(color, 0.27);
          ctx.fill();
          drawArrow(ctx, x, headY, NOTE_SIZE, color, LANE_DIRECTIONS[note.lane] as [number, number]);
        }
        continue;
      }

      if (note.hit || note.missed) continue;
      if (headY < -NOTE_SIZE || headY > H + NOTE_SIZE) continue;
      ctx.beginPath();
      ctx.arc(x, headY, NOTE_SIZE, 0, Math.PI * 2);
      ctx.fillStyle = rgba(color, 0.27);
      ctx.fill();
      drawArrow(ctx, x, headY, NOTE_SIZE, color, LANE_DIRECTIONS[note.lane] as [number, number]);
    }
  }

  private renderBackground(dt: number): void {
    if (this.bgMode === "off" || !this.bg.isReady) return;
    if (this.bgMode === "half") {
      this.bgAccum += dt;
      if (this.bgAccum < 1 / 30) return;
      this.bg.render(Math.min(0.1, this.bgAccum));
      this.bgAccum = 0;
    } else {
      this.bg.render(dt);
    }
  }

  private updateHud(force = false): void {
    if (force || this.hudScore !== this.score) {
      this.scoreEl.textContent = String(this.score);
      this.hudScore = this.score;
    }
    const mult = this.multiplier();
    if (force || this.hudCombo !== this.combo || this.hudMult !== mult) {
      this.comboCountEl.textContent = String(this.combo);
      this.comboMultEl.textContent = `×${mult}`;
      this.comboMultEl.style.color = mult > 1 ? "var(--accent)" : "var(--text)";
      this.hudCombo = this.combo;
      this.hudMult = mult;
    }
    if (force || this.hudHp !== this.hp) {
      this.hpValueEl.textContent = String(Math.round(this.hp));
      this.hpFillEl.style.width = `${Math.max(0, Math.min(100, this.hp))}%`;
      this.hpFillEl.style.background =
        this.hp > 50 ? "var(--accent)" : this.hp > 25 ? "var(--warning)" : "var(--negative)";
      this.hudHp = this.hp;
    }
    this.hpNormalEl.style.display = this.noHp ? "none" : "flex";
    this.noHpBadgeEl.style.display = this.noHp ? "inline-flex" : "none";
  }

  private updateFps(now: number): void {
    this.fpsFrames += 1;
    if (this.fpsWindowStart === 0) this.fpsWindowStart = now;
    const elapsed = now - this.fpsWindowStart;
    if (elapsed >= 500) {
      this.fpsValue = (this.fpsFrames * 1000) / elapsed;
      this.fpsFrames = 0;
      this.fpsWindowStart = now;
      this.fpsValueEl.textContent = String(Math.round(this.fpsValue));
      this.fpsEl.classList.toggle("warn", this.fpsValue < 55 && this.fpsValue >= 30);
      this.fpsEl.classList.toggle("bad", this.fpsValue < 30);
    }
  }

  tick(now: number, dt: number): void {
    this.update(dt);
    this.drawField();
    this.renderBackground(dt);
    this.updateHud();
    this.updateFps(now);
  }

  // ------------------------------------------------------------------ overlays

  private showLoading(text: string): void {
    this.loadingTextEl.textContent = text;
    this.loadingEl.classList.remove("hidden");
  }

  private hideLoading(): void {
    this.loadingEl.classList.add("hidden");
  }

  private notify(text: string): void {
    window.clearTimeout(this.toastTimer);
    this.toastEl.textContent = text;
    this.toastEl.classList.remove("hidden");
    this.toastTimer = window.setTimeout(() => this.toastEl.classList.add("hidden"), 2200);
  }
}
