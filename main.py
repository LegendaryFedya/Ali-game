#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Alistar's Rhythm — десктопная ритм-игра в стиле Guitar Hero.

На фоне — 3D-сцена с танцующим Alistar (модель .glb, рендерится через Panda3D),
поверх — прозрачный слой с 4 вертикальными полосами (Pygame). Ноты-стрелки
падают сверху вниз; нужно нажимать клавиши-стрелки в момент пересечения
нотой «линии удара».

Технологии:
  * Python 3.10+
  * Pygame      — 2D-графика, UI, звук (pygame.mixer)
  * Panda3D     — 3D-рендеринг фона (offscreen-буфер -> pygame.Surface)
  * panda3d-gltf — загрузка .glb-моделей в Panda3D

Управление:
  Left / Down / Up / Right  — нажать на полосу
  Space                     — старт / перезапуск
  Esc                       — выход

Механика:
  * Здоровье 100 HP. Промах — минус 10 HP. Попадание — плюс 2 HP (макс. 100).
  * При 0 HP — Game Over.
  * Комбо: >=10 -> множитель x2, >=20 -> x3. Промах сбрасывает комбо.
  * +100 очков за попадание (с учётом множителя).
  * Ноты появляются за LEAD_TIME (2 с) до нажатия; скорость падения
    подобрана так, чтобы нота приходила на линию удара ровно в нужную
    секунду из notes.txt.
  * Попадание: вспышка полосы + короткий звук.

Файлы (пути вынесены в константы в начале скрипта):
  assets/alistar.glb  — 3D-модель персонажа Alistar
  assets/music.mp3    — музыкальный трек
  notes.txt           — тайминги нот `время_сек полоса` (генерирует audio_analyzer.py)
"""

from __future__ import annotations

import array
import colorsys
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import pygame

# ===========================================================================
# ПУТИ К ФАЙЛАМ (менять здесь)
# ===========================================================================
BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"

ALISTAR_MODEL_PATH = ASSETS_DIR / "alistar.glb"   # 3D-модель персонажа (.glb)
MUSIC_PATH = ASSETS_DIR / "music.mp3"             # музыкальный трек (.mp3)
NOTES_PATH = BASE_DIR / "notes.txt"               # тайминги нот
NOTES_DIR = BASE_DIR                              # где искать per-song `<песня>.txt`
SCORES_PATH = BASE_DIR / "scores.txt"             # сохранение лучшего забега (рекорд по очкам)
HIT_SOUND_PATH = ASSETS_DIR / "hit.wav"           # короткий звук попадания (необязательно)

# ===========================================================================
# НАСТРОЙКИ
# ===========================================================================
WINDOW_TITLE = "Alistar's Rhythm"
SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 60                                  # pygame.time.Clock() -> 60 FPS

# --- Игровая механика ---
LANES = 4                                 # количество полос
LEAD_TIME = 2.0                           # за сколько секунд нота появляется до удара
HIT_WINDOW = 0.15                         # допустимое окно попадания, сек

# --- Механика hold-нот (зажать 1-2 стрелки и отпустить в ритме) ---
HOLD_MIN_DURATION = 0.10                  # короче этого — считаем короткой нотой
HOLD_RELEASE_WINDOW = 0.18                # окно отпускания в ритме на конце hold
SCORE_PER_RELEASE = 100                   # базовые очки за отпускание hold в ритме

# --- Режим без здоровья (проще) ---
# NO_HP_MODE — НАЧАЛЬНЫЙ выбор в стартовом меню. В меню можно переключить.
# no-HP=True: здоровье не отслеживается, промахи не отнимают HP, попадания не
# восстанавливают HP, Game Over по 0 HP отключён, индикатор HP скрыт.
# Режим с HP (False): 100 HP, промах -10, попадание +2, Game Over при 0 HP.
NO_HP_MODE = True

MAX_HP = 100
START_HP = 100
HP_MISS = -10                             # штраф за промах
HP_HIT = +2                               # бонус за попадание (макс. MAX_HP)
SCORE_PER_HIT = 100                       # базовые очки за попадание
COMBO_X2 = 10                             # комбо для множителя x2
COMBO_X3 = 20                             # комбо для множителя x3

# --- Громкость музыки ---
DEFAULT_MUSIC_VOLUME = 0.70                 # начальная громкость музыки 0.0..1.0
VOLUME_STEP = 0.05                          # шаг клавишами [ / ]

# --- 3D-персонаж Alistar (опционально; по умолчанию убран, игра проще) ---
ALISTAR_ENABLED = True                    # 3D-модель Alistar (.glb) на фоне
BPM = 120.0                               # темп покачивания модели, если анимации нет (для 3D-режима)
BOB_AMPLITUDE = 0.12                      # амплитуда покачивания (в единицах сцены)
ANIM_PLAY_RATE = 0.8                      # скорость анимации (1.0=норма; <1=чуть замедлить)
ALISTAR_CENTER = False                    # центральная модель на фоне (дополнительно к боковым); по запросу только боковые
SIDE_MODELS = True                        # боковые модели слева/справа (только если ALISTAR_ENABLED)
SIDE_X = 1.4                              # сдвиг боковых моделей по оси X (меньше = ближе к полю)
SIDE_MODEL_SCALE = 1.0                    # дополнительный масштаб боковых моделей

# --- Управление: полоса 0=Left, 1=Down, 2=Up, 3=Right ---
LANE_KEYS = [pygame.K_LEFT, pygame.K_DOWN, pygame.K_UP, pygame.K_RIGHT]
KEY_LABELS = ["LEFT", "DOWN", "UP", "RIGHT"]
LANE_DIRECTIONS = [(-1, 0), (0, 1), (0, -1), (1, 0)]   # куда «смотрит» стрелка ноты

# --- Цвета (тёмный фон, яркие ноты: красный, синий, зелёный, жёлтый) ---
BG_COLOR = (10, 10, 16)
LANE_COLORS = [
    (255, 70, 80),     # 0 красный
    (80, 150, 255),    # 1 синий
    (90, 225, 120),    # 2 зелёный
    (255, 210, 60),    # 3 жёлтый
]
LANE_COLOR_NAMES = ["RED", "BLUE", "GREEN", "YELLOW"]
TEXT_COLOR = (235, 235, 245)
SUBTLE_COLOR = (150, 150, 175)
HIT_LINE_COLOR = (240, 240, 255)
PANEL_COLOR = (18, 18, 28)

# --- Геометрия полос ---
LANE_AREA_WIDTH = LANES * 150
LANE_WIDTH = LANE_AREA_WIDTH // LANES
LANE_LEFT = (SCREEN_WIDTH - LANE_AREA_WIDTH) // 2
HIT_LINE_Y = SCREEN_HEIGHT - 130
SPAWN_Y = -60
NOTE_SIZE = 46
FLASH_TIME = 0.20

# --- Волны (ripple) при нажатии на стрелку ---
RIPPLE_START_RADIUS = 10.0
RIPPLE_MAX_RADIUS = 170.0
RIPPLE_LIFETIME = 0.6
RIPPLE_RINGS = 3                          # колец на волну (перелив)
PERFECT_WINDOW = 0.05                     # отклонение (сек), при котором попадание «идеальное»
PERFECT_RIPPLE_COLOR = (255, 215, 90)     # золотая волна за Perfect

# --- Состояния игры ---
STATE_MENU = "menu"            # главное меню (отдельное окно, кнопки)
STATE_SONG_SELECT = "song_select"  # выбор песни (отдельное окно)
STATE_SCORES = "scores"        # рекорды (лучший забег по очкам)
STATE_SETTINGS = "settings"    # настройки (микшер громкости, режим)
STATE_PLAYING = "playing"
STATE_PAUSED = "paused"        # пауза (Esc во время игры)
STATE_PAUSED_SETTINGS = "paused_settings"  # настройки из паузы (микшер громкости)
STATE_GAME_OVER = "game_over"
STATE_END = "end"
# (старое имя сохранено для совместимости)
STATE_READY = STATE_MENU


# ===========================================================================
# ДАННЫЕ
# ===========================================================================
@dataclass
class Note:
    """Одна нота: момент удара (сек), полоса 0..LANES-1 и длительность (для hold)."""
    time: float
    lane: int
    duration: float = 0.0    # 0 => короткая нота; >0 => hold-нота до time+duration
    hit: bool = False        # начальное нажатие засчитано
    missed: bool = False     # нота прошла линию без попадания
    # --- для hold-нот ---
    holding: bool = False    # кнопка зажата во время hold
    released: bool = False   # отпускание в ритме засчитано
    hold_broken: bool = False  # hold прерван (отпустили рано / поздно)

    @property
    def is_hold(self) -> bool:
        return self.duration > HOLD_MIN_DURATION

    @property
    def end_time(self) -> float:
        return self.time + max(0.0, self.duration)


@dataclass
class RippleWave:
    """Расходящаяся волна-кольцо: обновляется по dt и сама себя рисует."""
    x: float
    y: float
    base_color: Tuple[int, int, int]
    radius: float = RIPPLE_START_RADIUS
    max_radius: float = RIPPLE_MAX_RADIUS
    lifetime: float = RIPPLE_LIFETIME
    current_life: float = 0.0
    width: int = 4

    @property
    def progress(self) -> float:
        return min(1.0, self.current_life / self.lifetime) if self.lifetime > 0 else 1.0

    def update(self, dt: float) -> bool:
        """Продвинуть волну; вернуть False, когда она отжила своё (для очистки списка)."""
        self.current_life += dt
        t = self.progress
        # ease-out: быстро в начале, плавно к концу
        self.radius = RIPPLE_START_RADIUS + (self.max_radius - RIPPLE_START_RADIUS) * (1.0 - (1.0 - t) ** 2)
        return self.current_life < self.lifetime

    def draw(self, surface: pygame.Surface) -> None:
        """Нарисовать 2-3 кольца с переливом оттенка и затуханием альфы."""
        t = self.progress
        alpha = int(230 * (1.0 - t) ** 1.5)
        if alpha <= 0:
            return
        h, s, v = colorsys.rgb_to_hsv(*(c / 255.0 for c in self.base_color))
        v = min(1.0, v + 0.25 * t)
        cx, cy = int(self.x), int(self.y)
        for i in range(RIPPLE_RINGS):
            ring_radius = self.radius - i * (4.0 + self.radius * 0.08)
            a = alpha - i * 70
            if ring_radius <= 0 or a <= 0:
                continue
            cr, cg, cb = colorsys.hsv_to_rgb((h + i * 0.05 + 0.20 * t) % 1.0, s, v)
            pygame.draw.circle(surface, (int(cr * 255), int(cg * 255), int(cb * 255), a),
                               (cx, cy), int(ring_radius), self.width)


# ===========================================================================
# ЗАГРУЗКА notes.txt (отдельная функция, как требуется)
# ===========================================================================
def load_notes(path: Path | str) -> List[Note]:
    """
    Загрузить тайминги нот из файла.

    Формат строки: `время_в_секундах номер_полосы [длительность]`.
    `1.50 2` — короткая нота; `1.50 2 0.80` — hold-нота (зажать и отпустить в ритме).
    Пустые строки и строки-комментарии (начинаются с `#`) игнорируются.
    Повреждённые строки пропускаются с предупреждением.
    Номер полосы приводится к диапазону 0..LANES-1.

    Возвращает список Note, отсортированный по времени.
    Поднимает FileNotFoundError с понятным сообщением, если файла нет.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Файл с таймингами не найден: {path}\n"
            f"Сначала запустите генератор: python audio_analyzer.py "
            f"(он создаст notes.txt из assets/music.mp3)."
        )

    notes: List[Note] = []
    with open(path, "r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                print(f"[notes] Предупреждение: строка {line_no} пропущена "
                      f"(нужно `время полоса`): {line!r}", file=sys.stderr)
                continue
            try:
                t = float(parts[0])
                lane = int(parts[1])
                duration = float(parts[2]) if len(parts) >= 3 else 0.0
            except ValueError:
                print(f"[notes] Предупреждение: строка {line_no} пропущена "
                      f"(не число): {line!r}", file=sys.stderr)
                continue
            lane = max(0, min(LANES - 1, lane))   # защита от выхода за диапазон
            duration = max(0.0, duration)
            notes.append(Note(time=t, lane=lane, duration=duration))

    notes.sort(key=lambda n: n.time)
    return notes


