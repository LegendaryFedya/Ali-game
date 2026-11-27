#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audio_analyzer.py — автоматическая генерация нот для Alistar's Rhythm.

Анализирует аудиофайл (mp3/wav/ogg/flac...) с помощью библиотеки **librosa**,
находит onset-ы (начала звуковых событий) через `librosa.onset.onset_detect`,
переводит их в секунды, распределяет ноты по 4 полосам (0..3) и записывает
результат в `notes.txt` в формате:

    время_в_секундах номер_полосы

Пример строки: `1.500 2` — нота на полосе 2 (клавиша UP) на 1.5-й секунде.

Распределение по полосам (рекомендуемая простая логика):
  * если интервал между нотами маленький (< SMALL_INTERVAL) — чередовать полосы
    по паттерну 0,1,2,3,2,1,0,1,2,3,2,1...;
  * если интервал большой — выбирать случайную полосу (не повторяя предыдущую).

Пути задаются переменными AUDIO_PATH / OUTPUT_PATH в начале скрипта.
Скрипт устойчив к ошибкам: при отсутствии файла или сбое анализа выводит
понятное сообщение, а не traceback.

Запуск:  python audio_analyzer.py
"""

from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import List, Optional, Sequence

# ===========================================================================
# ПУТИ (менять здесь)
# ===========================================================================
BASE_DIR = Path(__file__).resolve().parent
AUDIO_PATH = BASE_DIR / "assets" / "music.mp3"   # путь к аудиофайлу
OUTPUT_PATH = BASE_DIR / "notes.txt"             # куда записать тайминги

# ===========================================================================
# НАСТРОЙКИ
# ===========================================================================
LANES = 4                 # количество полос (0..3)
SMALL_INTERVAL = 0.25     # порог «маленького» интервала между нотами, сек
RANDOM_SEED = 42          # для воспроизводимой случайности; None — без seed

# Упрощение («поменьше стрелочек»): минимальный интервал между нотами, сек.
# Onset-ы, попадающие ближе этого к предыдущей принятой ноте, отбрасываются.
MIN_NOTE_GAP = 0.30

# --- Механика hold-нот (зажать 1-2 стрелки и отпустить в ритме) ---
# Каждая HOLD_EVERY-я нота превращается в hold (0 — не генерировать hold).
HOLD_EVERY = 6
HOLD_DURATION = 0.50          # длительность hold-ноты, сек (ограничивается до след. ноты)
HOLD_MIN_DURATION = 0.10      # короче этого hold не делаем

# Onset-детекция librosa (можно подкрутить под конкретный трек).
ONSET_DETECT_KWARGS = {
    # backtrack=False — использовать точный onset, а не начало тишины перед ним.
    "backtrack": False,
}


# ===========================================================================
# ЗАГРУЗКА АУДИО
# ===========================================================================
def load_audio(path: Path | str):
    """
    Загрузить аудиофайл через librosa.

    Возвращает (y, sr): моно-сигнал и частоту дискретизации.
    sr=None сохраняет исходный sample rate. Поднимает исключение при сбое.
    """
    import librosa  # импорт здесь, чтобы дать понятное сообщение, если не установлена
    y, sr = librosa.load(str(path), sr=None, mono=True)
    return y, sr


# ===========================================================================
# ONSET-ДЕТЕКЦИЯ
# ===========================================================================
def detect_onsets(y, sr: int) -> List[float]:
    """
    Найти onset-ы и вернуть их времена в СЕКУНДАХ (отсортированные).

    librosa.onset.onset_detect возвращает номера фреймов; переводим их в
    секунды через librosa.frames_to_time. (Альтернатива: units='time'.)
    """
    import librosa

    onset_frames = librosa.onset.onset_detect(y=y, sr=sr, **ONSET_DETECT_KWARGS)
    onset_times = librosa.frames_to_time(onset_frames, sr=sr)
    return sorted(float(t) for t in onset_times)


# ===========================================================================
# УПРОЩЕНИЕ (меньше нот)
# ===========================================================================
def simplify_onsets(onset_times: Sequence[float], min_gap: float = MIN_NOTE_GAP) -> List[float]:
    """
    Проредить onset-ы: оставить только ноты, отстоящие друг от друга не менее
    чем на `min_gap` секунд. Уменьшает плотность нот (игра проще).

    min_gap <= 0 — ничего не отбрасывать. Возвращает отсортированный список.
    """
    times = sorted(float(t) for t in onset_times)
    if min_gap is None or min_gap <= 0:
        return times
    out: List[float] = []
    last: Optional[float] = None
    for t in times:
        if last is None or (t - last) >= min_gap:
            out.append(t)
            last = t
    return out


# ===========================================================================
# РАСПРЕДЕЛЕНИЕ ПО ПОЛОСАМ
# ===========================================================================
def assign_lanes(onset_times: Sequence[float], lanes: int = LANES,
                 small_interval: float = SMALL_INTERVAL,
                 rng: Optional[random.Random] = None) -> List[int]:
    """
    Распределить ноты по `lanes` полосам (0..lanes-1).

    Логика:
      * Первая нота — на полосу 0 (или, если хочется, случайную).
      * Маленький интервал до предыдущей ноты (< small_interval):
        чередуем полосы по «прыгающему» паттерну 0,1,2,3,2,1,0,1,...
      * Большой интервал (или первая нота в серии): выбираем случайную полосу,
        не повторяя предыдущую (требование допускает «случайную или по паттерну»).

    Возвращает список номеров полос той же длины, что onset_times.
    """
    if rng is None:
        rng = random.Random(RANDOM_SEED)

    # «Прыгающий» паттерн: 0,1,2,3,2,1 (для 4 полос).
    pattern = list(range(lanes)) + list(range(lanes - 2, 0, -1))
    # На всякий случай защита от вырожденного lanes.
    if not pattern:
        pattern = [0]

    result: List[int] = []
    pos = -1                  # текущая позиция в паттерне
    prev_lane: Optional[int] = None
    prev_time: Optional[float] = None

    for t in onset_times:
        gap = (t - prev_time) if prev_time is not None else None

        if gap is not None and gap < small_interval and prev_lane is not None:
            # Маленький интервал — чередуем полосы по паттерну.
            pos = (pos + 1) % len(pattern)
            lane = pattern[pos] % lanes
        elif not result:
            # Самая первая нота — начинаем с первой полосы.
            lane = pattern[0]
            pos = 0
        else:
            # Большой интервал — случайная полоса, но не та же, что предыдущая.
            choices = [l for l in range(lanes) if l != prev_lane] or list(range(lanes))
            lane = rng.choice(choices)
            pos = pattern.index(lane) if lane in pattern else pos

        result.append(lane)
        prev_lane = lane
        prev_time = t

    return result


# ===========================================================================
# ЗАПИСЬ notes.txt
# ===========================================================================
def emit_holds(onset_times: Sequence[float], lanes: Sequence[int],
               hold_every: int = HOLD_EVERY, hold_duration: float = HOLD_DURATION,
               min_duration: float = HOLD_MIN_DURATION) -> List[float]:
    """
    Определить длительность каждой ноты (0.0 => короткая; >0 => hold-нота).

    Каждая `hold_every`-я нота становится hold; длительность = `hold_duration`,
    но не длиннее половины промежутка до следующей ноты (чтобы не перекрываться);
    короче `min_duration` hold не делается. hold_every <= 0 — не генерировать hold.
    """
    n = len(onset_times)
    durations = [0.0] * n
    if hold_every is None or hold_every <= 0:
        return durations
    for i, t in enumerate(onset_times):
        if (i + 1) % hold_every != 0:          # hold на каждой hold_every-й ноте
            continue
        gap_to_next = (onset_times[i + 1] - t) if (i + 1) < n else float("inf")
        dur = min(hold_duration, gap_to_next * 0.5) if gap_to_next != float("inf") else hold_duration
        if dur >= min_duration:
            durations[i] = float(dur)
    return durations


def write_notes(output_path: Path | str, onset_times: Sequence[float],
                lanes: Sequence[int], durations: Optional[Sequence[float]] = None,
                header: bool = True) -> None:
    """Записать notes.txt: `время_сек полоса [длительность]`, отсортировано по времени."""
    output_path = Path(output_path)
    if durations is None:
        durations = [0.0] * len(onset_times)
    # Сортируем по времени на случай, если onset-ы пришли не по порядку.
    events = sorted(zip(onset_times, lanes, durations), key=lambda p: p[0])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        if header:
            fh.write("# Alistar's Rhythm — тайминги нот\n")
            fh.write("# формат строки: <время_сек> <полоса 0-3> [длительность_сек]\n")
            fh.write("# без длительности — короткая нота; с длительностью — hold (зажать+отпустить в ритме)\n")
            fh.write("# полосы: 0=LEFT 1=DOWN 2=UP 3=RIGHT; комментарии начинаются с #\n")
        for t, lane, dur in events:
            if dur >= HOLD_MIN_DURATION:
                fh.write(f"{t:.3f} {lane} {dur:.3f}\n")
            else:
                fh.write(f"{t:.3f} {lane}\n")


# ===========================================================================
# ТОЧКА ВХОДА
# ===========================================================================
def analyze_file(audio_path: Path | str, output_path: Path | str) -> int:
    """
    Полный пайплайн: загрузить аудио -> onset-ы -> полосы -> записать notes.txt.
    Возвращает код выхода (0 — успех, 1 — ошибка). Не поднимает исключения.
    """
    audio_path = Path(audio_path)
    output_path = Path(output_path)

    # --- Проверка наличия файла (устойчивость к ошибкам) ---
    if not audio_path.exists():
        print(f"Ошибка: аудиофайл не найден: {audio_path}\n"
              f"Положите ваш трек в {audio_path.parent} под именем "
              f"'{audio_path.name}' или измените переменную AUDIO_PATH в начале скрипта.",
              file=sys.stderr)
        return 1

    # --- Проверка наличия librosa ---
    try:
        import librosa  # noqa: F401
    except ImportError:
        print("Ошибка: библиотека librosa не установлена.\n"
              "Установите зависимости: pip install -r requirements.txt",
              file=sys.stderr)
        return 1

    # --- Загрузка аудио ---
    try:
        print(f"Загружаю аудио: {audio_path}")
        y, sr = load_audio(audio_path)
    except Exception as exc:
        print(f"Ошибка: не удалось прочитать аудиофайл {audio_path}: {exc}\n"
              f"Убедитесь, что это корректный аудиофайл (mp3/wav/ogg/flac).",
              file=sys.stderr)
        return 1

    duration = (len(y) / sr) if sr else 0.0
    print(f"Длительность: {duration:.2f} с, sample rate: {sr} Гц")

    # --- Onset-детекция ---
    try:
        onset_times = detect_onsets(y, sr)
    except Exception as exc:
        print(f"Ошибка: сбой onset-детекции: {exc}", file=sys.stderr)
        return 1

    print(f"Найдено onset-ов: {len(onset_times)}")

    if not onset_times:
        print("Предупреждение: onset-ы не найдены; notes.txt будет пустым "
              "(только заголовок).", file=sys.stderr)

    # --- Упрощение: прореживаем onset-ы (меньше нот) ---
    simplified = simplify_onsets(onset_times, min_gap=MIN_NOTE_GAP)
    if len(simplified) != len(onset_times):
        print(f"Прореживание (MIN_NOTE_GAP={MIN_NOTE_GAP}с): "
              f"{len(onset_times)} -> {len(simplified)} нот")

    # --- Распределение по полосам ---
    lanes = assign_lanes(simplified, lanes=LANES, small_interval=SMALL_INTERVAL)

    # --- Механика hold-нот: некоторые ноты становятся длинными (зажать+отпустить) ---
    durations = emit_holds(simplified, lanes)

    # --- Запись результата ---
    try:
        write_notes(output_path, simplified, lanes, durations=durations)
    except OSError as exc:
        print(f"Ошибка: не удалось записать {output_path}: {exc}", file=sys.stderr)
        return 1

    print(f"Записано {len(simplified)} нот в {output_path}")
    return 0


def main() -> int:
    return analyze_file(AUDIO_PATH, OUTPUT_PATH)


if __name__ == "__main__":
    sys.exit(main())
