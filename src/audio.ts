export class AudioEngine {
  readonly ctx: AudioContext;
  private readonly musicGain: GainNode;
  private readonly sfxGain: GainNode;
  private readonly cache = new Map<string, AudioBuffer>();
  private hitBuffer: AudioBuffer | null = null;

  private source: AudioBufferSourceNode | null = null;
  private buffer: AudioBuffer | null = null;
  private startedAt = 0;
  private offset = 0;
  private playing = false;
  private ended = false;

  constructor() {
    this.ctx = new AudioContext({ latencyHint: "interactive" });
    this.musicGain = this.ctx.createGain();
    this.musicGain.connect(this.ctx.destination);
    this.sfxGain = this.ctx.createGain();
    this.sfxGain.connect(this.ctx.destination);
  }

  async unlock(): Promise<void> {
    if (this.ctx.state === "suspended") {
      try {
        await this.ctx.resume();
      } catch {
        /* ignored */
      }
    }
  }

  async load(url: string): Promise<AudioBuffer> {
    const cached = this.cache.get(url);
    if (cached) return cached;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`audio ${response.status}: ${url}`);
    const data = await response.arrayBuffer();
    const buffer = await this.ctx.decodeAudioData(data);
    this.cache.set(url, buffer);
    return buffer;
  }

  async loadHit(url: string): Promise<void> {
    try {
      this.hitBuffer = await this.load(url);
    } catch {
      this.hitBuffer = null;
    }
  }

  setMusicVolume(value: number): void {
    this.musicGain.gain.value = Math.max(0, Math.min(1, value));
  }

  setSfxVolume(value: number): void {
    this.sfxGain.gain.value = Math.max(0, Math.min(1, value));
  }

  play(buffer: AudioBuffer, offsetSeconds = 0): void {
    this.stopSource();
    this.buffer = buffer;
    this.offset = Math.max(0, Math.min(offsetSeconds, buffer.duration));
    const src = this.ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(this.musicGain);
    src.onended = () => {
      if (this.source === src) this.ended = true;
    };
    this.source = src;
    void this.unlock();
    src.start(0, this.offset);
    this.startedAt = this.ctx.currentTime;
    this.playing = true;
    this.ended = false;
  }

  time(): number {
    if (!this.buffer) return 0;
    if (!this.playing) return this.offset;
    const t = this.offset + (this.ctx.currentTime - this.startedAt);
    return Math.min(t, this.buffer.duration);
  }

  duration(): number {
    return this.buffer?.duration ?? 0;
  }

  isPlaying(): boolean {
    return this.playing && !this.ended;
  }

  pause(): void {
    if (!this.playing) return;
    this.offset = this.time();
    this.stopSource();
    this.playing = false;
  }

  resume(): void {
    if (this.playing || !this.buffer) return;
    this.play(this.buffer, this.offset);
  }

  stop(): void {
    this.stopSource();
    this.playing = false;
    this.ended = false;
    this.offset = 0;
  }

  playHit(): void {
    if (!this.hitBuffer) return;
    const source = this.ctx.createBufferSource();
    source.buffer = this.hitBuffer;
    source.connect(this.sfxGain);
    source.start();
  }

  private stopSource(): void {
    if (!this.source) return;
    try {
      this.source.stop();
    } catch {
      /* already stopped */
    }
    this.source.disconnect();
    this.source = null;
  }
}