# ===========================================================================
# ВСПОМОГАТЕЛЬНОЕ РИСОВАНИЕ
# ===========================================================================
def draw_arrow(surface: pygame.Surface, center: Tuple[float, float],
               size: float, color: Tuple[int, int, int],
               direction: Tuple[int, int]) -> None:
    """Нарисовать яркую стрелку (полигон) в заданном направлении."""
    cx, cy = center
    dx, dy = direction
    nx, ny = -dy, dx                      # вектор, перпендикулярный направлению
    length = size

    def pt(along: float, across: float) -> Tuple[float, float]:
        return (cx + dx * along + nx * across, cy + dy * along + ny * across)

    polygon = [
        pt(length, 0.0),                  # кончик стрелки
        pt(length * 0.25, length * 0.55), # внешний край «крыла»
        pt(length * 0.25, length * 0.22), # внутренний край «крыла»
        pt(-length * 0.55, length * 0.22),# низ хвоста
        pt(-length * 0.55, -length * 0.22),
        pt(length * 0.25, -length * 0.22),
        pt(length * 0.25, -length * 0.55),
    ]
    pygame.draw.polygon(surface, color, polygon)


def _make_font(size: int) -> pygame.font.Font:
    """Создать шрифт с поддержкой кириллицы (Arial), с запасным вариантом."""
    try:
        return pygame.font.SysFont("Arial", size)
    except Exception:
        return pygame.font.Font(None, size)


def _draw_text(surface: pygame.Surface, text: str, pos: Tuple[int, int],
               font: pygame.font.Font, color: Tuple[int, int, int],
               center: bool = False) -> None:
    """Отрисовать строку текста."""
    rendered = font.render(text, True, color)
    rect = rendered.get_rect()
    if center:
        rect.center = pos
    else:
        rect.topleft = pos
    surface.blit(rendered, rect)


# ===========================================================================
# КОРОТКИЙ ЗВУК ПОПАДАНИЯ
# ===========================================================================
def make_hit_tap(duration: float = 0.06, volume: float = 0.40,
                 frequency: float = 520.0, sample_rate: int = 44100) -> Optional[pygame.mixer.Sound]:
    """
    Синтезировать мягкий короткий «тап» звука попадания, если hit.wav недоступен.

    Чистый синус без шума: короткая плавная атака + экспоненциальное затухание.
    """
    try:
        count = max(1, int(duration * sample_rate))
        samples = array.array("h")
        attack = max(1, int(0.008 * sample_rate))   # ~8 мс мягкой атаки
        for i in range(count):
            t = i / sample_rate
            body = math.sin(2 * math.pi * frequency * t)
            env = math.exp(-t * 55.0)                # затухание
            attack_env = min(1.0, i / attack)        # плавный старт без щелчка
            value = int(32767 * volume * body * env * attack_env)
            samples.append(max(-32768, min(32767, value)))
        return pygame.mixer.Sound(buffer=samples.tobytes())
    except Exception:
        return None


def load_hit_sound() -> Optional[pygame.mixer.Sound]:
    """Загрузить короткий звук попадания (assets/hit.wav) или синтезировать его."""
    try:
        if HIT_SOUND_PATH.exists():
            return pygame.mixer.Sound(str(HIT_SOUND_PATH))
    except Exception:
        pass
    return make_hit_tap()


