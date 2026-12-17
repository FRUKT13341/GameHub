#!/usr/bin/env python3
"""Ритм-стрелки: пять треков со звёздами сложности, синтезируемая музыка и пауза на ПРОБЕЛ."""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import random
import sys
import tempfile
import wave
from dataclasses import dataclass, replace
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "0")
try:
    import pygame
except ImportError:
    pygame = None

try:
    import numpy as np
except ImportError:
    np = None


# ---------------------------------------------------------------------------
# Константы
# ---------------------------------------------------------------------------

WIDTH, HEIGHT, FPS = 1280, 720, 60
LANES = 4
DEFAULT_BPM = 118.0
LEAD_IN_BEATS = 4.0
HIT_Y = 584.0
LANE_CENTERS = [382, 554, 726, 898]
LANE_HALF_WIDTH = 68
LANE_LEFT = LANE_CENTERS[0] - LANE_HALF_WIDTH
LANE_RIGHT = LANE_CENTERS[-1] + LANE_HALF_WIDTH
PERFECT_WINDOW, GOOD_WINDOW, MISS_WINDOW = 0.052, 0.112, 0.185
MISS_LIMIT, MISS_WINDOW_SECONDS = 3, 3.0
TOP_Y = 92.0
PX_PER_BEAT = (HIT_Y - TOP_Y) / LEAD_IN_BEATS
SAMPLE_RATE = 44100
SYNTH_VERSION = 4
TAIL_SECONDS = 1.8
PREVIEW_START_BEAT = 20.0
PREVIEW_SECONDS = 11.0
MENU_VISIBLE_ROWS = 8
RANK_ORDER = {"P+": 0, "S": 1, "A": 2, "B": 3, "C": 4, "D": 5}
RANK_COLORS = {
    "P+": (255, 150, 235),
    "S": (255, 224, 110),
    "A": (110, 233, 180),
    "B": (112, 206, 255),
    "C": (255, 176, 100),
    "D": (255, 112, 136),
}

DARK = (11, 15, 34)
WHITE = (238, 243, 255)
MUTED = (128, 146, 196)
CYAN = (84, 222, 240)
GOLD = (255, 226, 120)
LANE_COLORS = [(255, 93, 143), (54, 214, 231), (124, 226, 107), (255, 184, 77)]
LANE_ANGLES = [180.0, 90.0, -90.0, 0.0]
ARROW_BASE = [
    (-0.58, -0.20), (-0.12, -0.20), (-0.12, -0.58), (0.58, 0.0),
    (-0.12, 0.58), (-0.12, 0.20), (-0.58, 0.20),
]
CHORDS = {
    "C": ((36, 43, 48, 52, 55), 36),
    "Am": ((45, 52, 57, 60, 64), 45),
    "F": ((41, 48, 53, 57, 60), 41),
    "G": ((43, 50, 55, 59, 62), 43),
    "Dm": ((50, 57, 62, 65, 69), 38),
    "Bb": ((46, 53, 58, 62, 65), 46),
    "Em": ((40, 47, 52, 55, 59), 40),
    "D": ((38, 45, 50, 54, 57), 38),
    "A": ((45, 52, 57, 61, 64), 45),
    "Bm": ((47, 54, 59, 62, 66), 47),
    "C#": ((49, 56, 61, 65, 68), 49),
    "F#m": ((42, 49, 54, 57, 61, 66), 42),
}


# ---------------------------------------------------------------------------
# Пять треков: мелодия = карта стрелок, аккорды = аккомпанемент
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Track:
    index: int
    title: str
    genre: str
    difficulty: int
    bpm: float
    song_beats: float
    color: tuple
    melody: tuple
    chords: tuple
    chart: tuple
    audio_name: str
    slug: str

    @property
    def beat_seconds(self):
        return 60.0 / self.bpm

    @property
    def duration(self):
        return self.song_beats * self.beat_seconds


def _line(start, items):
    return [(start + off, lane, midi, dur) for off, lane, midi, dur in items]


_LANE_FROM_CHAR = {"L": 0, "D": 1, "U": 2, "R": 3}


def _with_lanes(events, code):
    """Подменяет дорожки партии по строке L/D/U/R, сохраняя ритм и высоты нот."""
    if len(events) != len(code):
        raise ValueError(f"длина партии {len(events)} не совпадает с рисунком {len(code)}")
    return [(beat, _LANE_FROM_CHAR[ch], midi, dur) for (beat, _, midi, dur), ch in zip(events, code)]


def _make_track(index, title, genre, difficulty, bpm, song_beats, chord_names, melody, slug):
    melody = tuple(sorted(melody, key=lambda item: item[0]))
    chords = tuple((4.0 * i, 4.0, name) for i, name in enumerate(chord_names))
    chart = tuple(sorted(((lane, float(beat)) for beat, lane, _, _ in melody), key=lambda item: (item[1], item[0])))
    return Track(
        index=index, title=title, genre=genre, difficulty=difficulty, bpm=bpm,
        song_beats=float(song_beats), color=LANE_COLORS[(index - 1) % LANES],
        melody=melody, chords=chords, chart=chart,
        audio_name=f"0{index}-{slug}-v{SYNTH_VERSION}.wav", slug=slug,
    )


