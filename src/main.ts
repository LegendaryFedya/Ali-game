import "./styles.css";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { PhysicalSize } from "@tauri-apps/api/dpi";
import { Game } from "./game";
import { Background3D } from "./three-bg";

const isTauri = "__TAURI_INTERNALS__" in window;
const appWindow = isTauri ? getCurrentWindow() : null;

function fitStage(): void {
  const stage = document.getElementById("stage") as HTMLElement;
  const game = document.getElementById("game") as HTMLElement;
  if (!stage || !game) return;
  const scale = Math.min(stage.clientWidth / 1280, stage.clientHeight / 720);
  const x = (stage.clientWidth - 1280 * scale) / 2;
  const y = (stage.clientHeight - 720 * scale) / 2;
  game.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
}

async function quit(): Promise<void> {
  if (appWindow) {
    try {
      await appWindow.close();
      return;
    } catch {
      /* fall through */
    }
  }
  window.close();
}

async function initWindowControls(): Promise<void> {
  const min = document.getElementById("win-min");
  const max = document.getElementById("win-max");
  const close = document.getElementById("win-close");
  min?.addEventListener("click", (event) => {
    (event.currentTarget as HTMLElement | null)?.blur();
    void appWindow?.minimize();
  });
  max?.addEventListener("click", (event) => {
    (event.currentTarget as HTMLElement | null)?.blur();
    void appWindow?.toggleMaximize();
  });
  close?.addEventListener("click", (event) => {
    (event.currentTarget as HTMLElement | null)?.blur();
    void quit();
  });

  const titlebar = document.getElementById("titlebar");
  titlebar?.addEventListener("dblclick", (event) => {
    if ((event.target as HTMLElement).closest("button")) return;
    void appWindow?.toggleMaximize();
  });
}

async function boot(): Promise<void> {
  await initWindowControls();
  if (appWindow) {
    try {
      const dpr = window.devicePixelRatio || 1;
      await appWindow.setSize(new PhysicalSize(Math.round(1280 * dpr), Math.round(760 * dpr)));
      await appWindow.center();
    } catch (error) {
      console.warn("window sizing failed", error);
    }
  }
  fitStage();
  window.addEventListener("resize", fitStage);

  const bgCanvas = document.getElementById("bg3d") as HTMLCanvasElement;
  const fieldCanvas = document.getElementById("field") as HTMLCanvasElement;
  const bg = new Background3D(bgCanvas);
  const game = new Game({ field: fieldCanvas, bg, onQuit: () => void quit() });

  try {
    await bg.load("/assets/alistar.glb");
  } catch (error) {
    console.warn("3D background unavailable", error);
  }

  let lastTime = performance.now();
  let nextFrame = lastTime;
  const frame = (now: number): void => {
    requestAnimationFrame(frame);
    const limit = game.fpsLimit;
    if (limit > 0) {
      const interval = 1000 / limit;
      if (now + 2 < nextFrame) return;
      nextFrame += interval;
      // после долгой паузы (сворачивание, вкладка в фоне) не копим догоняющие кадры
      if (now - nextFrame > 1000) nextFrame = now + interval;
    }
    const dt = Math.min(0.1, (now - lastTime) / 1000);
    lastTime = now;
    game.tick(now, dt);
  };
  requestAnimationFrame(frame);
}

void boot();