# ===========================================================================
# 3D-ФОН НА PANDA3D
# ===========================================================================
class PandaBackground:
    """
    3D-сцена на Panda3D, рендерящаяся в offscreen-буфер и отдающая
    pygame.Surface для отрисовки под 2D-слоем.

    Загружает модель `alistar.glb` (через плагин panda3d-gltf). Если в модели
    есть встроенная анимация — воспроизводит её в цикле. Если анимации нет —
    покачивает модель вверх-вниз с частотой BPM. Если Panda3D недоступна или
    модель не загрузилась — мягко деградирует (available=False).
    """

    def __init__(self, width: int, height: int, model_path: Path | str,
                 bpm: float = BPM) -> None:
        self.width = width
        self.height = height
        self.model_path = Path(model_path)
        self.bpm = bpm
        self.available = False
        self.has_animation = False

        self.base = None
        self.tex = None
        self.holder = None
        self.holders: List = []
        self.models: List = []                     # загруженные модели (Actor/NodePath)
        self._base_z = 0.0
        self._bob_amp = BOB_AMPLITUDE
        # Центральная + боковые модели (см. ALISTAR_CENTER / SIDE_MODELS / SIDE_X / SIDE_MODEL_SCALE).
        self.alistar_center = ALISTAR_CENTER
        self.side_models = SIDE_MODELS
        self.side_x = SIDE_X
        self.side_model_scale = SIDE_MODEL_SCALE
        self.anim_play_rate = ANIM_PLAY_RATE

        try:
            self._init_panda3d()
            self.available = True
        except Exception as exc:  # не роняем игру, если 3D недоступно
            print(f"[Panda3D] 3D-фон недоступен: {exc}", file=sys.stderr)
            self.available = False

    # -- инициализация ------------------------------------------------------
    def _init_panda3d(self) -> None:
        from panda3d.core import (  # type: ignore
            AmbientLight, DirectionalLight, GraphicsOutput, LColor, Texture,
            loadPrcFileData,
        )

        # Panda3D не открывает своё окно и не воспроизводит звук.
        loadPrcFileData("", "window-type offscreen")
        loadPrcFileData("", f"win-size {self.width} {self.height}")
        loadPrcFileData("", "win-origin 0 0")
        loadPrcFileData("", "audio-library-name null")
        loadPrcFileData("", "notify-level error")
        loadPrcFileData("", "sync-video false")

        from direct.showbase.ShowBase import ShowBase  # type: ignore
        self.base = ShowBase(windowType="offscreen")
        base = self.base

        if base.win is None:
            raise RuntimeError("не удалось создать offscreen-буфер Panda3D")

        base.disableMouse()
        base.setBackgroundColor(0.03, 0.03, 0.05, 1.0)

        # Просим копировать пиксели цвета в RAM, чтобы забрать их в Pygame.
        self.tex = Texture()
        base.win.addRenderTexture(
            self.tex, GraphicsOutput.RTMCopyRam, GraphicsOutput.RTPColor
        )

        # Освещение: мягкий ambient + направленный «солнце».
        ambient = AmbientLight("ambient")
        ambient.setColor(LColor(0.45, 0.45, 0.5, 1.0))
        ambient_np = base.render.attachNewNode(ambient)
        base.render.setLight(ambient_np)

        sun = DirectionalLight("sun")
        sun.setColor(LColor(0.95, 0.9, 0.85, 1.0))
        sun_np = base.render.attachNewNode(sun)
        sun_np.setHpr(45, -45, 0)
        base.render.setLight(sun_np)

        # PBR-рендеринг glTF-материалов/текстур (цвет!) через panda3d-simplepbr.
        # Без этого .glb-модель может выглядеть «без цвета»/плоско.
        self._simplepbr = False
        try:
            import simplepbr  # type: ignore
            simplepbr.init()
            self._simplepbr = True
        except Exception:
            self._simplepbr = False

        # Камера.
        try:
            base.camLens.setFov(50)
        except Exception:
            pass

        # Подключаем плагин загрузки .glb/.gltf (panda3d-gltf).
        # В panda3d-gltf достаточно `import gltf` — он регистрирует загрузчик
        # (.glb/.gltf) в Panda3D; отдельной функции patch_loader нет.
        self._gltf = None
        try:
            import gltf  # type: ignore
            self._gltf = gltf
        except Exception:
            self._gltf = None

        # Размещаем Alistar: центральная модель + (опционально) боковые
        # слева/справа от игрового поля. Каждая — своя NodePath-держка,
        # которую двигаем для покачивания; анимация зацикливается на каждой.
        self.holder = None
        self.holders = []

        placements = []
        if self.alistar_center:
            placements.append(("alistar_center", 0.0, 1.0, True))
        if self.side_models:
            placements.append(("alistar_left", -self.side_x, self.side_model_scale, False))
            placements.append(("alistar_right", self.side_x, self.side_model_scale, False))

        for name, offset_x, scale_mult, is_center in placements:
            holder = base.render.attachNewNode(name)
            holder.setPos(offset_x, 0.0, 0.0)
            model = self._load_model()
            if model is not None:
                model.reparentTo(holder)
                self._frame_model(model, scale_mult=scale_mult)
                self._setup_animation(model)
                self.holders.append(holder)
                self.models.append(model)
            if is_center:
                self.holder = holder

        if self.holder is None and self.holders:
            self.holder = self.holders[0]

        base.camera.setPos(0, -self._cam_distance(), self._cam_height())
        base.camera.lookAt(0, 0, self._base_z)

    def _cam_distance(self) -> float:
        return getattr(self, "_cam_dist", 6.0)

    def _cam_height(self) -> float:
        return 1.2

    def _load_model(self):
        """Загрузить alistar.glb; при неудаче — встроенную заглушку Panda3D."""
        from panda3d.core import Filename, getModelPath  # type: ignore

        base = self.base
        candidates = []

        if self.model_path.exists():
            # Panda3D использует свой формат путей (Unix-стиль). На Windows
            # абсолютный путь `E:\...` надо перевести через Filename.fromOsSpecific.
            try:
                fn = Filename.fromOsSpecific(str(self.model_path))
                candidates.append(fn.getFullpath())
                # Добавим папку модели в model-path на случай относительных текстур.
                try:
                    getModelPath().appendPath(
                        Filename.fromOsSpecific(str(self.model_path.parent))
                    )
                except Exception:
                    pass
            except Exception:
                candidates.append(str(self.model_path))
        else:
            print(f"[Panda3D] Модель не найдена: {self.model_path}; "
                  f"использую временную заглушку.", file=sys.stderr)

        # Основной путь: загрузить как Actor — чтобы поддерживать анимации.
        if self.model_path.exists():
            try:
                from direct.actor.Actor import Actor  # type: ignore
                actor = Actor(candidates[0])
                if actor is not None:
                    return actor
            except Exception:
                pass

        # Встроенные в Panda3D модели-заглушки.
        candidates += ["models/smiley", "models/panda-model", "models/box"]

        for name in candidates:
            try:
                model = base.loader.loadModel(name)
                if model is not None:
                    return model
            except Exception:
                continue

        # Прямая загрузка через panda3d-gltf как последний шанс для .glb.
        if self._gltf is not None and self.model_path.exists():
            try:
                model = self._gltf.load_model(str(self.model_path))
                if model is not None:
                    return model
            except Exception:
                pass

        # Крайний случай: простая карточка-заглушка.
        try:
            from panda3d.core import CardMaker  # type: ignore
            cm = CardMaker("placeholder")
            cm.setFrame(-1, 1, -1, 1)
            return base.render.attachNewNode(cm.generate())
        except Exception:
            return None

    def _frame_model(self, model, scale_mult: float = 1.0) -> None:
        """Центрировать модель и подобрать масштаб/камеру."""
        try:
            min_p, max_p = model.getTightBounds()
        except Exception:
            return
        if min_p is None or max_p is None:
            return

        center = (min_p + max_p) * 0.5
        size_vec = max_p - min_p
        try:
            size = size_vec.length()
        except Exception:
            size = max(size_vec.x, size_vec.y, size_vec.z)

        target_height = 2.0
        scale = target_height / size if (size and size > 1e-6) else 1.0
        scale *= scale_mult
        model.setScale(scale)
        # Центрировать уже отмасштабированную модель внутри своей держки.
        model.setPos(-center.x * scale, -center.y * scale, -center.z * scale)
        self._base_z = 0.0

        # Отступить камеру так, чтобы модель была в кадре.
        self._cam_dist = max(4.0, target_height * 2.2)

    def _setup_animation(self, model) -> None:
        """Если в модели есть анимация — зациклить первую найденную."""
        anim_names = []

        # Вариант 1: Actor уже разобрал анимации.
        try:
            names = model.getAnimNames()
            if names:
                anim_names = list(names)
        except Exception:
            pass

        # Вариант 2: ищем узлы AnimBundleNode в поддереве.
        if not anim_names:
            try:
                found = model.findAllMatches("**/+AnimBundleNode")
                for i in range(found.getNumPaths()):
                    node = found.getPath(i).node()
                    try:
                        anim_names.append(node.getBundle().getName())
                    except Exception:
                        anim_names.append(node.getName())
            except Exception:
                pass

        # Убираем пустые/служебные имена.
        anim_names = [n for n in anim_names if n]
        if not anim_names:
            self.has_animation = False
            return

        name = anim_names[0]
        for method in ("loop", "play"):
            try:
                getattr(model, method)(name)
                # Чуть замедлить анимацию.
                try:
                    model.setPlayRate(self.anim_play_rate, name)
                except Exception:
                    pass
                self.has_animation = True
                print(f"[Panda3D] Найдена анимация модели, воспроизвожу в цикле: {name!r} "
                      f"(speed={self.anim_play_rate})")
                return
            except Exception:
                continue
        self.has_animation = False

    # -- отрисовка ----------------------------------------------------------
    def render(self, dt: float, song_time: float) -> Optional[pygame.Surface]:
        """Отрендерить кадр и вернуть pygame.Surface (или None при ошибке)."""
        if not self.available or self.base is None or self.tex is None:
            return None
        try:
            base = self.base

            # Покачивание с частотой BPM, если своей анимации нет (для всех моделей).
            if self.holders and not self.has_animation:
                freq = self.bpm / 60.0
                bob = math.sin(2 * math.pi * freq * song_time) * self._bob_amp
                for holder in self.holders:
                    holder.setZ(self._base_z + bob)

            base.taskMgr.step()               # продвинуть задачи/анимации
            base.graphicsEngine.renderFrame() # отрендерить кадр

            w = self.tex.getXSize()
            h = self.tex.getYSize()
            if w <= 0 or h <= 0:
                return None

            ram = self.tex.getRamImageAs("RGBA")
            if ram is None:
                return None
            try:
                if ram.isNull():
                    return None
            except Exception:
                pass
            try:
                data = ram.getData()
            except Exception:
                data = bytes(ram)
            if not data or len(data) == 0:
                return None

            surf = pygame.image.frombuffer(data, (w, h), "RGBA").copy()
            surf = pygame.transform.flip(surf, False, True)  # Panda3D снизу-вверх
            # Подгоняем под размер окна на случай несовпадения.
            if surf.get_size() != (self.width, self.height):
                surf = pygame.transform.scale(surf, (self.width, self.height))
            return surf
        except Exception as exc:
            print(f"[Panda3D] Ошибка отрисовки кадра: {exc}", file=sys.stderr)
            return None

    def cleanup(self) -> None:
        """Освободить ресурсы Panda3D."""
        try:
            if self.base is not None:
                self.base.destroy()
        except Exception:
            pass
        self.base = None
        self.available = False