def build_tracks():
    # 1★ «Порог рассвета» — эмбиент, C major, 90 BPM: все четыре стрелки в спокойном рисунке.
    t1 = (
        _line(4, [(0, 0, 64, 1.6), (2, 1, 67, 1.6), (4, 2, 69, 1.6), (6, 3, 72, 1.6)])
        + _line(12, [(0, 1, 65, 1.6), (2, 2, 69, 1.6), (4, 0, 67, 1.4), (6, 3, 74, 1.6)])
        + _line(20, [(0, 3, 76, 1.6), (2, 2, 72, 1.5), (4, 0, 69, 1.6), (6, 1, 72, 1.6)])
        + _line(28, [(0, 0, 65, 1.6), (2, 1, 69, 1.6), (4, 2, 71, 1.5), (6, 3, 74, 1.6)])
        + _line(36, [(0, 3, 76, 1.4), (2, 0, 72, 1.4), (4, 2, 74, 1.4), (6, 3, 76, 1.4)])
        + _line(44, [(0, 0, 69, 1.5), (2, 2, 72, 1.5), (4, 3, 71, 1.5), (6, 1, 74, 1.5)])
        + [(52, 0, 72, 2.0)]
    )
    c1 = ["Am", "C", "Am", "F", "G", "C", "Am", "F", "G", "C", "Am", "F", "G", "C"]

    # 2★ «Шаги по стеклу» — lo-fi, A minor, 102 BPM: четверти с восьмыми всплесками.
    t2 = (
        _line(4, [(0, 0, 69, .85), (1, 1, 72, .8), (2, 2, 76, .85), (3, 3, 72, .8), (4, 2, 69, .85), (5, 1, 65, .85), (6, 0, 69, .85)])
        + _line(12, [(0, 0, 67, .85), (1, 1, 72, .8), (2, 2, 74, .85), (3, 3, 72, .8), (4, 2, 71, .85), (5, 1, 67, .85), (6, 2, 71, .85)])
        + _line(20, [(0, 1, 69, .8), (1, 2, 72, .8), (2, 0, 69, .8), (2.5, 1, 65, .42), (3, 0, 69, .55), (4, 2, 72, .8), (5, 3, 69, .8), (6, 1, 65, .8), (7, 2, 67, .8)])
        + _line(28, [(0, 3, 76, .8), (1, 2, 72, .8), (2, 3, 74, .8), (2.5, 1, 72, .42), (3, 0, 67, .55), (4, 1, 71, .8), (5, 2, 74, .8), (6, 1, 71, .8), (7, 0, 67, .8)])
        + _line(36, [(0, 3, 76, .8), (1, 2, 72, .8), (2, 1, 69, .8), (2.5, 0, 72, .42), (3, 3, 76, .55), (4, 2, 72, .8), (5, 1, 69, .8), (6, 0, 65, .8), (7, 2, 69, .8)])
        + _line(44, [(0, 3, 79, .8), (1, 2, 76, .8), (2, 1, 72, .8), (2.5, 2, 76, .42), (3, 3, 74, .55), (4, 1, 71, .8), (5, 2, 74, .8), (6, 0, 71, .8), (7, 1, 67, .8)])
        + _line(52, [(0, 1, 72, .8), (1, 0, 69, .8), (2, 2, 65, .8), (3, 1, 69, .8), (4, 3, 72, .8), (5, 2, 69, .8), (6, 0, 72, 1.6)])
    )
    c2 = ["G", "Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "F"]

    # 3★ «Неоновый дождь» — synthwave, D minor, 118 BPM: семь разных фраз вместо повтора A/B.
    m3p1 = [(0, 2, 74, .42), (.5, 3, 77, .42), (1.5, 1, 70, .42), (2, 2, 72, .42), (2.5, 3, 74, .42), (3, 0, 72, .70),
            (4, 3, 77, .42), (4.5, 2, 74, .42), (5.5, 1, 72, .42), (6, 2, 69, .42), (6.5, 0, 72, .42), (7, 1, 69, .70)]
    m3p2 = [(0, 3, 76, .42), (.75, 2, 74, .42), (1.25, 3, 72, .42), (1.75, 1, 69, .42), (2, 0, 72, .42), (2.5, 3, 74, .42), (3, 2, 76, .70),
            (4, 2, 77, .42), (4.5, 3, 81, .42), (5.25, 2, 77, .42), (5.75, 1, 74, .42), (6.5, 0, 72, .42), (7, 3, 74, .70)]
    m3p3 = [(0, 0, 70, .42), (.5, 1, 74, .42), (1, 2, 77, .42), (1.5, 3, 79, .42), (2, 2, 77, .42), (2.5, 1, 74, .42), (3, 0, 72, .70),
            (4, 1, 69, .42), (4.5, 2, 72, .42), (5, 3, 77, .42), (5.75, 2, 74, .42), (6.25, 1, 72, .42), (7, 0, 69, .70)]
    m3p4 = [(0, 3, 76, .42), (.5, 2, 72, .42), (1, 1, 67, .42), (1.5, 0, 72, .42), (2, 3, 79, .42), (2.5, 2, 76, .21), (2.75, 3, 79, .21), (3.25, 2, 76, .42), (3.75, 1, 72, .35),
            (4, 2, 74, .42), (4.5, 3, 77, .42), (5, 2, 81, .42), (5.5, 1, 79, .42), (6, 3, 77, .42), (6.5, 0, 74, .42), (7, 1, 69, .70)]
    m3p5 = [(0, 3, 74, .42), (.5, 2, 77, .42), (1, 3, 74, .42), (1.5, 0, 70, .42), (2, 1, 72, .42), (2.5, 2, 74, .42), (3.25, 3, 77, .42), (3.75, 2, 74, .42),
            (4, 1, 72, .42), (4.5, 0, 69, .42), (5, 1, 72, .42), (5.5, 2, 77, .42), (6, 3, 79, .42), (6.5, 2, 77, .42), (7, 1, 69, .70)]
    m3p6 = [(0, 3, 76, .20), (.25, 2, 79, .20), (.5, 1, 76, .20), (.75, 0, 72, .20), (1, 1, 74, .42), (1.5, 2, 76, .42), (2, 3, 79, .42), (2.5, 2, 76, .42), (3, 1, 74, .42), (3.5, 3, 72, .42),
            (4, 2, 74, .20), (4.25, 3, 77, .20), (4.5, 2, 81, .20), (4.75, 1, 77, .20), (5, 0, 74, .20), (5.5, 1, 77, .42), (6, 3, 81, .42), (6.5, 2, 79, .42), (7, 1, 77, .70)]
    m3p7 = [(0, 3, 74, .42), (.5, 2, 77, .42), (1, 1, 74, .42), (1.5, 0, 70, .70), (2.5, 1, 72, .42), (3, 2, 74, .70),
            (4, 3, 72, .42), (4.5, 2, 77, .42), (5, 1, 74, .42), (5.5, 0, 72, .42), (6, 1, 69, .42), (6.5, 0, 72, .42), (7, 1, 69, 1.8)]
    t3 = (_line(4, m3p1) + _line(12, m3p2) + _line(20, m3p3) + _line(28, m3p4)
          + _line(36, m3p5) + _line(44, m3p6) + _line(52, m3p7))
    c3 = ["Dm", "Bb", "F", "C", "Dm", "Bb", "F", "C", "Dm", "Bb", "F", "C", "Dm", "Bb", "F", "Dm"]

    # 4★ «Разрыв цепи» — synth-rock, E minor, 132 BPM: у каждой фразы свой рисунок дорожек.
    m4x_base = [(0, 67, .40), (.5, 72, .40), (1, 71, .40), (1.5, 72, .40), (2, 67, .40), (2.5, 64, .40), (3, 67, .40),
                (4, 74, .40), (4.5, 71, .40), (5, 74, .40), (5.5, 71, .40), (6, 67, .40), (6.5, 64, .40), (7, 67, .40), (7.5, 71, .40)]
    m4y_base = [(0, 74, .40), (.5, 69, .40), (1, 66, .40), (1.5, 69, .40), (2, 74, .40), (2.5, 62, .40), (3, 69, .40),
                (4, 64, .40), (4.5, 67, .40), (5, 71, .40), (5.5, 76, .40), (6, 74, .40), (6.5, 71, .40), (7, 67, .40), (7.5, 64, .40)]
    x_lanes = [
        [0, 2, 3, 1, 2, 1, 0, 3, 1, 2, 3, 0, 1, 2, 3],
        [1, 2, 3, 0, 2, 1, 3, 0, 1, 2, 3, 0, 1, 2, 3],
        [0, 1, 2, 0, 3, 1, 2, 3, 0, 1, 3, 2, 1, 2, 3],
        [2, 0, 3, 1, 2, 0, 1, 3, 2, 0, 3, 1, 0, 3, 2],
    ]
    y_lanes = [
        [0, 2, 1, 3, 0, 2, 1, 3, 0, 1, 2, 3, 1, 0, 2],
        [1, 0, 2, 3, 1, 0, 2, 3, 1, 0, 2, 3, 0, 2, 1],
        [2, 3, 1, 0, 2, 3, 1, 0, 2, 3, 1, 0, 2, 3, 1],
        [0, 1, 3, 2, 0, 1, 3, 2, 0, 3, 1, 2, 0, 1, 3],
    ]
    t4 = []
    for i, start in enumerate((4, 12, 20, 28, 36, 44, 52, 60)):
        base = m4x_base if i % 2 == 0 else m4y_base
        lanes = x_lanes[(i // 2) % 4] if i % 2 == 0 else y_lanes[(i // 2) % 4]
        t4 += _line(start, [(off, lanes[j], midi, dur) for j, (off, midi, dur) in enumerate(base)])
    t4.append((68, 3, 76, 1.8))
    c4 = ["Em", "C", "G", "D", "Em", "C", "G", "D", "Em", "C", "G", "D", "Em", "C", "G", "D", "Em", "C"]

    # 5★ «Срыв синхронизации» — breakbeat, F# minor, 146 BPM: десять разных рисунков дорожек.
    m5a_base = [(0, 66, .20), (.25, 69, .20), (.5, 73, .20), (.75, 76, .20), (1.25, 78, .34), (1.75, 73, .34), (2.25, 69, .34), (2.75, 73, .34), (3.25, 76, .34),
                (4, 74, .32), (4.5, 78, .32), (5, 69, .18), (5.25, 74, .18), (5.5, 78, .18), (5.75, 81, .18), (6.25, 78, .30), (6.75, 74, .30), (7.25, 69, .30)]
    m5b_base = [(0, 59, .20), (.25, 66, .20), (.5, 71, .20), (.75, 74, .20), (1.25, 78, .34), (1.75, 74, .34), (2.25, 71, .34), (2.75, 74, .34), (3.25, 78, .34),
                (4, 73, .32), (4.5, 77, .32), (5, 73, .18), (5.25, 77, .18), (5.5, 80, .18), (5.75, 77, .18), (6.25, 80, .30), (6.75, 77, .30), (7.25, 73, .30)]
    a_lanes = [
        [0, 1, 2, 3, 2, 1, 0, 1, 2, 3, 2, 0, 1, 2, 3, 2, 1, 0],
        [1, 0, 2, 3, 1, 2, 0, 3, 1, 2, 3, 0, 1, 2, 3, 1, 0, 2],
        [0, 2, 1, 3, 0, 2, 1, 3, 0, 2, 3, 1, 0, 2, 3, 2, 0, 1],
        [2, 0, 3, 1, 2, 0, 3, 1, 2, 0, 3, 1, 0, 2, 3, 1, 2, 0],
        [0, 1, 3, 2, 0, 3, 1, 2, 0, 1, 2, 3, 0, 2, 1, 3, 0, 1],
    ]
    b_lanes = [
        [0, 1, 2, 3, 2, 1, 3, 0, 0, 3, 1, 2, 0, 3, 1, 2, 3, 1],
        [1, 0, 3, 2, 1, 0, 2, 3, 1, 2, 0, 3, 1, 2, 0, 3, 2, 1],
        [0, 2, 1, 3, 0, 2, 3, 1, 0, 3, 2, 0, 1, 3, 2, 0, 1, 3],
        [0, 1, 3, 0, 2, 1, 0, 3, 2, 1, 3, 0, 2, 1, 3, 2, 0, 1],
        [1, 0, 2, 3, 0, 2, 1, 3, 0, 2, 3, 1, 0, 2, 3, 1, 0, 2],
    ]
    t5 = []
    for i, start in enumerate((4, 12, 20, 28, 36, 44, 52, 60, 68, 76)):
        base = m5a_base if i % 2 == 0 else m5b_base
        lanes = a_lanes[(i // 2) % 5] if i % 2 == 0 else b_lanes[(i // 2) % 5]
        t5 += _line(start, [(off, lanes[j], midi, dur) for j, (off, midi, dur) in enumerate(base)])
    c5 = ["F#m"] + ["F#m", "D", "Bm", "C#"] * 5

    # 6. «Летний экспресс» — диско, G major, 112 BPM, 2★: лёгкий танцевальный грув.
    t6 = (
        _line(4, [(0, 0, 71, .8), (1, 1, 76, .8), (2, 2, 79, .8), (3, 3, 76, .8), (4, 2, 72, .8), (5, 1, 76, .8), (6, 0, 74, .8), (7, 3, 72, .8)])
        + _line(12, [(0, 3, 78, .42), (.5, 2, 74, .42), (1.5, 1, 69, .42), (2, 0, 74, .42), (3, 2, 78, .70),
                     (4, 1, 71, .42), (4.5, 3, 74, .42), (5.5, 2, 71, .42), (6, 0, 67, .42), (7, 1, 71, .70)])
        + _line(20, [(0, 1, 76, .8), (1, 3, 79, .8), (2, 2, 76, .8), (3, 0, 71, .8), (4, 1, 72, .8), (5, 3, 76, .8), (6, 2, 79, .8), (7, 0, 72, .8)])
        + _line(28, [(0, 0, 74, .8), (1, 2, 78, .8), (2, 3, 81, .8), (3, 1, 78, .8), (4, 2, 79, .8), (5, 0, 74, .8), (6, 1, 71, .8), (7, 3, 71, .8)])
        + _line(36, [(0, 2, 79, .8), (1, 0, 76, .8), (2, 1, 71, .8), (3, 3, 76, .8), (4, 2, 72, .8), (5, 1, 79, .8), (6, 3, 76, .8), (7, 0, 72, .8)])
        + _line(44, [(0, 3, 74, .42), (.5, 1, 78, .42), (1.5, 2, 81, .42), (2, 0, 78, .42), (2.5, 3, 74, .42), (3.5, 1, 69, .42),
                     (4, 2, 71, .42), (5, 0, 74, .42), (6, 1, 71, .42), (6.5, 3, 67, .42), (7, 0, 67, .70)])
        + _line(52, [(0, 2, 72, .8), (1, 0, 76, .8), (2, 3, 79, .8), (3, 1, 76, .8), (4, 0, 74, .8), (5, 2, 71, .8), (6, 1, 67, .8), (7, 3, 79, 1.2)])
    )
    c6 = ["G", "Em", "C", "D", "G", "Em", "C", "D", "G", "Em", "C", "D", "G", "C", "G", "G"]

    # 7. «Северное сияние» — симфо-поп, D major/B minor, 100 BPM, 3★: светлая баллада.
    t7 = (
        _line(4, [(0, 0, 71, .55), (.75, 1, 74, .45), (1.25, 2, 78, .45), (2, 3, 78, .70), (3, 1, 74, .45), (3.5, 0, 71, .45),
                  (4, 2, 79, .55), (4.75, 3, 78, .45), (5.25, 1, 74, .45), (6, 2, 71, .45), (6.5, 0, 74, .45), (7, 1, 67, .75)])
        + _line(12, [(0, 2, 74, .55), (.5, 3, 78, .45), (1.25, 2, 81, .45), (1.75, 1, 78, .45), (2.5, 0, 74, .45), (3, 2, 76, .75),
                     (4, 3, 76, .45), (4.5, 1, 73, .45), (5.25, 2, 69, .45), (5.75, 0, 73, .45), (6.25, 1, 76, .45), (6.75, 3, 73, .45), (7.25, 2, 69, .65)])
        + _line(20, [(0, 1, 71, .55), (.75, 0, 66, .45), (1.25, 2, 71, .45), (2, 3, 74, .55), (2.75, 2, 78, .45), (3.25, 1, 74, .45),
                     (4, 0, 67, .55), (4.75, 1, 71, .45), (5.25, 2, 74, .45), (6, 3, 79, .55), (6.75, 2, 78, .45), (7.25, 0, 74, .65)])
        + _line(28, [(0, 3, 78, .55), (.5, 2, 74, .45), (1.25, 1, 69, .45), (1.75, 0, 74, .45), (2.25, 2, 78, .45), (2.75, 3, 81, .45), (3.25, 1, 78, .45),
                     (4, 2, 76, .55), (4.75, 0, 73, .45), (5.25, 1, 69, .45), (5.75, 3, 73, .45), (6.5, 2, 76, .45), (7, 0, 69, .75)])
        + _line(36, [(0, 0, 74, .55), (.5, 1, 78, .45), (1.25, 2, 83, .45), (1.75, 3, 81, .45), (2.25, 1, 78, .45), (2.75, 0, 74, .45), (3.25, 2, 71, .45),
                     (4, 3, 79, .45), (4.5, 1, 78, .45), (5, 2, 74, .45), (5.5, 0, 71, .45), (6, 1, 67, .50), (6.75, 2, 74, .45), (7.25, 3, 71, .65)])
        + _line(44, [(0, 3, 78, .45), (.5, 2, 81, .45), (1, 1, 78, .45), (1.5, 0, 74, .45), (2.25, 1, 78, .45), (2.75, 3, 81, .45), (3.25, 2, 74, .45),
                     (4, 0, 76, .45), (4.5, 2, 73, .45), (5, 1, 69, .45), (5.5, 3, 73, .45), (6.25, 2, 76, .45), (6.75, 1, 69, .45), (7.25, 0, 73, .65)])
        + _line(52, [(0, 2, 79, .55), (.75, 1, 74, .45), (1.25, 0, 71, .45), (2, 3, 79, .55), (2.75, 2, 78, .45), (3.25, 1, 74, .45),
                     (4, 0, 78, .55), (4.75, 1, 74, .45), (5.25, 2, 69, .45), (6, 3, 74, .55), (6.5, 0, 69, .45), (7, 1, 74, 1.0)])
    )
    c7 = ["D", "Bm", "G", "D", "A", "Bm", "G", "D", "A", "Bm", "G", "D", "A", "G", "D"]

    # 8. «Кислотный рассвет» — acid trance, A minor, 138 BPM, 5★: быстрые пассажи и синкопы.
    t8 = (
        _line(4, [(0, 0, 69, .20), (.25, 1, 72, .20), (.5, 2, 76, .20), (.75, 3, 81, .20), (1.25, 2, 79, .32), (1.75, 1, 76, .32), (2.25, 0, 72, .32), (2.75, 1, 69, .32), (3.25, 2, 72, .32),
                  (4, 3, 77, .32), (4.5, 2, 81, .32), (5, 1, 77, .20), (5.25, 0, 72, .20), (5.5, 1, 77, .20), (5.75, 2, 81, .20), (6.25, 3, 79, .30), (6.75, 2, 77, .30), (7.25, 1, 72, .30)])
        + _line(12, [(0, 3, 76, .20), (.25, 2, 79, .20), (.5, 1, 76, .20), (.75, 0, 72, .20), (1.25, 1, 74, .32), (1.75, 2, 76, .32), (2.25, 3, 79, .32), (2.75, 1, 76, .32), (3.25, 0, 74, .32), (3.75, 2, 72, .32),
                  (4, 0, 71, .32), (4.5, 1, 74, .32), (5, 2, 79, .20), (5.25, 1, 74, .20), (5.5, 0, 71, .20), (5.75, 1, 74, .20), (6.25, 2, 79, .30), (6.75, 3, 74, .30), (7.25, 2, 71, .30)])
        + _line(20, [(0, 1, 69, .20), (.25, 0, 72, .20), (.5, 2, 76, .20), (.75, 1, 81, .20), (1.25, 3, 79, .32), (1.75, 2, 76, .32), (2.25, 1, 72, .32), (2.75, 0, 69, .32), (3.25, 2, 72, .32), (3.75, 3, 76, .32),
                  (4, 1, 77, .32), (4.5, 2, 81, .20), (4.75, 3, 77, .20), (5, 2, 72, .20), (5.25, 1, 77, .20), (5.5, 0, 81, .20), (6, 1, 79, .32), (6.5, 2, 77, .32), (7, 3, 72, .60)])
        + _line(28, [(0, 2, 72, .20), (.25, 1, 76, .20), (.5, 0, 79, .20), (.75, 1, 83, .20), (1.25, 2, 79, .32), (1.75, 3, 76, .32), (2.25, 2, 74, .32), (2.75, 1, 72, .32), (3.25, 0, 74, .32), (3.75, 2, 76, .32),
                  (4, 3, 71, .32), (4.5, 2, 74, .32), (5, 1, 79, .20), (5.25, 0, 74, .20), (5.5, 1, 71, .20), (5.75, 2, 74, .20), (6.25, 3, 79, .30), (6.75, 2, 74, .30), (7.25, 1, 71, .30)])
        + _line(36, [(0, 3, 81, .20), (.25, 2, 76, .20), (.5, 1, 72, .20), (.75, 0, 69, .20), (1.25, 1, 72, .32), (1.75, 2, 76, .32), (2.25, 3, 79, .32), (2.75, 2, 76, .32), (3.25, 1, 74, .32), (3.75, 0, 72, .32),
                  (4, 1, 77, .20), (4.25, 2, 81, .20), (4.5, 3, 77, .20), (4.75, 2, 72, .20), (5, 1, 77, .20), (5.5, 0, 81, .32), (6, 1, 79, .32), (6.5, 2, 77, .32), (7, 3, 72, .50)])
        + _line(44, [(0, 0, 72, .20), (.25, 1, 76, .20), (.5, 2, 79, .20), (.75, 3, 84, .20), (1.25, 2, 79, .32), (1.75, 1, 76, .32), (2.25, 0, 72, .32), (2.75, 1, 74, .32), (3.25, 2, 76, .32), (3.75, 3, 79, .32),
                  (4, 2, 71, .20), (4.25, 3, 74, .20), (4.5, 2, 79, .20), (4.75, 1, 74, .20), (5, 0, 71, .20), (5.25, 1, 74, .20), (5.5, 2, 79, .20), (6, 3, 83, .32), (6.5, 2, 79, .32), (7, 1, 74, .32), (7.5, 0, 71, .30)])
        + _line(52, [(0, 2, 81, .32), (.5, 1, 76, .32), (1, 0, 72, .32), (1.5, 1, 69, .32), (2, 2, 72, .20), (2.25, 3, 76, .20), (2.5, 2, 81, .20), (2.75, 1, 76, .20), (3.25, 0, 74, .32), (3.75, 1, 72, .32),
                  (4, 2, 77, .32), (4.5, 3, 81, .32), (5, 2, 77, .20), (5.25, 1, 72, .20), (5.5, 0, 77, .20), (5.75, 1, 81, .20), (6.25, 2, 79, .30), (6.75, 3, 77, .30), (7.25, 2, 72, .30)])
        + _line(60, [(0, 3, 79, .20), (.25, 2, 76, .20), (.5, 1, 72, .20), (.75, 0, 76, .20), (1.25, 2, 79, .32), (1.75, 3, 84, .32), (2.25, 1, 83, .32), (2.75, 2, 79, .32), (3.25, 0, 76, .32), (3.75, 1, 74, .32),
                  (4, 1, 71, .20), (4.25, 2, 74, .20), (4.5, 3, 79, .20), (4.75, 2, 83, .20), (5.25, 1, 79, .32), (5.75, 0, 74, .32), (6.25, 1, 71, .32), (6.75, 2, 74, .32), (7.25, 3, 79, .30)])
        + _line(68, [(0, 2, 69, .20), (.25, 3, 72, .20), (.5, 2, 76, .20), (.75, 1, 81, .20), (1.25, 0, 79, .32), (1.75, 1, 76, .32), (2.25, 2, 72, .32), (2.75, 3, 69, .32), (3.25, 1, 72, .32), (3.75, 2, 76, .32),
                  (4, 3, 81, .45), (4.75, 2, 79, .45), (5.25, 1, 76, .45), (6, 0, 72, .45), (6.5, 1, 69, .45), (7, 0, 69, 1.0)])
    )
    c8 = ["Am", "Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "Am"]

    # У каждого трека собственный стиль стрелок:
    # 1 — плавные соседние качели; 2 — лестницы с перескоками; 3 — диагональные прыжки через дорожку;
    # 4 — звенья цепи с прыжками L/R; 5 — глитч-трели; 6 — танцевальные пружины;
    # 7 — плавные длинные волны; 8 — кислотные спирали.
    # Первые 10 стрелок различаются, общих серий из 6 стрелок нет, дорожки сбалансированы,
    # а ритм и мелодия (высоты нот) остаются прежними.
    lane_codes = {
        1: "LDLURURDUDLDLULUURLLDRUDR",
        2: "RUDLDURRURDURULDUDUDRLDDURDLDRURRUDULUUDUDLRLRUDRURURLDUL",
        3: "RUDRDRURDLULRDURDULURLLRUUDLDLDRULUDULRULULUDULDRDLDLRUDDLUDLRDRDURDRRULUUDLURDRDDURUDRUULURDUDRULULD",
        4: "RLDLDLLRURLRUDLRLDURDDURLDUDLURLDRURUULDRDDLULRURURRLUDDLRUULRUDUDULLRULRRLLRURRDRDUDDUURDRRDLDULRDLLULRLLRULUDRLUULULLRL",
        5: "LRUUDRUDURDLLDLDLRLDLLRDLRLDLRURUURUULUDUDDLDUDDRULLULURURLUDURULUULUURRDLRRDRUDLRURRLRLLUUDRRDRRDRDLUDRDURUULUDUURLULULDUDRRDLRLLRLDRDLRDLDRLDULULLUDDUDLDUDLDRLRUULUDUUDLLULDUDRLU",
        6: "DLULRLULURDRLRURULLRLRDRURULULRLDLDULURUDDUDRDUDRDLDUUDLDDURU",
        7: "DURURULDLDURLDLRLURUDLDRUUDUURUDUDLDDRURUDULDUDLLRRURURDLDLUDLURRURUDULRRURDLDDLULDURUDURU",
        8: "DRULDRLULDRULDRULDDLURDLURDLURDLURDLUDLLRDDUDUDLUDDRDRULLDRULDDLURRDDRULURULURDLDUDRUDDRUDRULDRULDLURDURDLURULRLRURDRLLRLURDLURLRDLURDDRURDRDRULDLLUDLRULDLURDLRLULLRURDL",
    }
    t1 = _with_lanes(t1, lane_codes[1])
    t2 = _with_lanes(t2, lane_codes[2])
    t3 = _with_lanes(t3, lane_codes[3])
    t4 = _with_lanes(t4, lane_codes[4])
    t5 = _with_lanes(t5, lane_codes[5])
    t6 = _with_lanes(t6, lane_codes[6])
    t7 = _with_lanes(t7, lane_codes[7])
    t8 = _with_lanes(t8, lane_codes[8])

    return [
        _make_track(1, "Порог рассвета", "эмбиент", 1, 90.0, 56, c1, t1, "porog-rassveta"),
        _make_track(2, "Шаги по стеклу", "lo-fi", 2, 102.0, 60, c2, t2, "shagi-po-steklu"),
        _make_track(3, "Неоновый дождь", "synthwave", 3, 118.0, 62, c3, t3, "neonovyy-dozhd"),
        _make_track(4, "Разрыв цепи", "synth-rock", 4, 132.0, 70, c4, t4, "razryv-cepi"),
        _make_track(5, "Срыв синхронизации", "breakbeat", 5, 146.0, 84, c5, t5, "sryv-sinhronizacii"),
        _make_track(6, "Летний экспресс", "диско", 2, 112.0, 62, c6, t6, "letniy-ekspress"),
        _make_track(7, "Северное сияние", "симфо-поп", 3, 100.0, 60, c7, t7, "severnoe-siyanie"),
        _make_track(8, "Кислотный рассвет", "acid trance", 5, 138.0, 76, c8, t8, "kislotnyy-rassvet"),
    ]


_TRACKS_CACHE = None


def get_tracks():
    global _TRACKS_CACHE
    if _TRACKS_CACHE is None:
        _TRACKS_CACHE = build_tracks()
    return _TRACKS_CACHE


# ---------------------------------------------------------------------------
# Синтез музыки (numpy + wave)
# ---------------------------------------------------------------------------


def _midi_hz(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def _place(left, right, start, sample, gain=1.0, pan=0.0):
    if start < 0:
        start = 0
    if start >= len(left):
        return
    n = min(len(sample), len(left) - start)
    if n <= 0:
        return
    left[start:start + n] += sample[:n] * (gain * min(1.0, 1.0 - pan))
    right[start:start + n] += sample[:n] * (gain * min(1.0, 1.0 + pan))


def _norm_peak(x, peak):
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    return x * (peak / m) if m > 1e-9 else x


def _make_drum_kernels(sr, seed):
    rng = np.random.default_rng(seed)
    t = np.arange(int(0.34 * sr)) / sr
    freq = 44.0 + 120.0 * np.exp(-t * 32.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    kick = np.sin(phase) * np.exp(-t * 9.0) * (1.0 - np.exp(-t * 500.0)) + rng.standard_normal(len(t)) * np.exp(-t * 180.0) * 0.12
    kick = _norm_peak(kick, 0.95).astype(np.float32)

    t = np.arange(int(0.23 * sr)) / sr
    noise = rng.standard_normal(len(t))
    hp = np.concatenate(([0.0], np.diff(noise)))
    hp = hp / (np.max(np.abs(hp)) + 1e-9)
    body = np.zeros(len(t))
    for delay, gain in ((0.0, 0.55), (0.012, 0.35), (0.026, 0.28)):
        k = int(delay * sr)
        body[k:] += hp[:len(t) - k] * np.exp(-t[:len(t) - k] * 55.0) * gain
    snare = np.sin(2 * np.pi * 185.0 * t) * np.exp(-t * 26.0) * 0.45 + hp * np.exp(-t * 20.0) * 0.4 + body * 0.5
    snare = _norm_peak(snare, 0.85).astype(np.float32)

    def hat(dur, decay):
        tt = np.arange(int(dur * sr)) / sr
        nz = rng.standard_normal(len(tt))
        h = np.concatenate(([0.0], np.diff(nz)))
        h = h / (np.max(np.abs(h)) + 1e-9)
        return _norm_peak(h * np.exp(-tt * decay), 0.85).astype(np.float32)

    return {"kick": kick, "snare": snare, "hat": hat(0.07, 85.0), "ohat": hat(0.24, 18.0)}


def _synth_lead(midi, dur_s, style, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    f = _midi_hz(midi)
    phase = 2.0 * np.pi * f * t - (f * style["vib"] / 5.2) * np.cos(2.0 * np.pi * 5.2 * t)
    wave_ = np.zeros(n)
    for i, amp in enumerate(style["harm"]):
        wave_ += amp * np.sin((i + 1) * phase)
    env = 1.0 - np.exp(-t / style["attack"])
    env *= style["sustain"] + (1.0 - style["sustain"]) * np.exp(-t * style["decay"])
    rel = min(0.07, max(0.02, dur_s * 0.3))
    env *= np.clip((dur_s - t) / rel, 0.0, 1.0)
    return (wave_ * env * 0.5).astype(np.float32)


def _synth_pluck(freq, dur_s, sr):
    n = max(1, int(max(dur_s, 0.06) * sr))
    t = np.arange(n) / sr
    ph = 2.0 * np.pi * freq * t
    tone = np.sin(ph) + 0.33 * np.sin(2.0 * ph) + 0.12 * np.sin(3.0 * ph)
    env = (1.0 - np.exp(-t / 0.004)) * np.exp(-t * 7.0) * np.clip((dur_s - t) / 0.03, 0.0, 1.0)
    return (tone * env * 0.5).astype(np.float32)


def _synth_bass(freq, dur_s, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    ph = 2.0 * np.pi * freq * t
    tone = np.sin(ph) + 0.35 * np.sin(2.0 * ph) + 0.12 * np.sin(3.0 * ph)
    env = (1.0 - np.exp(-t / 0.006)) * (0.55 + 0.45 * np.exp(-t * 4.0)) * np.clip((dur_s - t) / 0.035, 0.0, 1.0)
    return (tone * env * 0.55).astype(np.float32)


LEAD_STYLES = {
    1: dict(harm=(1.0, 0.28, 0.08, 0.03), sustain=0.22, decay=2.2, attack=0.005, vib=0.0018, gain=0.36, echo=0.22),
    2: dict(harm=(1.0, 0.32, 0.12, 0.05), sustain=0.32, decay=2.8, attack=0.005, vib=0.0028, gain=0.33, echo=0.22),
    3: dict(harm=(1.0, 0.40, 0.20, 0.09, 0.04), sustain=0.52, decay=3.4, attack=0.008, vib=0.0038, gain=0.30, echo=0.24),
    4: dict(harm=(1.0, 0.45, 0.25, 0.12, 0.07, 0.04), sustain=0.54, decay=4.0, attack=0.007, vib=0.0045, gain=0.28, echo=0.24),
    5: dict(harm=(1.0, 0.50, 0.30, 0.17, 0.10, 0.06, 0.035), sustain=0.57, decay=4.5, attack=0.006, vib=0.0055, gain=0.26, echo=0.24),
}


def _synthesize_track_legacy(track, sr=SAMPLE_RATE):
    if np is None:
        raise RuntimeError("Для синтеза музыки нужен numpy: pip install numpy")
    bs = track.beat_seconds
    diff = track.difficulty
    total_s = track.song_beats * bs + 1.3
    n_total = int(total_s * sr)
    mix_l = np.zeros(n_total, dtype=np.float64)
    mix_r = np.zeros(n_total, dtype=np.float64)
    lead_l = np.zeros(n_total, dtype=np.float64)
    lead_r = np.zeros(n_total, dtype=np.float64)
    rng = np.random.default_rng(1000 + track.index * 97)

    def at(beat):
        return int(round(beat * bs * sr))

    # Пэд: тёплые аккорды с мягкой атакой и стерео-расширением.
    for start_beat, dur_beats, name in track.chords:
        notes, _ = CHORDS[name]
        dur_s = dur_beats * bs
        n = int((dur_s + 0.30) * sr)
        if n <= 0:
            continue
        t = np.arange(n) / sr
        env = np.clip(t / 0.26, 0.0, 1.0) * np.clip((dur_s + 0.28 - t) / 0.34, 0.0, 1.0)
        env *= 1.0 + 0.05 * np.sin(2.0 * np.pi * 0.23 * t + track.index)
        wl = np.zeros(n)
        wr = np.zeros(n)
        for midi in notes:
            f = _midi_hz(midi)
            ph = 2.0 * np.pi * f * t
            wl += np.sin(ph) + 0.30 * np.sin(2.0 * ph) + 0.12 * np.sin(3.0 * ph)
            ph2 = 2.0 * np.pi * f * 1.0030 * t
            wr += np.sin(ph + 0.4) + 0.30 * np.sin(2.0 * ph2 + 0.3) + 0.12 * np.sin(3.0 * ph2)
        scale = (0.32 if diff <= 2 else 0.25) / max(1, len(notes))
        idx = at(start_beat)
        m = min(n, n_total - idx)
        if m > 0:
            mix_l[idx:idx + m] += wl[:m] * env[:m] * scale
            mix_r[idx:idx + m] += wr[:m] * env[:m] * scale

    # Бас: рисунок зависит от сложности, но всегда поддерживает ритм.
    for start_beat, dur_beats, name in track.chords:
        root = CHORDS[name][1]
        if diff == 1:
            slots = [(0.0, 3.5, root)]
        elif diff == 2:
            slots = [(0.0, 1.8, root), (2.0, 1.7, root)]
        elif diff == 3:
            slots = [(i * 0.5, 0.43, root + (12 if i in (2, 5, 7) else 0)) for i in range(8)]
        elif diff == 4:
            slots = [(i * 0.5, 0.42, root + (12 if i in (1, 3, 5, 7) else 0)) for i in range(8)]
        else:
            slots = [(i * 0.5, 0.40, root + (12 if i % 2 else 0)) for i in range(8)]
        if start_beat + 4.0 > track.song_beats:
            slots = [s for s in slots if start_beat + s[0] < track.song_beats - 0.1]
        for off, dur_b, root_note in slots:
            tone = _synth_bass(_midi_hz(root_note), dur_b * bs, sr)
            _place(mix_l, mix_r, at(start_beat + off), tone, 0.42 if diff <= 2 else 0.35, 0.0)

    # Мелодия: каждая нота — отдельная стрелка в карте.
    style = LEAD_STYLES[diff]
    pans = (-0.32, -0.11, 0.11, 0.32)
    for beat, lane, midi, dur_beats in track.melody:
        dur_s = max(0.09, min(dur_beats * bs * 0.94, bs * 2.2))
        tone = _synth_lead(midi, dur_s, style, sr)
        _place(lead_l, lead_r, at(beat), tone, style["gain"], pans[lane])

    # Эхо мелодии: пунктирная восьмая, перекрёстно между каналами.
    delay = int(0.75 * bs * sr)
    g = style["echo"]
    if 0 < delay < n_total:
        lead_l[delay:] += lead_r[:-delay] * g
        lead_r[delay:] += lead_l[:-delay] * g
    if 0 < delay * 2 < n_total:
        lead_l[2 * delay:] += lead_l[:-2 * delay] * (g * 0.5)
        lead_r[2 * delay:] += lead_r[:-2 * delay] * (g * 0.5)
    mix_l += lead_l
    mix_r += lead_r

    # Арпеджио: искрящийся колокольчик по тонам аккорда.
    arp_step = 1.0 if diff == 1 else (0.25 if diff == 5 else 0.5)
    arp_pattern = [0, 1, 2, 3, 4, 3, 2, 1]
    arp_gain = 0.15 if diff == 1 else (0.12 if diff <= 3 else (0.10 if diff == 4 else 0.07))
    for start_beat, dur_beats, name in track.chords:
        notes, _ = CHORDS[name]
        pool = [n + 12 for n in notes[:3]] + [notes[0] + 24, notes[1] + 24]
        count = int(round(dur_beats / arp_step))
        for k in range(count):
            beat = start_beat + k * arp_step
            if beat >= track.song_beats - 0.05:
                break
            midi = pool[arp_pattern[k % len(arp_pattern)] % len(pool)]
            tone = _synth_pluck(_midi_hz(midi), arp_step * bs * 0.95, sr)
            _place(mix_l, mix_r, at(beat), tone, arp_gain, 0.35 if k % 2 else -0.35)

    # Ударные: стабильный ритм-скелет, меняется только энергия.
    drums = _make_drum_kernels(sr, 500 + track.index)
    kick_pats = {1: (0.0, 2.0), 2: (0.0, 2.0), 3: (0.0, 2.0, 3.5), 4: (0.0, 1.5, 2.0, 3.5), 5: (0.0, 1.0, 2.0, 3.0)}
    kick_gains = {1: 0.46, 2: 0.54, 3: 0.62, 4: 0.68, 5: 0.72}
    snare_gains = {1: 0.22, 2: 0.27, 3: 0.32, 4: 0.36, 5: 0.40}
    bars = int(math.ceil(track.song_beats / 4.0))
    for bar in range(bars):
        base = bar * 4.0
        intro = base < LEAD_IN_BEATS
        for off in kick_pats[diff]:
            if base + off < track.song_beats - 0.02:
                _place(mix_l, mix_r, at(base + off), drums["kick"], kick_gains[diff] * (0.55 if intro else 1.0), 0.0)
        if not intro or diff >= 4:
            for off in (1.0, 3.0):
                if base + off < track.song_beats - 0.02:
                    _place(mix_l, mix_r, at(base + off), drums["snare"], snare_gains[diff], 0.0)
        hats = []
        if diff == 1:
            hats = [(0.5, "hat", 0.15), (1.5, "hat", 0.12), (2.5, "hat", 0.15), (3.5, "hat", 0.12)]
        elif diff in (2, 3):
            for i in range(8):
                is_open = diff == 3 and i == 7
                hats.append((i * 0.5, "ohat" if is_open else "hat", 0.10 if is_open else (0.12 if i % 2 else 0.08)))
        elif diff == 4:
            for i in range(8):
                hats.append((i * 0.5, "ohat" if i == 7 else "hat", 0.10 if i == 7 else (0.11 if i % 2 else 0.08)))
            hats += [(1.75, "hat", 0.06), (3.75, "hat", 0.06)]
        else:
            for i in range(16):
                off = i * 0.25
                if abs(off - 3.5) < 1e-6:
                    hats.append((off, "ohat", 0.09))
                else:
                    hats.append((off, "hat", 0.11 if i % 4 == 0 else (0.075 if i % 2 == 0 else 0.05)))
        for off, kind, gain in hats:
            if base + off < track.song_beats - 0.02:
                pan = -0.25 if int(round(off * 4)) % 2 else 0.25
                _place(mix_l, mix_r, at(base + off), drums[kind], gain * (0.8 if intro else 1.0), pan)

    # Мастер: плавные края, нормализация, 16-битный стерео WAV.
    t = np.arange(n_total) / sr
    fade_in = np.clip(t / 0.03, 0.0, 1.0)
    fade_out = np.clip((total_s - t) / 0.9, 0.0, 1.0)
    env = fade_in * fade_out
    mix_l *= env
    mix_r *= env
    peak = max(float(np.max(np.abs(mix_l))), float(np.max(np.abs(mix_r))), 1e-9)
    scale = 0.90 / peak
    stereo = np.stack((mix_l * scale, mix_r * scale), axis=1)
    return np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)


# ---------------------------------------------------------------------------
# Пять разных жанров: эмбиент, lo-fi, synthwave, synth-rock, breakbeat
# ---------------------------------------------------------------------------


def _buffers(track, sr):
    total_s = track.duration + TAIL_SECONDS
    n = int(round(total_s * sr))
    return total_s, n, np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)


def _at(beat, bs, sr):
    return int(round(beat * bs * sr))


def _parabolic_fade(t, dur_s, rel_s):
    return np.clip((dur_s - t) / max(0.01, rel_s), 0.0, 1.0)


def _reverb(L, R, send_l, send_r, sr, seed, decay, length, gain, damp=25):
    if gain <= 0 or not np.any(send_l) and not np.any(send_r):
        return
    n = len(L)
    rng = np.random.default_rng(seed)
    ir_n = int(length * sr)
    tt = np.arange(ir_n) / sr
    env = np.exp(-tt * decay)
    kernel = np.hanning(max(3, damp))
    kernel /= kernel.sum()
    nfft = 1 << int(np.ceil(np.log2(n + ir_n - 1)))
    for send, out in ((send_l, L), (send_r, R)):
        if not np.any(send):
            continue
        ir = np.convolve(rng.standard_normal(ir_n) * env, kernel, "same")
        pre = int(0.012 * sr)
        ir[:pre] *= np.linspace(0.0, 1.0, pre)
        wet = np.fft.irfft(np.fft.rfft(send, nfft) * np.fft.rfft(ir, nfft), nfft)[:n]
        rms_s = float(np.sqrt(np.mean(send ** 2)))
        rms_w = float(np.sqrt(np.mean(wet ** 2)))
        if rms_w > 1e-12:
            out += wet * (gain * rms_s / rms_w)


def _finalize(L, R, sr, total_s):
    n = len(L)
    t = np.arange(n) / sr
    env = np.clip(t / 0.025, 0.0, 1.0) * np.clip((total_s - t) / 1.5, 0.0, 1.0)
    L = L * env
    R = R * env
    peak = max(float(np.max(np.abs(L))), float(np.max(np.abs(R))), 1e-9)
    scale = 0.90 / peak
    stereo = np.stack((L * scale, R * scale), axis=1)
    return np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)


def _make_shaker(sr, seed):
    n = int(0.09 * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(seed)
    hp = np.concatenate(([0.0], np.diff(rng.standard_normal(n))))
    hp /= np.max(np.abs(hp)) + 1e-9
    return _norm_peak(hp * np.exp(-t * 38.0) * (1.0 - np.exp(-t * 180.0)), 0.8).astype(np.float32)


def _make_crash(sr, seed, dur=1.0, decay=4.5):
    n = int(dur * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(seed)
    nz = rng.standard_normal(n)
    hp = np.concatenate(([0.0], np.diff(nz)))
    hp = np.concatenate(([0.0], np.diff(hp)))
    hp /= np.max(np.abs(hp)) + 1e-9
    return _norm_peak(hp * np.exp(-t * decay) * (1.0 - np.exp(-t * 250.0)), 0.8).astype(np.float32)


def _make_tom(sr, freq=110.0):
    n = int(0.32 * sr)
    t = np.arange(n) / sr
    f = freq * (0.55 + 0.45 * np.exp(-t * 16.0))
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    return _norm_peak(np.sin(ph) * np.exp(-t * 10.0) * (1.0 - np.exp(-t * 300.0)), 0.85).astype(np.float32)


def _bell_tone(midi, dur_s, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    ph = 2.0 * np.pi * _midi_hz(midi) * t
    wave = (np.sin(ph) * np.exp(-t * 1.35) + 0.32 * np.sin(2.0 * ph) * np.exp(-t * 2.3)
            + 0.20 * np.sin(2.76 * ph) * np.exp(-t * 3.7) + 0.08 * np.sin(5.40 * ph) * np.exp(-t * 6.5))
    env = (1.0 - np.exp(-t / 0.006)) * _parabolic_fade(t, dur_s, min(0.28, dur_s * 0.35))
    return (wave * env * 0.55).astype(np.float32)


def _harp_pluck(freq, dur_s, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    ph = 2.0 * np.pi * freq * t
    tone = np.sin(ph) + 0.35 * np.sin(2.0 * ph) + 0.08 * np.sin(3.0 * ph)
    env = (1.0 - np.exp(-t / 0.005)) * np.exp(-t * 3.0) * _parabolic_fade(t, dur_s, 0.05)
    return (tone * env * 0.5).astype(np.float32)


def _soft_bass(freq, dur_s, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    ph = 2.0 * np.pi * freq * t
    tone = np.sin(ph) + 0.22 * np.sin(2.0 * ph)
    env = (1.0 - np.exp(-t / 0.025)) * (0.55 + 0.45 * np.exp(-t * 1.8)) * _parabolic_fade(t, dur_s, 0.12)
    return (tone * env * 0.6).astype(np.float32)


def _synth_ep(midi, dur_s, sr, vel=1.0, phase=0.0):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    f = _midi_hz(midi)
    ph = 2.0 * np.pi * f * t - (f * 0.0012 / 0.33) * np.cos(2.0 * np.pi * 0.33 * t + phase)
    index = 0.4 + 2.2 * vel * np.exp(-t * 5.5)
    tone = np.sin(ph + index * np.sin(ph)) + 0.16 * vel * np.sin(ph * 14.0) * np.exp(-t * 35.0)
    tone += 0.22 * np.sin(2.0 * ph) * np.exp(-t * 4.0)
    env = (1.0 - np.exp(-t / 0.006)) * (0.32 + 0.68 * np.exp(-t * 2.2)) * _parabolic_fade(t, dur_s, min(0.12, dur_s * 0.4))
    env *= 1.0 + 0.06 * np.sin(2.0 * np.pi * 4.1 * t + phase)
    return (tone * env * 0.5).astype(np.float32)


def _synth_saw_bass(freq, dur_s, sr, gain_env=0.75):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    ph = 2.0 * np.pi * freq * t
    wave = sum(np.sin(k * ph) / (k ** 1.05) for k in range(1, 8))
    env = (1.0 - np.exp(-t / 0.004)) * (gain_env + (1.0 - gain_env) * np.exp(-t * 9.0)) * _parabolic_fade(t, dur_s, 0.03)
    return (np.tanh(1.4 * wave * 0.5) * env).astype(np.float32)


def _synth_supersaw(midi, dur_s, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    f = _midi_hz(midi)
    outs = []
    for side in (-1.0, 1.0):
        wave = np.zeros(n)
        for det in (-0.0038, 0.0, 0.0038):
            ph = 2.0 * np.pi * f * (1.0 + det) * t + side * 0.25 + det * 40.0
            vib = 0.0035 * np.sin(2.0 * np.pi * 5.4 * t + side)
            wave += sum(np.sin((k * ph) + 0.35 * k * vib) / (k ** 1.15) for k in range(1, 6))
        env = (1.0 - np.exp(-t / 0.007)) * (0.58 + 0.42 * np.exp(-t * 4.2)) * _parabolic_fade(t, dur_s, min(0.08, dur_s * 0.3))
        outs.append(wave * env * 0.25)
    return outs[0].astype(np.float32), outs[1].astype(np.float32)


def _synth_acid(midi, dur_s, sr, phase=0.0):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    f = _midi_hz(midi)
    ph = 2.0 * np.pi * f * t + 0.002 * np.sin(2.0 * np.pi * 6.0 * t + phase)
    wave = np.zeros(n)
    for k in range(1, 9):
        wave += np.sin(k * ph + 0.15 * k) * np.exp(-t * (k - 1) * 8.5) / k
    wave += 0.25 * np.sin(ph + 2.2 * np.sin(2.0 * ph)) * np.exp(-t * 14.0)
    env = (1.0 - np.exp(-t / 0.003)) * (0.45 + 0.55 * np.exp(-t * 6.0)) * _parabolic_fade(t, dur_s, 0.02)
    return (np.tanh(2.4 * wave) * env).astype(np.float32)


def _synth_rock_lead(midi, dur_s, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    f = _midi_hz(midi)
    ph = 2.0 * np.pi * f * t - (f * 0.0045 / 5.6) * np.cos(2.0 * np.pi * 5.6 * t)
    wave = sum(np.sin(k * ph + 0.2 * k) / (k ** 1.02) for k in range(1, 9))
    env = (1.0 - np.exp(-t / 0.005)) * (0.62 + 0.38 * np.exp(-t * 5.5)) * _parabolic_fade(t, dur_s, min(0.06, dur_s * 0.3))
    env *= 1.0 + 0.05 * np.sin(2.0 * np.pi * 28.0 * t)
    return (np.tanh(4.2 * wave * 0.35) * env * 0.6).astype(np.float32)


def _synth_ambient(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    for start, dur, name in track.chords:
        notes, root = CHORDS[name]
        dur_s = dur * bs
        m = int((dur_s + 0.8) * sr)
        t = np.arange(m) / sr
        env = np.clip(t / 0.5, 0.0, 1.0) * np.clip((dur_s + 0.72 - t) / 0.85, 0.0, 1.0)
        env *= 1.0 + 0.06 * np.sin(2.0 * np.pi * 0.17 * t + track.index)
        wl = np.zeros(m)
        wr = np.zeros(m)
        for midi in notes:
            f = _midi_hz(midi)
            ph = 2.0 * np.pi * f * t
            wl += np.sin(ph) + 0.28 * np.sin(2.0 * ph + 0.3) + 0.10 * np.sin(3.0 * ph)
            wr += np.sin(ph * 1.0035) + 0.28 * np.sin(2.0 * ph * 1.0035 + 0.5) + 0.10 * np.sin(3.0 * ph * 1.0035)
        scale = 0.36 / len(notes)
        i = _at(start, bs, sr)
        k = max(0, min(m, n - i))
        if k > 0:
            L[i:i + k] += wl[:k] * env[:k] * scale
            R[i:i + k] += wr[:k] * env[:k] * scale
            SL[i:i + k] += wl[:k] * env[:k] * scale * 0.75
            SR[i:i + k] += wr[:k] * env[:k] * scale * 0.75
        tone = _soft_bass(_midi_hz(root), 3.4 * bs, sr)
        _place(L, R, _at(start, bs, sr), tone, 0.35, 0.0)
        pool = [notes[0] + 12, notes[1] + 12, notes[2] + 12, notes[0] + 24, notes[1] + 24]
        for k2, idx in enumerate((0, 2, 3, 4)):
            beat = start + k2 * 1.0
            if beat >= track.song_beats - 0.05:
                break
            pl = _harp_pluck(_midi_hz(pool[idx]), bs * 1.6, sr)
            pan = -0.32 if k2 % 2 == 0 else 0.32
            _place(L, R, _at(beat, bs, sr), pl, 0.17, pan)
            _place(SL, SR, _at(beat, bs, sr), pl, 0.13, pan)
    for beat, lane, midi, dur in track.melody:
        dur_s = min(dur * bs * 1.5, 2.4 * bs)
        tone = _bell_tone(midi, dur_s, sr)
        pan = (-0.26, -0.09, 0.09, 0.26)[lane]
        _place(L, R, _at(beat, bs, sr), tone, 0.42, pan)
        _place(SL, SR, _at(beat, bs, sr), tone, 0.46, pan)
    drums = _make_drum_kernels(sr, 711)
    shaker = _make_shaker(sr, 712)
    bars = int(math.ceil(track.song_beats / 4.0))
    for bar in range(bars):
        base = bar * 4.0
        for off, gain in ((0.0, 0.28), (2.5, 0.16)):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["kick"], gain, 0.0)
        for off in (0.5, 1.5, 2.5, 3.5):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), shaker, 0.055, -0.3 if off in (0.5, 2.5) else 0.3)
    _reverb(L, R, SL, SR, sr, seed=101, decay=1.15, length=2.2, gain=0.52, damp=31)
    return _finalize(L, R, sr, total_s)


def _synth_lofi(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    for start, dur, name in track.chords:
        notes, root = CHORDS[name]
        for voice, midi in enumerate(notes[:4]):
            tone = _synth_ep(midi, 3.65 * bs, sr, vel=0.85, phase=voice * 0.7)
            i = _at(start, bs, sr) + int(voice * 0.012 * sr)
            pan = (-0.22, -0.06, 0.08, 0.22)[voice]
            _place(L, R, i, tone, 0.16, pan)
            _place(SL, SR, i, tone, 0.10, pan)
        if start + 2.5 < track.song_beats - 0.1:
            for voice, midi in enumerate(notes[:3]):
                tone = _synth_ep(midi, 1.25 * bs, sr, vel=0.5, phase=1.1 + voice * 0.5)
                i = _at(start + 2.5, bs, sr) + int(voice * 0.010 * sr)
                _place(L, R, i, tone, 0.075, (-0.18, 0.05, 0.2)[voice])
        for off, dur_b, midi in ((0.0, 1.25, root), (1.75, 0.5, root + 7), (2.5, 1.0, root), (3.5, 0.35, root)):
            beat = start + off
            if beat < track.song_beats - 0.05:
                _place(L, R, _at(beat, bs, sr), _soft_bass(_midi_hz(midi), dur_b * bs, sr), 0.42, 0.0)
    for beat, lane, midi, dur in track.melody:
        tone = _synth_ep(midi, min(dur * bs * 1.18, 2.2 * bs), sr, vel=1.0, phase=lane * 0.4)
        pan = (-0.26, -0.09, 0.09, 0.26)[lane]
        _place(L, R, _at(beat, bs, sr), tone, 0.42, pan)
        _place(SL, SR, _at(beat, bs, sr), tone, 0.26, pan)
    drums = _make_drum_kernels(sr, 721)
    bars = int(math.ceil(track.song_beats / 4.0))
    for bar in range(bars):
        base = bar * 4.0
        intro = base < LEAD_IN_BEATS
        kicks = (0.0, 2.5, 2.75) if bar % 2 == 0 else (0.0, 1.75, 2.5)
        for off in kicks:
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["kick"], 0.42 if intro else 0.56, 0.0)
        if not intro:
            for off in (1.0, 3.0):
                _place(L, R, _at(base + off, bs, sr), drums["snare"], 0.29, 0.0)
        for off, gain, kind in ((0.0, 0.085, "hat"), (0.54, 0.05, "hat"), (1.0, 0.075, "hat"), (1.54, 0.05, "hat"),
                                (2.0, 0.08, "hat"), (2.54, 0.05, "hat"), (3.0, 0.075, "hat"), (3.54, 0.065, "ohat")):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums[kind], gain, -0.25 if int(off) % 2 == 0 else 0.25)
    # Пыль, виниловый шум и редкие щелчки.
    rng = np.random.default_rng(722)
    hiss = np.convolve(rng.standard_normal(n), np.ones(11) / 11.0, mode="same")
    L += hiss * 0.006
    R += np.convolve(rng.standard_normal(n), np.ones(11) / 11.0, mode="same") * 0.006
    for _ in range(150):
        idx = int(rng.integers(0, max(1, n - 500)))
        ln = int(rng.integers(8, 34))
        burst = rng.standard_normal(ln) * np.exp(-np.arange(ln) / (ln / 3.5)) * float(rng.uniform(0.035, 0.08))
        pan = float(rng.uniform(-0.5, 0.5))
        _place(L, R, idx, burst, 1.0, pan)
    kernel = np.array([1.0, 2.0, 3.0, 2.0, 1.0]) / 9.0
    L = np.tanh(np.convolve(L, kernel, mode="same") * 1.25) / 1.25
    R = np.tanh(np.convolve(R, kernel, mode="same") * 1.25) / 1.25
    _reverb(L, R, SL, SR, sr, seed=723, decay=3.2, length=1.0, gain=0.24, damp=17)
    return _finalize(L, R, sr, total_s)


def _duck_curve(n, kick_beats, bs, sr, depth, release_s=0.26):
    duck = np.ones(n)
    m = int(release_s * sr)
    if m <= 0:
        return duck
    shape = 1.0 - depth * (1.0 - np.linspace(0.0, 1.0, m)) ** 0.7
    for beat in kick_beats:
        i = int(round(beat * bs * sr))
        if i >= n:
            continue
        k = min(m, n - i)
        duck[i:i + k] = np.minimum(duck[i:i + k], shape[:k])
    return duck


def _synth_synthwave(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    kick_beats = [float(b) for b in range(int(math.floor(track.song_beats - 0.05)))]
    duck = _duck_curve(n, kick_beats, bs, sr, depth=0.50, release_s=0.28)
    for start, dur, name in track.chords:
        notes, root = CHORDS[name]
        dur_s = dur * bs
        m = int((dur_s + 0.35) * sr)
        t = np.arange(m) / sr
        env = np.clip(t / 0.16, 0.0, 1.0) * np.clip((dur_s + 0.30 - t) / 0.3, 0.0, 1.0)
        env *= 1.0 + 0.05 * np.sin(2.0 * np.pi * 0.22 * t + track.index)
        wl = np.zeros(m)
        wr = np.zeros(m)
        for midi in notes:
            f = _midi_hz(midi)
            ph = 2.0 * np.pi * f * t
            wl += np.sin(ph) + 0.35 * np.sin(2.0 * ph) + 0.16 * np.sin(3.0 * ph) + 0.07 * np.sin(4.0 * ph)
            ph2 = 2.0 * np.pi * f * 1.0045 * t
            wr += np.sin(ph2 + 0.4) + 0.35 * np.sin(2.0 * ph2 + 0.2) + 0.16 * np.sin(3.0 * ph2) + 0.07 * np.sin(4.0 * ph2)
        scale = 0.30 / len(notes)
        i = _at(start, bs, sr)
        k = max(0, min(m, n - i))
        if k > 0:
            gain_arr = duck[i:i + k] * env[:k] * scale
            L[i:i + k] += wl[:k] * gain_arr
            R[i:i + k] += wr[:k] * gain_arr
            SL[i:i + k] += wl[:k] * gain_arr * 0.55
            SR[i:i + k] += wr[:k] * gain_arr * 0.55
        for j in range(8):
            off = j * 0.5
            if start + off >= track.song_beats - 0.05:
                break
            midi = root + (12 if j % 2 else 0)
            tone = _synth_saw_bass(_midi_hz(midi), 0.43 * bs, sr)
            _place(L, R, _at(start + off, bs, sr), tone, 0.36, 0.0)
    arp_pattern = [0, 1, 2, 3, 4, 3, 2, 1]
    for start, dur, name in track.chords:
        notes, _ = CHORDS[name]
        pool = [x + 12 for x in notes[:3]] + [notes[0] + 24, notes[1] + 24]
        for k in range(16):
            beat = start + k * 0.25
            if beat >= track.song_beats - 0.05:
                break
            midi = pool[arp_pattern[k % len(arp_pattern)] % len(pool)]
            tone = _synth_pluck(_midi_hz(midi), 0.24 * bs, sr)
            i = _at(beat, bs, sr)
            pan = 0.36 if k % 2 else -0.36
            _place(L, R, i, tone, 0.085, pan)
            _place(SL, SR, i, tone, 0.065, pan)
    lead_l = np.zeros(n)
    lead_r = np.zeros(n)
    pans = (-0.28, -0.09, 0.09, 0.28)
    for beat, lane, midi, dur in track.melody:
        dur_s = max(0.09, min(dur * bs * 0.92, 2.2 * bs))
        wl, wr = _synth_supersaw(midi, dur_s, sr)
        i = _at(beat, bs, sr)
        k = max(0, min(len(wl), n - i))
        if k > 0:
            p = pans[lane]
            lead_l[i:i + k] += wl[:k] * (0.46 * (1.0 - p))
            lead_r[i:i + k] += wr[:k] * (0.46 * (1.0 + p))
    delay = int(0.75 * bs * sr)
    if 0 < delay < n:
        lead_l[delay:] += lead_r[:-delay] * 0.24
        lead_r[delay:] += lead_l[:-delay] * 0.24
    if 0 < delay * 2 < n:
        lead_l[2 * delay:] += lead_l[:-2 * delay] * 0.11
        lead_r[2 * delay:] += lead_r[:-2 * delay] * 0.11
    L += lead_l
    R += lead_r
    SL += lead_l * 0.38
    SR += lead_r * 0.38
    kick = _make_drum_kernels(sr, 731)["kick"]
    snare = _make_drum_kernels(sr, 732)["snare"]
    hat, ohat = _make_drum_kernels(sr, 733)["hat"], _make_drum_kernels(sr, 733)["ohat"]
    crash = _make_crash(sr, 734)
    bars = int(math.ceil(track.song_beats / 4.0))
    for bar in range(bars):
        base = bar * 4.0
        for off in (0.0, 1.0, 2.0, 3.0):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), kick, 0.72, 0.0)
        for off in (1.0, 3.0):
            if base + off < track.song_beats - 0.02:
                i = _at(base + off, bs, sr)
                _place(L, R, i, snare, 0.40, 0.0)
                _place(SL, SR, i, snare, 0.16, 0.0)
        for off in (0.5, 1.5, 2.5, 3.5):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), ohat, 0.065, 0.28 if off in (0.5, 2.5) else -0.28)
        for k in range(16):
            off = k * 0.25
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), hat, 0.06 if k % 4 == 0 else 0.035, -0.22 if k % 2 else 0.22)
    for beat in (4.0, 36.0, 52.0):
        if beat < track.song_beats - 0.1:
            _place(L, R, _at(beat, bs, sr), crash, 0.16, 0.0)
            _place(SL, SR, _at(beat, bs, sr), crash, 0.12, 0.0)
    _reverb(L, R, SL, SR, sr, seed=735, decay=2.6, length=1.6, gain=0.27, damp=21)
    return _finalize(L, R, sr, total_s)


def _make_rock_guitar(name, bs, sr, dur_beats, muted):
    root = CHORDS[name][1] + 12
    notes = (root, root + 7, root + 12)
    dur_s = dur_beats * bs
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    outs = []
    for side in (-1.0, 1.0):
        wave = np.zeros(n)
        for j, midi in enumerate(notes):
            f = _midi_hz(midi) * (1.0 + side * 0.0022)
            ph = 2.0 * np.pi * f * t + j * 0.6 + side * 0.2
            wave += sum(np.sin(k * ph + 0.15 * k) / (k ** 1.05) for k in range(1, 7))
        drive = 6.5 if not muted else 3.8
        env = (1.0 - np.exp(-t / 0.004)) * (0.7 + 0.3 * np.exp(-t * (10.0 if muted else 4.0))) * _parabolic_fade(t, dur_s, 0.035)
        out = np.tanh(drive * wave * 0.38 * env)
        out = np.convolve(out, np.ones(3) / 3.0, mode="same")
        outs.append(out.astype(np.float32))
    return outs[0], outs[1]


def _synth_rock(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    names = sorted({name for _, _, name in track.chords})
    cache = {}
    for name in names:
        cache[(name, "ring")] = _make_rock_guitar(name, bs, sr, 1.0, muted=False)
        cache[(name, "mute")] = _make_rock_guitar(name, bs, sr, 0.34, muted=True)
    for start, dur, name in track.chords:
        root = CHORDS[name][1]
        for off, kind, gain in ((0.0, "ring", 0.24), (2.5, "ring", 0.21)):
            if start + off < track.song_beats - 0.05:
                gl, gr = cache[(name, kind)]
                i = _at(start + off, bs, sr)
                k = max(0, min(len(gl), n - i))
                if k > 0:
                    L[i:i + k] += gl[:k] * gain
                    R[i:i + k] += gr[:k] * gain
                    SL[i:i + k] += gl[:k] * gain * 0.22
                    SR[i:i + k] += gr[:k] * gain * 0.22
        for off in (0.5, 1.5, 2.0, 3.0, 3.5):
            if start + off < track.song_beats - 0.05:
                gl, gr = cache[(name, "mute")]
                i = _at(start + off, bs, sr)
                k = max(0, min(len(gl), n - i))
                if k > 0:
                    L[i:i + k] += gl[:k] * 0.19
                    R[i:i + k] += gr[:k] * 0.19
        for j in range(8):
            beat = start + j * 0.5
            if beat >= track.song_beats - 0.05:
                break
            midi = root + (12 if j in (3, 7) else 0) + (7 if j == 5 else 0)
            _place(L, R, _at(beat, bs, sr), _synth_saw_bass(_midi_hz(midi), 0.42 * bs, sr), 0.34, 0.0)
    lead_l = np.zeros(n)
    lead_r = np.zeros(n)
    pans = (-0.26, -0.09, 0.09, 0.26)
    for beat, lane, midi, dur in track.melody:
        tone = _synth_rock_lead(midi, max(0.1, min(dur * bs * 0.9, 1.8 * bs)), sr)
        pan = pans[lane]
        _place(lead_l, lead_r, _at(beat, bs, sr), tone, 0.44, pan)
    slap = int(0.32 * bs * sr)
    if 0 < slap < n:
        lead_l[slap:] += lead_r[:-slap] * 0.14
        lead_r[slap:] += lead_l[:-slap] * 0.14
    L += lead_l
    R += lead_r
    SL += lead_l * 0.22
    SR += lead_r * 0.22
    drums = _make_drum_kernels(sr, 741)
    crash = _make_crash(sr, 742, dur=0.9, decay=5.0)
    tom_hi, tom_mid, tom_lo = _make_tom(sr, 150.0), _make_tom(sr, 115.0), _make_tom(sr, 86.0)
    bars = int(math.ceil(track.song_beats / 4.0))
    for bar in range(bars):
        base = bar * 4.0
        intro = base < LEAD_IN_BEATS
        for off, gain in ((0.0, 0.70), (1.5, 0.42), (2.0, 0.62), (2.5, 0.36)):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["kick"], gain, 0.0)
        for off in (1.0, 3.0):
            if not intro and base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["snare"], 0.40, 0.0)
                _place(SL, SR, _at(base + off, bs, sr), drums["snare"], 0.10, 0.0)
        for i in range(8):
            off = i * 0.5
            if base + off < track.song_beats - 0.02:
                if i == 7:
                    _place(L, R, _at(base + off, bs, sr), drums["ohat"], 0.10, 0.25)
                else:
                    _place(L, R, _at(base + off, bs, sr), drums["hat"], 0.11 if i % 2 == 0 else 0.075, -0.25 if i % 2 else 0.25)
        if bar % 2 == 0 and not intro:
            _place(L, R, _at(base, bs, sr), crash, 0.16, 0.0)
            _place(SL, SR, _at(base, bs, sr), crash, 0.10, 0.0)
        if bar % 2 == 1 and base + 3.2 < track.song_beats:
            for off, tom, gain, pan in ((3.25, tom_hi, 0.34, -0.3), (3.5, tom_mid, 0.36, 0.0), (3.75, tom_lo, 0.38, 0.3)):
                if base + off < track.song_beats - 0.02:
                    _place(L, R, _at(base + off, bs, sr), tom, gain, pan)
    _reverb(L, R, SL, SR, sr, seed=743, decay=3.4, length=0.8, gain=0.16, damp=19)
    return _finalize(L, R, sr, total_s)


def _synth_reese(freq, dur_s, sr, phase=0.0):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    wave = np.zeros(n)
    for det in (-0.007, 0.007):
        ph = 2.0 * np.pi * freq * (1.0 + det) * t + phase
        wave += sum(np.sin(k * ph) / (k ** 1.05) for k in range(1, 8))
    wave += 0.6 * np.sin(2.0 * np.pi * freq * t)
    wobble = 0.70 + 0.30 * np.sin(2.0 * np.pi * 8.0 * t + phase)
    env = (1.0 - np.exp(-t / 0.008)) * (0.62 + 0.38 * np.exp(-t * 4.0)) * _parabolic_fade(t, dur_s, 0.025)
    out = np.tanh(2.3 * wave * 0.35) * env * wobble
    return np.convolve(out, np.ones(5) / 5.0, mode="same").astype(np.float32)


def _synth_breakbeat(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    for start, dur, name in track.chords:
        notes, root = CHORDS[name]
        dur_s = dur * bs
        m = int((dur_s + 0.5) * sr)
        t = np.arange(m) / sr
        env = np.clip(t / 0.3, 0.0, 1.0) * np.clip((dur_s + 0.45 - t) / 0.5, 0.0, 1.0)
        wl = np.zeros(m)
        wr = np.zeros(m)
        for midi in notes[:3]:
            f = _midi_hz(midi - 12)
            ph = 2.0 * np.pi * f * t
            wl += np.sin(ph) + 0.32 * np.sin(2.0 * ph) + 0.14 * np.sin(3.0 * ph)
            ph2 = 2.0 * np.pi * f * 1.005 * t
            wr += np.sin(ph2 + 0.4) + 0.32 * np.sin(2.0 * ph2) + 0.14 * np.sin(3.0 * ph2)
        scale = 0.22 / 3.0
        i = _at(start, bs, sr)
        k = max(0, min(m, n - i))
        if k > 0:
            L[i:i + k] += wl[:k] * env[:k] * scale
            R[i:i + k] += wr[:k] * env[:k] * scale
            SL[i:i + k] += wl[:k] * env[:k] * scale * 0.9
            SR[i:i + k] += wr[:k] * env[:k] * scale * 0.9
        if start >= LEAD_IN_BEATS - 1e-9:
            for off, dur_b, semis in ((0.0, 0.58, 0), (0.75, 0.42, 0), (1.5, 0.55, 0), (2.25, 0.45, 7), (3.0, 0.5, 0), (3.5, 0.36, 12)):
                beat = start + off
                if beat < track.song_beats - 0.05:
                    tone = _synth_reese(_midi_hz(root + semis), dur_b * bs, sr, phase=off * 1.7)
                    _place(L, R, _at(beat, bs, sr), tone, 0.36, 0.0)
    lead_l = np.zeros(n)
    lead_r = np.zeros(n)
    pans = (-0.28, -0.09, 0.09, 0.28)
    for beat, lane, midi, dur in track.melody:
        dur_s = max(0.07, min(dur * bs * 0.9, 1.6 * bs))
        tone = _synth_acid(midi, dur_s, sr, phase=beat * 0.9)
        _place(lead_l, lead_r, _at(beat, bs, sr), tone, 0.50, pans[lane])
    delay = int(0.5 * bs * sr)
    if 0 < delay < n:
        lead_l[delay:] += lead_r[:-delay] * 0.18
        lead_r[delay:] += lead_l[:-delay] * 0.18
    L += lead_l
    R += lead_r
    SL += lead_l * 0.28
    SR += lead_r * 0.28
    drums = _make_drum_kernels(sr, 751)
    crash = _make_crash(sr, 752, dur=1.1, decay=4.0)
    kick, snare, hat, ohat = drums["kick"], drums["snare"], drums["hat"], drums["ohat"]
    bars = int(math.ceil(track.song_beats / 4.0))
    for bar in range(bars):
        base = bar * 4.0
        intro = base < LEAD_IN_BEATS
        if bar % 2 == 0:
            kicks, ghosts = ((0.0, 0.62), (0.75, 0.48), (2.5, 0.58)), ((1.75, 0.12), (2.25, 0.10), (3.75, 0.11))
        else:
            kicks, ghosts = ((0.0, 0.60), (1.5, 0.50), (2.25, 0.44)), ((0.75, 0.10), (1.75, 0.12), (2.75, 0.13), (3.5, 0.11))
        for off, gain in kicks:
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), kick, gain * (0.45 if intro else 1.0), 0.0)
        if not intro:
            for off in (1.0, 3.0):
                if base + off < track.song_beats - 0.02:
                    _place(L, R, _at(base + off, bs, sr), snare, 0.40, 0.0)
                    _place(SL, SR, _at(base + off, bs, sr), snare, 0.12, 0.0)
            for off, gain in ghosts:
                if base + off < track.song_beats - 0.02:
                    _place(L, R, _at(base + off, bs, sr), snare, gain, 0.15 if int(off * 4) % 2 else -0.15)
        for i in range(16):
            off = i * 0.25
            if base + off >= track.song_beats - 0.02:
                break
            gain = 0.10 if i % 4 == 0 else (0.08 if i % 2 == 0 else 0.05)
            if intro:
                gain *= 0.6
            _place(L, R, _at(base + off, bs, sr), hat, gain, -0.22 if i % 2 else 0.22)
        for off in (0.5, 1.5, 2.5, 3.5):
            if base + off < track.song_beats - 0.02 and not intro:
                _place(L, R, _at(base + off, bs, sr), ohat, 0.075, 0.28 if off in (1.5, 3.5) else -0.28)
        if bar % 4 == 3 and not intro:
            for off in (3.0, 3.25, 3.5, 3.75):
                _place(L, R, _at(base + off, bs, sr), snare, 0.085, 0.0)
    for beat in (4.0, 36.0, 68.0):
        if beat < track.song_beats - 0.1:
            _place(L, R, _at(beat, bs, sr), crash, 0.16, 0.0)
            _place(SL, SR, _at(beat, bs, sr), crash, 0.10, 0.0)
    _reverb(L, R, SL, SR, sr, seed=753, decay=2.3, length=1.2, gain=0.21, damp=23)
    return _finalize(L, R, sr, total_s)


def _synth_brass_lead(midi, dur_s, sr):
    n = max(1, int(dur_s * sr))
    t = np.arange(n) / sr
    f = _midi_hz(midi)
    ph = 2.0 * np.pi * f * t - (f * 0.0032 / 5.2) * np.cos(2.0 * np.pi * 5.2 * t)
    wave = sum(np.sin(k * ph + 0.2 * k) / (k ** 1.15) for k in range(1, 7))
    env = (1.0 - np.exp(-t / 0.012)) * (0.6 + 0.4 * np.exp(-t * 5.0)) * _parabolic_fade(t, dur_s, min(0.06, dur_s * 0.3))
    return (np.tanh(2.0 * wave * 0.35) * env * 0.6).astype(np.float32)


def _synth_disco(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    kick_beats = [float(b) for b in range(int(math.floor(track.song_beats - 0.05)))]
    duck = _duck_curve(n, kick_beats, bs, sr, depth=0.24, release_s=0.20)
    pans = (-0.28, -0.09, 0.09, 0.28)
    for start, dur, name in track.chords:
        notes, root = CHORDS[name]
        dur_s = dur * bs
        m = int((dur_s + 0.3) * sr)
        t = np.arange(m) / sr
        env = np.clip(t / 0.12, 0.0, 1.0) * np.clip((dur_s + 0.25 - t) / 0.25, 0.0, 1.0)
        wl = np.zeros(m)
        wr = np.zeros(m)
        for midi in notes:
            f = _midi_hz(midi)
            ph = 2.0 * np.pi * f * t
            wl += np.sin(ph) + 0.3 * np.sin(2.0 * ph) + 0.12 * np.sin(3.0 * ph)
            ph2 = 2.0 * np.pi * f * 1.004 * t
            wr += np.sin(ph2 + 0.3) + 0.3 * np.sin(2.0 * ph2) + 0.12 * np.sin(3.0 * ph2)
        scale = 0.20 / len(notes)
        i = _at(start, bs, sr)
        k = max(0, min(m, n - i))
        if k > 0:
            ga = duck[i:i + k] * env[:k] * scale
            L[i:i + k] += wl[:k] * ga
            R[i:i + k] += wr[:k] * ga
            SL[i:i + k] += wl[:k] * ga * 0.55
            SR[i:i + k] += wr[:k] * ga * 0.55
        for off, dur_b, gain in ((0.0, 0.85, 0.16), (1.5, 0.32, 0.075), (2.0, 0.85, 0.14), (3.5, 0.32, 0.075)):
            if start + off >= track.song_beats - 0.05:
                break
            for j, midi in enumerate(notes[:4]):
                tone = _synth_ep(midi, dur_b * bs, sr, vel=0.82, phase=j * 0.5)
                idx = _at(start + off, bs, sr) + int(j * 0.008 * sr)
                _place(L, R, idx, tone, gain, (-0.22, -0.07, 0.07, 0.22)[j])
                _place(SL, SR, idx, tone, gain * 0.45, (-0.22, -0.07, 0.07, 0.22)[j])
        for j in range(8):
            beat = start + j * 0.5
            if beat >= track.song_beats - 0.05:
                break
            midi = root + (12 if j in (2, 5, 7) else 0)
            _place(L, R, _at(beat, bs, sr), _synth_saw_bass(_midi_hz(midi), 0.42 * bs, sr), 0.37, 0.0)
    lead_l = np.zeros(n)
    lead_r = np.zeros(n)
    for beat, lane, midi, dur in track.melody:
        dur_s = max(0.09, min(dur * bs * 0.9, 2.0 * bs))
        tone = _synth_brass_lead(midi, dur_s, sr)
        _place(lead_l, lead_r, _at(beat, bs, sr), tone, 0.46, pans[lane])
    delay = int(0.75 * bs * sr)
    if 0 < delay < n:
        lead_l[delay:] += lead_r[:-delay] * 0.15
        lead_r[delay:] += lead_l[:-delay] * 0.15
    L += lead_l
    R += lead_r
    SL += lead_l * 0.25
    SR += lead_r * 0.25
    drums = _make_drum_kernels(sr, 761)
    shaker = _make_shaker(sr, 762)
    crash = _make_crash(sr, 763)
    for bar in range(int(math.ceil(track.song_beats / 4.0))):
        base = bar * 4.0
        for off in (0.0, 1.0, 2.0, 3.0):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["kick"], 0.64, 0.0)
        for off in (1.0, 3.0):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["snare"], 0.30, 0.0)
                _place(SL, SR, _at(base + off, bs, sr), drums["snare"], 0.09, 0.0)
        for off in (0.5, 1.5, 2.5, 3.5):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["ohat"], 0.085, 0.26 if off in (0.5, 2.5) else -0.26)
        for k in range(16):
            off = k * 0.25
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), shaker, 0.050 if k % 4 == 0 else 0.032, -0.3 if k % 2 else 0.3)
    for beat in (4.0, 36.0):
        if beat < track.song_beats - 0.1:
            _place(L, R, _at(beat, bs, sr), crash, 0.14, 0.0)
            _place(SL, SR, _at(beat, bs, sr), crash, 0.10, 0.0)
    _reverb(L, R, SL, SR, sr, seed=764, decay=2.8, length=1.4, gain=0.22, damp=21)
    return _finalize(L, R, sr, total_s)


