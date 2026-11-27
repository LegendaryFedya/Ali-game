# Alistar's Rhythm

Ритм-игра в стиле Guitar Hero: 4 полосы, падающие стрелки, hold-ноты и
3D-модель Alistar с анимацией `Dance_Loop` на фоне. Интерфейс — в стиле
Spotify: near-black, зелёный акцент, пилюли и карточки.

**Стек:** Tauri 2 + Three.js + TypeScript + Vite + WebAudio.
Desktop: Windows. Мобильная обёртка (Capacitor) — в планах.

## Запуск

Нужны Node.js 20+, Rust (GNU toolchain) и WebView2 (на Windows 11 уже есть).

```powershell
npm install
npm run app:dev
```

`app:dev` запускает `scripts/tauri.ps1`, который собирает Rust в
`%TEMP%\alistar-rhythm-target`. Это обход бага `windres`, который ломается
на пробелах в пути проекта (`Millenium Falcon`).

Готовая сборка:

```powershell
npm run app:build
```

Или просто **дважды кликните `build.cmd`** в корне проекта: он при необходимости
поставит npm-зависимости, соберёт release и откроет папку `release/`.

Файлы появятся в `release/`:

- `Alistar Rhythm.exe` — портативный запуск (рядом должен лежать
  `WebView2Loader.dll`);
- `Alistar Rhythm Setup.exe` — установщик NSIS.

Сборка не подписана: при первом запуске возможен SmartScreen →
«Подробнее» → «Выполнить всё равно».

## Управление

- `← / ↓ / ↑ / →` — удары по полосам;
- `Space` — старт/перезапуск, `Enter` — подтверждение;
- `Esc` — пауза / назад / выход из меню;
- `S` — настройки из паузы, `M` — главное меню;
- `Ctrl+F` — счётчик FPS;
- `[` / `]` — громкость музыки, `-` / `=` — звуки.

## Настройки

- **Лимит FPS** — 30 / 60 / 90 / 120 / 144 / 165 / 240 / без лимита.
- **3D-фон** — 60 FPS (полный) / 30 FPS (кэш) / выкл.
- **Режим игры** — с HP / без HP.
- **Громкость** музыки и звуков.

Настройки и рекорд сохраняются в `localStorage` WebView2.

## Музыка и чарты

Ассеты лежат в `assets/`:

- `alistar.glb` — модель с анимацией;
- `*.mp3` — песни (список создаётся автоматически);
- `hit.wav` — звук попадания.

`npm run sync-assets` (вызывается автоматически перед dev/build) копирует
ассеты в `public/`, создаёт `songs.json` и переносит `notes.txt`.

Формат чарта — `время_сек полоса [длительность]`, полоса `0..3`.
Если для песни нет `<имя_файла>.txt`, используется общий `notes.txt`.

Чтобы добавить песню:

1. положите `.mp3` в `assets/`;
2. при необходимости добавьте `<имя_файла_без_расширения>.txt` в корень;
3. перезапустите `npm run app:dev`.

## Структура

```
index.html          разметка интерфейса
src/main.ts         запуск, окно Tauri, игровой цикл, лимит FPS
src/game.ts         логика игры, меню, настройки, 2D-поле
src/three-bg.ts     3D-сцена Alistar (GLTF + AnimationMixer)
src/audio.ts        WebAudio: музыка, пауза, SFX
src/notes.ts        парсер notes.txt и константы
src/styles.css      Spotify-стиль
src-tauri/          Rust-обвязка Tauri, capabilities, иконки
scripts/            sync-assets, tauri.ps1
release/            собранные exe (в git не попадают)
```

## Мобильные устройства

Frontend отделён от Tauri: для Android/iOS можно обернуть через Capacitor
(или Tauri 2 mobile). Понадобятся тач-ввод по полосам, ландшафтная
ориентация и калибровка задержки WebAudio.