# ===========================================================================
# ИГРА
# ===========================================================================
class Game:
    """Состояние и логика ритм-игры."""

    def __init__(self, screen: pygame.Surface, notes: List[Note],
                 hit_sound: Optional[pygame.mixer.Sound], music_ok: bool,
                 notes_error: Optional[str] = None,
                 songs: Optional[List[Path]] = None,
                 notes_path: Path = NOTES_PATH) -> None:
        self.screen = screen
        self.all_notes = notes
        self.hit_sound = hit_sound
        self.music_ok = music_ok
        self.notes_error = notes_error
        self.notes_path = notes_path
        # Список песен для выбора в стартовом меню.
        self.songs: List[Path] = list(songs) if songs else []
        self.menu_song_index = 0
        # Главное меню: кнопки и текущий выбор.
        self.menu_buttons = ["Играть", "Выбор песни", "Рекорды", "Настройки"]
        self.menu_button_index = 0
        # Звуковые эффекты.
        self.sfx_volume = DEFAULT_MUSIC_VOLUME
        # Рекорд (лучший забег по очкам), загружается из SCORES_PATH.
        self.best_score = 0
        self._load_best_score()
        # Режим без здоровья (проще): промахи не отнимают HP, нет Game Over.
        self.no_hp = NO_HP_MODE
        # Выбор режима в стартовом меню (True = без HP, False = с HP).
        self.menu_no_hp = NO_HP_MODE
        # Громкость музыки 0.0..1.0 и состояние перетаскивания ползунка.
        self.music_volume = DEFAULT_MUSIC_VOLUME
        self.dragging_volume = False
        self.dragging_sfx = False
        self.volume_rect = pygame.Rect(0, 0, 0, 0)   # заполняется при отрисовке
        self.sfx_volume_rect = pygame.Rect(0, 0, 0, 0)

        self.font_title = _make_font(64)
        self.font_big = _make_font(48)
        self.font = _make_font(32)
        self.font_small = _make_font(24)

        # Слой для прозрачной полупрозрачной подложки под нотами.
        self.overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)

        self.state = STATE_MENU
        self._reset_runtime()

    # -- сброс состояния перед стартом -------------------------------------
    def _reset_runtime(self) -> None:
        self.notes: List[Note] = [Note(n.time, n.lane, n.duration) for n in self.all_notes]  # свежие копии
        self.active: List[Note] = []
        self.next_index = 0
        self.score = 0
        self.combo = 0
        self.hp = START_HP
        self.flash = [0.0] * LANES
        self.active_waves: List[RippleWave] = []   # волны от нажатий (чистятся в update)
        self._song_time = 0.0
        self._started = False
        self._song_start_ticks = 0
        self.music_playing = False
        self.last_note_time = max((n.end_time for n in self.notes), default=0.0)
        self.held_lanes = set()               # полосы, чьи клавиши сейчас зажаты
        self._pause_ticks = 0                  # pygame.time.get_ticks() в момент паузы

    # -- стартовое меню -----------------------------------------------------
    def toggle_menu_mode(self) -> None:
        """В стартовом меню переключить режим: с HP / без HP."""
        self.menu_no_hp = not self.menu_no_hp

    def select_song(self, delta: int) -> None:
        """В стартовом меню переключить песню (с циклической прокруткой)."""
        if not self.songs:
            return
        self.menu_song_index = (self.menu_song_index + delta) % len(self.songs)

    @property
    def selected_song(self) -> Optional[Path]:
        """Выбранная в меню песня."""
        if not self.songs:
            return None
        return self.songs[self.menu_song_index % len(self.songs)]

    def _notes_path_for_current_song(self) -> Path:
        """notes-файл для выбранной песни: per-song `<песня>.txt`, иначе notes.txt."""
        song = self.selected_song
        if song is not None:
            stem_txt = song.with_suffix(".txt")
            if stem_txt.exists():
                return stem_txt
            alt = NOTES_DIR / (song.stem + ".txt")
            if alt.exists():
                return alt
            alt2 = song.parent / (song.stem + ".txt")
            if alt2.exists():
                return alt2
        return self.notes_path

    def _load_current_notes(self) -> List[Note]:
        """Загрузить ноты для выбранной песни (с мягкой деградацией)."""
        path = self._notes_path_for_current_song()
        try:
            return load_notes(path)
        except FileNotFoundError as exc:
            self.notes_error = str(exc)
            return list(self.all_notes)   # фолбэк на исходно загруженные ноты

    # -- пауза --------------------------------------------------------------
    def pause(self) -> None:
        """Пауза во время игры (Esc). Музыка ставится на паузу."""
        if self.state != STATE_PLAYING:
            return
        self._pause_ticks = pygame.time.get_ticks()   # запомнить момент паузы
        self.state = STATE_PAUSED
        try:
            pygame.mixer.music.pause()
        except Exception:
            pass

    def resume(self) -> None:
        """Снять паузу, продолжить игру и музыку."""
        if self.state != STATE_PAUSED:
            return
        paused_for = pygame.time.get_ticks() - self._pause_ticks
        # Тихий режим (без музыки) считает время по системным часам —
        # сдвигаем старт, чтобы время песни не «прыгнуло» вперёд на паузу.
        if not self.music_playing:
            self._song_start_ticks += paused_for
        self.state = STATE_PLAYING
        try:
            pygame.mixer.music.unpause()
        except Exception:
            pass

    def toggle_pause(self) -> None:
        """Esc: поставить/снять паузу."""
        if self.state == STATE_PLAYING:
            self.pause()
        elif self.state == STATE_PAUSED:
            self.resume()

    # -- рекорды (лучший забег по очкам) ------------------------------------
    def _load_best_score(self) -> None:
        """Загрузить лучший счёт из SCORES_PATH."""
        self.best_score = 0
        try:
            if SCORES_PATH.exists():
                for line in SCORES_PATH.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line.startswith("best_score"):
                        self.best_score = int(line.split("=", 1)[1].strip())
                        return
        except Exception:
            self.best_score = 0

    def _save_best_score(self) -> None:
        try:
            SCORES_PATH.write_text(f"best_score={self.best_score}\n", encoding="utf-8")
        except Exception:
            pass

    def _update_record(self, score: int) -> bool:
        """Обновить рекорд, если score лучше. Возвращает True при новом рекорде."""
        if score > self.best_score:
            self.best_score = score
            self._save_best_score()
            return True
        return False

    def back_to_menu(self) -> None:
        """Вернуться в главное меню (используется по Esc после завершения забега)."""
        self._stop_music()
        self.state = STATE_MENU

    def menu_move(self, delta: int) -> None:
        """Переместить выбор кнопки в главном меню (циклически)."""
        n = len(self.menu_buttons)
        if n:
            self.menu_button_index = (self.menu_button_index + delta) % n

    def menu_activate(self) -> None:
        """Активировать выбранную кнопку главного меню."""
        if not self.menu_buttons:
            return
        label = self.menu_buttons[self.menu_button_index % len(self.menu_buttons)]
        if label == "Играть":
            self.start_or_restart(no_hp=self.menu_no_hp)
        elif label == "Выбор песни":
            self.state = STATE_SONG_SELECT
        elif label == "Рекорды":
            self._load_best_score()              # перечитать рекорд с диска
            self.state = STATE_SCORES
        elif label == "Настройки":
            self.state = STATE_SETTINGS

    # -- громкость музыки ---------------------------------------------------
    def set_music_volume(self, volume: float) -> None:
        """Установить громкость музыки 0.0..1.0 и применить к pygame.mixer."""
        self.music_volume = max(0.0, min(1.0, float(volume)))
        try:
            pygame.mixer.music.set_volume(self.music_volume)
        except Exception:
            pass

    def adjust_music_volume(self, delta: float) -> None:
        """Изменить громкость на delta (клавишами)."""
        self.set_music_volume(self.music_volume + delta)

    def set_sfx_volume(self, volume: float) -> None:
        """Громкость звуковых эффектов (попадания) 0.0..1.0."""
        self.sfx_volume = max(0.0, min(1.0, float(volume)))
        if self.hit_sound is not None:
            try:
                self.hit_sound.set_volume(self.sfx_volume)
            except Exception:
                pass

    # -- старт / перезапуск -------------------------------------------------
    def start_or_restart(self, no_hp: Optional[bool] = None) -> None:
        """Space/Enter — старт / перезапуск. no_hp задаёт режим (с/без HP)."""
        if no_hp is not None:
            self.no_hp = no_hp
        self._stop_music()
        # При выборе песни подгружаем ноты для выбранной песни (per-song или notes.txt).
        if self.songs:
            self.all_notes = self._load_current_notes()
        self._reset_runtime()
        self.state = STATE_PLAYING
        self._started = True
        self._song_start_ticks = pygame.time.get_ticks()
        self._start_music()

    # -- музыка -------------------------------------------------------------
    def _start_music(self) -> None:
        song = self.selected_song
        if self.music_ok and song is not None and song.exists():
            try:
                pygame.mixer.music.load(str(song))      # загрузить выбранную песню
                pygame.mixer.music.set_volume(self.music_volume)
                pygame.mixer.music.play()
                self.music_playing = True
                return
            except Exception as exc:
                print(f"[audio] Не удалось воспроизвести музыку {song}: {exc}", file=sys.stderr)
        self.music_playing = False

    def _stop_music(self) -> None:
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        self.music_playing = False

    # -- время песни --------------------------------------------------------
    def song_time(self) -> float:
        """Текущее время песни в секундах (из аудио или системных часов)."""
        if self.state != STATE_PLAYING:
            return self._song_time
        # Приоритет — реальная позиция аудиопотока (синхронизация с музыкой).
        if self.music_playing:
            try:
                pos = pygame.mixer.music.get_pos()
            except Exception:
                pos = -1
            if pos is not None and pos >= 0:
                return pos / 1000.0
        return max(0.0, (pygame.time.get_ticks() - self._song_start_ticks) / 1000.0)

    # -- комбо / множитель --------------------------------------------------
    def multiplier(self) -> int:
        if self.combo >= COMBO_X3:
            return 3
        if self.combo >= COMBO_X2:
            return 2
        return 1

    # -- обновление ---------------------------------------------------------
    def update(self, dt: float, song_time: float) -> None:
        # Волны живут своей жизнью даже в паузе/после конца — и удаляются по истечении.
        self.active_waves = [w for w in self.active_waves if w.update(dt)]
        if self.state != STATE_PLAYING:
            return
        self._song_time = song_time

        # Выпускаем ноты за LEAD_TIME до их удара.
        while (self.next_index < len(self.notes)
               and self.notes[self.next_index].time - LEAD_TIME <= song_time):
            self.active.append(self.notes[self.next_index])
            self.next_index += 1

        # Проверяем промахи и убираем отыгравшие ноты.
        still_active: List[Note] = []
        for note in self.active:
            if note.is_hold:
                # --- hold-нота: начало + зажим + отпускание в ритме ---
                start, end = note.time, note.end_time

                # промах по НАЧАЛУ hold (не нажали вовремя)
                if not note.hit and not note.missed and song_time > start + HIT_WINDOW:
                    note.missed = True
                    self._register_miss()
                    if self.state != STATE_PLAYING:
                        break

                # промах по ОТПУСКАНИЮ hold (не отпустили в ритме к концу)
                if note.hit and note.holding and not note.released \
                        and song_time > end + HOLD_RELEASE_WINDOW:
                    note.holding = False
                    note.hold_broken = True
                    note.missed = True
                    self._register_miss()         # промах: hold не завершён
                    if self.state != STATE_PLAYING:
                        break

                # убрать завершённую/просроченную hold-ноту
                if song_time > end + LEAD_TIME:
                    continue
                still_active.append(note)
                continue

            # --- короткая нота ---
            if note.hit:
                continue
            if not note.missed and song_time > note.time + HIT_WINDOW:
                note.missed = True
                self._register_miss()             # промах: нота прошла линию
                if self.state != STATE_PLAYING:
                    break
            if song_time > note.time + LEAD_TIME:
                continue                          # убрать старую ноту с экрана
            still_active.append(note)
        self.active = still_active

        # Затухание вспышек полос.
        for i in range(LANES):
            if self.flash[i] > 0.0:
                self.flash[i] = max(0.0, self.flash[i] - dt)

        # Конец песни: нот больше нет, активных нет, музыка закончилась.
        if self.state == STATE_PLAYING and self.next_index >= len(self.notes) and not self.active:
            music_busy = False
            if self.music_playing:
                try:
                    music_busy = pygame.mixer.music.get_busy()
                except Exception:
                    music_busy = False
            if not music_busy and song_time >= self.last_note_time + 0.5:
                self.state = STATE_END
                self._stop_music()
                self._update_record(self.score)

    # -- ввод ---------------------------------------------------------------
    def press_lane(self, lane: int, song_time: float) -> None:
        """Нажатие (KEYDOWN) на полосу в момент song_time."""
        if self.state != STATE_PLAYING:
            return

        self.held_lanes.add(lane)             # кнопка зажата
        self.flash[lane] = FLASH_TIME

        # Ищем незасчитанную ноту на этой полосе в пределах окна попадания.
        candidates = [
            n for n in self.active
            if not n.hit and not n.missed and n.lane == lane
            and abs(song_time - n.time) <= HIT_WINDOW
        ]
        if candidates:
            note = min(candidates, key=lambda n: abs(song_time - n.time))
            perfect = abs(song_time - note.time) <= PERFECT_WINDOW
            note.hit = True
            self.combo += 1
            self.score += SCORE_PER_HIT * self.multiplier()
            if not self.no_hp:
                self.hp = min(MAX_HP, self.hp + HP_HIT)
            self.flash[lane] = FLASH_TIME
            if note.is_hold:
                note.holding = True               # зажать: держать до отпускания в ритме
            if self.hit_sound is not None:
                try:
                    self.hit_sound.play()
                except Exception:
                    pass
        else:
            perfect = False
            self._register_miss()             # промах: нажатие впустую

        self._spawn_ripple(lane, perfect)

    def _spawn_ripple(self, lane: int, perfect: bool = False) -> None:
        """Двойная волна из центра зоны хита; за Perfect — крупнее и золотая."""
        x = LANE_LEFT + lane * LANE_WIDTH + LANE_WIDTH // 2
        color = PERFECT_RIPPLE_COLOR if perfect else LANE_COLORS[lane]
        scale = 1.35 if perfect else 1.0
        # Большая прозрачная + маленькая яркая: эффект «сочности».
        self.active_waves.append(RippleWave(
            x, HIT_LINE_Y, color, max_radius=RIPPLE_MAX_RADIUS * scale,
            lifetime=RIPPLE_LIFETIME * 1.2, width=3))
        self.active_waves.append(RippleWave(
            x, HIT_LINE_Y, color, max_radius=RIPPLE_MAX_RADIUS * 0.65 * scale,
            lifetime=RIPPLE_LIFETIME * 0.8, width=5))

    def release_lane(self, lane: int, song_time: float) -> None:
        """
        Отпускание (KEYUP) полосы. Для hold-ноты нужно отпустить В РИТМЕ
        к концу ноты (|song_time - end_time| <= HOLD_RELEASE_WINDOW).
        Ранний/поздний отпуск = промах и прерывание hold.
        """
        if self.state != STATE_PLAYING:
            self.held_lanes.discard(lane)
            return

        self.held_lanes.discard(lane)
        self.flash[lane] = FLASH_TIME

        # Активная зажатая hold-нота на этой полосе.
        candidates = [
            n for n in self.active
            if n.is_hold and n.lane == lane and n.hit and n.holding
            and not n.released and not n.hold_broken
        ]
        if not candidates:
            return
        note = min(candidates, key=lambda n: abs(song_time - n.end_time))
        note.holding = False

        if abs(song_time - note.end_time) <= HOLD_RELEASE_WINDOW:
            # отпустили в ритме -> успешное завершение hold
            note.released = True
            self.combo += 1
            self.score += SCORE_PER_RELEASE * self.multiplier()
            if not self.no_hp:
                self.hp = min(MAX_HP, self.hp + HP_HIT)
            if self.hit_sound is not None:
                try:
                    self.hit_sound.play()
                except Exception:
                    pass
        else:
            # отпустили слишком рано/поздно -> промах, hold прерван
            note.hold_broken = True
            note.missed = True
            self._register_miss()

    # -- промах -------------------------------------------------------------
    def _register_miss(self) -> None:
        self.combo = 0
        if self.no_hp:
            return                            # режим без HP: только сброс комбо
        self.hp = max(0, self.hp + HP_MISS)
        if self.hp <= 0 and self.state == STATE_PLAYING:
            self.state = STATE_GAME_OVER
            self._stop_music()
            self._update_record(self.score)

    # =====================================================================
    # ОТРИСОВКА
    # =====================================================================
    def draw(self, screen: pygame.Surface, song_time: float) -> None:
        self._draw_overlay(song_time)
        screen.blit(self.overlay, (0, 0))
        self._draw_ui(screen)

    def _draw_overlay(self, song_time: float) -> None:
        ov = self.overlay
        ov.fill((0, 0, 0, 0))

        x0 = LANE_LEFT
        width = LANE_AREA_WIDTH

        # Тёмная полупрозрачная подложка под полосами.
        panel = pygame.Rect(x0, 0, width, SCREEN_HEIGHT)
        pygame.draw.rect(ov, (*PANEL_COLOR, 150), panel)

        # Вертикальные полосы + разделители.
        for lane in range(LANES):
            lx = x0 + lane * LANE_WIDTH
            color = LANE_COLORS[lane]
            lane_surf = pygame.Surface((LANE_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            lane_surf.fill((*color, 12))
            ov.blit(lane_surf, (lx, 0))
            pygame.draw.line(ov, (*color, 60), (lx, 0), (lx, SCREEN_HEIGHT), 1)
        pygame.draw.line(ov, (*PANEL_COLOR, 200), (x0 + width, 0), (x0 + width, SCREEN_HEIGHT), 1)

        # Линия удара.
        pygame.draw.line(ov, (*HIT_LINE_COLOR, 230), (x0, HIT_LINE_Y), (x0 + width, HIT_LINE_Y), 4)

        # Рецепторы на линии удара (светятся при вспышке / нажатии).
        for lane in range(LANES):
            cx = x0 + lane * LANE_WIDTH + LANE_WIDTH // 2
            color = LANE_COLORS[lane]
            flash = self.flash[lane]
            receptor_color = _brighten(color, 0.5 + 0.5 * (flash / FLASH_TIME)) if flash > 0 else _brighten(color, 0.35)
            pygame.draw.circle(ov, (*receptor_color, 220), (cx, HIT_LINE_Y), NOTE_SIZE // 2 + 4, 3)
            draw_arrow(ov, (cx, HIT_LINE_Y), NOTE_SIZE * 0.62,
                       (*receptor_color, 200), LANE_DIRECTIONS[lane])

        # Вспышка полосы при попадании.
        for lane in range(LANES):
            if self.flash[lane] > 0:
                lx = x0 + lane * LANE_WIDTH
                a = int(90 * (self.flash[lane] / FLASH_TIME))
                flash_surf = pygame.Surface((LANE_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
                flash_surf.fill((*LANE_COLORS[lane], a))
                ov.blit(flash_surf, (lx, 0))
                pygame.draw.rect(ov, (*LANE_COLORS[lane], min(255, a + 60)),
                                 pygame.Rect(lx, HIT_LINE_Y - 8, LANE_WIDTH, 16))

        # Волны от нажатий: над фоном/рецепторами, но под нотами.
        for wave in self.active_waves:
            wave.draw(ov)

        # Ноты.
        if self.state == STATE_PLAYING or self.active:
            speed = (HIT_LINE_Y - SPAWN_Y) / LEAD_TIME   # px/сек падения
            for note in self.active:
                cx = x0 + note.lane * LANE_WIDTH + LANE_WIDTH // 2
                color = LANE_COLORS[note.lane]

                head_progress = (song_time - (note.time - LEAD_TIME)) / LEAD_TIME
                head_y = SPAWN_Y + head_progress * (HIT_LINE_Y - SPAWN_Y)

                if note.is_hold:
                    # --- hold-нота: голова + хвост до конца; не прячем пока не отпущена ---
                    if note.released or note.hold_broken:
                        continue
                    if note.missed and not note.holding:
                        continue
                    end_progress = (song_time - (note.end_time - LEAD_TIME)) / LEAD_TIME
                    tail_y = SPAWN_Y + end_progress * (HIT_LINE_Y - SPAWN_Y)
                    top = int(min(head_y, tail_y))
                    bottom = int(max(head_y, tail_y))
                    # Хвост-полоса.
                    bar_w = NOTE_SIZE * 2 // 3
                    bar = pygame.Rect(cx - bar_w // 2, top, bar_w, max(2, bottom - top))
                    tail_surf = pygame.Surface((bar.width, max(2, bar.height)), pygame.SRCALPHA)
                    tail_surf.fill((*color, 120))
                    ov.blit(tail_surf, bar.topleft)
                    pygame.draw.rect(ov, (*color, 200), bar, 2, border_radius=4)
                    # Маркер конца (когда отпускать).
                    if not note.released:
                        pygame.draw.circle(ov, (*color, 230), (cx, int(tail_y)), NOTE_SIZE // 2, 0)
                        pygame.draw.circle(ov, TEXT_COLOR, (cx, int(tail_y)), NOTE_SIZE // 2, 2)
                    # Подсветка зажатой полосы.
                    if note.holding:
                        pygame.draw.rect(ov, (*color, 90),
                                         pygame.Rect(cx - NOTE_SIZE, HIT_LINE_Y - 10, NOTE_SIZE * 2, 20), border_radius=5)
                    # Голова (если ещё не нажата).
                    if not note.hit:
                        if not (-NOTE_SIZE <= head_y <= SCREEN_HEIGHT + NOTE_SIZE):
                            continue
                        glow = pygame.Surface((NOTE_SIZE * 2, NOTE_SIZE * 2), pygame.SRCALPHA)
                        pygame.draw.circle(glow, (*color, 70), (NOTE_SIZE, NOTE_SIZE), NOTE_SIZE)
                        ov.blit(glow, (int(cx - NOTE_SIZE), int(head_y - NOTE_SIZE)))
                        draw_arrow(ov, (cx, head_y), NOTE_SIZE, color, LANE_DIRECTIONS[note.lane])
                    continue

                # --- короткая нота ---
                if note.hit or note.missed:
                    continue
                y = head_y
                if y < -NOTE_SIZE or y > SCREEN_HEIGHT + NOTE_SIZE:
                    continue
                # Мягкое свечение вокруг ноты.
                glow = pygame.Surface((NOTE_SIZE * 2, NOTE_SIZE * 2), pygame.SRCALPHA)
                pygame.draw.circle(glow, (*color, 70), (NOTE_SIZE, NOTE_SIZE), NOTE_SIZE)
                ov.blit(glow, (int(cx - NOTE_SIZE), int(y - NOTE_SIZE)))
                draw_arrow(ov, (cx, y), NOTE_SIZE, color, LANE_DIRECTIONS[note.lane])

    def _draw_ui(self, screen: pygame.Surface) -> None:
        s = screen
        # Верхняя панель.
        bar = pygame.Surface((SCREEN_WIDTH, 84), pygame.SRCALPHA)
        bar.fill((*PANEL_COLOR, 210))
        s.blit(bar, (0, 0))

        # Очки (слева).
        _draw_text(s, f"SCORE  {self.score}", (24, 14), self.font, TEXT_COLOR)
        # Комбо + множитель (по центру).
        combo_txt = f"COMBO {self.combo}   x{self.multiplier()}"
        _draw_text(s, combo_txt, (SCREEN_WIDTH // 2, 28), self.font, TEXT_COLOR, center=True)
        # Здоровье (справа) — только в режиме с HP.
        if not self.no_hp:
            hp_color = _hp_color(self.hp)
            _draw_text(s, f"HP {self.hp}", (SCREEN_WIDTH - 24, 14), self.font, hp_color)
            hp_w = int((SCREEN_WIDTH - 48) * 0.25)
            hp_x = SCREEN_WIDTH - 24 - hp_w
            pygame.draw.rect(s, (60, 20, 24), pygame.Rect(hp_x, 48, hp_w, 14), border_radius=4)
            fill = int(hp_w * (self.hp / MAX_HP))
            if fill > 0:
                pygame.draw.rect(s, hp_color, pygame.Rect(hp_x, 48, fill, 14), border_radius=4)
        else:
            # В режиме без HP показываем режим справа сверху.
            _draw_text(s, "NO-HP", (SCREEN_WIDTH - 24, 14), self.font_small, SUBTLE_COLOR)

        # Подсказка управления внизу.
        hint = "LEFT / DOWN / UP / RIGHT — удар     SPACE — старт/перезапуск     ESC — пауза"
        _draw_text(s, hint, (SCREEN_WIDTH // 2, SCREEN_HEIGHT - 22), self.font_small, SUBTLE_COLOR, center=True)

        # Сообщения состояний.
        if self.state == STATE_MENU:
            self._draw_menu(s)
        elif self.state == STATE_SONG_SELECT:
            self._draw_song_select(s)
        elif self.state == STATE_SCORES:
            self._draw_scores(s)
        elif self.state == STATE_SETTINGS:
            self._draw_settings(s)
        elif self.state == STATE_PAUSED:
            self._draw_paused(s)
        elif self.state == STATE_PAUSED_SETTINGS:
            self._draw_paused_settings(s)
        elif self.state == STATE_GAME_OVER:
            self._draw_center_panel(s, "GAME OVER",
                                    [f"Счёт: {self.score}   Рекорд: {self.best_score}",
                                     "SPACE — перезапустить     ESC — главное меню"])
        elif self.state == STATE_END:
            self._draw_center_panel(s, "ПЕСНЯ ЗАКОНЧИЛАСЬ",
                                    [f"Счёт: {self.score}   Рекорд: {self.best_score}",
                                     "SPACE — перезапустить     ESC — главное меню"])

        # Предупреждение, если notes.txt не загрузился.
        if self.notes_error:
            _draw_text(s, "notes.txt не найден — запустите python audio_analyzer.py",
                       (SCREEN_WIDTH // 2, SCREEN_HEIGHT - 50), self.font_small, (255, 120, 120), center=True)

    def _draw_menu(self, screen: pygame.Surface) -> None:
        """Главное меню (отдельное окно): кнопки Играть / Выбор песни / Рекорды / Настройки."""
        cx = SCREEN_WIDTH // 2
        cy = SCREEN_HEIGHT // 2
        box_w, box_h = 560, 470
        box = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        box.fill((0, 0, 0, 205))
        rect = box.get_rect(center=(cx, cy))
        screen.blit(box, rect)

        _draw_text(screen, "ALISTAR'S RHYTHM", (cx, rect.top + 46), self.font_title, TEXT_COLOR, center=True)
        _draw_text(screen, "Главное меню", (cx, rect.top + 96), self.font_small, SUBTLE_COLOR, center=True)

        # Кнопки меню.
        self._menu_button_rects = []
        n = len(self.menu_buttons)
        btn_w, btn_h, gap = 300, 52, 14
        first_y = rect.top + 150
        for i, label in enumerate(self.menu_buttons):
            bx = cx - btn_w // 2
            by = first_y + i * (btn_h + gap)
            brect = pygame.Rect(bx, by, btn_w, btn_h)
            self._menu_button_rects.append(brect)
            selected = (self.menu_button_index == i)
            color = LANE_COLORS[1] if selected else SUBTLE_COLOR
            fill = pygame.Surface((btn_w, btn_h), pygame.SRCALPHA)
            fill.fill((255, 255, 255, 36) if selected else (255, 255, 255, 12))
            screen.blit(fill, brect.topleft)
            pygame.draw.rect(screen, color, brect, 2, border_radius=10)
            mark = ">" if selected else " "
            _draw_text(screen, f"{mark}  {label}", (cx, by + btn_h // 2 - 2), self.font, TEXT_COLOR if selected else SUBTLE_COLOR, center=True)

        _draw_text(screen, "стрелки ↑/↓ + SPACE/ENTER    клик мышью    ESC — выход",
                   (cx, rect.bottom - 22), self.font_small, SUBTLE_COLOR, center=True)

    def _draw_song_select(self, screen: pygame.Surface) -> None:
        """Отдельное окно выбора песни."""
        cx = SCREEN_WIDTH // 2
        cy = SCREEN_HEIGHT // 2
        box_w, box_h = 720, 480
        box = pygame.Surface((box_w, box_h), pygame.SRCALPHA); box.fill((0, 0, 0, 205))
        rect = box.get_rect(center=(cx, cy)); screen.blit(box, rect)

        _draw_text(screen, "ВЫБОР ПЕСНИ", (cx, rect.top + 42), self.font_title, TEXT_COLOR, center=True)

        self._song_item_rects = []
        if not self.songs:
            _draw_text(screen, "Песни не найдены в assets/", (cx, cy), self.font, SUBTLE_COLOR, center=True)
        else:
            row_h = 40
            max_rows = 8
            total = len(self.songs)
            idx = self.menu_song_index % total
            # простая прокрутка: держим выбранный видимым
            start = max(0, min(idx - max_rows // 2, max(0, total - max_rows)))
            for row, i in enumerate(range(start, min(start + max_rows, total))):
                song = self.songs[i]
                ry = rect.top + 110 + row * row_h
                r = pygame.Rect(rect.left + 24, ry, box_w - 48, row_h - 4)
                self._song_item_rects.append((r, i))
                selected = (i == idx)
                if selected:
                    sel = pygame.Surface((r.width, r.height), pygame.SRCALPHA); sel.fill((255, 255, 255, 30)); screen.blit(sel, r.topleft)
                    pygame.draw.rect(screen, LANE_COLORS[1], r, 2, border_radius=8)
                mark = ">" if selected else " "
                _draw_text(screen, f"{mark} {song.name}", (rect.left + 36, ry + 8), self.font_small, TEXT_COLOR if selected else SUBTLE_COLOR)
            # Текущая песня + позиция.
            cur = self.songs[idx].name
            _draw_text(screen, f"Выбрано: {cur}   ({idx + 1}/{total})", (cx, rect.bottom - 56), self.font_small, TEXT_COLOR, center=True)

        _draw_text(screen, "↑/↓ выбор    SPACE/ENTER — играть    ESC — назад",
                   (cx, rect.bottom - 22), self.font_small, SUBTLE_COLOR, center=True)

    def _draw_scores(self, screen: pygame.Surface) -> None:
        """Отдельное окно рекордов: лучший забег по очкам."""
        cx = SCREEN_WIDTH // 2
        cy = SCREEN_HEIGHT // 2
        box_w, box_h = 560, 360
        box = pygame.Surface((box_w, box_h), pygame.SRCALPHA); box.fill((0, 0, 0, 205))
        rect = box.get_rect(center=(cx, cy)); screen.blit(box, rect)

        _draw_text(screen, "РЕКОРДЫ", (cx, rect.top + 44), self.font_title, TEXT_COLOR, center=True)
        _draw_text(screen, "Самый лучший забег по очкам", (cx, rect.top + 96), self.font_small, SUBTLE_COLOR, center=True)

        # Большая цифра рекорда.
        _draw_text(screen, f"{self.best_score}", (cx, cy + 6), self.font_big, LANE_COLORS[3], center=True)
        _draw_text(screen, "очков", (cx, cy + 46), self.font_small, SUBTLE_COLOR, center=True)

        _draw_text(screen, "ESC — назад", (cx, rect.bottom - 28), self.font_small, SUBTLE_COLOR, center=True)

    def _draw_settings(self, screen: pygame.Surface, title: str = "НАСТРОЙКИ",
                       back_label: str = "ESC — назад") -> None:
        """Отдельное окно настроек: микшер громкости + режим."""
        cx = SCREEN_WIDTH // 2
        cy = SCREEN_HEIGHT // 2
        box_w, box_h = 620, 460
        box = pygame.Surface((box_w, box_h), pygame.SRCALPHA); box.fill((0, 0, 0, 205))
        rect = box.get_rect(center=(cx, cy)); screen.blit(box, rect)

        _draw_text(screen, title, (cx, rect.top + 42), self.font_title, TEXT_COLOR, center=True)

        # --- Микшер громкости ---
        _draw_text(screen, "МИКШЕР ГРОМКОСТИ", (rect.left + 24, rect.top + 100), self.font, TEXT_COLOR)
        slider_x = rect.left + 24
        # Громкость музыки.
        self._draw_slider(screen, "Музыка", self.music_volume, slider_x, rect.top + 150, box_w - 48, "volume_rect")
        # Громкость звуковых эффектов.
        self._draw_slider(screen, "Звуки (попадания)", self.sfx_volume, slider_x, rect.top + 235, box_w - 48, "sfx_volume_rect")

        # --- Режим игры ---
        mode_label = "Без HP" if self.menu_no_hp else "С HP"
        _draw_text(screen, f"Режим игры: {mode_label}", (rect.left + 24, rect.top + 320), self.font_small, TEXT_COLOR)
        _draw_text(screen, "(←/→ или клик — переключить;  [ / ] — громкость музыки,  - / = — звуки)",
                   (rect.left + 24, rect.top + 346), self.font_small, SUBTLE_COLOR)

        _draw_text(screen, back_label, (cx, rect.bottom - 22), self.font_small, SUBTLE_COLOR, center=True)

    def _draw_slider(self, screen: pygame.Surface, label: str, value: float,
                     x: int, y: int, width: int, rect_attr: str) -> None:
        """Общий горизонтальный ползунок. rect_attr — атрибут для хит-теста мыши."""
        track_w = width - 90
        track_h = 14
        _draw_text(screen, label, (x, y - 22), self.font_small, TEXT_COLOR)
        track = pygame.Rect(x, y, track_w, track_h)
        setattr(self, rect_attr, track)
        pygame.draw.rect(screen, (60, 60, 72), track, border_radius=7)
        fill_w = int(track_w * value)
        if fill_w > 0:
            pygame.draw.rect(screen, LANE_COLORS[1], pygame.Rect(x, y, fill_w, track_h), border_radius=7)
        pygame.draw.rect(screen, SUBTLE_COLOR, track, 1, border_radius=7)
        knob = pygame.Rect(x + fill_w - 7, y - 5, 14, track_h + 10)
        pygame.draw.rect(screen, TEXT_COLOR, knob, border_radius=4)
        pct = int(round(value * 100))
        _draw_text(screen, f"{pct}%", (x + track_w + 12, y - 4), self.font_small, TEXT_COLOR)

    def _draw_paused(self, screen: pygame.Surface) -> None:
        """Экран паузы: кнопки «Настройки» и «Выйти в главное меню»."""
        cx = SCREEN_WIDTH // 2
        cy = SCREEN_HEIGHT // 2
        box_w, box_h = 520, 320
        box = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        box.fill((0, 0, 0, 200))
        rect = box.get_rect(center=(cx, cy))
        screen.blit(box, rect)

        _draw_text(screen, "ПАУЗА", (cx, rect.top + 42), self.font_title, TEXT_COLOR, center=True)

        btn_w, btn_h, gap = 300, 46, 14

        # Кнопка «Настройки» (микшер громкости музыки + нажатия кнопок).
        settings_rect = pygame.Rect(cx - btn_w // 2, rect.top + 150, btn_w, btn_h)
        self._pause_settings_rect = settings_rect
        self._draw_button(screen, settings_rect, "Настройки")

        # Кнопка «Выйти в главное меню».
        menu_rect = pygame.Rect(cx - btn_w // 2, settings_rect.bottom + gap, btn_w, btn_h)
        self._pause_menu_rect = menu_rect
        self._draw_button(screen, menu_rect, "Выйти в главное меню")

        _draw_text(screen, "ESC / SPACE — продолжить     S — настройки     M — меню",
                   (cx, rect.bottom - 24), self.font_small, SUBTLE_COLOR, center=True)

    def _draw_paused_settings(self, screen: pygame.Surface) -> None:
        """Настройки из паузы: микшер громкости песни + нажатия кнопок."""
        self._draw_settings(screen, title="НАСТРОЙКИ", back_label="ESC — назад к паузе")

    def _draw_button(self, screen: pygame.Surface, rect: pygame.Rect, label: str,
                     color=None) -> None:
        """Отрисовать кнопку."""
        color = color or LANE_COLORS[1]
        fill = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        fill.fill((255, 255, 255, 24))
        screen.blit(fill, rect.topleft)
        pygame.draw.rect(screen, color, rect, 2, border_radius=10)
        _draw_text(screen, label, (rect.centerx, rect.centery - 1), self.font_small, TEXT_COLOR, center=True)

    def _draw_volume_slider(self, screen: pygame.Surface) -> None:
        """Ползунок громкости музыки (клик/перетаскивание мышью)."""
        self._draw_slider(screen, "ГРОМКОСТЬ МУЗЫКИ", self.music_volume, 24, 48, 300, "volume_rect")
        _draw_text(screen, "мышью тяни  |  [ / ]", (24, 70), self.font_small, SUBTLE_COLOR)

    def _draw_center_panel(self, screen: pygame.Surface, title: str, lines: List[str]) -> None:
        cx = SCREEN_WIDTH // 2
        cy = SCREEN_HEIGHT // 2
        box = pygame.Surface((760, 200 + 34 * len(lines)), pygame.SRCALPHA)
        box.fill((0, 0, 0, 190))
        rect = box.get_rect(center=(cx, cy))
        screen.blit(box, rect)
        _draw_text(screen, title, (cx, rect.top + 48), self.font_title, TEXT_COLOR, center=True)
        for i, line in enumerate(lines):
            _draw_text(screen, line, (cx, rect.top + 110 + i * 34), self.font, SUBTLE_COLOR, center=True)


# ===========================================================================
# ЦВЕТОВЫЕ ПОМОЩНИКИ
# ===========================================================================
def _brighten(color: Tuple[int, int, int], factor: float) -> Tuple[int, int, int]:
    """Осветлить/затемнить цвет, сохраняя диапазон 0..255."""
    return tuple(max(0, min(255, int(c * factor))) for c in color)  # type: ignore


def _hp_color(hp: int) -> Tuple[int, int, int]:
    if hp > 50:
        return (90, 225, 120)
    if hp > 25:
        return (255, 210, 60)
    return (255, 80, 90)


# Аудио-расширения для поиска песен.
AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".flac"}


def discover_songs(assets_dir: Path | str = ASSETS_DIR) -> List[Path]:
    """Найти аудиофайлы-песни в папке assets (кроме звука попадания hit.*)."""
    assets_dir = Path(assets_dir)
    songs: List[Path] = []
    if not assets_dir.exists():
        return songs
    hit_name = HIT_SOUND_PATH.name.lower()
    for p in sorted(assets_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
            if p.name.lower() == hit_name:
                continue
            songs.append(p)
    return songs


def _volume_from_x(rect: pygame.Rect, mouse_x: int) -> float:
    """Перевести x-координату мыши в громкость 0.0..1.0 по треку ползунка."""
    if rect.width <= 0:
        return 0.0
    return max(0.0, min(1.0, (mouse_x - rect.left) / rect.width))


def _draw_fallback_background(screen: pygame.Surface) -> None:
    """Тёмный фон-заглушка, если 3D недоступно."""
    screen.fill(BG_COLOR)
    # Лёгкий вертикальный градиент.
    for y in range(0, SCREEN_HEIGHT, 4):
        shade = int(10 + 14 * (y / SCREEN_HEIGHT))
        pygame.draw.rect(screen, (shade, shade, shade + 4), pygame.Rect(0, y, SCREEN_WIDTH, 4))


# ===========================================================================
# ТОЧКА ВХОДА
# ===========================================================================
def main() -> int:
    pygame.init()

    # --- Аудио ---
    mixer_ok = False
    try:
        pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        mixer_ok = True
    except Exception as exc:
        print(f"[audio] pygame.mixer недоступен: {exc}", file=sys.stderr)

    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption(WINDOW_TITLE)

    # --- Музыка + список песен для выбора в меню ---
    # Загрузка конкретной песни происходит при старте (_start_music).
    songs = discover_songs(ASSETS_DIR)
    music_ok = mixer_ok
    if not songs:
        print(f"[audio] Песни не найдены в {ASSETS_DIR}; играем без звука.", file=sys.stderr)

    hit_sound = load_hit_sound() if mixer_ok else None

    # --- Ноты ---
    notes_error: Optional[str] = None
    try:
        notes = load_notes(NOTES_PATH)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        notes = []
        notes_error = str(exc)

    # --- 3D-фон (Panda3D, опционально; по умолчанию выключено, игра проще) ---
    panda = None
    if ALISTAR_ENABLED:
        panda = PandaBackground(SCREEN_WIDTH, SCREEN_HEIGHT, ALISTAR_MODEL_PATH, bpm=BPM)

    game = Game(screen, notes, hit_sound, music_ok, notes_error=notes_error,
                songs=songs, notes_path=NOTES_PATH)

    clock = pygame.time.Clock()      # pygame.time.Clock() для 60 FPS
    running = True

    try:
        while running:
            dt = clock.tick(FPS) / 1000.0
            song_time = game.song_time()

            # --- События ---
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    key = event.key
                    if key == pygame.K_q:                            # Q — выход из игры
                        running = False
                    elif key == pygame.K_ESCAPE:
                        # Esc: во время игры — пауза; после завершения забега — в главное меню;
                        # в подменю — назад; в главном меню — выход из игры.
                        if game.state == STATE_PAUSED_SETTINGS:
                            game.state = STATE_PAUSED                # из настроек паузы — назад к паузе
                        elif game.state in (STATE_PLAYING, STATE_PAUSED):
                            game.toggle_pause()
                        elif game.state in (STATE_END, STATE_GAME_OVER):
                            game.back_to_menu()                      # после забега -> главное меню, НЕ выход
                        elif game.state in (STATE_SONG_SELECT, STATE_SCORES, STATE_SETTINGS):
                            game.state = STATE_MENU                  # назад в главное меню
                        else:
                            running = False                          # в главном меню — выход
                    elif key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                        if game.state == STATE_MENU:
                            game.menu_activate()                     # Играть / Выбор песни / Рекорды / Настройки
                        elif game.state == STATE_SONG_SELECT:
                            game.start_or_restart(no_hp=game.menu_no_hp)   # выбранная песня + играть
                        elif game.state == STATE_PAUSED:
                            game.resume()                            # SPACE в паузе — продолжить
                        elif game.state in (STATE_END, STATE_GAME_OVER):
                            game.start_or_restart()                  # перезапуск забега
                        elif game.state == STATE_PLAYING:
                            game.start_or_restart()                  # SPACE в игре — перезапуск (как в ТЗ)
                        song_time = game.song_time()
                    elif game.state == STATE_MENU:
                        # Главное меню: ↑/↓ выбор кнопки.
                        if key in (pygame.K_UP, pygame.K_DOWN):
                            game.menu_move(+1 if key == pygame.K_DOWN else -1)
                        elif key in (pygame.K_LEFT, pygame.K_RIGHT):
                            game.toggle_menu_mode()                  # (на всякий) режим с/без HP
                    elif game.state == STATE_SONG_SELECT:
                        # Выбор песни: ↑/↓; PgUp/PgDn страницы.
                        if key in (pygame.K_UP, pygame.K_DOWN):
                            game.select_song(+1 if key == pygame.K_DOWN else -1)
                        elif key == pygame.K_PAGEUP:
                            game.select_song(-5)
                        elif key == pygame.K_PAGEDOWN:
                            game.select_song(+5)
                    elif game.state == STATE_SETTINGS:
                        # Настройки: микшер громкости + режим.
                        if key in (pygame.K_LEFT, pygame.K_RIGHT):
                            game.toggle_menu_mode()
                        elif key == pygame.K_LEFTBRACKET:
                            game.adjust_music_volume(-VOLUME_STEP)
                        elif key == pygame.K_RIGHTBRACKET:
                            game.adjust_music_volume(+VOLUME_STEP)
                        elif key == pygame.K_MINUS:
                            game.set_sfx_volume(game.sfx_volume - VOLUME_STEP)
                        elif key == pygame.K_EQUALS:
                            game.set_sfx_volume(game.sfx_volume + VOLUME_STEP)
                    elif game.state == STATE_PAUSED:
                        if key == pygame.K_m:                       # M в паузе — выйти в главное меню
                            game.back_to_menu()
                        elif key == pygame.K_s:                     # S в паузе — настройки
                            game.state = STATE_PAUSED_SETTINGS
                    elif game.state == STATE_PAUSED_SETTINGS:
                        # Настройки из паузы: микшер громкости песни + нажатия кнопок.
                        if key in (pygame.K_LEFT, pygame.K_RIGHT):
                            game.toggle_menu_mode()
                        elif key == pygame.K_LEFTBRACKET:
                            game.adjust_music_volume(-VOLUME_STEP)
                        elif key == pygame.K_RIGHTBRACKET:
                            game.adjust_music_volume(+VOLUME_STEP)
                        elif key == pygame.K_MINUS:
                            game.set_sfx_volume(game.sfx_volume - VOLUME_STEP)
                        elif key == pygame.K_EQUALS:
                            game.set_sfx_volume(game.sfx_volume + VOLUME_STEP)
                    elif game.state == STATE_PLAYING:
                        for lane, key2 in enumerate(LANE_KEYS):      # стрелки — удар по полосе
                            if key == key2:
                                game.press_lane(lane, song_time)
                                break

                # --- Отпускание клавиши (для hold-нот: отпустить в ритме) ---
                elif event.type == pygame.KEYUP:
                    for lane, key in enumerate(LANE_KEYS):
                        if event.key == key:
                            game.release_lane(lane, song_time)
                            break

                # --- Мышь ---
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    pos = event.pos
                    # Ползунки громкости (настройки главного меню / настройки паузы).
                    if game.state in (STATE_SETTINGS, STATE_PAUSED_SETTINGS) and game.volume_rect.collidepoint(pos):
                        game.dragging_volume = True
                        game.set_music_volume(_volume_from_x(game.volume_rect, pos[0]))
                    elif game.state in (STATE_SETTINGS, STATE_PAUSED_SETTINGS) and game.sfx_volume_rect.collidepoint(pos):
                        game.dragging_sfx = True
                        game.set_sfx_volume(_volume_from_x(game.sfx_volume_rect, pos[0]))
                    # Клик по кнопке «Настройки» на паузе.
                    elif game.state == STATE_PAUSED and getattr(game, "_pause_settings_rect", None) is not None \
                            and game._pause_settings_rect.collidepoint(pos):
                        game.state = STATE_PAUSED_SETTINGS
                    # Клик по кнопке «Выйти в главное меню» на паузе.
                    elif game.state == STATE_PAUSED and getattr(game, "_pause_menu_rect", None) is not None \
                            and game._pause_menu_rect.collidepoint(pos):
                        game.back_to_menu()
                    # Клик по кнопкам главного меню.
                    elif game.state == STATE_MENU:
                        for i, brect in enumerate(getattr(game, "_menu_button_rects", [])):
                            if brect.collidepoint(pos):
                                game.menu_button_index = i
                                game.menu_activate()
                                break
                    # Клик по песне в выборе песни.
                    elif game.state == STATE_SONG_SELECT:
                        for srect, idx in getattr(game, "_song_item_rects", []):
                            if srect.collidepoint(pos):
                                game.menu_song_index = idx
                                break
                elif event.type == pygame.MOUSEMOTION:
                    if game.dragging_volume and event.buttons and event.buttons[0]:
                        game.set_music_volume(_volume_from_x(game.volume_rect, event.pos[0]))
                    elif game.dragging_sfx and event.buttons and event.buttons[0]:
                        game.set_sfx_volume(_volume_from_x(game.sfx_volume_rect, event.pos[0]))
                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 1:
                        game.dragging_volume = False
                        game.dragging_sfx = False

            # --- Обновление ---
            game.update(dt, song_time)

            # --- Отрисовка: (опционально 3D-фон) + прозрачный 2D-слой ---
            bg_time = pygame.time.get_ticks() / 1000.0
            bg_surface = panda.render(dt, bg_time) if panda is not None else None
            if bg_surface is not None:
                screen.blit(bg_surface, (0, 0))
            else:
                _draw_fallback_background(screen)

            game.draw(screen, song_time)
            pygame.display.flip()
    finally:
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        if panda is not None:
            panda.cleanup()
        pygame.quit()

    return 0


if __name__ == "__main__":
    sys.exit(main())