def _synth_cinematic(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    pans = (-0.28, -0.09, 0.09, 0.28)
    for start, dur, name in track.chords:
        notes, root = CHORDS[name]
        dur_s = dur * bs
        m = int((dur_s + 0.9) * sr)
        t = np.arange(m) / sr
        env = np.clip(t / 0.32, 0.0, 1.0) * np.clip((dur_s + 0.82 - t) / 0.55, 0.0, 1.0)
        wl = np.zeros(m)
        wr = np.zeros(m)
        for midi in notes:
            f = _midi_hz(midi)
            ph = 2.0 * np.pi * f * t
            wl += np.sin(ph) + 0.30 * np.sin(2.0 * ph + 0.25) + 0.14 * np.sin(3.0 * ph)
            ph2 = 2.0 * np.pi * f * 1.0045 * t
            wr += np.sin(ph2 + 0.5) + 0.30 * np.sin(2.0 * ph2) + 0.14 * np.sin(3.0 * ph2)
        for midi in notes[-2:]:
            f = _midi_hz(midi + 12)
            ph = 2.0 * np.pi * f * t
            trem = 1.0 + 0.18 * np.sin(2.0 * np.pi * 4.2 * t + midi)
            wl += 0.16 * np.sin(ph) * trem
            wr += 0.16 * np.sin(ph * 1.003 + 0.4) * trem
        scale = 0.31 / (len(notes) + 0.4)
        i = _at(start, bs, sr)
        k = max(0, min(m, n - i))
        if k > 0:
            L[i:i + k] += wl[:k] * env[:k] * scale
            R[i:i + k] += wr[:k] * env[:k] * scale
            SL[i:i + k] += wl[:k] * env[:k] * scale * 0.85
            SR[i:i + k] += wr[:k] * env[:k] * scale * 0.85
        _place(L, R, _at(start, bs, sr), _soft_bass(_midi_hz(root), 3.5 * bs, sr), 0.35, 0.0)
        pool = [notes[0] + 12, notes[1] + 12, notes[2] + 12, notes[3] + 12 if len(notes) > 3 else notes[0] + 24, notes[0] + 24]
        for j in range(8):
            beat = start + j * 0.5
            if beat >= track.song_beats - 0.05:
                break
            midi = pool[(j * 2 if j < 4 else (7 - j) * 2) % len(pool)]
            pl = _harp_pluck(_midi_hz(midi), 0.9 * bs, sr)
            pan = -0.34 if j % 2 else 0.34
            _place(L, R, _at(beat, bs, sr), pl, 0.10, pan)
            _place(SL, SR, _at(beat, bs, sr), pl, 0.08, pan)
    lead_l = np.zeros(n)
    lead_r = np.zeros(n)
    for beat, lane, midi, dur in track.melody:
        dur_s = min(dur * bs * 1.45, 2.4 * bs)
        tone = _bell_tone(midi, dur_s, sr)
        _place(lead_l, lead_r, _at(beat, bs, sr), tone, 0.44, pans[lane])
    delay = int(bs * sr)
    if 0 < delay < n:
        lead_l[delay:] += lead_r[:-delay] * 0.14
        lead_r[delay:] += lead_l[:-delay] * 0.14
    L += lead_l
    R += lead_r
    SL += lead_l * 0.70
    SR += lead_r * 0.70
    drums = _make_drum_kernels(sr, 771)
    timpani = _make_tom(sr, 58.0)
    crash = _make_crash(sr, 772, dur=1.5, decay=1.9)
    shaker = _make_shaker(sr, 773)
    for bar in range(int(math.ceil(track.song_beats / 4.0))):
        base = bar * 4.0
        for off, gain in ((0.0, 0.36), (2.5, 0.22)):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), timpani, gain, 0.0)
                _place(SL, SR, _at(base + off, bs, sr), timpani, gain * 0.4, 0.0)
        for off in (0.0, 2.0):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["kick"], 0.30, 0.0)
        for off in (0.0, 1.0, 2.0, 3.0):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), shaker, 0.035, -0.25 if int(off) % 2 else 0.25)
    for beat in (4.0, 20.0, 36.0, 52.0):
        if beat < track.song_beats - 0.1:
            _place(L, R, _at(beat, bs, sr), crash, 0.11, 0.0)
            _place(SL, SR, _at(beat, bs, sr), crash, 0.12, 0.0)
    _reverb(L, R, SL, SR, sr, seed=774, decay=1.15, length=2.4, gain=0.58, damp=33)
    return _finalize(L, R, sr, total_s)


