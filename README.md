# Alistar's Rhythm

Ритм-игра в стиле Guitar Hero: 4 полосы, падающие стрелки, hold-ноты и
3D-модель Alistar с анимацией `Dance_Loop` на фоне. Интерфейс — в стиле
Spotify: near-black, зелёный акцент, пилюли и карточки.

**Стек:** Tauri 2 + Three.js + TypeScript + Vite + WebAudio.
Desktop: Windows. Мобильная обёртка (Capacitor) — в планах.

## Запуск

Нужны Node.js 20+, Rust (GNU toolchain) и WebView2 (на Windows 11 уже есть).

Если Node.js нет:

```powershell
winget install --id OpenJS.NodeJS.LTS -e
```

После установки закройте и заново откройте терминал. Альтернатива — установщик
LTS с [nodejs.org](https://nodejs.org/en/download).

Если Rust нет:

```powershell
winget install --id Rustlang.Rustup -e
```

Тоже перезапустите терминал и проверьте `cargo --version`. Для сборки на
чистой Windows также нужен C++ toolchain: Visual Studio Build Tools с
компонентом «Desktop development with C++» (MSVC) либо MinGW для GNU
toolchain.

### Чистая Windows — быстрый старт (GNU + MinGW)

Выполните один раз, затем перезапустите терминал:

```powershell
winget install --id OpenJS.NodeJS.LTS -e
winget install --id Rustlang.Rustup -e
winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e
rustup toolchain install stable-x86_64-pc-windows-gnu
rustup override set stable-x86_64-pc-windows-gnu
```

Проверка:

```powershell
node -v
cargo --version
where dlltool
```

Затем из папки проекта:

```powershell
build.cmd
```

Другой вариант — MSVC: установить Visual Studio Build Tools с C++ и выполнить
`rustup override unset` вместо установки WinLibs.

### Если нужен только готовый exe

Node, Rust и MinGW не нужны. Отправьте другу `release\Alistar Rhythm Setup.exe`
(или `Alistar Rhythm.exe` + `WebView2Loader.dll`). На Windows 11 WebView2 уже
есть; на Windows 10 при необходимости доустанавливается WebView2 Runtime.

### Если ошибка `link.exe not found`

Это значит, что Rust использует MSVC-сборку, но не установлен C++ линковщик.
Выберите один вариант:

**MSVC (стандартный):**

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

**GNU + MinGW (легче; именно так собран этот проект):**

```powershell
winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e
rustup override set stable-x86_64-pc-windows-gnu
```

После установки закройте терминал и снова запустите `build.cmd`.

Важно: Node, Rust и Visual Studio нужны **только для сборки**. Пользователю
готового `exe` нужен только WebView2 (на Windows 11 уже есть).

### Если ошибка `dlltool.exe not found`

Это активный GNU-toolchain, но не установлен MinGW/binutils:

```powershell
winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e
```

Закройте терминал, проверьте `where dlltool` и снова запустите `build.cmd`.
`build.cmd` и `scripts/tauri.ps1` сами добавляют путь WinLibs из WinGet в PATH.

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