def _synth_trance(track, sr):
    total_s, n, L, R, SL, SR = _buffers(track, sr)
    bs = track.beat_seconds
    kick_beats = [float(b) for b in range(int(math.floor(track.song_beats - 0.05)))]
    duck = _duck_curve(n, kick_beats, bs, sr, depth=0.42, release_s=0.24)
    pans = (-0.28, -0.09, 0.09, 0.28)
    arp_pattern = [0, 1, 2, 3, 4, 3, 2, 1]
    for start, dur, name in track.chords:
        notes, root = CHORDS[name]
        dur_s = dur * bs
        m = int((dur_s + 0.35) * sr)
        t = np.arange(m) / sr
        env = np.clip(t / 0.14, 0.0, 1.0) * np.clip((dur_s + 0.30 - t) / 0.28, 0.0, 1.0)
        wl = np.zeros(m)
        wr = np.zeros(m)
        for midi in notes:
            f = _midi_hz(midi)
            ph = 2.0 * np.pi * f * t
            wl += np.sin(ph) + 0.35 * np.sin(2.0 * ph) + 0.16 * np.sin(3.0 * ph) + 0.07 * np.sin(4.0 * ph)
            ph2 = 2.0 * np.pi * f * 1.005 * t
            wr += np.sin(ph2 + 0.4) + 0.35 * np.sin(2.0 * ph2 + 0.2) + 0.16 * np.sin(3.0 * ph2) + 0.07 * np.sin(4.0 * ph2)
        scale = 0.25 / len(notes)
        i = _at(start, bs, sr)
        k = max(0, min(m, n - i))
        if k > 0:
            ga = duck[i:i + k] * env[:k] * scale
            L[i:i + k] += wl[:k] * ga
            R[i:i + k] += wr[:k] * ga
            SL[i:i + k] += wl[:k] * ga * 0.55
            SR[i:i + k] += wr[:k] * ga * 0.55
        for j in range(8):
            beat = start + j * 0.5 + 0.25
            if beat >= track.song_beats - 0.05:
                break
            midi = root + (12 if j in (2, 5, 7) else 0)
            _place(L, R, _at(beat, bs, sr), _synth_saw_bass(_midi_hz(midi), 0.25 * bs, sr), 0.38, 0.0)
        pool = [x + 12 for x in notes[:3]] + [notes[0] + 24, notes[1] + 24]
        for k2 in range(16):
            beat = start + k2 * 0.25
            if beat >= track.song_beats - 0.05:
                break
            midi = pool[arp_pattern[k2 % len(arp_pattern)] % len(pool)]
            tone = _synth_pluck(_midi_hz(midi), 0.23 * bs, sr)
            idx = _at(beat, bs, sr)
            pan = 0.38 if k2 % 2 else -0.38
            _place(L, R, idx, tone, 0.075, pan)
            _place(SL, SR, idx, tone, 0.05, pan)
        for j, midi in enumerate(notes[2:4]):
            wl2, wr2 = _synth_supersaw(midi + 12, 0.55 * bs, sr)
            idx = _at(start, bs, sr)
            kk = max(0, min(len(wl2), n - idx))
            if kk > 0:
                L[idx:idx + kk] += wl2[:kk] * duck[idx:idx + kk] * 0.10
                R[idx:idx + kk] += wr2[:kk] * duck[idx:idx + kk] * 0.10
                SL[idx:idx + kk] += wl2[:kk] * duck[idx:idx + kk] * 0.06
                SR[idx:idx + kk] += wr2[:kk] * duck[idx:idx + kk] * 0.06
    lead_l = np.zeros(n)
    lead_r = np.zeros(n)
    for beat, lane, midi, dur in track.melody:
        dur_s = max(0.07, min(dur * bs * 0.9, 1.5 * bs))
        tone = _synth_acid(midi, dur_s, sr, phase=beat * 0.8)
        _place(lead_l, lead_r, _at(beat, bs, sr), tone, 0.48, pans[lane])
    delay = int(0.75 * bs * sr)
    if 0 < delay < n:
        lead_l[delay:] += lead_r[:-delay] * 0.17
        lead_r[delay:] += lead_l[:-delay] * 0.17
    L += lead_l
    R += lead_r
    SL += lead_l * 0.28
    SR += lead_r * 0.28
    drums = _make_drum_kernels(sr, 781)
    crash = _make_crash(sr, 782, dur=1.1, decay=4.2)
    for bar in range(int(math.ceil(track.song_beats / 4.0))):
        base = bar * 4.0
        for off in (0.0, 1.0, 2.0, 3.0):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["kick"], 0.74, 0.0)
        for off in (1.0, 3.0):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["snare"], 0.37, 0.0)
                _place(SL, SR, _at(base + off, bs, sr), drums["snare"], 0.12, 0.0)
        for off in (0.5, 1.5, 2.5, 3.5):
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["ohat"], 0.09, 0.27 if off in (0.5, 2.5) else -0.27)
        for k in range(16):
            off = k * 0.25
            if base + off < track.song_beats - 0.02:
                _place(L, R, _at(base + off, bs, sr), drums["hat"], 0.05 if k % 4 == 0 else 0.03, -0.22 if k % 2 else 0.22)
    for beat in (4.0, 20.0, 36.0, 52.0, 68.0):
        if beat < track.song_beats - 0.1:
            _place(L, R, _at(beat, bs, sr), crash, 0.15, 0.0)
            _place(SL, SR, _at(beat, bs, sr), crash, 0.10, 0.0)
    _reverb(L, R, SL, SR, sr, seed=783, decay=2.4, length=1.5, gain=0.26, damp=21)
    return _finalize(L, R, sr, total_s)


def synthesize_track(track, sr=SAMPLE_RATE):
    if np is None:
        raise RuntimeError("Для синтеза музыки нужен numpy: pip install numpy")
    synths = {
        1: _synth_ambient,
        2: _synth_lofi,
        3: _synth_synthwave,
        4: _synth_rock,
        5: _synth_breakbeat,
        6: _synth_disco,
        7: _synth_cinematic,
        8: _synth_trance,
    }
    return synths[track.index](track, sr)


def _tracks_dir():
    local = Path(__file__).resolve().parent / "tracks"
    try:
        local.mkdir(parents=True, exist_ok=True)
        probe = local / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return local
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "gigatool" / "rhythm_tracks"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def ensure_track_audio(track, force=False):
    path = _tracks_dir() / track.audio_name
    if path.exists() and path.stat().st_size > 1000 and not force:
        return path
    data = synthesize_track(track)
    tmp = path.with_name(path.name + ".tmp")
    with wave.open(str(tmp), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(np.ascontiguousarray(data).tobytes())
    os.replace(tmp, path)
    return path


def backing_path(track):
    return _tracks_dir() / f"0{track.index}-{track.slug}-backing-v{SYNTH_VERSION}.wav"


def synthesize_backing(track, sr=SAMPLE_RATE):
    """Аккомпанемент без ведущей мелодии: её «играют» сами стрелки при попадании."""
    if np is None:
        raise RuntimeError("Для синтеза музыки нужен numpy: pip install numpy")
    return synthesize_track(replace(track, melody=(), chart=()), sr)


def ensure_backing_audio(track, force=False):
    path = backing_path(track)
    if path.exists() and path.stat().st_size > 1000 and not force:
        return path
    data = synthesize_backing(track)
    tmp = path.with_name(path.name + ".tmp")
    with wave.open(str(tmp), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(np.ascontiguousarray(data).tobytes())
    os.replace(tmp, path)
    return path


def preview_path(track):
    return _tracks_dir() / f"0{track.index}-{track.slug}-preview-v{SYNTH_VERSION}.wav"


def ensure_track_preview(track, force=False):
    path = preview_path(track)
    if path.exists() and path.stat().st_size > 1000 and not force:
        return path
    if np is None:
        raise RuntimeError("Для нарезки превью нужен numpy: pip install numpy")
    src = ensure_track_audio(track)
    with wave.open(str(src), "rb") as wav:
        sr = wav.getframerate()
        channels = wav.getnchannels()
        frames = wav.getnframes()
        raw = wav.readframes(frames)
    data = np.frombuffer(raw, dtype=np.int16).reshape(-1, channels).astype(np.float64) / 32768.0
    start = int(PREVIEW_START_BEAT * track.beat_seconds * sr)
    if start >= frames - sr * 2:
        start = max(0, frames // 4)
    count = min(int(PREVIEW_SECONDS * sr), frames - start)
    clip = data[start:start + count].copy()
    fade_in = min(int(0.15 * sr), count // 4)
    fade_out = min(int(0.45 * sr), count // 3)
    if fade_in > 0:
        clip[:fade_in] *= np.linspace(0.0, 1.0, fade_in)[:, None]
    if fade_out > 0:
        clip[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)[:, None] ** 1.4
    out = np.clip(clip * 32767.0, -32768, 32767).astype(np.int16)
    tmp = path.with_name(path.name + ".tmp")
    with wave.open(str(tmp), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(sr)
        wav.writeframes(np.ascontiguousarray(out).tobytes())
    os.replace(tmp, path)
    return path


class AudioManager:
    def __init__(self):
        self.available = pygame is not None and pygame.mixer.get_init() is not None
        self.error = None
        self.mode = None
        self.preview_track = None
        self.base_volume = 0.72
        self.duck_timer = 0.0
        self.duck_total = 0.0
        self.duck_level = 0.08

    def _load_and_play(self, path, volume, loops=0):
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
        self.duck_timer = self.duck_total = 0.0
        self.base_volume = volume
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.set_volume(volume)
        pygame.mixer.music.play(loops=loops)

    def duck(self, duration=0.60, level=0.08):
        if not self.available or self.mode != "game":
            return
        self.duck_timer = max(self.duck_timer, float(duration))
        self.duck_total = max(self.duck_total, float(duration))
        self.duck_level = float(level)
        try:
            pygame.mixer.music.set_volume(self.duck_level)
        except pygame.error:
            pass

    def tick(self, dt):
        if not self.available or self.duck_timer <= 0.0:
            return
        self.duck_timer = max(0.0, self.duck_timer - dt)
        try:
            if self.duck_timer <= 0.22:
                ramp = 1.0 - self.duck_timer / 0.22
                pygame.mixer.music.set_volume(self.duck_level + (self.base_volume - self.duck_level) * ramp)
            else:
                pygame.mixer.music.set_volume(self.duck_level)
        except pygame.error:
            pass

    def play(self, track):
        if not self.available:
            return False
        try:
            self.mode, self.preview_track = None, None
            path = ensure_track_audio(track)
            self._load_and_play(path, 0.72, loops=0)
            self.mode = "game"
            return True
        except Exception as exc:  # noqa: BLE001
            self.available = False
            self.error = str(exc)
            return False

    def play_preview(self, track):
        if not self.available:
            return False
        try:
            if self.mode == "preview" and self.preview_track == track.index and pygame.mixer.music.get_busy():
                return True
            path = ensure_track_preview(track)
            self._load_and_play(path, 0.62, loops=-1)
            self.mode, self.preview_track = "preview", track.index
            return True
        except Exception as exc:  # noqa: BLE001
            self.available = False
            self.error = str(exc)
            self.mode, self.preview_track = None, None
            return False

    def stop_preview(self):
        if self.mode != "preview":
            return
        self.stop(0)
        self.duck_timer = self.duck_total = 0.0
        self.mode, self.preview_track = None, None

    def position(self):
        if not self.available:
            return None
        try:
            ms = pygame.mixer.music.get_pos()
        except pygame.error:
            return None
        return None if ms is None or ms < 0 else ms / 1000.0

    def pause(self, paused):
        if not self.available or self.mode != "game":
            return
        try:
            if paused:
                pygame.mixer.music.pause()
            else:
                pygame.mixer.music.unpause()
        except pygame.error:
            pass

    def stop(self, fade_ms=0):
        self.duck_timer = self.duck_total = 0.0
        if not self.available:
            self.mode, self.preview_track = None, None
            return
        try:
            if pygame.mixer.music.get_busy():
                if fade_ms > 0:
                    pygame.mixer.music.fadeout(fade_ms)
                else:
                    pygame.mixer.music.stop()
        except pygame.error:
            pass
        self.mode, self.preview_track = None, None


# ---------------------------------------------------------------------------
# Игровая логика
# ---------------------------------------------------------------------------


@dataclass
class Note:
    lane: int
    beat: float
    state: str = "pending"
    judgement: str | None = None


class RhythmGame:
    def __init__(self, chart, bpm=DEFAULT_BPM, song_beats=None):
        self.chart = list(chart)
        self.total_notes = len(self.chart)
        self.bpm = float(bpm)
        self.beat_seconds = 60.0 / self.bpm
        self.perfect_window, self.good_window, self.miss_window = PERFECT_WINDOW, GOOD_WINDOW, MISS_WINDOW
        self.miss_limit, self.miss_window_seconds = MISS_LIMIT, MISS_WINDOW_SECONDS
        self.miss_window_beats = self.miss_window / self.beat_seconds
        last_beat = max((beat for _, beat in self.chart), default=0.0)
        self.end_beat = float(song_beats) if song_beats is not None else last_beat + self.miss_window_beats + 0.55
        self.end_time = self.end_beat * self.beat_seconds
        self.reset()

    def reset(self):
        self.notes = [Note(lane, beat) for lane, beat in sorted(self.chart, key=lambda item: (item[1], item[0]))]
        self.state = "menu"
        self.paused = False
        self.time = 0.0
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.perfect = 0
        self.good = 0
        self.missed = 0
        self.judged = 0
        self.miss_times = []
        self.end_reason = None
        self.last_grade = ""
        self.last_lane = 0
        self.last_hit_beat = None
        self.event_id = 0

    def enter_menu(self):
        self.reset()

    def start(self):
        self.reset()
        self.state = "play"

    @property
    def beat(self):
        return self.time / self.beat_seconds

    @property
    def progress(self):
        return max(0.0, min(1.0, self.time / self.end_time))

    @property
    def recent_misses(self):
        return len(self.miss_times)

    @property
    def accuracy(self):
        return 0.0 if self.judged == 0 else (self.perfect + 0.6 * self.good) / self.judged

    @property
    def rank(self):
        if (
            self.total_notes > 0
            and self.judged == self.total_notes
            and self.perfect == self.total_notes
            and self.good == 0
            and self.missed == 0
        ):
            return "P+"
        acc = self.accuracy
        if acc >= 0.95:
            return "S"
        if acc >= 0.85:
            return "A"
        if acc >= 0.70:
            return "B"
        if acc >= 0.55:
            return "C"
        return "D"

    def toggle_pause(self):
        if self.state != "play":
            return False
        self.paused = not self.paused
        return True

    def _emit(self, grade, lane):
        self.last_grade = grade
        self.last_lane = lane
        self.event_id += 1

    def _prune_misses(self):
        cutoff = self.time - self.miss_window_seconds
        while self.miss_times and self.miss_times[0] < cutoff:
            self.miss_times.pop(0)

    def finish(self, reason):
        self.state = "finished"
        self.paused = False
        self.end_reason = reason

    def _register_miss(self, lane):
        self.missed += 1
        self.judged += 1
        self.combo = 0
        self.miss_times.append(self.time)
        self._prune_misses()
        self._emit("miss", lane)
        if len(self.miss_times) >= self.miss_limit:
            self.finish("misses")

    def advance_to(self, new_time):
        if self.state != "play" or self.paused or new_time <= self.time:
            return
        self.time = float(new_time)
        self._prune_misses()
        beat = self.beat
        for note in self.notes:
            if note.state == "pending" and beat - note.beat > self.miss_window_beats:
                note.state = "missed"
                note.judgement = "miss"
                self._register_miss(note.lane)
                if self.state != "play":
                    return
        if self.state == "play" and beat >= self.end_beat:
            self.finish("complete")

    def update(self, dt):
        if self.state != "play" or self.paused or dt <= 0:
            return
        self.advance_to(self.time + dt)

    def press(self, lane):
        self.last_hit_beat = None
        if self.state != "play" or self.paused:
            return "ignored"
        self._prune_misses()
        beat = self.beat
        candidates = [n for n in self.notes if n.state == "pending" and n.lane == lane]
        if not candidates:
            return "ignored"
        note = min(candidates, key=lambda n: abs(n.beat - beat))
        delta = abs(note.beat - beat) * self.beat_seconds
        if delta > self.miss_window:
            return "ignored"
        if delta <= self.perfect_window:
            grade, base = "perfect", 100
        elif delta <= self.good_window:
            grade, base = "good", 60
        else:
            note.state, note.judgement = "missed", "miss"
            self._register_miss(lane)
            return "miss"
        bonus = min(50, (self.combo // 10) * 10)
        self.combo += 1
        self.max_combo = max(self.max_combo, self.combo)
        self.judged += 1
        self.score += base + bonus
        if grade == "perfect":
            self.perfect += 1
        else:
            self.good += 1
        if self.miss_times:
            self.miss_times.pop()
        note.state, note.judgement = "hit", grade
        self.last_hit_beat = note.beat
        self._emit(grade, lane)
        return grade


# ---------------------------------------------------------------------------
# Спрайты, эффекты и интерфейс
# ---------------------------------------------------------------------------

KEY_TO_LANE = {}
LANE_KEYS = []


def _init_pygame_keys():
    global KEY_TO_LANE, LANE_KEYS
    KEY_TO_LANE = {
        pygame.K_LEFT: 0, pygame.K_a: 0,
        pygame.K_DOWN: 1, pygame.K_s: 1,
        pygame.K_UP: 2, pygame.K_w: 2,
        pygame.K_RIGHT: 3, pygame.K_d: 3,
    }
    LANE_KEYS = [pygame.K_LEFT, pygame.K_DOWN, pygame.K_UP, pygame.K_RIGHT]


def _shade(color, factor):
    return tuple(max(0, min(255, int(channel * factor))) for channel in color)


def _mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def _arrow_polygon(cx, cy, radius, lane):
    angle = math.radians(LANE_ANGLES[lane])
    ca, sa = math.cos(angle), math.sin(angle)
    return [(cx + (px * radius) * ca - (py * radius) * sa, cy + (px * radius) * sa + (py * radius) * ca) for px, py in ARROW_BASE]


def _transparent_layer(size, points, color, width=0):
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.polygon(layer, color, points, width)
    return layer


def _gradient_arrow(size, points, lane, light=0.55, dark=0.62):
    color = LANE_COLORS[lane]
    mask = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), points)
    grad = pygame.Surface((size, size), pygame.SRCALPHA)
    ys = [p[1] for p in points]
    y0, y1 = max(0, int(min(ys)) - 1), min(size - 1, int(max(ys)) + 1)
    top, bottom = _mix(color, WHITE, light), _shade(color, dark)
    for y in range(y0, y1 + 1):
        t = (y - y0) / max(1, y1 - y0)
        col = _mix(top, color, t * 2.0) if t < 0.5 else _mix(color, bottom, (t - 0.5) * 2.0)
        pygame.draw.line(grad, (*col, 255), (0, y), (size, y))
    grad.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return grad, mask, y0, y1


def _add_gloss(canvas, mask, size, y0, y1, start_frac, height_frac, alpha):
    gloss = pygame.Surface((size, size), pygame.SRCALPHA)
    band_y = int(y0 + (y1 - y0) * start_frac)
    band_h = max(1, int((y1 - y0) * height_frac))
    pygame.draw.rect(gloss, (255, 255, 255, alpha), (0, band_y, size, band_h))
    gloss.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    canvas.blit(gloss, (0, 0))


def _make_arrow_sprite(lane, style="note", half=35.0, box=104):
    color = LANE_COLORS[lane]
    ss = 4
    size = box * ss
    center = size / 2.0
    hi_half = half * ss
    canvas = pygame.Surface((size, size), pygame.SRCALPHA)
    if style == "note":
        for scale, alpha in ((1.62, 16), (1.51, 28), (1.42, 40)):
            canvas.blit(_transparent_layer(size, _arrow_polygon(center, center, hi_half * scale, lane), (*color, alpha)), (0, 0))
        shadow_pts = _arrow_polygon(center, center + 4 * ss, hi_half * 1.44, lane)
        canvas.blit(_transparent_layer(size, shadow_pts, (3, 6, 16, 105)), (0, 0))
        pts = _arrow_polygon(center, center, hi_half * 1.36, lane)
        grad, mask, y0, y1 = _gradient_arrow(size, pts, lane, light=0.68, dark=0.52)
        canvas.blit(grad, (0, 0))
        inner_pts = _arrow_polygon(center, center, hi_half * 0.94, lane)
        canvas.blit(_transparent_layer(size, inner_pts, (*_mix(color, WHITE, 0.55), 58), width=max(1, int(1.0 * ss))), (0, 0))
        _add_gloss(canvas, mask, size, y0, y1, 0.07, 0.16, 82)
        _add_gloss(canvas, mask, size, y0, y1, 0.27, 0.035, 44)
        canvas.blit(_transparent_layer(size, pts, (*_mix(color, WHITE, 0.80), 220), width=max(1, int(1.25 * ss))), (0, 0))
    elif style == "target":
        for scale, alpha in ((1.74, 16), (1.60, 26), (1.49, 42)):
            canvas.blit(_transparent_layer(size, _arrow_polygon(center, center, hi_half * scale, lane), (*color, alpha)), (0, 0))
        outer_pts = _arrow_polygon(center, center, hi_half * 1.42, lane)
        grad, _, _, _ = _gradient_arrow(size, outer_pts, lane, light=0.38, dark=0.68)
        canvas.blit(grad, (0, 0))
        cut_pts = _arrow_polygon(center, center, hi_half * 0.96, lane)
        canvas.blit(_transparent_layer(size, cut_pts, (13, 18, 42, 255)), (0, 0))
        inner_cut = _arrow_polygon(center, center, hi_half * 0.86, lane)
        canvas.blit(_transparent_layer(size, inner_cut, (*_shade(color, 0.45), 110), width=max(1, int(0.8 * ss))), (0, 0))
        ghost_pts = _arrow_polygon(center, center, hi_half * 0.62, lane)
        canvas.blit(_transparent_layer(size, ghost_pts, (*color, 72)), (0, 0))
        canvas.blit(_transparent_layer(size, outer_pts, (*_mix(color, WHITE, 0.72), 220), width=max(1, int(1.1 * ss))), (0, 0))
    else:
        for scale, alpha in ((1.78, 22), (1.65, 38), (1.53, 58), (1.46, 76)):
            canvas.blit(_transparent_layer(size, _arrow_polygon(center, center, hi_half * scale, lane), (*color, alpha)), (0, 0))
        pts = _arrow_polygon(center, center, hi_half * 1.40, lane)
        grad, mask, y0, y1 = _gradient_arrow(size, pts, lane, light=0.86, dark=0.70)
        canvas.blit(grad, (0, 0))
        _add_gloss(canvas, mask, size, y0, y1, 0.06, 0.18, 95)
        core_pts = _arrow_polygon(center, center, hi_half * 0.62, lane)
        canvas.blit(_transparent_layer(size, core_pts, (255, 255, 255, 52)), (0, 0))
        canvas.blit(_transparent_layer(size, pts, (*_mix(color, WHITE, 0.88), 245), width=max(1, int(1.5 * ss))), (0, 0))
    return pygame.transform.smoothscale(canvas, (box, box))


def _star_points(cx, cy, outer, inner, rotation=-math.pi / 2.0):
    pts = []
    for k in range(10):
        r = outer if k % 2 == 0 else inner
        a = rotation + k * math.pi / 5.0
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


def _draw_star(surface, cx, cy, size, filled):
    if filled:
        pygame.draw.polygon(surface, (92, 66, 22), _star_points(cx, cy + 1.5, size + 1.0, (size + 1.0) * 0.44))
        pygame.draw.polygon(surface, GOLD, _star_points(cx, cy, size, size * 0.44))
        pygame.draw.polygon(surface, (255, 247, 200), _star_points(cx - size * 0.12, cy - size * 0.14, size * 0.42, size * 0.19))
    else:
        pygame.draw.polygon(surface, (27, 37, 72), _star_points(cx, cy, size, size * 0.44))
        pygame.draw.polygon(surface, (72, 91, 144), _star_points(cx, cy, size, size * 0.44), 1)


def _draw_stars(surface, x_right, cy, difficulty, size=11.0, spacing=23):
    for i in range(5):
        cx = x_right - (4 - i) * spacing
        _draw_star(surface, cx, cy, size, i < difficulty)


def _arrows_word(n):
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return "стрелка"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "стрелки"
    return "стрелок"


def _draw_sparkle(surface, cx, cy, size, color):
    pts = [(cx, cy - size), (cx + size * 0.28, cy - size * 0.28), (cx + size, cy),
           (cx + size * 0.28, cy + size * 0.28), (cx, cy + size),
           (cx - size * 0.28, cy + size * 0.28), (cx - size, cy),
           (cx - size * 0.28, cy - size * 0.28)]
    pygame.draw.polygon(surface, color, pts)
    pygame.draw.circle(surface, (255, 250, 225), (round(cx), round(cy)), max(1, round(size * 0.18)))


def _make_broken_record_sound_wav(seed=1, pitch=1.0, sr=SAMPLE_RATE):
    """Звук «обрывающейся пластинки»: плавный уход высоты, скретч-шум и щелчки винила."""
    if np is None:
        return None
    rng = np.random.default_rng(seed)
    dur = 0.66
    n = int(dur * sr)
    t = np.arange(n) / sr
    f_start, f_end = 760.0 * pitch, 68.0 * pitch
    glide = (1.0 - np.exp(-t * 5.5)) / (1.0 - np.exp(-dur * 5.5))
    freq = f_start * (f_end / f_start) ** glide
    phase = 2.0 * np.pi * np.cumsum(freq) / sr + 0.22 * np.sin(2.0 * np.pi * 8.0 * t) * np.exp(-t * 3.0)
    env = (1.0 - np.exp(-t / 0.004)) * np.exp(-t * 4.6) * np.clip((dur - t) / 0.09, 0.0, 1.0)
    wobble = 1.0 + 0.055 * np.sin(2.0 * np.pi * 10.0 * t + 0.5)
    dip = 1.0 - 0.35 * np.exp(-((t - 0.07) / 0.025) ** 2)
    tone = (
        np.sin(phase)
        + 0.33 * np.sin(1.5 * phase + 0.35) * np.exp(-t * 4.5)
        + 0.16 * np.sin(2.0 * phase + 0.1) * np.exp(-t * 9.0)
    ) * env * wobble * dip * 0.42
    f_th = 52.0 + 92.0 * np.exp(-t * 26.0)
    thump = np.sin(2.0 * np.pi * np.cumsum(f_th) / sr) * np.exp(-t * 15.0) * (1.0 - np.exp(-t * 380.0)) * 0.34
    noise = rng.standard_normal(n)
    d1 = np.concatenate(([0.0], np.diff(noise)))
    d2 = np.concatenate(([0.0], np.diff(d1)))
    scratch_noise = d1 * 0.65 + d2 * 0.35
    scratch_noise /= np.max(np.abs(scratch_noise)) + 1e-9
    scratch_env = np.exp(-t * 9.0) * (0.50 + 0.50 * np.abs(np.sin(2.0 * np.pi * 27.0 * t + 0.3)))
    scratch_env *= 1.0 - 0.55 * np.exp(-((t - 0.055) / 0.016) ** 2)
    scratch = scratch_noise * scratch_env * 0.20
    crackle = np.zeros(n)
    for _ in range(14):
        pos = int(rng.uniform(0.0, 0.44) * sr)
        ln = min(n - pos, int(rng.uniform(0.004, 0.013) * sr))
        if ln > 0:
            crackle[pos:pos + ln] += rng.standard_normal(ln) * np.exp(-np.arange(ln) / (ln / 4.0)) * rng.uniform(0.10, 0.22)
    left = tone + thump + scratch * 0.9 + crackle * 0.62
    right = tone + thump + np.roll(scratch, 23) * 0.95 + np.roll(crackle, 13) * 0.62
    fade = np.clip((dur - t) / 0.05, 0.0, 1.0)
    left *= fade
    right *= fade
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-9)
    stereo = np.stack((left, right), axis=1) * (0.86 / peak)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype("<i2")
    buf = io.BytesIO()
    wav = wave.open(buf, "wb")
    wav.setnchannels(2)
    wav.setsampwidth(2)
    wav.setframerate(sr)
    wav.writeframes(pcm.tobytes())
    raw = buf.getvalue()
    wav.close()
    return raw


def _make_wav_bytes(left, right, sr=SAMPLE_RATE, peak_out=0.86):
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-9)
    stereo = np.stack((left, right), axis=1) * (peak_out / peak)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype("<i2")
    buf = io.BytesIO()
    wav = wave.open(buf, "wb")
    wav.setnchannels(2)
    wav.setsampwidth(2)
    wav.setframerate(sr)
    wav.writeframes(pcm.tobytes())
    raw = buf.getvalue()
    wav.close()
    return raw


def _make_hit_sound_wav(midi, lane, sr=SAMPLE_RATE, long_note=False):
    """Тёплое «электропианино» с устойчивой высотой тона: одна нота — один чистый тон."""
    if np is None:
        return None
    dur = 1.45 if long_note else 0.95
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = _midi_hz(midi)
    ph = 2.0 * np.pi * f * t
    # FM-электропианино: модулятор кратен несущей, поэтому тон остаётся чистым и ровным.
    index = 1.15 * np.exp(-t * 7.0) + 0.12
    ep = np.sin(ph + index * np.sin(ph))
    body = (
        0.55 * np.sin(ph)
        + 0.24 * np.sin(2.0 * ph + 0.12) * np.exp(-t * 4.2)
        + 0.09 * np.sin(3.0 * ph + 0.20) * np.exp(-t * 6.5)
        + 0.035 * np.sin(4.0 * ph) * np.exp(-t * 9.0)
    )
    tone = 0.58 * ep + 0.52 * body
    slow_decay = 0.72 if long_note else 1.25
    env = (1.0 - np.exp(-t / 0.008)) * (0.55 * np.exp(-t * 2.7) + 0.45 * np.exp(-t * slow_decay))
    env *= np.clip((dur - t) / (0.35 if long_note else 0.28), 0.0, 1.0) ** 1.35
    env *= 1.0 + 0.022 * np.sin(2.0 * np.pi * 2.3 * t + midi * 0.37)
    wave = tone * env * 0.44
    # Мягкая «войлочная» атака вместо пластикового щелчка.
    rng = np.random.default_rng(midi * 131 + lane + (7 if long_note else 0))
    felt = np.convolve(rng.standard_normal(n), np.ones(64) / 64.0, mode="same") * np.exp(-t * 38.0)
    wave = wave + felt * 0.035
    pan = (-0.16, -0.05, 0.05, 0.16)[lane]
    left = wave * (1.0 - pan)
    right = wave * (1.0 + pan)
    return _make_wav_bytes(left, right, sr, 0.74)


def _make_miss_sound_wav(seed=1, pitch=1.0, sr=SAMPLE_RATE):
    """Мягкий глухой звук промаха: короткий низкий отзвук без скрежета и помех."""
    if np is None:
        return None
    rng = np.random.default_rng(seed)
    dur = 0.30
    n = int(dur * sr)
    t = np.arange(n) / sr
    f0, f1 = 175.0 * pitch, 92.0 * pitch
    freq = f1 + (f0 - f1) * np.exp(-t * 17.0)
    ph = 2.0 * np.pi * np.cumsum(freq) / sr
    env = (1.0 - np.exp(-t / 0.004)) * np.exp(-t * 13.5) * np.clip((dur - t) / 0.06, 0.0, 1.0)
    body = (np.sin(ph) + 0.30 * np.sin(1.5 * ph + 0.3) * np.exp(-t * 7.0)) * env
    felt = np.convolve(rng.standard_normal(n), np.ones(26) / 26.0, mode="same") * np.exp(-t * 42.0) * 2.4
    total = body + felt * 0.55
    total *= 1.0 + 0.04 * np.sin(2.0 * np.pi * 3.0 * t + seed)
    left = total * (1.0 - 0.03 * math.sin(seed))
    right = total * (1.0 + 0.03 * math.sin(seed))
    return _make_wav_bytes(left, right, sr, 0.78)


def _default_records_path():
    local = Path(__file__).resolve().parent / "records.json"
    if local.parent.exists():
        return local
    return Path(tempfile.gettempdir()) / "gigatool" / "rhythm_records.json"


class RhythmApp:
    def __init__(self, screen, use_audio_clock=True, persist_records=True, records_path=None):
        self.display = screen
        self.screen = pygame.Surface((WIDTH, HEIGHT))
        self.canvas = self.screen
        self.view_rect = pygame.Rect(0, 0, WIDTH, HEIGHT)
        self.use_audio_clock = use_audio_clock
        self.persist_records = persist_records
        self.records_path = Path(records_path) if records_path else _default_records_path()
        self.records = self._load_records()
        self.tracks = sorted(get_tracks(), key=lambda tr: (tr.difficulty, tr.index))
        self.selected = 0
        self.track = self.tracks[0]
        self.game = self._new_game(self.track)
        self.audio = AudioManager()
        self.audio_active = False
        self.audio_warned = False
        self.miss_sounds = []
        self.miss_sfx_index = 0
        self.hit_sounds = {}
        self._midi_index = None
        self._midi_lookup = {}
        self._long_lookup = {}
        if pygame is not None and pygame.mixer.get_init() is not None:
            try:
                pygame.mixer.set_num_channels(max(32, pygame.mixer.get_num_channels()))
                for seed, pitch in ((11, 1.0), (29, 0.94), (47, 1.07)):
                    raw = _make_broken_record_sound_wav(seed, pitch)
                    if raw:
                        snd = pygame.mixer.Sound(file=io.BytesIO(raw))
                        snd.set_volume(0.88)
                        self.miss_sounds.append(snd)
            except Exception:
                self.miss_sounds = []
        self.hovered = None
        self.preview_index = None
        self.menu_scroll = 0
        self.menu_row_rects = []
        self.menu_start_button = pygame.Rect(0, 0, 0, 0)
        self.pause_continue_button = pygame.Rect(0, 0, 0, 0)
        self.pause_menu_button = pygame.Rect(0, 0, 0, 0)
        self.end_replay_button = pygame.Rect(0, 0, 0, 0)
        self.end_menu_button = pygame.Rect(0, 0, 0, 0)
        self.record_angles = [0.0] * len(self.tracks)
        self.result_saved = False
        self.new_record = False
        self.fonts = {
            "tiny": self._font(13, True), "small": self._font(17), "body": self._font(21),
            "medium": self._font(23, True), "large": self._font(26, True), "score": self._font(32, True),
            "menu_title": self._font(54, True), "row": self._font(20, True), "rowmeta": self._font(12),
            "rowbest": self._font(14, True), "rowlabel": self._font(11, True),
            "overlay": self._font(48, True), "endtitle": self._font(42, True),
            "endscore": self._font(46, True), "huge": self._font(104, True), "button": self._font(24, True),
        }
        self.bg = self._make_background()
        self.note_sprites = [_make_arrow_sprite(i, "note", half=35.0, box=104) for i in range(LANES)]
        self.receptors_idle = [_make_arrow_sprite(i, "target", half=36.0, box=108) for i in range(LANES)]
        self.receptors_pressed = [_make_arrow_sprite(i, "hot", half=36.0, box=108) for i in range(LANES)]
        self.vignette_miss = self._make_vignette((255, 36, 72), 205, 3.2)
        self.vignette_hit = self._make_vignette((150, 225, 255), 62, 2.7)
        self.fx_layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.rng = random.Random()
        self.flash, self.miss_shake = [0.0] * LANES, [0.0] * LANES
        self.particles, self.rings = [], []
        self.damage_flash = self.hit_flash = self.selection_pulse = 0.0
        self.last_event_id = self.game.event_id
        self.running = True
        self.ambient = 0.0
        self._reset_visuals()

    @staticmethod
    def _font(size, bold=False):
        return pygame.font.SysFont("segoeui,arial,dejavusans", size, bold=bold)

    @staticmethod
    def _new_game(track):
        return RhythmGame(track.chart, bpm=track.bpm, song_beats=track.song_beats)

    def _load_records(self):
        try:
            raw = json.loads(self.records_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return {}
        records = {}
        if isinstance(raw, dict):
            for key, value in raw.items():
                try:
                    idx = int(key)
                    rank = str(value.get("rank", "D"))
                    score = int(value.get("score", 0))
                    acc = float(value.get("accuracy", 0.0))
                except (TypeError, ValueError, AttributeError):
                    continue
                if rank in RANK_ORDER and 0 <= idx <= 8:
                    records[idx] = {"rank": rank, "score": max(0, score), "accuracy": max(0.0, min(1.0, acc))}
        return records

    def _save_records(self):
        try:
            self.records_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.records_path.with_name(self.records_path.name + ".tmp")
            data = {str(k): v for k, v in sorted(self.records.items())}
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.records_path)
        except OSError:
            pass

    def _remember_result(self):
        g = self.game
        rec = {"rank": g.rank, "score": int(g.score), "accuracy": round(float(g.accuracy), 4)}
        old = self.records.get(self.track.index)
        better = (
            old is None
            or rec["score"] > old.get("score", -1)
            or (rec["score"] == old.get("score", -1) and rec["accuracy"] > old.get("accuracy", 0.0))
        )
        self.new_record = bool(better)
        if better:
            self.records[self.track.index] = rec
            if self.persist_records:
                self._save_records()

    def _view_metrics(self):
        dw, dh = self.display.get_size()
        scale = min(dw / WIDTH, dh / HEIGHT)
        w, h = max(1, int(round(WIDTH * scale))), max(1, int(round(HEIGHT * scale)))
        return scale, pygame.Rect((dw - w) // 2, (dh - h) // 2, w, h)

    def present(self):
        scale, rect = self._view_metrics()
        self.view_rect = rect
        if rect.topleft == (0, 0) and rect.size == (WIDTH, HEIGHT):
            self.display.blit(self.screen, (0, 0))
        else:
            self.display.fill((3, 5, 14))
            self.display.blit(pygame.transform.scale(self.screen, rect.size), rect.topleft)
        pygame.display.flip()

    def _to_logical(self, pos):
        scale, rect = self._view_metrics()
        self.view_rect = rect
        return int(round((pos[0] - rect.x) / scale)), int(round((pos[1] - rect.y) / scale))

    def _make_background(self):
        bg = pygame.Surface((WIDTH, HEIGHT))
        top, bottom = (7, 10, 26), (17, 22, 58)
        for y in range(HEIGHT):
            pygame.draw.line(bg, _mix(top, bottom, y / (HEIGHT - 1)), (0, y), (WIDTH, y))
        rng = random.Random(2025)
        for _ in range(56):
            x, y = rng.randint(0, WIDTH), rng.randint(0, HEIGHT - 120)
            pygame.draw.circle(bg, (34, 46, 92), (x, y), rng.choice([1, 1, 1, 2]))
        glow = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for cx, color in zip(LANE_CENTERS, LANE_COLORS):
            pygame.draw.circle(glow, (*color, 20), (cx, HEIGHT + 30), 155)
        bg.blit(glow, (0, 0))
        lanes = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for cx, color in zip(LANE_CENTERS, LANE_COLORS):
            rect = pygame.Rect(cx - LANE_HALF_WIDTH, 96, 2 * LANE_HALF_WIDTH, 540)
            pygame.draw.rect(lanes, (9, 14, 34, 120), rect, border_radius=24)
            pygame.draw.rect(lanes, (*_shade(color, 0.50), 105), rect, width=1, border_radius=24)
        bg.blit(lanes, (0, 0))
        return bg.convert()

    @staticmethod
    def _make_vignette(color, max_alpha, power):
        sw, sh = 96, 77
        small = pygame.Surface((sw, sh), pygame.SRCALPHA)
        for y in range(sh):
            for x in range(sw):
                nx = min(x, sw - 1 - x) / (sw / 2.0)
                ny = min(y, sh - 1 - y) / (sh / 2.0)
                alpha = int(max_alpha * max(0.0, 1.0 - min(nx, ny) * power) ** 2)
                small.set_at((x, y), (*color, alpha))
        return pygame.transform.smoothscale(small, (WIDTH, HEIGHT)).convert_alpha()

    def _reset_visuals(self):
        self.flash, self.miss_shake = [0.0] * LANES, [0.0] * LANES
        self.particles, self.rings = [], []
        self.damage_flash = self.hit_flash = 0.0
        self.last_event_id = self.game.event_id

    def _ensure_visible(self, index):
        if index < self.menu_scroll:
            self.menu_scroll = index
        elif index >= self.menu_scroll + MENU_VISIBLE_ROWS:
            self.menu_scroll = index - MENU_VISIBLE_ROWS + 1
        self.menu_scroll = max(0, min(self.menu_scroll, max(0, len(self.tracks) - MENU_VISIBLE_ROWS)))

    def _start_preview(self, index):
        self.preview_index = index
        self.audio.play_preview(self.tracks[index])

    def _stop_preview(self):
        self.preview_index = None
        if self.audio.mode == "preview":
            self.audio.stop_preview()

    def _select_track(self, index, preview=True):
        index %= len(self.tracks)
        self._ensure_visible(index)
        if index != self.selected or self.game.state != "menu":
            self.selected = index
            self.track = self.tracks[index]
            self.game = self._new_game(self.track)
            self.audio_active = False
            self.selection_pulse = 1.0
            self._reset_visuals()
        if preview:
            self._start_preview(index)

    def _hover_at(self, pos):
        if self.game.state != "menu":
            return
        lx, ly = self._to_logical(pos)
        found = None
        if 0 <= lx < WIDTH and 0 <= ly < HEIGHT:
            for j, rect in enumerate(self.menu_row_rects):
                if rect.collidepoint(lx, ly):
                    found = self.menu_scroll + j
                    break
        if found != self.hovered:
            self.hovered = found
            if found is not None and found < len(self.tracks):
                self._select_track(found, preview=True)
            else:
                self._stop_preview()

    def _start_track(self):
        self._stop_preview()
        self.hovered = None
        self.preview_index = None
        self.game.start()
        self.result_saved = False
        self.new_record = False
        self._reset_visuals()
        self.audio_active = self.audio.play(self.track)
        if not self.audio.available and not self.audio_warned:
            self.audio_warned = True
            reason = self.audio.error or "нет звукового устройства или numpy"
            print(f"Звук недоступен ({reason}); игра продолжится без музыки.", file=sys.stderr)

    def _add_ring(self, x, y, duration, r0, r1, width, color, delay=0.0):
        self.rings.append({"x": x, "y": y, "age": 0.0, "delay": delay, "dur": duration, "r0": r0, "r1": r1, "width": width, "color": color})

    def _play_miss_sound(self):
        if self.miss_sounds:
            try:
                snd = self.miss_sounds[self.miss_sfx_index % len(self.miss_sounds)]
                self.miss_sfx_index += 1
                snd.play()
            except pygame.error:
                pass
        self.audio.duck(0.62, 0.08)

    def _midi_for_hit(self, beat, lane):
        if self._midi_index != self.track.index:
            self._midi_lookup = {(round(b, 4), l): m for b, l, m, _ in self.track.melody}
            self._long_lookup = {(round(b, 4), l): d >= 0.7 for b, l, _, d in self.track.melody}
            self._midi_index = self.track.index
        return self._midi_lookup.get((round(beat, 4), lane))

    def _play_hit_sound(self, midi, lane, long_note=False):
        if pygame is None or pygame.mixer.get_init() is None:
            return
        key = (midi, lane, bool(long_note))
        snd = self.hit_sounds.get(key)
        if snd is None:
            raw = _make_hit_sound_wav(midi, lane, long_note=bool(long_note))
            if not raw:
                return
            try:
                snd = pygame.mixer.Sound(file=io.BytesIO(raw))
                snd.set_volume(0.52)
                self.hit_sounds[key] = snd
            except Exception:
                return
        try:
            snd.play()
        except pygame.error:
            pass

    def _spawn_effect(self, grade, lane):
        cx, cy, color, rng = LANE_CENTERS[lane], HIT_Y, LANE_COLORS[lane], self.rng
        if grade in ("perfect", "good"):
            strong = grade == "perfect"
            self._add_ring(cx, cy, 0.46 if strong else 0.36, 24, 126 if strong else 88, 6 if strong else 4, _mix(color, WHITE, 0.50))
            if strong:
                self._add_ring(cx, cy, 0.56, 30, 160, 3, GOLD, delay=0.05)
            palette = [color, _mix(color, WHITE, 0.65), WHITE, GOLD if strong else CYAN]
            for _ in range(30 if strong else 16):
                ang = rng.uniform(0.0, 2.0 * math.pi)
                speed = rng.uniform(125, 365) if strong else rng.uniform(90, 250)
                roll = rng.random()
                self.particles.append({
                    "x": cx + rng.uniform(-8, 8), "y": cy + rng.uniform(-4, 4),
                    "vx": math.cos(ang) * speed, "vy": math.sin(ang) * speed * 0.75 - (rng.uniform(75, 190) if strong else rng.uniform(45, 120)),
                    "gravity": 460.0, "drag": 1.6, "age": 0.0,
                    "life": rng.uniform(0.38, 0.72) if strong else rng.uniform(0.30, 0.52),
                    "size": rng.uniform(2.4, 5.2) if strong else rng.uniform(2.0, 4.0),
                    "color": rng.choice(palette), "kind": "star" if roll < 0.28 else ("streak" if roll < 0.56 else "dot"),
                    "rot": rng.uniform(0.0, 2.0 * math.pi), "spin": rng.uniform(-7.0, 7.0),
                })
            self.flash[lane] = max(self.flash[lane], 0.2 if strong else 0.15)
            self.hit_flash = max(self.hit_flash, 0.9 if strong else 0.45)
        else:
            red, deep, coral = (255, 78, 104), (176, 32, 66), (255, 140, 122)
            self._add_ring(cx, cy, 0.48, 34, 108, 5, red)
            self._add_ring(cx, cy, 0.36, 22, 72, 3, deep)
            for i in range(20):
                ang = rng.uniform(0.12 * math.pi, 0.88 * math.pi) if i < 15 else rng.uniform(0.0, 2.0 * math.pi)
                speed = rng.uniform(90, 340)
                self.particles.append({
                    "x": cx + rng.uniform(-8, 8), "y": cy + rng.uniform(-4, 4),
                    "vx": math.cos(ang) * speed, "vy": math.sin(ang) * speed - rng.uniform(20, 95),
                    "gravity": 720.0, "drag": 1.1, "age": 0.0, "life": rng.uniform(0.38, 0.68),
                    "size": rng.uniform(3.0, 6.0), "color": rng.choice([red, red, deep, coral, (255, 220, 220)]),
                    "kind": "shard" if rng.random() < 0.55 else "dot",
                    "rot": rng.uniform(0.0, 2.0 * math.pi), "spin": rng.uniform(-9.0, 9.0),
                })
            self.miss_shake[lane] = 0.36
            self.damage_flash = 1.0
            self._play_miss_sound()

    def _sync_events(self):
        if self.game.event_id != self.last_event_id:
            self.last_event_id = self.game.event_id
            self._spawn_effect(self.game.last_grade, self.game.last_lane)

    def _update_effects(self, dt):
        for i in range(LANES):
            self.flash[i] = max(0.0, self.flash[i] - dt)
            self.miss_shake[i] = max(0.0, self.miss_shake[i] - dt)
        self.hit_flash = max(0.0, self.hit_flash - dt * 5.5)
        self.damage_flash = max(0.0, self.damage_flash - dt * 2.6)
        for p in self.particles:
            p["age"] += dt
            damping = math.exp(-p["drag"] * dt)
            p["vx"] *= damping
            p["vy"] = p["vy"] * damping + p["gravity"] * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["rot"] += p["spin"] * dt
        if self.particles:
            self.particles = [p for p in self.particles if p["age"] < p["life"]]
        if self.rings:
            for ring in self.rings:
                ring["age"] += dt
            self.rings = [r for r in self.rings if r["age"] < r["dur"] + r["delay"]]

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            return
        g = self.game
        if event.type == pygame.MOUSEMOTION:
            if g.state == "menu":
                self._hover_at(event.pos)
            return
        if event.type == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 0) == 1:
            lx, ly = self._to_logical(event.pos)
            if g.state == "menu":
                if self.menu_start_button.collidepoint(lx, ly):
                    self._start_track()
                else:
                    for j, rect in enumerate(self.menu_row_rects):
                        if rect.collidepoint(lx, ly):
                            self._select_track(self.menu_scroll + j, preview=True)
                            break
            elif g.state == "play" and g.paused:
                if self.pause_continue_button.collidepoint(lx, ly):
                    if g.toggle_pause():
                        self.audio.pause(False)
                elif self.pause_menu_button.collidepoint(lx, ly):
                    self.audio.stop(120)
                    self.audio_active = False
                    g.enter_menu()
                    self._stop_preview()
                    self.hovered = None
                    self._reset_visuals()
            elif g.state == "finished":
                if self.end_replay_button.collidepoint(lx, ly):
                    self._start_track()
                elif self.end_menu_button.collidepoint(lx, ly):
                    g.enter_menu()
                    self._stop_preview()
                    self.hovered = None
                    self._reset_visuals()
            return
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if g.state == "menu":
            if key == pygame.K_ESCAPE:
                self.running = False
            elif key in (pygame.K_UP, pygame.K_LEFT):
                self._select_track(self.selected - 1, preview=True)
                self.hovered = None
            elif key in (pygame.K_DOWN, pygame.K_RIGHT):
                self._select_track(self.selected + 1, preview=True)
                self.hovered = None
            elif pygame.K_1 <= key <= pygame.K_8:
                self._select_track(key - pygame.K_1, preview=True)
                self.hovered = None
            elif key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self._start_track()
        elif g.state == "play":
            if key == pygame.K_ESCAPE:
                self.audio.stop(120)
                self.audio_active = False
                g.enter_menu()
                self._stop_preview()
                self.hovered = None
                self._reset_visuals()
            elif key == pygame.K_SPACE:
                if g.toggle_pause():
                    self.audio.pause(g.paused)
            elif g.paused:
                return
            elif key in KEY_TO_LANE:
                lane = KEY_TO_LANE[key]
                self.flash[lane] = 0.14
                g.press(lane)
                self._sync_events()
        elif g.state == "finished":
            if key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self._start_track()
            elif key == pygame.K_ESCAPE:
                g.enter_menu()
                self._stop_preview()
                self.hovered = None
                self._reset_visuals()

    def step(self, dt):
        self.ambient += dt
        self.selection_pulse = max(0.0, self.selection_pulse - dt * 3.0)
        self.audio.tick(dt)
        g = self.game
        if g.state == "menu" and self.preview_index is not None:
            self.record_angles[self.preview_index] = (self.record_angles[self.preview_index] + dt * 4.8) % (2.0 * math.pi)
        audio_pos = None
        if g.state == "play" and not g.paused and self.use_audio_clock and self.audio_active:
            audio_pos = self.audio.position()
        if audio_pos is not None:
            g.advance_to(min(audio_pos, g.end_time))
        else:
            g.update(dt)
        self._sync_events()
        if g.state == "finished" and not self.result_saved:
            self.result_saved = True
            self._remember_result()
        if g.state == "finished" and self.audio_active:
            self.audio.stop(350)
            self.audio_active = False
        if g.paused:
            return
        if g.state in ("play", "finished"):
            self._update_effects(dt)

    # ------------------------------------------------------------------ вывод

    def _text(self, text, font_key, color, center=None, topleft=None, midtop=None, midright=None, midleft=None, alpha=255):
        surf = self.fonts[font_key].render(text, True, color)
        rect = surf.get_rect()
        if center is not None:
            rect.center = center
        elif topleft is not None:
            rect.topleft = topleft
        elif midtop is not None:
            rect.midtop = midtop
        elif midright is not None:
            rect.midright = midright
        elif midleft is not None:
            rect.midleft = midleft
        if alpha < 255:
            surf.set_alpha(alpha)
        self.screen.blit(surf, rect)
        return rect

    def draw(self):
        self.screen.blit(self.bg, (0, 0))
        g = self.game
        if g.state == "menu":
            self._draw_menu()
        elif g.state == "play":
            self._draw_playfield()
            if g.paused:
                self._draw_pause()
        else:
            self._draw_playfield()
            self._draw_end()

    def _draw_playfield(self):
        g, screen, beat = self.game, self.screen, self.game.beat
        pygame.draw.line(screen, (43, 59, 108), (LANE_LEFT, HIT_Y + 2), (LANE_RIGHT, HIT_Y + 2), 2)
        for i, cx in enumerate(LANE_CENTERS):
            pygame.draw.line(screen, _shade(LANE_COLORS[i], 0.65), (cx - 56, HIT_Y + 2), (cx + 56, HIT_Y + 2), 2)
        for i, cx in enumerate(LANE_CENTERS):
            dx = dy = 0.0
            if self.miss_shake[i] > 0:
                progress = 1.0 - self.miss_shake[i] / 0.36
                amp = 9.0 * (self.miss_shake[i] / 0.36)
                dx, dy = math.sin(progress * math.pi * 6.0) * amp, math.cos(progress * math.pi * 8.0) * amp * 0.35
            pressed = self.flash[i] > 0 and self.miss_shake[i] <= 0
            sprite = self.receptors_pressed[i] if pressed else self.receptors_idle[i]
            screen.blit(sprite, sprite.get_rect(center=(round(cx + dx), round(HIT_Y + dy))))
        for note in g.notes:
            if note.state != "pending":
                continue
            y = HIT_Y - (note.beat - beat) * PX_PER_BEAT
            if 92 <= y <= HIT_Y + 92:
                sprite = self.note_sprites[note.lane]
                screen.blit(sprite, sprite.get_rect(center=(LANE_CENTERS[note.lane], round(y))))
        self._draw_effects()
        self._draw_header()
        self._draw_edge_flash()

    def _draw_effects(self):
        if not self.particles and not self.rings:
            return
        fx = self.fx_layer
        fx.fill((0, 0, 0, 0))
        for ring in self.rings:
            t = (ring["age"] - ring["delay"]) / ring["dur"]
            if not 0.0 <= t < 1.0:
                continue
            radius = max(1, int(ring["r0"] + (ring["r1"] - ring["r0"]) * (1.0 - (1.0 - t) ** 3)))
            alpha = int(255 * (1.0 - t) ** 1.6)
            if alpha > 15:
                pos, col = (round(ring["x"]), round(ring["y"])), ring["color"]
                pygame.draw.circle(fx, (*col, int(alpha * 0.28)), pos, radius, ring["width"] + 5)
                pygame.draw.circle(fx, (*col, alpha), pos, radius, max(2, ring["width"]))
        for p in self.particles:
            t = p["age"] / p["life"]
            alpha = int(255 * (1.0 - t) ** 1.25)
            if alpha <= 0:
                continue
            col, x, y, s = (*p["color"], alpha), p["x"], p["y"], p["size"] * (1.0 - 0.45 * t)
            if p["kind"] == "dot":
                pygame.draw.circle(fx, col, (round(x), round(y)), max(1, round(s)))
            elif p["kind"] == "streak":
                pygame.draw.line(fx, col, (round(x), round(y)), (round(x - p["vx"] * 0.045), round(y - p["vy"] * 0.045)), max(2, round(s * 0.8)))
            elif p["kind"] == "star":
                pts = []
                for k in range(8):
                    r, a = s * (2.25 if k % 2 == 0 else 0.7), p["rot"] + k * math.pi / 4.0
                    pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
                pygame.draw.polygon(fx, col, pts)
            else:
                ca, sa = math.cos(p["rot"]), math.sin(p["rot"])
                pts = [(x + (lx * ca - ly * sa) * s, y + (lx * sa + ly * ca) * s) for lx, ly in ((1.7, 0.0), (0.2, -0.9), (-1.3, 0.2), (-0.2, 1.1))]
                pygame.draw.polygon(fx, col, pts)
        self.screen.blit(fx, (0, 0))

    def _draw_edge_flash(self):
        if self.hit_flash > 0:
            self.vignette_hit.set_alpha(int(255 * min(1.0, self.hit_flash)))
            self.screen.blit(self.vignette_hit, (0, 0))
        if self.damage_flash > 0:
            self.vignette_miss.set_alpha(int(255 * min(1.0, self.damage_flash)))
            self.screen.blit(self.vignette_miss, (0, 0))

    def _draw_header(self):
        g, screen = self.game, self.screen
        panel = pygame.Surface((WIDTH, 91), pygame.SRCALPHA)
        panel.fill((7, 11, 28, 238))
        screen.blit(panel, (0, 0))
        pygame.draw.line(screen, (34, 48, 92), (0, 90), (WIDTH, 90), 1)
        self._text("СЧЁТ", "tiny", MUTED, topleft=(36, 9))
        self._text(f"{g.score:,}".replace(",", " "), "score", WHITE, topleft=(36, 24))
        combo_color = (GOLD if g.combo >= 10 else (214, 228, 255)) if g.combo > 0 else (108, 124, 172)
        self._text(f"КОМБО ×{g.combo}", "large", combo_color, center=(WIDTH // 2, 39))
        self._text(f"{self.track.title}  •  {self.track.bpm:.0f} BPM", "tiny", MUTED, center=(WIDTH // 2, 64))
        count = min(g.miss_limit, len(g.miss_times))
        danger = count >= g.miss_limit - 1
        pulse = 0.5 + 0.5 * math.sin(self.ambient * 12.0) if danger else 0.0
        right = WIDTH - 44
        for i in range(g.miss_limit):
            cx, cy = right - (g.miss_limit - 1 - i) * 23, 40
            if i < count:
                color = _mix((255, 86, 110), (255, 238, 238), pulse * 0.55) if danger else (255, 86, 110)
                pygame.draw.circle(screen, _shade(color, 0.45), (cx, cy), 10)
                pygame.draw.circle(screen, color, (cx, cy), 7)
                pygame.draw.circle(screen, (255, 238, 238), (cx - 2, cy - 2), 2)
            else:
                pygame.draw.circle(screen, (36, 46, 82), (cx, cy), 8)
                pygame.draw.circle(screen, (4, 8, 22), (cx, cy), 6)
                pygame.draw.circle(screen, (58, 74, 122), (cx, cy), 8, 1)
        bar_rect = pygame.Rect(36, 82, WIDTH - 72, 4)
        pygame.draw.rect(screen, (27, 38, 74), bar_rect, border_radius=2)
        fill_w = int(bar_rect.width * g.progress)
        if fill_w > 0:
            pygame.draw.rect(screen, CYAN, (bar_rect.x, bar_rect.y, max(4, fill_w), bar_rect.height), border_radius=2)

    def _draw_vinyl(self, cx, cy, radius, angle, color, number, spinning):
        screen = self.screen
        pygame.draw.circle(screen, (4, 7, 18), (cx, cy + 3), radius + 2)
        pygame.draw.circle(screen, (20, 23, 36), (cx, cy), radius)
        pygame.draw.circle(screen, (62, 70, 104), (cx, cy), radius, 2)
        for rr in (radius - 4, radius - 8, radius - 12):
            if rr > 0:
                pygame.draw.circle(screen, (43, 48, 70), (cx, cy), rr, 1)
        for k in range(2):
            a0 = angle + 0.5 + k * math.pi
            rect = pygame.Rect(cx - radius + 4, cy - radius + 4, 2 * (radius - 4), 2 * (radius - 4))
            try:
                pygame.draw.arc(screen, (108, 120, 164), rect, a0, a0 + 0.8, 2)
            except ValueError:
                pass
        pygame.draw.circle(screen, _shade(color, 0.9 if spinning else 0.62), (cx, cy), max(7, radius - 12))
        pygame.draw.circle(screen, (8, 12, 26), (cx, cy), max(7, radius - 12), 1)
        dx = cx + math.cos(angle - math.pi / 2) * (radius - 6)
        dy = cy + math.sin(angle - math.pi / 2) * (radius - 6)
        pygame.draw.circle(screen, (255, 236, 170), (round(dx), round(dy)), 2)
        num = self.fonts["rowlabel"].render(str(number), True, (10, 15, 32))
        screen.blit(num, num.get_rect(center=(cx, cy)))
        if spinning:
            arm = [(cx + radius - 2, cy - radius - 6), (cx + radius * 0.45, cy - radius * 0.2)]
            pygame.draw.line(screen, (178, 190, 222), arm[0], arm[1], 3)
            pygame.draw.circle(screen, (224, 232, 250), arm[0], 4)
            pygame.draw.circle(screen, color, arm[1], 3)

    def _draw_menu(self):
        screen = self.screen
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((4, 7, 20, 205))
        glow = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*LANE_COLORS[0], 26), (WIDTH // 2 - 330, 10), 280)
        pygame.draw.circle(glow, (*LANE_COLORS[1], 22), (WIDTH // 2 + 330, HEIGHT - 10), 300)
        overlay.blit(glow, (0, 0))
        panel = pygame.Rect(WIDTH // 2 - 500, 14, 1000, 692)
        pygame.draw.rect(overlay, (14, 20, 50, 90), panel.inflate(10, 10), border_radius=38)
        pygame.draw.rect(overlay, (9, 14, 36, 238), panel, border_radius=34)
        pygame.draw.rect(overlay, (58, 82, 152, 235), panel, width=2, border_radius=34)
        pygame.draw.rect(overlay, (27, 39, 82, 220), panel.inflate(-14, -14), width=1, border_radius=28)
        screen.blit(overlay, (0, 0))

        self._text("РИТМ-СТРЕЛКИ", "menu_title", (3, 6, 18), center=(WIDTH // 2 + 2, 52))
        self._text("РИТМ-СТРЕЛКИ", "menu_title", WHITE, center=(WIDTH // 2, 50))
        _draw_sparkle(screen, WIDTH // 2 - 252, 42, 8, LANE_COLORS[1])
        _draw_sparkle(screen, WIDTH // 2 + 250, 34, 6, LANE_COLORS[0])
        _draw_sparkle(screen, WIDTH // 2 + 226, 62, 4, GOLD)
        seg_w = 54
        start_x = WIDTH // 2 - 2 * seg_w - 7
        for i, color in enumerate(LANE_COLORS):
            pygame.draw.rect(screen, color, (start_x + i * (seg_w + 5), 86, seg_w, 4), border_radius=2)

        row_x, row_w, row_h, top = WIDTH // 2 - 436, 872, 53, 102
        self.menu_row_rects = []
        for j in range(MENU_VISIBLE_ROWS):
            i = self.menu_scroll + j
            if i >= len(self.tracks):
                break
            track = self.tracks[i]
            y = top + j * (row_h + 4)
            cy = y + row_h // 2
            rect = pygame.Rect(row_x, y, row_w, row_h)
            self.menu_row_rects.append(rect)
            selected = i == self.selected
            color = track.color
            if selected:
                glow = 0.5 + 0.5 * math.sin(self.ambient * 5.5) + self.selection_pulse
                fill = (22, 34, 74)
                border = _mix(color, WHITE, min(0.55, 0.22 * glow))
                pygame.draw.rect(screen, _shade(color, 0.32), rect.inflate(4, 4), width=1, border_radius=18)
            else:
                fill, border = (13, 19, 44), (37, 51, 94)
            pygame.draw.rect(screen, fill, rect, border_radius=16)
            pygame.draw.rect(screen, border, rect, width=2 if selected else 1, border_radius=16)
            pygame.draw.rect(screen, color if selected else _shade(color, 0.48), (row_x + 9, y + 11, 4, row_h - 22), border_radius=2)
            spinning = self.preview_index == i
            self._draw_vinyl(row_x + 38, cy, 19.0, self.record_angles[i], color, i + 1, spinning)
            self._text(track.title, "row", WHITE if selected else (198, 213, 244), midleft=(row_x + 68, cy))

            # Количество стрелок — отдельной плашкой справа от названия трека.
            count_text = f"{len(track.chart)} {_arrows_word(len(track.chart))}"
            c_surf = self.fonts["rowlabel"].render(count_text, True, (190, 210, 255) if selected else (126, 148, 200))
            c_rect = c_surf.get_rect(midright=(rect.right - 248, cy))
            chip = c_rect.inflate(22, 13)
            pygame.draw.rect(screen, (23, 35, 76) if selected else (17, 25, 56), chip, border_radius=11)
            pygame.draw.rect(screen, _shade(color, 0.55) if selected else (44, 61, 106), chip, width=1, border_radius=11)
            screen.blit(c_surf, c_rect)

            _draw_stars(screen, rect.right - 22, cy, track.difficulty, size=10.5, spacing=21)
            rec = self.records.get(track.index)
            rec_right = rect.right - 134
            if rec:
                rank = rec["rank"]
                col = RANK_COLORS.get(rank, (200, 214, 245))
                score_surf = self.fonts["rowbest"].render(f"{rec['score']:,}".replace(",", " "), True, WHITE)
                score_rect = score_surf.get_rect(midright=(rec_right, cy))
                screen.blit(score_surf, score_rect)
                rank_surf = self.fonts["rowbest"].render(rank, True, col)
                rank_rect = rank_surf.get_rect(midright=(score_rect.left - 10, cy))
                pill = rank_rect.inflate(14, 7)
                pygame.draw.rect(screen, _shade(col, 0.26), pill, border_radius=9)
                pygame.draw.rect(screen, _shade(col, 0.75), pill, width=1, border_radius=9)
                screen.blit(rank_surf, rank_rect)
            else:
                self._text("—", "rowbest", (86, 102, 146), midright=(rec_right, cy))

        button = pygame.Rect(WIDTH // 2 - 160, 580, 320, 56)
        self.menu_start_button = button
        pygame.draw.rect(screen, (6, 16, 30), button.move(0, 4), border_radius=20)
        pygame.draw.rect(screen, _shade(CYAN, 0.35), button.inflate(6, 6), width=1, border_radius=23)
        pygame.draw.rect(screen, CYAN, button, border_radius=20)
        pygame.draw.rect(screen, (128, 238, 250), (button.x + 7, button.y + 5, button.w - 14, 24), border_radius=14)
        pygame.draw.rect(screen, (165, 244, 252), button.inflate(-6, -6), width=2, border_radius=17)
        by = button.centery
        pygame.draw.polygon(screen, (10, 16, 36), [(button.x + 86, by - 9), (button.x + 86, by + 9), (button.x + 104, by)])
        self._text("ИГРАТЬ", "button", (10, 16, 36), center=(WIDTH // 2 + 20, by))
        if not self.audio.available:
            self._text("звук недоступен", "rowmeta", (160, 100, 120), center=(WIDTH // 2, 662))

    def _draw_pause(self):
        screen = self.screen
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((4, 8, 22, 196))
        panel = pygame.Rect(WIDTH // 2 - 300, 196, 600, 292)
        pygame.draw.rect(overlay, (11, 17, 42, 242), panel, border_radius=30)
        pygame.draw.rect(overlay, (74, 224, 240, 220), panel, width=2, border_radius=30)
        pygame.draw.rect(overlay, (28, 50, 92, 150), panel.inflate(-14, -14), width=1, border_radius=24)
        screen.blit(overlay, (0, 0))
        pygame.draw.rect(screen, CYAN, (WIDTH // 2 - 17, 226, 12, 34), border_radius=5)
        pygame.draw.rect(screen, CYAN, (WIDTH // 2 + 5, 226, 12, 34), border_radius=5)
        self._text("ПАУЗА", "overlay", WHITE, center=(WIDTH // 2, 308))
        self._text(f"Трек {self.selected + 1} • {self.track.title}", "small", (156, 184, 234), center=(WIDTH // 2, 352))
        _draw_stars(screen, WIDTH // 2 + 40, 378, self.track.difficulty, size=9.5, spacing=20)
        cont = pygame.Rect(WIDTH // 2 - 210, 414, 220, 48)
        menu_b = pygame.Rect(WIDTH // 2 + 30, 414, 180, 48)
        self.pause_continue_button = cont
        self.pause_menu_button = menu_b
        pygame.draw.rect(screen, CYAN, cont, border_radius=17)
        pygame.draw.rect(screen, (155, 240, 250), cont.inflate(-6, -6), width=2, border_radius=14)
        self._text("Продолжить", "medium", (10, 16, 36), center=cont.center)
        pygame.draw.rect(screen, (19, 29, 62), menu_b, border_radius=17)
        pygame.draw.rect(screen, (68, 92, 150), menu_b, width=2, border_radius=17)
        self._text("В меню", "medium", (200, 216, 248), center=menu_b.center)

    def _draw_end(self):
        g, screen = self.game, self.screen
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((5, 8, 22, 198))
        panel = pygame.Rect(WIDTH // 2 - 335, 100, 670, 572)
        pygame.draw.rect(overlay, (11, 17, 42, 242), panel, border_radius=32)
        pygame.draw.rect(overlay, (62, 82, 146, 235), panel, width=2, border_radius=32)
        screen.blit(overlay, (0, 0))
        complete = g.end_reason == "complete"
        title = "ТРЕК ПРОЙДЕН!" if complete else "МНОГО ПРОМАХОВ"
        subtitle = "Отличный ритм!" if complete else "3 промаха за 3 секунды — попробуйте ещё раз!"
        if self.new_record:
            subtitle += "  •  Новый рекорд!"
        self._text(title, "endtitle", WHITE, center=(WIDTH // 2, 146))
        self._text(f"{self.track.title}  •  {subtitle}", "small", MUTED, center=(WIDTH // 2, 184))
        rank = g.rank
        rank_color = RANK_COLORS.get(rank, WHITE)
        self._text("РАНГ", "tiny", MUTED, center=(WIDTH // 2, 219))
        self._text(rank, "huge", (5, 9, 22), center=(WIDTH // 2 + 3, 282))
        self._text(rank, "huge", rank_color, center=(WIDTH // 2, 279))
        self._text("СЧЁТ", "tiny", MUTED, center=(WIDTH // 2, 347))
        self._text(f"{g.score:,}".replace(",", " "), "endscore", WHITE, center=(WIDTH // 2, 378))
        self._text(f"Точность {int(round(g.accuracy * 100))}%   •   Максимум комбо ×{g.max_combo}", "small", (190, 205, 240), center=(WIDTH // 2, 420))
        stats = [("ИДЕАЛЬНО", g.perfect, (255, 230, 130)), ("ХОРОШО", g.good, (126, 229, 255)), ("МИМО", g.missed, (255, 108, 132))]
        for i, (label, value, color) in enumerate(stats):
            box = pygame.Rect(WIDTH // 2 - 285 + i * 195, 446, 180, 84)
            pygame.draw.rect(screen, (17, 25, 58), box, border_radius=18)
            pygame.draw.rect(screen, _shade(color, 0.55), box, width=1, border_radius=18)
            self._text(label, "tiny", color, center=(box.centerx, box.y + 23))
            self._text(str(value), "large", WHITE, center=(box.centerx, box.y + 54))
        replay = pygame.Rect(WIDTH // 2 - 232, 556, 294, 54)
        to_menu = pygame.Rect(WIDTH // 2 + 78, 556, 154, 54)
        self.end_replay_button = replay
        self.end_menu_button = to_menu
        pygame.draw.rect(screen, CYAN, replay, border_radius=19)
        pygame.draw.rect(screen, (155, 240, 250), replay.inflate(-6, -6), width=2, border_radius=16)
        self._text("Играть ещё", "button", (10, 16, 36), center=replay.center)
        pygame.draw.rect(screen, (19, 29, 62), to_menu, border_radius=19)
        pygame.draw.rect(screen, (68, 92, 150), to_menu, width=2, border_radius=19)
        self._text("В меню", "button", (200, 216, 248), center=to_menu.center)


# ---------------------------------------------------------------------------
# Проверки
# ---------------------------------------------------------------------------


def _advance_to_beat(game, target_beat, step=1.0 / 240.0):
    while game.state == "play" and game.beat < target_beat - 1e-12:
        dt = min(step * game.beat_seconds, (target_beat - game.beat) * game.beat_seconds)
        if dt <= 0:
            break
        game.update(dt)


def _test_tracks():
    tracks = build_tracks()
    assert len(tracks) == 8, "нужно ровно восемь треков"
    assert all(t.difficulty in (1, 2, 3, 4, 5) for t in tracks), "сложности должны быть 1–5 звёзд"
    assert {t.difficulty for t in tracks} == {1, 2, 3, 4, 5}, "должны быть представлены все сложности 1–5 звёзд"
    counts = []
    for t in tracks:
        assert t.title and 80 <= t.bpm <= 160, f"некорректный трек {t.title}"
        beats = [beat for _, beat in t.chart]
        assert beats == sorted(beats) and len(beats) == len(set(beats)), f"карта {t.title} не отсортирована или содержит дубли"
        assert len(t.chart) == len(t.melody), f"карта {t.title} не совпадает с мелодией"
        assert all(0 <= lane < LANES for lane, _ in t.chart), "некорректная дорожка"
        assert t.chart[0][1] == LEAD_IN_BEATS, "первая стрелка должна приходить после вступления"
        assert t.melody[-1][0] < t.song_beats, "мелодия выходит за длительность трека"
        assert t.chords[-1][0] + t.chords[-1][1] >= t.song_beats, "аккорды короче трека"
        assert t.duration >= 20.0, "трек слишком короткий"
        for a, b in zip(t.melody, t.melody[1:]):
            assert b[0] - a[0] >= 0.20, f"в {t.title} слишком тесный интервал {b[0] - a[0]:.2f} доли"
        lanes = [lane for lane, _ in t.chart]
        lane_counts = [lanes.count(i) for i in range(LANES)]
        assert all(count > 0 for count in lane_counts), f"в {t.title} используются не все четыре стрелки: {lane_counts}"
        shares = [count / len(lanes) for count in lane_counts]
        assert all(0.15 <= share <= 0.35 for share in shares), f"в {t.title} перекос дорожек: {lane_counts} ({[round(s * 100, 1) for s in shares]}%)"
        assert not any(lanes[i] == lanes[i + 1] == lanes[i + 2] for i in range(len(lanes) - 2)), f"в {t.title} три одинаковые стрелки подряд"
        counts.append(len(t.chart))
    by_diff = {d: [len(t.chart) for t in tracks if t.difficulty == d] for d in range(1, 6)}
    assert min(by_diff[2]) > max(by_diff[1]) and min(by_diff[3]) > max(by_diff[2]), "плотность 1–3★ должна расти"
    assert min(by_diff[4]) > max(by_diff[3]) and min(by_diff[5]) > max(by_diff[4]), "плотность 3–5★ должна расти"
    assert min(counts) >= 20 and max(counts) >= 150, "треки должны быть достаточно насыщенными"
    assert len({t.genre for t in tracks}) == 8, "у всех треков должны быть разные жанры"
    lane_codes = ["".join("LDUR"[lane] for lane, _ in t.chart) for t in tracks]
    openers = [code[:10] for code in lane_codes]
    assert len(set(openers)) == len(tracks), "у всех треков должны быть разные первые 10 стрелок"
    gram_sets = [{code[i:i + 6] for i in range(len(code) - 5)} for code in lane_codes]
    for i in range(len(tracks)):
        for j in range(i + 1, len(tracks)):
            common = gram_sets[i] & gram_sets[j]
            assert not common, f"в «{tracks[i].title}» и «{tracks[j].title}» есть общая серия стрелок: {sorted(common)[:3]}"
    styles = set()
    for code, t in zip(lane_codes, tracks):
        n = len(code)
        steps = [abs("LDUR".index(a) - "LDUR".index(b)) for a, b in zip(code, code[1:])]
        unique4 = len({code[i:i + 4] for i in range(n - 3)}) / (n - 3)
        min_unique4 = 0.45 if t.index == 8 else 0.65
        assert unique4 >= min_unique4, f"в «{t.title}» слишком много повторяющихся фрагментов: {unique4:.2f}"
        assert not any(
            code[i] == code[i + 2] == code[i + 4] and code[i + 1] == code[i + 3] == code[i + 5]
            for i in range(n - 5)
        ), f"в «{t.title}» слишком длинная однообразная качалка из двух стрелок"
        lane_nums = ["LDUR".index(ch) for ch in code]
        circle_pos = {0: 0, 2: 1, 3: 2, 1: 3}  # L -> U -> R -> D по кругу
        dirs = [(circle_pos[b] - circle_pos[a]) % 4 for a, b in zip(lane_nums, lane_nums[1:])]
        runs, cur, run_dir = [], 0, None
        for d in dirs:
            if d in (1, 3):
                if d == run_dir:
                    cur += 1
                else:
                    cur, run_dir = 1, d
            else:
                if cur:
                    runs.append(cur)
                cur, run_dir = 0, None
        if cur:
            runs.append(cur)
        long_spiral = sum(run for run in runs if run >= 3) / len(dirs)
        max_spiral = max(runs) if runs else 0
        if t.index == 8:
            assert long_spiral >= 0.30 and max_spiral >= 10, f"у «{t.title}» не выражена круговая спираль: {long_spiral:.2f}, {max_spiral}"
        if t.index == 7:
            assert long_spiral <= 0.15 and max_spiral <= 6, f"у «{t.title}» слишком много круговых серий: {long_spiral:.2f}, {max_spiral}"
        styles.add((
            round(sum(steps) / len(steps), 2),
            round(sum(s <= 1 for s in steps) / len(steps), 2),
            round(steps.count(3) / len(steps), 2),
        ))
    assert len(styles) == len(tracks), f"стили стрелок должны различаться: {sorted(styles)}"


def _test_autoplay():
    for t in build_tracks():
        game = RhythmGame(t.chart, bpm=t.bpm, song_beats=t.song_beats)
        game.start()
        ordered, index, guard = game.notes[:], 0, 0
        while game.state == "play" and guard < 30000:
            guard += 1
            while index < len(ordered) and ordered[index].beat <= game.beat + 1e-9:
                result = game.press(ordered[index].lane)
                assert result == "perfect", f"{t.title}: автоигра не попала идеально ({result})"
                index += 1
            game.update(1.0 / 120.0)
        assert game.state == "finished" and game.end_reason == "complete", f"{t.title}: партия не завершилась"
        assert index == game.total_notes and game.perfect == game.total_notes, f"{t.title}: обработаны не все ноты"
        assert game.good == 0 and game.missed == 0 and game.max_combo == game.total_notes
        assert game.recent_misses == 0 and game.accuracy == 1.0 and game.rank == "P+", f"{t.title}: за идеальную игру должен быть ранг P+"
        assert game.score > game.total_notes * 100, f"{t.title}: бонус за комбо не начислился"
        assert abs(game.end_time - t.duration) < 1e-9, f"{t.title}: конец партии не совпадает с треком"


def _test_pause():
    t = build_tracks()[2]
    game = RhythmGame(t.chart, bpm=t.bpm, song_beats=t.song_beats)
    assert game.toggle_pause() is False
    game.start()
    _advance_to_beat(game, 1.0)
    assert game.toggle_pause() is True and game.paused
    snapshot = (game.time, game.beat, game.score, game.combo, game.recent_misses)
    for _ in range(4):
        game.update(2.0)
    assert (game.time, game.beat, game.score, game.combo, game.recent_misses) == snapshot, "пауза не заморозила игру"
    assert game.press(0) == "ignored" and game.time == snapshot[0]
    assert game.toggle_pause() is True and not game.paused
    game.update(0.1)
    assert game.time > snapshot[0], "после паузы время не идёт"


def _test_miss_burst():
    t = build_tracks()[0]
    game = RhythmGame(t.chart, bpm=t.bpm, song_beats=t.song_beats)
    game.start()
    for _ in range(3000):
        if game.state != "play":
            break
        game.update(1.0 / 120.0)
    assert game.state == "finished" and game.end_reason == "misses", "серия промахов не завершила игру"
    assert game.missed == MISS_LIMIT and game.judged == MISS_LIMIT and game.recent_misses == MISS_LIMIT
    assert game.perfect == 0 and game.good == 0 and game.combo == 0 and game.score == 0 and game.rank == "D"


def _test_miss_window_and_hits():
    chart = [(0, 0.5), (1, 1.0), (2, 1.5), (3, 2.0), (0, 12.0), (1, 14.0), (2, 15.0)]
    game = RhythmGame(chart, bpm=120.0)
    game.start()
    late = (game.miss_window + 0.02) / game.beat_seconds
    _advance_to_beat(game, 0.5 + late)
    assert game.state == "play" and game.recent_misses == 1 and game.missed == 1
    _advance_to_beat(game, 1.0 + late)
    assert game.state == "play" and game.recent_misses == 2 and game.missed == 2
    _advance_to_beat(game, 1.5)
    assert game.press(2) == "perfect" and game.recent_misses == 1 and game.perfect == 1 and game.score == 100
    _advance_to_beat(game, 2.0 + late)
    assert game.state == "play" and game.recent_misses == 2 and game.missed == 3 and game.combo == 0
    _advance_to_beat(game, 12.0 + late)
    assert game.state == "play" and game.recent_misses == 1 and game.missed == 4, "старые промахи должны забываться"
    _advance_to_beat(game, 14.0 + late)
    assert game.state == "play" and game.recent_misses == 2 and game.missed == 5
    _advance_to_beat(game, 15.0 + late)
    assert game.state == "finished" and game.end_reason == "misses" and game.recent_misses == MISS_LIMIT
    assert game.missed == 6 and game.judged == 7 and game.perfect == 1 and game.good == 0 and game.score == 100


def _test_timing_and_lanes():
    game = RhythmGame(build_tracks()[1].chart, bpm=104.0)
    game.start()
    first, second, third = game.notes[0:3]
    _advance_to_beat(game, first.beat - 0.30 / game.beat_seconds)
    assert game.press(first.lane) == "ignored" and game.judged == 0 and game.score == 0
    _advance_to_beat(game, first.beat - 0.03 / game.beat_seconds)
    assert game.press((first.lane + 1) % LANES) == "ignored"
    assert game.press(first.lane) == "perfect" and game.perfect == 1 and game.combo == 1 and game.score == 100
    assert game.press((first.lane + 2) % LANES) == "ignored" and game.combo == 1 and game.recent_misses == 0
    _advance_to_beat(game, second.beat - 0.085 / game.beat_seconds)
    assert game.press(second.lane) == "good" and game.good == 1 and game.combo == 2 and game.score == 160
    _advance_to_beat(game, third.beat + 0.15 / game.beat_seconds)
    assert game.press(third.lane) == "miss", "позднее нажатие в окне промаха должно быть промахом"
    assert game.missed == 1 and game.judged == 3 and game.combo == 0 and game.recent_misses == 1
    assert game.score == 160 and game.last_grade == "miss" and game.state == "play"


def _test_restart_and_selection():
    tracks = build_tracks()
    game = RhythmGame(tracks[3].chart, bpm=tracks[3].bpm, song_beats=tracks[3].song_beats)
    game.start()
    _advance_to_beat(game, game.notes[0].beat)
    game.press(game.notes[0].lane)
    game.update(0.4)
    game.toggle_pause()
    game.start()
    assert game.state == "play" and not game.paused and game.time == 0 and game.score == 0 and game.combo == 0
    assert game.perfect == 0 and game.good == 0 and game.missed == 0 and game.miss_times == [] and game.end_reason is None
    assert all(n.state == "pending" and n.judgement is None for n in game.notes)
    game.enter_menu()
    assert game.state == "menu" and game.time == 0


def run_selftest():
    tests = [
        ("восемь треков и уникальные партии стрелок", _test_tracks),
        ("идеальное автопрохождение всех треков", _test_autoplay),
        ("пауза замораживает игру", _test_pause),
        ("серия промахов завершает игру", _test_miss_burst),
        ("окно промахов, попадание и забывание", _test_miss_window_and_hits),
        ("окна попаданий и дорожки", _test_timing_and_lanes),
        ("рестарт и выход в меню", _test_restart_and_selection),
    ]
    print("Самопроверка логики:")
    failed = 0
    for name, func in tests:
        try:
            func()
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL  {name}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {name}: {type(exc).__name__}: {exc}")
        else:
            print(f"  OK    {name}")
    print(f"Пройдено {len(tests) - failed} из {len(tests)}.")
    return failed == 0


def run_render_check(app):
    def press_key(key):
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))

    try:
        assert app.game.state == "menu" and app.selected == 0 and len(app.tracks) == 8
        app.draw()
        app.present()
        assert len(app.menu_row_rects) == MENU_VISIBLE_ROWS
        target_rect = app.menu_row_rects[2]
        app.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=target_rect.center, rel=(0, 0), buttons=(0, 0, 0)))
        assert app.selected == 2 and app.preview_index == 2, "наведение мыши не выбирает трек"
        assert app.audio.available and app.audio.mode == "preview", "наведение не запускает превью"
        assert app.audio.preview_track == app.tracks[2].index
        angle_before = app.record_angles[2]
        for _ in range(6):
            app.step(1.0 / 60.0)
        assert app.record_angles[2] > angle_before, "пластинка не вращается при превью"
        app.draw()
        app.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(5, 5), rel=(0, 0), buttons=(0, 0, 0)))
        assert app.preview_index is None and app.audio.mode is None, "уход мыши не останавливает превью"
        press_key(pygame.K_1)
        assert app.selected == 0 and app.game.bpm == app.tracks[0].bpm, "клавиша 1 не выбирает первый трек"
        assert app.preview_index == 0 and app.audio.mode == "preview", "выбор с клавиатуры не запускает превью"
        press_key(pygame.K_UP)
        assert app.selected == len(app.tracks) - 1, "переключение треков должно идти по кругу"
        assert app.menu_scroll == 0 and len(app.menu_row_rects) == 8, "все восемь треков должны быть видны сразу"
        press_key(pygame.K_DOWN)
        assert app.selected == 0 and app.menu_scroll == 0
        app.draw()

        press_key(pygame.K_SPACE)
        assert app.game.state == "play", "ПРОБЕЛ не запускает трек из меню"
        assert app.audio.available and app.audio.mode == "game", f"звук не инициализирован: {app.audio.error}"
        assert app.preview_index is None, "превью должно сменяться полной песней"

        first = app.game.notes[0]
        guard = 0
        while app.game.beat < first.beat and guard < 1500:
            app.step(1.0 / 120.0)
            guard += 1
        app.draw()
        press_key(LANE_KEYS[first.lane])
        app.step(1.0 / 120.0)
        assert app.game.perfect == 1 and app.game.score == 100, "нажатие стрелки не дало попадание"
        assert app.particles and app.rings, "эффект попадания не создан"
        particle_age = app.particles[0]["age"]
        app.draw()

        press_key(pygame.K_SPACE)
        assert app.game.paused, "ПРОБЕЛ не ставит паузу"
        paused_time, paused_score = app.game.time, app.game.score
        for _ in range(30):
            app.step(1.0 / 60.0)
        assert app.game.time == paused_time and app.game.score == paused_score, "время идёт на паузе"
        assert app.particles and app.particles[0]["age"] == particle_age, "эффекты должны замирать на паузе"
        press_key(LANE_KEYS[(first.lane + 1) % LANES])
        app.step(1.0 / 60.0)
        assert app.game.score == paused_score, "стрелка на паузе изменила счёт"
        app.draw()

        press_key(pygame.K_SPACE)
        assert not app.game.paused, "ПРОБЕЛ не снимает паузу"
        app.step(0.1)
        assert app.game.time > paused_time, "после паузы время не продолжило идти"

        guard = 0
        while app.game.state == "play" and guard < 3000:
            app.step(1.0 / 60.0)
            guard += 1
        assert app.game.state == "finished" and app.game.end_reason == "misses", "без нажатий игра не завершилась серией промахов"
        assert app.game.missed == MISS_LIMIT and app.game.recent_misses == MISS_LIMIT
        assert app.particles, "эффект промаха не создан"
        assert app.result_saved and app.track.index in app.records, "результат и ранг не сохранены"
        assert app.records[app.track.index]["score"] == app.game.score
        app.draw()

        press_key(pygame.K_SPACE)
        assert app.game.state == "play" and app.game.score == 0, "ПРОБЕЛ не перезапускает трек"
        assert not app.particles and not app.rings and app.damage_flash == 0, "эффекты не очищены при рестарте"
        app.step(1.0 / 60.0)
        app.draw()

        press_key(pygame.K_ESCAPE)
        assert app.game.state == "menu", "Esc не возвращает в меню"
        app.draw()
        assert len(app.menu_row_rects) == MENU_VISIBLE_ROWS
        press_key(pygame.K_ESCAPE)
        assert app.running is False, "Esc в меню не закрывает игру"
    except AssertionError as exc:
        print(f"FAIL render-check: {exc}", file=sys.stderr)
        return False
    print("render-check OK: 8 треков, пластинки и превью по наведению, рекорды, P+, пауза, финал и рестарт.")
    return True


def _create_display(fullscreen=True):
    if fullscreen:
        try:
            return pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN | pygame.SCALED)
        except pygame.error:
            try:
                sizes = pygame.display.get_desktop_sizes()
                dw, dh = sizes[0] if sizes else (WIDTH, HEIGHT)
                return pygame.display.set_mode((dw, dh), pygame.FULLSCREEN)
            except pygame.error:
                pass
    return pygame.display.set_mode((WIDTH, HEIGHT))


def run_game(render_check=False):
    if pygame is None:
        print("Для запуска нужен pygame. Установите его командой: pip install pygame", file=sys.stderr)
        return 2
    if render_check:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
    pygame.mixer.pre_init(SAMPLE_RATE, -16, 2, 512)
    pygame.init()
    _init_pygame_keys()
    try:
        screen = pygame.display.set_mode((WIDTH, HEIGHT)) if render_check else _create_display(True)
    except pygame.error as exc:
        print(f"Не удалось открыть окно игры: {exc}", file=sys.stderr)
        pygame.quit()
        return 1
    if render_check:
        check_records = Path(tempfile.gettempdir()) / "gigatool" / "rhythm-records-check.json"
        try:
            check_records.unlink()
        except OSError:
            pass
        app = RhythmApp(screen, use_audio_clock=False, persist_records=False, records_path=check_records)
        ok = run_render_check(app)
        app.audio.stop()
        try:
            check_records.unlink()
        except OSError:
            pass
        pygame.quit()
        return 0 if ok else 1
    pygame.display.set_caption("Ритм-стрелки")
    pygame.key.set_repeat(0)
    app = RhythmApp(screen, use_audio_clock=True, persist_records=True)
    clock = pygame.time.Clock()
    while app.running:
        dt = min(clock.tick(FPS) / 1000.0, 0.05)
        for event in pygame.event.get():
            app.handle_event(event)
        app.step(dt)
        app.draw()
        app.present()
    app.audio.stop()
    pygame.quit()
    return 0


def main():
    parser = argparse.ArgumentParser(description="Ритм-стрелки — восемь треков, пластинки, превью и полный экран.")
    parser.add_argument("--selftest", action="store_true", help="проверить логику и треки без окна и выйти")
    parser.add_argument("--render-check", action="store_true", help="проверить интерфейс, звук и ввод без окна и выйти")
    args = parser.parse_args()
    if args.selftest:
        return 0 if run_selftest() else 1
    return run_game(render_check=args.render_check)


if __name__ == "__main__":
    sys.exit(main())
