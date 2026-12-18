# -*- coding: utf-8 -*-
"""ShopKeeper — симулятор средневековой лавки на pygame.

Игрок расставляет мебель по невидимой сетке, закупает товар ящиками,
выкладывает его на столы, назначает цены и обслуживает покупателей за кассой.
Купив кучу ящиков за 500 з, игрок расширяет лавку: появляется вторая комната,
а камера отдаляется.

Управление:
    WASD — ходьба, мышь — взгляд героя
    E — взаимодействие, B — расстановка, R — поворот
    Z (зажать) — перенести мебель, Q — поставить ящик
    ЛКМ — поставить / нажать, Esc — меню / выход
"""

import json
import math
import os
import random
import sys

import pygame

# ─────────────────────────────────────────────────────────────────────────────
#  Экран и мир
# ─────────────────────────────────────────────────────────────────────────────
CANVAS_W, CANVAS_H = 1600, 900
WORLD_W, WORLD_H = 2400, 1250
FPS = 60

CELL = 54
GRID_W = GRID_H = 12
WALL = 20
ROOM_A = pygame.Rect(476, 260, CELL * GRID_W, CELL * GRID_H)
ROOM_B = pygame.Rect(1144, 260, CELL * GRID_W, CELL * GRID_H)

DOOR_L, DOOR_R = ROOM_A.left + 240, ROOM_A.left + 372
DOOR_Y = ROOM_A.bottom
DOOR_CX = (DOOR_L + DOOR_R) // 2
PASS_TOP, PASS_BOTTOM = 470, 590
EDGE = 22

ZOOM_START = 1.0
ZOOM_EXPANDED = 0.8
START_CAM = pygame.Vector2(800, 584)
END_CAM = pygame.Vector2(1134, 604)

OFFER_POS = pygame.Vector2(1450, 560)
OFFER_PRICE = 500

PLAYER_R = 18
PLAYER_SPEED = 235.0
CARRY_SPEED = 170.0
VISITOR_R = 15
TABLE_CAP = 12
CRATE_QTY = 12
PATIENCE = 22.0
DELIVERY_MIN, DELIVERY_MAX = 30.0, 55.0
TABLE_PRICE = 150
TABLE_UPGRADE = 120
QUEUE_STEP = 46
QUEUE_GAP = 34
DESK_DEPTH = 62

# ─────────────────────────────────────────────────────────────────────────────
#  Палитра
# ─────────────────────────────────────────────────────────────────────────────
BG = (30, 26, 24)
STONE = (108, 101, 94)
STONE_DARK = (70, 65, 60)
FLOOR_A = (152, 106, 66)
FLOOR_B = (140, 97, 61)
FLOOR_LINE = (108, 72, 44)
WOOD = (120, 78, 48)
WOOD_TOP = (166, 118, 76)
WOOD_EDGE = (84, 54, 33)
PARCHMENT = (238, 227, 204)
INK = (58, 44, 34)
INK_SOFT = (112, 92, 74)
GOLD = (216, 174, 76)
GOLD_DARK = (158, 120, 44)
GREEN = (94, 154, 100)
AMBER = (198, 158, 60)
RED = (188, 80, 68)
OUTLINE = (52, 40, 32)
PLAYER_COLOR = (232, 214, 178)

VISITOR_COLORS = [
    (198, 92, 92),
    (92, 138, 198),
    (150, 112, 190),
    (96, 164, 124),
    (214, 148, 84),
    (124, 164, 200),
    (196, 120, 168),
]

PRODUCTS = {
    "bread": {"name": "Хлеб", "cost": 60, "price": 10, "popularity": 1.00,
              "demand": "средний", "why": "базовая еда"},
    "cheese": {"name": "Сыр", "cost": 100, "price": 18, "popularity": 0.62,
               "demand": "низкий", "why": "деликатес"},
    "wine": {"name": "Вино", "cost": 160, "price": 28, "popularity": 1.28,
             "demand": "высокий", "why": "пьют все"},
    "milk": {"name": "Молоко", "cost": 40, "price": 7, "popularity": 0.95,
             "demand": "высокий", "why": "берут каждый день"},
    "grain": {"name": "Зерно", "cost": 30, "price": 5, "popularity": 0.72,
              "demand": "низкий", "why": "крупа и корм"},
}
PRODUCT_KEYS = ["bread", "cheese", "wine", "milk", "grain"]

FURNITURE_SIZES = {"desk": (4, 2), "table": (3, 2)}
FRONT = [(0, 1), (-1, 0), (0, -1), (1, 0)]

PORCH_SLOTS = [(724, 984), (788, 984), (852, 984), (756, 1034), (820, 1034)]
SPAWN = pygame.Vector2(DOOR_CX, 1180)

WELL_RECT = pygame.Rect(180, 470, 92, 92)
CART_RECT = pygame.Rect(1900, 740, 160, 116)
WORLD_BORDERS = [
    pygame.Rect(0, 0, WORLD_W, EDGE),
    pygame.Rect(0, WORLD_H - EDGE, WORLD_W, EDGE),
    pygame.Rect(0, 0, EDGE, WORLD_H),
    pygame.Rect(WORLD_W - EDGE, 0, EDGE, WORLD_H),
    WELL_RECT,
    CART_RECT,
]

# ─────────────────────────────────────────────────────────────────────────────
#  Вспомогательные функции
# ─────────────────────────────────────────────────────────────────────────────
SAVE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "shopkeeper-save.json")


def has_save():
    try:
        return os.path.getsize(SAVE_PATH) > 2
    except OSError:
        return False


_FONT_CACHE = {}
_FONT_NAMES = ["segoe ui", "tahoma", "verdana", "arial", "dejavusans"]


def get_font(size, bold=False):
    key = (max(9, int(size)), bold)
    if key not in _FONT_CACHE:
        path = None
        for name in _FONT_NAMES:
            path = pygame.font.match_font(name, bold=bold)
            if path:
                break
        if path:
            font = pygame.font.Font(path, key[0])
        else:
            font = pygame.font.SysFont(None, key[0], bold=bold)
        _FONT_CACHE[key] = font
    return _FONT_CACHE[key]


def draw_text(surface, text, font, color, pos, anchor="topleft", alpha=255):
    img = font.render(text, True, color)
    if alpha < 255:
        img.set_alpha(max(0, int(alpha)))
    rect = img.get_rect(**{anchor: pos})
    surface.blit(img, rect)
    return rect


def dist_to_rect(pos, rect):
    dx = max(rect.left - pos[0], 0, pos[0] - rect.right)
    dy = max(rect.top - pos[1], 0, pos[1] - rect.bottom)
    return math.hypot(dx, dy)


def circle_rect_push(cx, cy, radius, rect):
    nx = min(max(cx, rect.left), rect.right)
    ny = min(max(cy, rect.top), rect.bottom)
    dx, dy = cx - nx, cy - ny
    d2 = dx * dx + dy * dy
    if d2 >= radius * radius:
        return None
    if d2 > 0.0001:
        d = math.sqrt(d2)
        return (dx / d * (radius - d), dy / d * (radius - d))
    left = cx - rect.left
    right = rect.right - cx
    top = cy - rect.top
    bottom = rect.bottom - cy
    m = min(left, right, top, bottom)
    if m == left:
        return (-(left + radius), 0.0)
    if m == right:
        return (right + radius, 0.0)
    if m == top:
        return (0.0, -(top + radius))
    return (0.0, bottom + radius)


def demand_label(price, base):
    ratio = price / float(base)
    if ratio <= 0.90:
        return "высокий", GREEN
    if ratio <= 1.15:
        return "средний", AMBER
    return "низкий", RED


def make_wants(wholesale=False):
    keys = list(PRODUCT_KEYS)
    weights = [PRODUCTS[k]["popularity"] for k in keys]
    count = random.choice([2, 3, 4]) if wholesale else random.choices([1, 2], [0.5, 0.5])[0]
    chosen = []
    for _ in range(count):
        if not keys:
            break
        key = random.choices(keys, weights)[0]
        i = keys.index(key)
        keys.pop(i)
        weights.pop(i)
        chosen.append(key)
    return chosen


def furniture_size(kind, rot):
    w, h = FURNITURE_SIZES[kind]
    if rot % 2:
        w, h = h, w
    return w, h


def cell_rect(kind, cx, cy, rot):
    w, h = furniture_size(kind, rot)
    return pygame.Rect(ROOM_A.left + cx * CELL, ROOM_A.top + cy * CELL, w * CELL, h * CELL)


def behind_zone(rect, rot):
    fx, fy = FRONT[rot % 4]
    if fy:
        if fy > 0:
            return pygame.Rect(rect.left, rect.top - DESK_DEPTH, rect.width, DESK_DEPTH)
        return pygame.Rect(rect.left, rect.bottom, rect.width, DESK_DEPTH)
    if fx < 0:
        return pygame.Rect(rect.left - DESK_DEPTH, rect.top, DESK_DEPTH, rect.height)
    return pygame.Rect(rect.right, rect.top, DESK_DEPTH, rect.height)


def furniture_front_point(rect, rot, offset):
    fx, fy = FRONT[rot % 4]
    half = rect.height / 2 if fy else rect.width / 2
    return pygame.Vector2(rect.centerx + fx * (half + offset),
                          rect.centery + fy * (half + offset))


def can_place(kind, cx, cy, rot, others, ignore=None):
    w, h = furniture_size(kind, rot)
    if cx < 0 or cy < 0 or cx + w > GRID_W or cy + h > GRID_H:
        return False
    rect = cell_rect(kind, cx, cy, rot)
    for other in others:
        if other is ignore:
            continue
        if rect.colliderect(other.rect()):
            return False
    if kind == "desk" and not ROOM_A.contains(behind_zone(rect, rot)):
        return False
    return True


# ─────────────────────────────────────────────────────────────────────────────
#  Иконки
# ─────────────────────────────────────────────────────────────────────────────


def draw_product_icon(surface, key, cx, cy, scale=1.0, shadow=False):
    s = scale
    if shadow:
        pygame.draw.ellipse(surface, (58, 42, 30),
                            (int(cx - 15 * s), int(cy + 7 * s),
                             max(2, int(30 * s)), max(1, int(7 * s))))
    if key == "bread":
        rect = pygame.Rect(0, 0, int(32 * s), int(20 * s))
        rect.center = (int(cx), int(cy))
        pygame.draw.ellipse(surface, (206, 156, 92), rect)
        pygame.draw.ellipse(surface, (146, 98, 48), rect, max(2, int(2 * s)))
        top = pygame.Rect(rect.left + int(7 * s), rect.top + int(3 * s),
                          rect.width - int(14 * s), max(2, int(7 * s)))
        pygame.draw.ellipse(surface, (228, 182, 118), top)
        for i in (-1, 0, 1):
            x0 = rect.centerx + i * int(7 * s)
            pygame.draw.line(surface, (160, 108, 54),
                             (x0 + int(2 * s), rect.top + int(5 * s)),
                             (x0 - int(2 * s), rect.bottom - int(5 * s)),
                             max(1, int(2 * s)))
    elif key == "cheese":
        pts = [(int(cx - 15 * s), int(cy + 10 * s)),
               (int(cx + 15 * s), int(cy + 10 * s)),
               (int(cx + 15 * s), int(cy - 2 * s)),
               (int(cx - 3 * s), int(cy - 12 * s))]
        pygame.draw.polygon(surface, (244, 206, 106), pts)
        pygame.draw.polygon(surface, (176, 138, 50), pts, max(2, int(2 * s)))
        pygame.draw.line(surface, (214, 172, 78),
                         (int(cx - 15 * s), int(cy + 9 * s)),
                         (int(cx - 3 * s), int(cy - 10 * s)), max(1, int(3 * s)))
        for dx, dy, r in ((-4, 3, 3), (4, 1, 3), (8, 6, 2)):
            pygame.draw.circle(surface, (206, 164, 66),
                               (int(cx + dx * s), int(cy + dy * s)),
                               max(1, int(r * s)))
    elif key == "wine":
        body = pygame.Rect(0, 0, int(16 * s), int(23 * s))
        body.center = (int(cx), int(cy + 2 * s))
        pygame.draw.rect(surface, (128, 44, 64), body,
                         border_radius=max(2, int(4 * s)))
        pygame.draw.rect(surface, (74, 24, 40), body, max(2, int(2 * s)),
                         border_radius=max(2, int(4 * s)))
        neck = pygame.Rect(0, 0, int(7 * s), int(9 * s))
        neck.midbottom = (body.centerx, body.top + int(4 * s))
        pygame.draw.rect(surface, (108, 38, 56), neck)
        pygame.draw.rect(surface, (74, 24, 40), neck, max(1, int(2 * s)))
        pygame.draw.rect(surface, (208, 180, 128),
                         (body.centerx - int(5 * s), body.top + int(2 * s),
                          max(2, int(10 * s)), max(1, int(3 * s))))
        label = pygame.Rect(0, 0, int(10 * s), int(8 * s))
        label.center = (body.centerx, body.centery + int(3 * s))
        pygame.draw.rect(surface, (236, 224, 198), label, border_radius=2)
        pygame.draw.rect(surface, (150, 120, 80), label, 1, border_radius=2)
    elif key == "milk":
        body = pygame.Rect(0, 0, int(18 * s), int(20 * s))
        body.center = (int(cx), int(cy + 3 * s))
        pygame.draw.rect(surface, (232, 226, 212), body,
                         border_radius=max(2, int(5 * s)))
        pygame.draw.rect(surface, (138, 128, 112), body, max(2, int(2 * s)),
                         border_radius=max(2, int(5 * s)))
        pygame.draw.rect(surface, (252, 250, 244),
                         (body.left + int(2 * s), body.centery,
                          body.width - int(4 * s), max(2, int(5 * s))))
        neck = pygame.Rect(0, 0, int(9 * s), int(7 * s))
        neck.midbottom = (body.centerx, body.top + int(4 * s))
        pygame.draw.rect(surface, (214, 206, 190), neck)
        pygame.draw.rect(surface, (138, 128, 112), neck, 1)
        pygame.draw.rect(surface, (120, 96, 72),
                         (body.centerx - int(5 * s), body.top - int(7 * s),
                          max(2, int(10 * s)), max(2, int(4 * s))), border_radius=2)
        pygame.draw.arc(surface, (138, 128, 112),
                        (body.right - int(3 * s), body.centery - int(6 * s),
                         int(9 * s), int(12 * s)), -1.4, 1.4, max(1, int(2 * s)))
    else:
        body = pygame.Rect(0, 0, int(20 * s), int(18 * s))
        body.center = (int(cx), int(cy + 3 * s))
        pygame.draw.rect(surface, (200, 168, 104), body,
                         border_radius=max(2, int(6 * s)))
        pygame.draw.rect(surface, (146, 114, 60), body, max(2, int(2 * s)),
                         border_radius=max(2, int(6 * s)))
        neck = [(cx - 5 * s, cy - 4 * s), (cx + 5 * s, cy - 4 * s),
                (cx + 7 * s, cy - 11 * s), (cx - 7 * s, cy - 11 * s)]
        pygame.draw.polygon(surface, (216, 184, 122), neck)
        pygame.draw.polygon(surface, (146, 114, 60), neck, max(1, int(2 * s)))
        pygame.draw.line(surface, (146, 114, 60), (cx - 6 * s, cy - 5 * s),
                         (cx + 6 * s, cy - 5 * s), max(1, int(2 * s)))
        for dx, dy in ((-4, 3), (1, 2), (5, 5), (0, 7)):
            pygame.draw.circle(surface, (236, 210, 152),
                               (int(cx + dx * s), int(cy + dy * s)),
                               max(1, int(1.6 * s)))
        pygame.draw.line(surface, (166, 132, 74),
                         (body.left + int(4 * s), body.centery),
                         (body.right - int(4 * s), body.centery), 1)


def draw_coin(surface, cx, cy, r=10):
    pygame.draw.circle(surface, GOLD_DARK, (int(cx), int(cy)), r)
    pygame.draw.circle(surface, GOLD, (int(cx), int(cy)), r - 1)
    pygame.draw.circle(surface, (246, 220, 140),
                       (int(cx - r * 0.3), int(cy - r * 0.3)), max(1, r // 4))


def draw_crate_obj(surface, cx, cy, product, qty, scale=1.0):
    w, h = int(58 * scale), int(52 * scale)
    rect = pygame.Rect(0, 0, w, h)
    rect.center = (int(cx), int(cy))
    pygame.draw.ellipse(surface, (46, 34, 26),
                        (rect.left - 2, rect.bottom - 12, w + 4, 18))
    pygame.draw.rect(surface, (148, 102, 62), rect, border_radius=5)
    pygame.draw.rect(surface, (86, 56, 34), rect, 3, border_radius=5)
    pygame.draw.line(surface, (114, 76, 48), (rect.left + 4, rect.centery),
                     (rect.right - 4, rect.centery), 2)
    pygame.draw.line(surface, (114, 76, 48), (rect.left + 6, rect.top + 6),
                     (rect.left + 6, rect.bottom - 6), 2)
    pygame.draw.line(surface, (114, 76, 48), (rect.right - 6, rect.top + 6),
                     (rect.right - 6, rect.bottom - 6), 2)
    draw_product_icon(surface, product, rect.centerx, rect.centery - 2, 0.6 * scale)
    draw_text(surface, "x%d" % qty, get_font(max(11, int(14 * scale)), True),
              (246, 232, 206), (rect.centerx, rect.bottom - 11), "center")


def draw_plain_crate(surface, cx, cy, scale=1.0):
    w, h = int(56 * scale), int(50 * scale)
    rect = pygame.Rect(0, 0, w, h)
    rect.center = (int(cx), int(cy))
    pygame.draw.ellipse(surface, (46, 34, 26), (rect.left - 2, rect.bottom - 12, w + 4, 18))
    pygame.draw.rect(surface, (150, 104, 64), rect, border_radius=5)
    pygame.draw.rect(surface, (86, 56, 34), rect, 3, border_radius=5)
    for i in (1, 2, 3):
        yy = rect.top + i * rect.height // 4
        pygame.draw.line(surface, (112, 74, 48), (rect.left + 4, yy),
                         (rect.right - 4, yy), 2)
    pygame.draw.rect(surface, (132, 90, 56),
                     (rect.left + 7, rect.top + 7, rect.width - 14, rect.height - 14), 2)
    pygame.draw.line(surface, (120, 82, 50), (rect.left + 8, rect.top + 8),
                     (rect.right - 8, rect.bottom - 8), 2)


def draw_character(surface, shadow, pos, color, facing, radius, walk_phase):
    x, y = pos
    pygame.draw.ellipse(surface, (38, 28, 22),
                        (int(x - radius * 0.95), int(y + radius * 0.68),
                         max(2, int(radius * 1.9)), max(2, int(radius * 0.62))))
    ang = math.atan2(facing[1], facing[0])
    pygame.draw.circle(surface, color, (int(x), int(y)), int(radius))
    pygame.draw.circle(surface, OUTLINE, (int(x), int(y)), int(radius), 3)
    fist_r = max(5, int(radius * 0.40))
    for side in (-1, 1):
        a = ang + side * 0.95
        d = radius + 3
        fx = x + math.cos(a) * d
        fy = y + math.sin(a) * d + math.sin(walk_phase + (0.0 if side < 0 else 1.7)) * 1.8
        fist_color = tuple(min(255, c + 16) for c in color)
        pygame.draw.circle(surface, fist_color, (int(fx), int(fy)), fist_r)
        pygame.draw.circle(surface, OUTLINE, (int(fx), int(fy)), fist_r, 2)


def draw_star(surface, cx, cy, size, fill):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = size if i % 2 == 0 else size * 0.45
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    pygame.draw.polygon(surface, (86, 70, 54), pts)
    if fill <= 0:
        return
    if fill >= 1:
        pygame.draw.polygon(surface, GOLD, pts)
        return
    clip = pygame.Surface((int(size * 2 + 4), int(size * 2 + 4)), pygame.SRCALPHA)
    shifted = [(x - cx + size + 2, y - cy + size + 2) for x, y in pts]
    pygame.draw.polygon(clip, GOLD, shifted)
    w = int((size * 2 + 4) * fill)
    mask = pygame.Surface(clip.get_size(), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, clip.get_height()))
    clip.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surface.blit(clip, (cx - size - 2, cy - size - 2))


# ─────────────────────────────────────────────────────────────────────────────
#  Мир: двор, комнаты, декор
# ─────────────────────────────────────────────────────────────────────────────


def draw_bricks(surf, rect, horizontal):
    step = 38
    if horizontal:
        for i in range(rect.width // step + 2):
            x = rect.left + i * step
            if x >= rect.right:
                break
            pygame.draw.line(surf, STONE_DARK, (x, rect.top), (x, rect.bottom), 2)
            off = 0 if i % 2 == 0 else step // 2
            pygame.draw.line(surf, STONE_DARK, (rect.left, rect.top + off),
                             (rect.right, rect.top + off), 1)
    else:
        for i in range(rect.height // step + 2):
            y = rect.top + i * step
            if y >= rect.bottom:
                break
            pygame.draw.line(surf, STONE_DARK, (rect.left, y), (rect.right, y), 2)
            off = 0 if i % 2 == 0 else step // 2
            if rect.left + off < rect.right:
                pygame.draw.line(surf, STONE_DARK, (rect.left + off, rect.top),
                                 (rect.left + off, rect.bottom), 1)


def shop_walls(expanded):
    walls = [
        pygame.Rect(ROOM_A.left - WALL, ROOM_A.top - WALL, ROOM_A.w + 2 * WALL, WALL),
        pygame.Rect(ROOM_A.left - WALL, ROOM_A.top, WALL, ROOM_A.h),
        pygame.Rect(ROOM_A.left - WALL, DOOR_Y, DOOR_L - (ROOM_A.left - WALL), WALL),
        pygame.Rect(DOOR_R, DOOR_Y, ROOM_A.right + WALL - DOOR_R, WALL),
    ]
    if not expanded:
        walls.append(pygame.Rect(ROOM_A.right, ROOM_A.top, WALL, ROOM_A.h))
        return walls
    walls.append(pygame.Rect(ROOM_A.right, ROOM_A.top, WALL, PASS_TOP - ROOM_A.top))
    walls.append(pygame.Rect(ROOM_A.right, PASS_BOTTOM, WALL,
                             ROOM_A.bottom - PASS_BOTTOM))
    walls.append(pygame.Rect(ROOM_B.left, ROOM_B.top - WALL, ROOM_B.w + WALL, WALL))
    walls.append(pygame.Rect(ROOM_B.right, ROOM_B.top, WALL, ROOM_B.h))
    walls.append(pygame.Rect(ROOM_B.left, DOOR_Y, ROOM_B.w + WALL, WALL))
    return walls


def draw_room_floor(surf, room):
    plank_h = 54
    rnd = random.Random(7 + room.left)
    for row in range(room.height // plank_h):
        color = FLOOR_A if row % 2 == 0 else FLOOR_B
        y = room.top + row * plank_h
        pygame.draw.rect(surf, color, (room.left, y, room.width, plank_h))
        pygame.draw.line(surf, FLOOR_LINE, (room.left, y + plank_h - 1),
                         (room.right, y + plank_h - 1), 2)
        for i in range(1, 3):
            sx = room.left + int(room.width * i / 3) + rnd.randint(-30, 30)
            pygame.draw.line(surf, FLOOR_LINE, (sx, y + 2), (sx, y + plank_h - 3), 1)
        for _ in range(4):
            bx = rnd.randint(room.left + 6, room.right - 46)
            by = rnd.randint(y + 4, y + plank_h - 6)
            pygame.draw.line(surf, (168, 122, 80), (bx, by),
                             (bx + rnd.randint(12, 34), by), 1)


def draw_room_shadow(surf, room):
    shadow = pygame.Surface((room.w + WALL * 2 + 60, room.h + WALL * 2 + 60),
                            pygame.SRCALPHA)
    pygame.draw.rect(shadow, (0, 0, 0, 105), shadow.get_rect(), border_radius=24)
    surf.blit(shadow, (room.left - WALL - 30 + 10, room.top - WALL - 30 + 16))


def draw_shop(surf, expanded):
    for room in ([ROOM_A, ROOM_B] if expanded else [ROOM_A]):
        draw_room_shadow(surf, room)
    for room in ([ROOM_A, ROOM_B] if expanded else [ROOM_A]):
        draw_room_floor(surf, room)

    # ковёр в первой комнате
    rug = pygame.Rect(ROOM_A.left + 236, ROOM_A.top + 426, 300, 150)
    pygame.draw.rect(surf, (104, 70, 54), rug, border_radius=10)
    pygame.draw.rect(surf, (74, 48, 38), rug, 3, border_radius=10)
    pygame.draw.rect(surf, (122, 84, 62), rug.inflate(-22, -22), border_radius=8)
    pygame.draw.rect(surf, (104, 70, 54), rug.inflate(-46, -46), border_radius=6)

    walls = shop_walls(expanded)
    for rect in walls:
        pygame.draw.rect(surf, STONE, rect)
    for rect in walls:
        draw_bricks(surf, rect, rect.width > rect.height)
    pygame.draw.line(surf, (142, 133, 122), (ROOM_A.left, ROOM_A.top + 1),
                     (ROOM_A.right, ROOM_A.top + 1), 2)
    pygame.draw.line(surf, (128, 119, 109), (ROOM_A.left + 1, ROOM_A.top),
                     (ROOM_A.left + 1, ROOM_A.top + ROOM_A.h), 1)
    pygame.draw.rect(surf, (56, 50, 45), ROOM_A.inflate(WALL * 2, WALL * 2), 2)
    if expanded:
        pygame.draw.rect(surf, (56, 50, 45), ROOM_B.inflate(WALL * 2, WALL * 2), 2)
        pygame.draw.line(surf, (142, 133, 122), (ROOM_B.left, ROOM_B.top + 1),
                         (ROOM_B.right, ROOM_B.top + 1), 2)

    # дверной проём на улицу
    pygame.draw.rect(surf, (20, 17, 15), (DOOR_L, DOOR_Y, DOOR_R - DOOR_L, WALL))
    pygame.draw.rect(surf, (120, 100, 74), (DOOR_L, DOOR_Y + WALL - 12,
                                            DOOR_R - DOOR_L, 12))
    pygame.draw.line(surf, (150, 128, 96), (DOOR_L, DOOR_Y + 2), (DOOR_R, DOOR_Y + 2), 2)
    pygame.draw.rect(surf, (156, 130, 98), (DOOR_L - 10, DOOR_Y - 8, 12, WALL + 8))
    pygame.draw.rect(surf, (156, 130, 98), (DOOR_R - 2, DOOR_Y - 8, 12, WALL + 8))
    pygame.draw.rect(surf, (104, 82, 58), (DOOR_L - 10, DOOR_Y - 8, 12, WALL + 8), 2)
    pygame.draw.rect(surf, (104, 82, 58), (DOOR_R - 2, DOOR_Y - 8, 12, WALL + 8), 2)

    mat = pygame.Rect(DOOR_L + 16, DOOR_Y - 54, DOOR_R - DOOR_L - 32, 30)
    pygame.draw.rect(surf, (150, 112, 76), mat, border_radius=4)
    pygame.draw.rect(surf, (120, 88, 58), mat, 1, border_radius=4)
    pygame.draw.line(surf, (132, 96, 64), (mat.left + 10, mat.centery),
                     (mat.right - 10, mat.centery), 1)

    # проход между комнатами
    if expanded:
        gap = pygame.Rect(ROOM_A.right, PASS_TOP, WALL, PASS_BOTTOM - PASS_TOP)
        pygame.draw.rect(surf, (58, 48, 40), gap)
        pygame.draw.rect(surf, (120, 100, 74), (gap.left, gap.top + gap.height - 8,
                                                gap.width, 8))
        pygame.draw.rect(surf, (156, 130, 98), (gap.left - 4, gap.top - 8,
                                                gap.width + 8, 10))
        pygame.draw.rect(surf, (156, 130, 98), (gap.left - 4, gap.bottom - 2,
                                                gap.width + 8, 10))

    # тень у стен
    for room in ([ROOM_A, ROOM_B] if expanded else [ROOM_A]):
        shade = pygame.Surface((room.w, room.h), pygame.SRCALPHA)
        for i in range(10):
            a = int(44 * (1 - i / 10.0))
            pygame.draw.rect(shade, (0, 0, 0, a),
                             (i, i, room.w - 2 * i, room.h - 2 * i), 1)
        surf.blit(shade, room.topleft)


def draw_ground(surf, expanded):
    surf.fill((34, 31, 29))
    rnd = random.Random(11)
    cw, ch = 50, 24
    skip = [ROOM_A.inflate(WALL * 2 + 20, WALL * 2 + 20)]
    if expanded:
        skip.append(ROOM_B.inflate(WALL * 2 + 20, WALL * 2 + 20))
    for row in range(WORLD_H // ch + 2):
        for col in range(WORLD_W // cw + 2):
            x = col * cw - cw // 2 + (cw // 2 if row % 2 else 0)
            y = row * ch
            r = pygame.Rect(x + 3, y + 3, cw - 6, ch - 6)
            if any(r.colliderect(s) for s in skip):
                continue
            v = rnd.randint(-9, 9)
            pygame.draw.rect(surf, (66 + v, 62 + v, 58 + v), r, border_radius=5)
    vignette = pygame.Surface((WORLD_W, WORLD_H), pygame.SRCALPHA)
    for i in range(140):
        a = int(4.0 * (140 - i) / 140 * 4)
        pygame.draw.rect(vignette, (0, 0, 0, a), (i, i, WORLD_W - 2 * i,
                                                  WORLD_H - 2 * i), 1)
    surf.blit(vignette, (0, 0))


def draw_barrel(surf, x, y, r=26):
    pygame.draw.ellipse(surf, (52, 38, 28), (x - r, y + r - 10, r * 2, 20))
    body = pygame.Rect(x - r, y - r, r * 2, r * 2)
    pygame.draw.rect(surf, (128, 86, 52), body, border_radius=int(r * 0.55))
    pygame.draw.rect(surf, (94, 60, 36), body, 3, border_radius=int(r * 0.55))
    pygame.draw.line(surf, (94, 60, 36), (body.left + 5, y - r + 8),
                     (body.right - 5, y - r + 8), 3)
    pygame.draw.line(surf, (94, 60, 36), (body.left + 5, y + r - 8),
                     (body.right - 5, y + r - 8), 3)
    pygame.draw.ellipse(surf, (86, 58, 38), (x - r + 3, y - r - 6, r * 2 - 6, 18))
    pygame.draw.ellipse(surf, (148, 104, 66), (x - r + 3, y - r - 6, r * 2 - 6, 18), 2)


def draw_well(surf, rect):
    c = rect.center
    pygame.draw.ellipse(surf, (54, 50, 46), (rect.left - 6, rect.top + rect.height - 26,
                                             rect.width + 12, 36))
    pygame.draw.circle(surf, (122, 116, 108), c, rect.width // 2)
    pygame.draw.circle(surf, (88, 82, 76), c, rect.width // 2, 4)
    pygame.draw.circle(surf, (34, 30, 28), c, rect.width // 2 - 16)
    pygame.draw.circle(surf, (150, 144, 134), c, rect.width // 2 - 12, 3)
    # стойка с ведром
    pygame.draw.rect(surf, (110, 74, 46), (c[0] - 4, c[1] - 42, 8, 30))
    pygame.draw.line(surf, (110, 74, 46), (c[0] - 34, c[1] - 40), (c[0] + 34, c[1] - 40), 5)
    pygame.draw.line(surf, (150, 124, 90), (c[0], c[1] - 40), (c[0], c[1] - 20), 2)
    pygame.draw.rect(surf, (96, 76, 52), (c[0] - 7, c[1] - 20, 14, 12), border_radius=3)


def draw_cart(surf, rect):
    pygame.draw.ellipse(surf, (40, 30, 24), (rect.left - 12, rect.bottom - 24,
                                             rect.width + 24, 36))
    # оглобли
    pygame.draw.line(surf, (112, 76, 48), (rect.centerx - 26, rect.top + 6),
                     (rect.centerx - 42, rect.top - 54), 7)
    pygame.draw.line(surf, (112, 76, 48), (rect.centerx + 26, rect.top + 6),
                     (rect.centerx + 42, rect.top - 54), 7)
    pygame.draw.line(surf, (150, 108, 70), (rect.centerx - 40, rect.top - 52),
                     (rect.centerx + 40, rect.top - 52), 7)
    # четыре колеса
    for wy in (rect.top + 24, rect.bottom - 20):
        for wx in (rect.left - 1, rect.right + 1):
            pygame.draw.ellipse(surf, (48, 34, 24), (wx - 16, wy - 11, 32, 22))
            pygame.draw.ellipse(surf, (104, 76, 52), (wx - 16, wy - 11, 32, 22), 4)
            pygame.draw.ellipse(surf, (62, 44, 30), (wx - 5, wy - 5, 10, 10))
            for a in range(0, 360, 60):
                rad = math.radians(a)
                pygame.draw.line(surf, (78, 56, 38), (wx, wy),
                                 (wx + math.cos(rad) * 13, wy + math.sin(rad) * 9), 2)
    # кузов
    body = pygame.Rect(rect.left + 14, rect.top + 4, rect.width - 28, rect.height - 8)
    pygame.draw.rect(surf, (140, 96, 58), body, border_radius=7)
    pygame.draw.rect(surf, (90, 58, 36), body, 3, border_radius=7)
    pygame.draw.rect(surf, (114, 78, 48), body.inflate(-14, -14), border_radius=4)
    for i in range(1, 4):
        yy = body.top + i * body.height // 4
        pygame.draw.line(surf, (108, 73, 45), (body.left + 5, yy),
                         (body.right - 5, yy), 2)
    # груз: бочка и мешки
    draw_barrel(surf, body.centerx - 24, body.centery, 16)
    for dx, dy in ((18, -10), (30, 10)):
        pygame.draw.ellipse(surf, (196, 170, 112),
                            (body.centerx + dx - 12, body.centery + dy - 9, 24, 18))
        pygame.draw.ellipse(surf, (160, 134, 82),
                            (body.centerx + dx - 12, body.centery + dy - 9, 24, 18), 2)


def draw_hay(surf, x, y, r=30):
    pygame.draw.ellipse(surf, (46, 36, 22), (x - r, y + r - 10, r * 2, 18))
    pygame.draw.circle(surf, (196, 160, 78), (x, y), r)
    pygame.draw.circle(surf, (170, 136, 62), (x, y), r, 3)
    for i in range(5):
        a = math.radians(i * 36)
        pygame.draw.line(surf, (170, 136, 62),
                         (x + math.cos(a) * 6, y + math.sin(a) * 6),
                         (x + math.cos(a) * (r - 4), y + math.sin(a) * (r - 4)), 2)


def draw_porch(surf):
    porch = pygame.Rect(DOOR_L - 46, DOOR_Y + 6, DOOR_R - DOOR_L + 92, 52)
    pygame.draw.ellipse(surf, (40, 30, 24), (porch.left + 4, porch.bottom - 14,
                                             porch.width, 28))
    pygame.draw.rect(surf, (128, 122, 112), porch, border_radius=8)
    pygame.draw.rect(surf, (86, 80, 74), porch, 3, border_radius=8)
    pygame.draw.rect(surf, (110, 104, 94), porch.inflate(-18, -14), border_radius=5)


def build_background(expanded):
    surf = pygame.Surface((WORLD_W, WORLD_H))
    surf.fill(BG)
    draw_ground(surf, expanded)
    draw_shop(surf, expanded)
    draw_porch(surf)
    draw_well(surf, WELL_RECT)
    draw_cart(surf, CART_RECT)
    draw_barrel(surf, 330, 930, 26)
    draw_barrel(surf, 286, 986, 22)
    draw_barrel(surf, 1880, 360, 24)
    draw_barrel(surf, 1928, 320, 20)
    draw_hay(surf, 2010, 560, 34)
    draw_hay(surf, 2060, 620, 26)
    return surf


# ─────────────────────────────────────────────────────────────────────────────
#  Всплывающий текст
# ─────────────────────────────────────────────────────────────────────────────


class FloatText:
    def __init__(self, pos, text, color, size=18, life=1.4, rise=42):
        self.x, self.y = float(pos[0]), float(pos[1])
        self.text = text
        self.color = color
        self.size = size
        self.life = life
        self.max_life = life
        self.rise = rise

    def update(self, dt):
        self.y -= self.rise * dt
        self.life -= dt
        return self.life > 0

    def draw(self, surface, pos, size=None):
        alpha = 255 * min(1.0, self.life / self.max_life * 1.8)
        draw_text(surface, self.text, get_font(size or self.size, True), self.color,
                  (int(pos[0]), int(pos[1])), "center", alpha)


# ─────────────────────────────────────────────────────────────────────────────
#  Ящик с товаром
# ─────────────────────────────────────────────────────────────────────────────


class Crate:
    def __init__(self, product, pos, qty=CRATE_QTY):
        self.product = product
        self.qty = qty
        self.pos = pygame.Vector2(pos)
        self.t = 0.0

    def update(self, dt):
        self.t += dt


# ─────────────────────────────────────────────────────────────────────────────
#  Мебель
# ─────────────────────────────────────────────────────────────────────────────


class Furniture:
    def __init__(self, kind, cx, cy, rot=0):
        self.kind = kind
        self.cx = cx
        self.cy = cy
        self.rot = rot % 4
        self.product = None
        self.stock = 0
        self.price = 0
        self.level = 1
        self.t = 0.0

    def rect(self):
        return cell_rect(self.kind, self.cx, self.cy, self.rot)

    def front(self):
        return FRONT[self.rot]

    def update(self, dt):
        self.t = min(1.0, self.t + dt * 3.2)

    def spot(self):
        return furniture_front_point(self.rect(), self.rot, 30)

    def queue_slot(self, index):
        return furniture_front_point(self.rect(), self.rot,
                                     QUEUE_GAP + index * QUEUE_STEP)

    def zone(self):
        return behind_zone(self.rect(), self.rot)

    def capacity(self):
        return TABLE_CAP * self.level

    def free_space(self):
        return self.capacity() - self.stock


# ─────────────────────────────────────────────────────────────────────────────
#  Посетитель
# ─────────────────────────────────────────────────────────────────────────────


class Visitor:
    def __init__(self, wants, color, game, wholesale=False):
        self.game = game
        self.wholesale = wholesale
        self.radius = 17 if wholesale else VISITOR_R
        self.pos = pygame.Vector2(SPAWN)
        self.facing = pygame.Vector2(0, -1)
        self.speed = random.uniform(118, 146) * (0.86 if wholesale else 1.0)
        self.color = color
        self.wants = wants
        self.max_price = {
            k: max(2, int(round(PRODUCTS[k]["price"]
                                * random.uniform(0.85, 1.20)
                                * (1 + game.rating * 0.05))))
            for k in PRODUCT_KEYS
        }
        self.budget = random.randint(260, 520) if wholesale else random.randint(45, 130)
        self.patience_limit = PATIENCE + 8 if wholesale else PATIENCE
        self.basket = []
        self.state = "walk"
        self.path = []
        self.after = None
        self.target_table = None
        self.want_index = 0
        self.timer = 0.0
        self.patience = 0.0
        self.queue_index = None
        self.walk_phase = random.random() * 6.0
        self.inside = False
        self.dead = False
        if self.wants:
            self._advance()
        else:
            self.leave()

    def _route_to(self, target):
        pts = []
        if not self.inside:
            pts.append(pygame.Vector2(DOOR_CX, 1000))
            pts.append(pygame.Vector2(DOOR_CX, 880))
            self.inside = True
        target_in_b = target[0] > ROOM_A.right
        here_in_b = self.pos.x > ROOM_A.right
        if target_in_b != here_in_b:
            pts.append(pygame.Vector2(ROOM_A.right + WALL // 2,
                                      (PASS_TOP + PASS_BOTTOM) // 2))
        pts.append(target)
        return pts

    def _advance(self):
        while self.want_index < len(self.wants):
            product = self.wants[self.want_index]
            table = self.game.find_table_for(product)
            if table is not None:
                self._path_to_table(table)
                return
            self.want_index += 1
        if self.basket and self.game.desk is not None:
            self._path_to_cash()
        else:
            self.leave()

    def _path_to_table(self, table):
        self.target_table = table
        self.path = self._route_to(table.spot())
        self.state = "walk"
        self.after = ("browse", table)

    def _path_to_cash(self):
        self.path = self._route_to(self.game.desk.queue_slot(0))
        self.state = "walk"
        self.after = ("queue",)

    def leave(self):
        self.state = "walk"
        self.after = ("exit",)
        self.path = self._route_to(pygame.Vector2(DOOR_CX, 890))
        self.path += [pygame.Vector2(DOOR_CX, 1010), pygame.Vector2(DOOR_CX, 1190)]
        self.patience = 0.0

    def update(self, dt, game):
        if self.state == "walk":
            self._follow(dt)
            if not self.path and self.after:
                self._arrive(game)
        elif self.state == "browse":
            self.timer -= dt
            if self.timer <= 0:
                self._decide(game)
        elif self.state == "queue":
            if game.desk is None:
                self.leave()
                return
            self._move_towards(game.desk.queue_slot(self.queue_index or 0), dt)
            if self.queue_index == 0:
                self.patience += dt
                if self.patience > self.patience_limit:
                    game.visitor_gives_up(self)
            else:
                self.patience = 0.0

    def _arrive(self, game):
        kind = self.after
        self.after = None
        if kind is None:
            return
        if kind[0] == "browse":
            self.state = "browse"
            self.target_table = kind[1]
            self.timer = 1.25
        elif kind[0] == "queue":
            game.enqueue(self)
        elif kind[0] == "exit":
            self.dead = True

    def _follow(self, dt):
        while self.path:
            target = self.path[0]
            dx = target[0] - self.pos.x
            dy = target[1] - self.pos.y
            dist = math.hypot(dx, dy)
            step = self.speed * dt
            if dist <= step:
                self.pos.update(target[0], target[1])
                self.path.pop(0)
                if dist > 0.001:
                    self.facing.update(dx / dist, dy / dist)
                self.walk_phase += dt * 9
                continue
            self.facing.update(dx / dist, dy / dist)
            self.pos.x += self.facing.x * step
            self.pos.y += self.facing.y * step
            self.walk_phase += dt * 9
            break

    def _move_towards(self, target, dt):
        dx = target[0] - self.pos.x
        dy = target[1] - self.pos.y
        dist = math.hypot(dx, dy)
        if dist < 2:
            return
        step = min(dist, self.speed * dt)
        self.facing.update(dx / dist, dy / dist)
        self.pos.x += self.facing.x * step
        self.pos.y += self.facing.y * step
        self.walk_phase += dt * 9

    def _decide(self, game):
        table = self.target_table
        product = table.product if table is not None else None
        if product is None or table.stock <= 0:
            game.add_float(self.pos + pygame.Vector2(0, -42), "пусто",
                           (164, 154, 142), 16)
        else:
            price = table.price
            limit = self.max_price[product]
            if price > limit:
                game.add_float(self.pos + pygame.Vector2(0, -42), "дорого", RED, 20)
                game.rating = max(0.0, game.rating - 0.004)
            else:
                cheap = price <= limit * 0.8
                hot = PRODUCTS[product]["popularity"] >= 1.2
                if self.wholesale:
                    qty = random.randint(3, 6)
                    if cheap:
                        qty = min(8, qty + 2)
                else:
                    qty = 1
                    if cheap:
                        qty = 2
                        if price <= limit * 0.62 and random.random() < 0.55:
                            qty = 3
                    elif hot and random.random() < 0.4:
                        qty = 2
                qty = max(1, min(qty, table.stock))
                while qty > 1 and price * qty > self.budget:
                    qty -= 1
                if price * qty <= self.budget:
                    table.stock -= qty
                    self.budget -= price * qty
                    self.basket.append((product, qty, price))
                    if cheap:
                        game.add_float(self.pos + pygame.Vector2(0, -44),
                                       "дешево!", (126, 204, 136), 19)
                    else:
                        game.add_float(self.pos + pygame.Vector2(0, -44),
                                       "+%d %s" % (qty, PRODUCTS[product]["name"].lower()),
                                       GREEN, 18)
                else:
                    game.add_float(self.pos + pygame.Vector2(0, -42),
                                   "не по карману", (176, 156, 124), 16)
        self.want_index += 1
        self._advance()

    def basket_total(self):
        return sum(qty * price for _, qty, price in self.basket)


# ─────────────────────────────────────────────────────────────────────────────
#  Игра
# ─────────────────────────────────────────────────────────────────────────────


class Game:
    def __init__(self, screen=None):
        pygame.init()
        pygame.display.set_caption("ShopKeeper")
        if screen is None:
            flags = 0
            if "--windowed" not in sys.argv:
                flags = pygame.FULLSCREEN | pygame.SCALED
            try:
                screen = pygame.display.set_mode((CANVAS_W, CANVAS_H), flags)
            except pygame.error:
                screen = pygame.display.set_mode((CANVAS_W, CANVAS_H))
        self.screen = screen
        self.clock = pygame.time.Clock()
        self.running = True
        self.state = "menu"

        self.expanded = False
        self.bg = build_background(False)
        self.bg_scaled = self.bg
        self.world_scale = ZOOM_START
        self.cam = pygame.Vector2(START_CAM)
        self.view = pygame.Rect(0, 0, CANVAS_W, CANVAS_H)
        self.walls = shop_walls(False) + WORLD_BORDERS

        self.shadow = pygame.Surface((60, 24), pygame.SRCALPHA)
        pygame.draw.ellipse(self.shadow, (0, 0, 0, 80), (0, 0, 60, 24))

        self.money = 260
        self.rating = 0.0
        self.furniture = []
        self.desk = None
        self.table_inv = 4
        self.desk_inv = 1

        self.crates = [Crate("bread", PORCH_SLOTS[0])]
        self.last_delivery = pygame.Vector2(PORCH_SLOTS[0])
        self.orders = []
        self.visitors = []
        self.queue = []
        self.floats = []
        self.carrying = None
        self.wholesale_ready = 40.0

        self.build = False
        self.build_kind = "desk"
        self.build_rot = 0
        self.build_cell = (4, 4)
        self.build_mouse_in = False
        self.palette_buttons = []
        self.moving = None
        self.move_origin = None

        self.offer_bought = False
        self.transition = None

        self.player_pos = pygame.Vector2(800, 700)
        self.player_facing = pygame.Vector2(0, -1)
        self.walk_phase = 0.0

        self.time = 0.0
        self.next_spawn = 8.0

        self.panel = None
        self.panel_key = None
        self.panel_buttons = []
        self.panel_rect = None
        self.menu_buttons = []
        self.autosave_timer = 0.0
        self._world_ready = True

    # ── камера ──────────────────────────────────────────────────────────────
    def update_view(self):
        zoom = max(0.4, self.world_scale)
        vis_w = CANVAS_W / zoom
        vis_h = CANVAS_H / zoom
        cx = WORLD_W / 2.0 if vis_w >= WORLD_W else \
            max(vis_w / 2.0, min(WORLD_W - vis_w / 2.0, self.cam.x))
        cy = WORLD_H / 2.0 if vis_h >= WORLD_H else \
            max(vis_h / 2.0, min(WORLD_H - vis_h / 2.0, self.cam.y))
        self.cam.update(cx, cy)
        self.view = pygame.Rect(int(cx - vis_w / 2), int(cy - vis_h / 2),
                                int(vis_w), int(vis_h))

    def wpos(self, pos):
        s = self.world_scale
        return ((pos[0] - self.view.x) * s, (pos[1] - self.view.y) * s)

    def wrect(self, rect):
        s = self.world_scale
        return pygame.Rect((rect.x - self.view.x) * s, (rect.y - self.view.y) * s,
                           max(1, rect.w * s), max(1, rect.h * s))

    def mouse_world(self):
        mx, my = pygame.mouse.get_pos()
        s = self.world_scale
        return pygame.Vector2(self.view.x + mx / s, self.view.y + my / s)

    # ── сохранения и меню ───────────────────────────────────────────────────
    def save_game(self):
        data = {
            "money": self.money,
            "rating": round(self.rating, 3),
            "table_inv": self.table_inv,
            "desk_inv": self.desk_inv,
            "expanded": bool(self.expanded),
            "offer_bought": bool(self.offer_bought),
            "player": [round(self.player_pos.x, 1), round(self.player_pos.y, 1)],
            "furniture": [
                {"kind": f.kind, "cx": f.cx, "cy": f.cy, "rot": f.rot,
                 "product": f.product, "stock": f.stock, "price": f.price,
                 "level": f.level}
                for f in self.furniture
            ],
            "crates": [
                {"product": c.product, "qty": c.qty,
                 "x": round(c.pos.x, 1), "y": round(c.pos.y, 1)}
                for c in self.crates
            ],
            "orders": [{"product": o["product"], "t": round(o["t"], 1)}
                       for o in self.orders],
        }
        try:
            with open(SAVE_PATH, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def load_game(self):
        try:
            with open(SAVE_PATH, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return False
        self.reset_state()
        self.money = int(data.get("money", 260))
        self.rating = float(data.get("rating", 0.0))
        self.table_inv = int(data.get("table_inv", 4))
        self.desk_inv = int(data.get("desk_inv", 1))
        self.offer_bought = bool(data.get("offer_bought", False))
        self.furniture = []
        self.desk = None
        for item in data.get("furniture", []):
            piece = Furniture(item.get("kind", "table"), int(item.get("cx", 0)),
                              int(item.get("cy", 0)), int(item.get("rot", 0)))
            piece.product = item.get("product")
            piece.stock = int(item.get("stock", 0))
            piece.price = int(item.get("price", 0))
            piece.level = int(item.get("level", 1))
            piece.t = 1.0
            self.furniture.append(piece)
            if piece.kind == "desk":
                self.desk = piece
        self.crates = []
        for item in data.get("crates", []):
            crate = Crate(item.get("product", "bread"),
                          (item.get("x", 0), item.get("y", 0)),
                          int(item.get("qty", 0)))
            crate.t = 2.0
            self.crates.append(crate)
        self.orders = [{"product": o.get("product"), "t": float(o.get("t", 30.0))}
                       for o in data.get("orders", [])]
        px, py = data.get("player", [800, 700])
        self.player_pos.update(float(px), float(py))
        self.set_expanded(bool(data.get("expanded", False)))
        return True

    def delete_save(self):
        try:
            os.remove(SAVE_PATH)
        except OSError:
            pass

    def reset_state(self):
        self.money = 260
        self.rating = 0.0
        self.furniture = []
        self.desk = None
        self.table_inv = 4
        self.desk_inv = 1
        self.crates = [Crate("bread", PORCH_SLOTS[0])]
        self.last_delivery = pygame.Vector2(PORCH_SLOTS[0])
        self.orders = []
        self.visitors = []
        self.queue = []
        self.floats = []
        self.carrying = None
        self.build = False
        self.build_kind = "desk"
        self.build_rot = 0
        self.moving = None
        self.move_origin = None
        self.offer_bought = False
        self.transition = None
        self.player_pos.update(800, 700)
        self.player_facing.update(0, -1)
        self.walk_phase = 0.0
        self.time = 0.0
        self.next_spawn = 8.0
        self.wholesale_ready = 40.0
        self.autosave_timer = 0.0
        self.panel = None
        self.panel_key = None
        self.panel_buttons = []
        self.set_expanded(False)

    def set_expanded(self, value):
        value = bool(value)
        if value == self.expanded and self._world_ready:
            return
        self.expanded = value
        self.bg = build_background(value)
        if value:
            self.world_scale = ZOOM_EXPANDED
            self.bg_scaled = pygame.transform.smoothscale(
                self.bg, (int(WORLD_W * ZOOM_EXPANDED), int(WORLD_H * ZOOM_EXPANDED)))
            self.cam.update(END_CAM)
        else:
            self.world_scale = ZOOM_START
            self.bg_scaled = self.bg
            self.cam.update(START_CAM)
        self.walls = shop_walls(value) + WORLD_BORDERS
        self._world_ready = True
        self.update_view()

    def start_game(self, fresh=False):
        if fresh:
            self.delete_save()
            self.reset_state()
        elif not self.load_game():
            self.reset_state()
        self.state = "game"
        self.update_view()
        self.save_game()

    # ── события ─────────────────────────────────────────────────────────────
    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            return
        if self.state == "menu":
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.start_game(fresh=not has_save())
                elif event.key == pygame.K_ESCAPE:
                    self.running = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for action, rect in self.menu_buttons:
                    if rect.collidepoint(event.pos):
                        if action == "continue":
                            self.start_game()
                        elif action == "new":
                            self.start_game(fresh=True)
                        else:
                            self.running = False
                        break
            return

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                if self.panel:
                    self.close_panel()
                elif self.build:
                    self.build = False
                elif self.moving is not None:
                    self.cancel_move()
                else:
                    self.save_game()
                    self.state = "menu"
            elif event.key == pygame.K_e:
                if self.transition:
                    return
                if self.panel:
                    self.close_panel()
                elif self.build:
                    self.build = False
                elif self.moving is not None:
                    pass
                else:
                    self.interact()
            elif event.key == pygame.K_b:
                if self.transition:
                    return
                if self.panel:
                    self.close_panel()
                self.toggle_build()
            elif event.key == pygame.K_r:
                if self.moving is not None:
                    self.moving.rot = (self.moving.rot + 1) % 4
                elif self.build:
                    self.rotate_ghost()
            elif event.key == pygame.K_z:
                if self.moving is None:
                    self.try_start_move()
            elif event.key == pygame.K_q:
                self.drop_crate()
            elif event.key == pygame.K_1 and self.build:
                self.select_build("desk")
            elif event.key == pygame.K_2 and self.build:
                self.select_build("table")
        elif event.type == pygame.KEYUP:
            if event.key == pygame.K_z and self.moving is not None:
                self.finish_move()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.transition:
                return
            if self.panel:
                for button in reversed(self.panel_buttons):
                    if button["rect"].collidepoint(event.pos) and button["enabled"]:
                        self.do_action(button["action"])
                        break
            elif self.build:
                if self.palette_click(event.pos):
                    return
                self.place_furniture()
            elif self.moving is None:
                self.click_world(event.pos)

    # ── режим расстановки ───────────────────────────────────────────────────
    def toggle_build(self):
        if self.moving is not None:
            return
        if self.build:
            self.build = False
            return
        if self.desk_inv <= 0 and self.table_inv <= 0:
            self.add_float(self.player_pos + pygame.Vector2(0, -48),
                           "мебели нет", (206, 186, 156), 17)
            return
        self.build = True
        if self.build_kind == "desk" and self.desk_inv <= 0:
            self.build_kind = "table"
        if self.build_kind == "table" and self.table_inv <= 0:
            self.build_kind = "desk"
        self.update_ghost()

    def select_build(self, kind):
        if kind == "desk" and (self.desk_inv <= 0 or self.desk is not None):
            return
        if kind == "table" and self.table_inv <= 0:
            return
        self.build_kind = kind
        self.update_ghost()

    def update_ghost(self):
        m = self.mouse_world()
        self.build_mouse_in = (ROOM_A.left - 60 <= m.x <= ROOM_A.right + 60
                               and ROOM_A.top - 60 <= m.y <= ROOM_A.bottom + 60)
        w, h = furniture_size(self.build_kind, self.build_rot)
        cx = int((m.x - ROOM_A.left) // CELL)
        cy = int((m.y - ROOM_A.top) // CELL)
        cx = max(0, min(GRID_W - w, cx))
        cy = max(0, min(GRID_H - h, cy))
        self.build_cell = (cx, cy)

    def ghost_ok(self):
        if not self.build_mouse_in:
            return False
        if self.build_kind == "desk" and (self.desk is not None or self.desk_inv <= 0):
            return False
        if self.build_kind == "table" and self.table_inv <= 0:
            return False
        cx, cy = self.build_cell
        return can_place(self.build_kind, cx, cy, self.build_rot, self.furniture)

    def rotate_ghost(self):
        w0, h0 = furniture_size(self.build_kind, self.build_rot)
        cx, cy = self.build_cell
        ccx, ccy = cx + w0 / 2.0, cy + h0 / 2.0
        self.build_rot = (self.build_rot + 1) % 4
        w1, h1 = furniture_size(self.build_kind, self.build_rot)
        self.build_cell = (max(0, min(GRID_W - w1, int(round(ccx - w1 / 2.0)))),
                           max(0, min(GRID_H - h1, int(round(ccy - h1 / 2.0)))))

    def place_furniture(self):
        if not self.ghost_ok():
            self.add_float(self.mouse_world(), "сюда нельзя", AMBER, 18)
            return
        cx, cy = self.build_cell
        piece = Furniture(self.build_kind, cx, cy, self.build_rot)
        self.furniture.append(piece)
        if self.build_kind == "desk":
            self.desk = piece
            self.desk_inv -= 1
            self.add_float(piece.rect().center, "касса готова", GREEN, 18)
        else:
            self.table_inv -= 1
            self.add_float(piece.rect().center, "стол готов", GREEN, 18)
        if self.build_kind == "desk" and self.desk_inv <= 0 and self.table_inv > 0:
            self.build_kind = "table"
        elif self.build_kind == "table" and self.table_inv <= 0 and self.desk_inv > 0:
            self.build_kind = "desk"
        if self.desk_inv <= 0 and self.table_inv <= 0:
            self.build = False
        self.update_ghost()

    def palette_click(self, pos):
        for button in self.palette_buttons:
            if button["rect"].collidepoint(pos):
                if button["enabled"]:
                    self.select_build(button["kind"])
                return True
        return False

    # ── перенос мебели (Z) ──────────────────────────────────────────────────
    def try_start_move(self):
        if self.build or self.panel or self.carrying or self.moving is not None:
            return
        best = None
        best_d = 1e9
        for piece in self.furniture:
            d = dist_to_rect(self.player_pos, piece.rect())
            if d <= 76 and d < best_d:
                best, best_d = piece, d
        if best is None:
            return
        self.moving = best
        self.move_origin = (best.cx, best.cy, best.rot)
        self.build = False

    def update_moving(self):
        if self.moving is None:
            return
        m = self.mouse_world()
        w, h = furniture_size(self.moving.kind, self.moving.rot)
        cx = int((m.x - ROOM_A.left) // CELL)
        cy = int((m.y - ROOM_A.top) // CELL)
        self.moving.cx = max(0, min(GRID_W - w, cx))
        self.moving.cy = max(0, min(GRID_H - h, cy))

    def moving_ok(self):
        if self.moving is None:
            return False
        return can_place(self.moving.kind, self.moving.cx, self.moving.cy,
                         self.moving.rot, self.furniture, ignore=self.moving)

    def finish_move(self):
        if self.moving is None:
            return
        if not self.moving_ok():
            self.moving.cx, self.moving.cy, self.moving.rot = self.move_origin
            self.add_float(self.moving.rect().center, "не сюда", AMBER, 17)
        self.moving = None
        self.move_origin = None

    def cancel_move(self):
        if self.moving is None:
            return
        self.moving.cx, self.moving.cy, self.moving.rot = self.move_origin
        self.moving = None
        self.move_origin = None

    # ── расширение лавки ────────────────────────────────────────────────────
    def try_buy_shop(self):
        if self.offer_bought:
            return
        if (self.player_pos - OFFER_POS).length() > 120:
            return
        if self.money < OFFER_PRICE:
            self.add_float(OFFER_POS + pygame.Vector2(0, -70),
                           "нужно %d з" % OFFER_PRICE, AMBER, 18)
            return
        self.money -= OFFER_PRICE
        self.offer_bought = True
        self.transition = {"phase": "out", "t": 0.0}

    def apply_expansion(self):
        self.set_expanded(True)
        self.save_game()

    # ── взаимодействия ──────────────────────────────────────────────────────
    def add_float(self, pos, text, color, size=18):
        spot = pygame.Vector2(pos)
        for _ in range(3):
            busy = any((spot - pygame.Vector2(f.x, f.y)).length() < 34 for f in self.floats)
            if not busy:
                break
            spot.y -= 26
        self.floats.append(FloatText(spot, text, color, size))

    def tables(self):
        return [f for f in self.furniture if f.kind == "table"]

    def find_table_for(self, product):
        fallback = None
        for table in self.tables():
            if table.product != product:
                continue
            if table.stock > 0:
                return table
            fallback = fallback or table
        return fallback

    def solid_rects(self):
        return self.walls + [f.rect() for f in self.furniture if f is not self.moving]

    def player_behind_desk(self):
        return self.desk is not None and self.desk.zone().collidepoint(
            self.player_pos.x, self.player_pos.y)

    def near_crate(self):
        best = None
        best_d = 1e9
        for crate in self.crates:
            d = (crate.pos - self.player_pos).length()
            if d <= 62 and d < best_d:
                best, best_d = crate, d
        return best

    def target(self):
        options = []
        if not self.carrying:
            crate = self.near_crate()
            if crate is not None:
                options.append(("crate", crate, (crate.pos - self.player_pos).length()))
        if self.player_behind_desk():
            options.append(("desk", None, 0.0))
        for table in self.tables():
            d = dist_to_rect(self.player_pos, table.rect())
            if d <= 62:
                options.append(("table", table, d))
        if not options:
            return None
        options.sort(key=lambda item: item[2])
        return (options[0][0], options[0][1])

    def s2w(self, pos):
        s = self.world_scale
        return pygame.Vector2(self.view.x + pos[0] / s, self.view.y + pos[1] / s)

    def click_world(self, pos):
        world = self.s2w(pos)
        if not self.carrying:
            for crate in self.crates:
                if (crate.pos - world).length() <= 34 \
                        and (crate.pos - self.player_pos).length() <= 80:
                    self.pick_up(crate)
                    return
        if self.desk is not None and self.player_behind_desk() \
                and self.desk.rect().inflate(16, 16).collidepoint(world):
            self.desk_action()
            return
        for table in self.tables():
            rect = table.rect()
            if rect.inflate(18, 18).collidepoint(world) \
                    and dist_to_rect(self.player_pos, rect) <= 62:
                if self.carrying:
                    self.unload(table)
                else:
                    self.open_table(table)
                return

    def interact(self):
        if not self.carrying and not self.offer_bought \
                and (self.player_pos - OFFER_POS).length() <= 120:
            self.try_buy_shop()
            return
        target = self.target()
        if self.carrying:
            if target and target[0] == "table":
                self.unload(target[1])
                return
            if target and target[0] == "desk":
                self.desk_action()
                return
            self.add_float(self.player_pos + pygame.Vector2(0, -48),
                           "ящик нужен у стола", (206, 186, 156), 17)
            return
        if target is None:
            return
        kind, obj = target
        if kind == "crate":
            self.pick_up(obj)
        elif kind == "desk":
            self.desk_action()
        else:
            self.open_table(obj)

    def desk_action(self):
        if not self.player_behind_desk():
            return
        front = self.front_ready()
        if front is not None:
            self.serve(front)
        else:
            self.open_supply()

    def pick_up(self, crate):
        self.crates.remove(crate)
        self.carrying = crate
        self.build = False
        self.add_float(crate.pos + pygame.Vector2(0, -38),
                       "%s x%d" % (PRODUCTS[crate.product]["name"], crate.qty),
                       (232, 216, 186), 17)

    def crate_spot(self):
        candidates = [self.player_facing * 46, self.player_facing * 30,
                      pygame.Vector2(0, 0), pygame.Vector2(46, 0),
                      pygame.Vector2(-46, 0), pygame.Vector2(0, 46),
                      pygame.Vector2(0, -46)]
        for offset in candidates:
            pos = self.player_pos + offset
            blocked = False
            for rect in self.solid_rects():
                if circle_rect_push(pos.x, pos.y, 24, rect):
                    blocked = True
                    break
            if not blocked:
                return pos
        return pygame.Vector2(self.player_pos)

    def drop_crate(self):
        if not self.carrying:
            return
        crate = self.carrying
        crate.pos = self.crate_spot()
        crate.t = 1.0
        self.crates.append(crate)
        self.carrying = None

    def unload(self, table):
        crate = self.carrying
        if table.product not in (None, crate.product) and table.stock > 0:
            self.add_float(table.rect().center + pygame.Vector2(0, -60),
                           "здесь другой товар", AMBER, 17)
            return
        if table.product != crate.product:
            table.product = crate.product
            table.price = PRODUCTS[crate.product]["price"]
            table.stock = 0
        if table.free_space() <= 0:
            self.add_float(table.rect().center + pygame.Vector2(0, -60),
                           "стол полон", AMBER, 17)
            return
        amount = min(table.free_space(), crate.qty)
        table.stock += amount
        crate.qty -= amount
        self.add_float(table.rect().center + pygame.Vector2(0, -62),
                       "+%d %s" % (amount, PRODUCTS[crate.product]["name"].lower()),
                       GREEN, 18)
        if crate.qty <= 0:
            self.carrying = None

    # ── заказы и доставка ───────────────────────────────────────────────────
    def order(self, key):
        cost = PRODUCTS[key]["cost"]
        if self.money < cost:
            return
        self.money -= cost
        self.orders.append({"product": key, "t": random.uniform(DELIVERY_MIN, DELIVERY_MAX)})
        self.add_float(pygame.Vector2(ROOM_A.centerx, ROOM_A.top + 30),
                       "заказ: %s" % PRODUCTS[key]["name"].lower(), GOLD, 18)

    def order_table(self):
        if self.money < TABLE_PRICE:
            return
        self.money -= TABLE_PRICE
        self.table_inv += 1
        self.add_float(pygame.Vector2(ROOM_A.centerx, ROOM_A.top + 30),
                       "стол доставлен", GOLD, 18)

    def free_slot(self):
        free = []
        for slot in PORCH_SLOTS:
            pos = pygame.Vector2(slot)
            if all((c.pos - pos).length() > 48 for c in self.crates):
                free.append(pos)
        if not free:
            return None
        if self.last_delivery is not None:
            free.sort(key=lambda p: (p - self.last_delivery).length())
        return free[0]

    def update_orders(self, dt):
        arrived = []
        for order in self.orders:
            order["t"] -= dt
            if order["t"] <= 0:
                slot = self.free_slot()
                if slot is not None:
                    self.crates.append(Crate(order["product"], slot))
                    self.last_delivery = pygame.Vector2(slot)
                    self.add_float(pygame.Vector2(slot[0], slot[1] - 44),
                                   "доставка", (236, 222, 198), 18)
                    arrived.append(order)
        for order in arrived:
            self.orders.remove(order)

    # ── очередь у кассы ─────────────────────────────────────────────────────
    def front_of_queue(self):
        return self.queue[0] if self.queue else None

    def front_ready(self):
        front = self.front_of_queue()
        if front is None or self.desk is None:
            return None
        if (front.pos - self.desk.queue_slot(0)).length() > 50:
            return None
        return front

    def enqueue(self, visitor):
        visitor.state = "queue"
        visitor.timer = 0.0
        visitor.patience = 0.0
        self.queue.append(visitor)
        self.refresh_queue()

    def refresh_queue(self):
        for i, visitor in enumerate(self.queue):
            visitor.queue_index = i

    def serve(self, visitor):
        total = visitor.basket_total()
        if total <= 0:
            return
        self.money += total
        satisfied = sum(1 for product, qty, price in visitor.basket
                        if price <= visitor.max_price[product] * 0.85)
        gain = 0.010 + 0.004 * (satisfied / max(1, len(visitor.basket)))
        self.rating = min(5.0, self.rating + gain)
        self.add_float(visitor.pos + pygame.Vector2(0, -46), "+%d з" % total, GOLD, 22)
        visitor.basket = []
        if visitor in self.queue:
            self.queue.remove(visitor)
            self.refresh_queue()
        visitor.leave()

    def visitor_gives_up(self, visitor):
        self.rating = max(0.0, self.rating - 0.03)
        self.add_float(visitor.pos + pygame.Vector2(0, -44), "ушёл...", RED, 18)
        if visitor in self.queue:
            self.queue.remove(visitor)
            self.refresh_queue()
        visitor.leave()

    # ── панели ──────────────────────────────────────────────────────────────
    def close_panel(self):
        self.panel = None
        self.panel_key = None
        self.panel_buttons = []

    def open_supply(self):
        self.panel = "supply"
        self.panel_key = None

    def open_table(self, table):
        self.panel = "table"
        self.panel_key = table

    def panel_rows(self):
        rows = []
        if self.panel == "supply":
            for key in PRODUCT_KEYS:
                p = PRODUCTS[key]
                rows.append((
                    p["name"],
                    "ящик %d шт · %d з · спрос %s" % (CRATE_QTY, p["cost"], p["demand"]),
                    [("Заказать", ("order", key), self.money >= p["cost"])],
                ))
            rows.append((
                "Стол для товара",
                "%d з · в запасе %d" % (TABLE_PRICE, self.table_inv),
                [("Заказать", ("order_table",), self.money >= TABLE_PRICE)],
            ))
        elif self.panel == "table":
            table = self.panel_key
            if table.product is None:
                rows.append(("Стол пуст", "положи товар из ящика", []))
            else:
                p = PRODUCTS[table.product]
                label, _ = demand_label(table.price, p["price"])
                rows.append((
                    "%s · %d/%d" % (p["name"], table.stock, table.capacity()),
                    "спрос на товар: %s · %s" % (p["demand"], p["why"]),
                    [],
                ))
                rows.append((
                    "Цена: %d з" % table.price,
                    "при этой цене: %s" % label,
                    [
                        ("−5", ("price", table, -5), table.price > 1),
                        ("−1", ("price", table, -1), table.price > 1),
                        ("+1", ("price", table, 1), table.price < 99),
                        ("+5", ("price", table, 5), table.price < 99),
                    ],
                ))
                if table.level < 2:
                    rows.append((
                        "Улучшение стола",
                        "вместимость 24 · %d з" % TABLE_UPGRADE,
                        [("Улучшить", ("upgrade", table),
                          self.money >= TABLE_UPGRADE)],
                    ))
                else:
                    rows.append(("Стол улучшен", "вместимость 24 шт", []))
        return rows

    def build_panel(self):
        self.panel_buttons = []
        if not self.panel:
            self.panel_rect = None
            return
        rows = self.panel_rows()
        width = 820
        header = 108
        row_h = 78
        footer = 74
        height = header + row_h * len(rows) + footer
        rect = pygame.Rect(0, 0, width, height)
        rect.center = (CANVAS_W // 2, CANVAS_H // 2 - 10)
        self.panel_rect = rect
        by = rect.top + header
        for title, info, buttons in rows:
            bw = 150 if len(buttons) <= 2 else 108
            gap = 10
            total_w = len(buttons) * bw + max(0, len(buttons) - 1) * gap
            bx = rect.right - 28 - total_w
            for text, action, enabled in buttons:
                r = pygame.Rect(bx, by + 16, bw, 46)
                self.panel_buttons.append({
                    "rect": r, "text": text, "action": action, "enabled": enabled
                })
                bx += bw + gap
            by += row_h
        close_rect = pygame.Rect(rect.right - 28 - 150, rect.bottom - 26 - 44, 150, 44)
        self.panel_buttons.append({
            "rect": close_rect, "text": "Закрыть", "action": ("close",), "enabled": True
        })

    def do_action(self, action):
        kind = action[0]
        if kind == "close":
            self.close_panel()
        elif kind == "order":
            self.order(action[1])
        elif kind == "order_table":
            self.order_table()
        elif kind == "price":
            _, table, delta = action
            table.price = max(1, min(99, table.price + delta))
        elif kind == "upgrade":
            table = action[1]
            if table.level < 2 and self.money >= TABLE_UPGRADE:
                self.money -= TABLE_UPGRADE
                table.level = 2
                self.add_float(table.rect().center + pygame.Vector2(0, -60),
                               "стол улучшен", GOLD, 19)
                self.save_game()

    # ── обновление ──────────────────────────────────────────────────────────
    def update(self, dt):
        self.time += dt
        self.update_view()

        if self.state == "menu":
            return

        if self.transition:
            tr = self.transition
            tr["t"] += dt
            if tr["phase"] == "out" and tr["t"] >= 3.0:
                self.apply_expansion()
                tr["phase"] = "in"
                tr["t"] = 0.0
            elif tr["phase"] == "in" and tr["t"] >= 0.9:
                self.transition = None
            return

        keys = pygame.key.get_pressed()
        if self.moving is not None:
            self.update_moving()
            if not keys[pygame.K_z]:
                self.finish_move()

        if not self.panel and not self.moving:
            move = pygame.Vector2(0, 0)
            if keys[pygame.K_w] or keys[pygame.K_UP]:
                move.y -= 1
            if keys[pygame.K_s] or keys[pygame.K_DOWN]:
                move.y += 1
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                move.x -= 1
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                move.x += 1
            if move.length_squared() > 0:
                move.normalize_ip()
                speed = CARRY_SPEED if self.carrying else PLAYER_SPEED
                self.player_pos += move * speed * dt
                self.walk_phase += dt * 11
            self.resolve_player()

        aim = self.mouse_world() - self.player_pos
        if aim.length_squared() > 16:
            self.player_facing = aim.normalize()

        if self.build:
            self.update_ghost()

        for visitor in list(self.visitors):
            visitor.update(dt, self)
        self.visitors = [v for v in self.visitors if not v.dead]
        for crate in self.crates:
            crate.update(dt)
        for piece in self.furniture:
            piece.update(dt)

        self.update_orders(dt)

        if self.time >= self.next_spawn:
            if self.desk is not None and len(self.visitors) < 5:
                wholesale = (self.time >= self.wholesale_ready
                             and random.random() < 0.10)
                if wholesale:
                    self.visitors.append(Visitor(make_wants(True),
                                                 random.choice(VISITOR_COLORS),
                                                 self, wholesale=True))
                    self.wholesale_ready = self.time + 60.0
                else:
                    self.visitors.append(Visitor(make_wants(),
                                                 random.choice(VISITOR_COLORS), self))
            pause = random.uniform(7.5, 11.0) * max(0.6, 1 - self.rating * 0.06)
            self.next_spawn = self.time + pause

        self.floats = [f for f in self.floats if f.update(dt)]

        self.autosave_timer += dt
        if self.autosave_timer >= 8.0:
            self.autosave_timer = 0.0
            self.save_game()

    def resolve_player(self):
        rects = self.solid_rects()
        for _ in range(3):
            for rect in rects:
                push = circle_rect_push(self.player_pos.x, self.player_pos.y,
                                        PLAYER_R, rect)
                if push:
                    self.player_pos.x += push[0]
                    self.player_pos.y += push[1]

    # ── отрисовка мира ──────────────────────────────────────────────────────
    def draw(self):
        if self.state == "menu":
            self.draw_menu()
            return
        self.build_panel()
        self.update_view()
        self.draw_world()
        self.draw_hud()
        if self.build:
            self.draw_build_ui()
        if self.panel:
            self.draw_panel()
        if self.transition:
            tr = self.transition
            if tr["phase"] == "out":
                alpha = min(255, int(255 * tr["t"] / 3.0))
            else:
                alpha = max(0, int(255 * (1 - tr["t"] / 0.9)))
            if alpha > 0:
                layer = pygame.Surface((CANVAS_W, CANVAS_H), pygame.SRCALPHA)
                layer.fill((6, 5, 4, alpha))
                self.screen.blit(layer, (0, 0))

    def draw_world(self):
        s = self.world_scale
        self.screen.blit(self.bg_scaled,
                         (int(-self.view.x * s), int(-self.view.y * s)))
        if self.build:
            self.draw_grid()

        for crate in self.crates:
            cx, cy = self.wpos(crate.pos)
            draw_crate_obj(self.screen, cx, cy, crate.product, crate.qty,
                           min(1.0, 0.55 + crate.t * 1.6) * s)

        for piece in self.furniture:
            if piece.kind == "desk":
                self.draw_desk(piece)
            else:
                self.draw_table(piece)
        if self.build:
            self.draw_ghost()
        self.draw_offer()

        for visitor in self.visitors:
            px, py = self.wpos(visitor.pos)
            draw_character(self.screen, None, (px, py), visitor.color,
                           visitor.facing, visitor.radius * s, visitor.walk_phase)


        if self.carrying:
            offset = self.player_facing * 50
            bob = math.sin(self.walk_phase) * 2.0
            px, py = self.wpos(self.player_pos + offset)
            draw_crate_obj(self.screen, px, py + bob * s + 8 * s,
                           self.carrying.product, self.carrying.qty, 1.0 * s)

        px, py = self.wpos(self.player_pos)
        draw_character(self.screen, None, (px, py), PLAYER_COLOR,
                       self.player_facing, PLAYER_R * s, self.walk_phase)

        for visitor in self.visitors:
            self.draw_visitor_bubble(visitor)

        for floater in self.floats:
            fx, fy = self.wpos((floater.x, floater.y))
            floater.draw(self.screen, (fx, fy), floater.size * s)

    def draw_offer(self):
        if self.offer_bought:
            return
        s = self.world_scale
        x, y = self.wpos(OFFER_POS)
        for dx, dy in ((0, 0), (-54, 8), (52, 12), (-26, -42), (30, -46)):
            draw_plain_crate(self.screen, x + dx * s, y + dy * s, s)
        board = pygame.Rect(0, 0, int(120 * s), int(44 * s))
        board.center = (int(x), int(y - 96 * s))
        pygame.draw.rect(self.screen, (96, 62, 40), board, border_radius=6)
        pygame.draw.rect(self.screen, (150, 110, 70), board.inflate(-6, -6),
                         border_radius=4)
        pygame.draw.rect(self.screen, (74, 46, 28), board, 2, border_radius=6)
        draw_text(self.screen, "%d з" % OFFER_PRICE, get_font(20 * s, True),
                  (250, 240, 214), board.center, "center")

    def draw_visitor_bubble(self, visitor):
        s = self.world_scale
        px, py = self.wpos(visitor.pos)
        if visitor.state == "browse" and visitor.target_table is not None:
            product = visitor.target_table.product
            if product:
                box = pygame.Rect(0, 0, int(46 * s), int(40 * s))
                box.midbottom = (int(px), int(py - visitor.radius * s - 6 * s))
                pygame.draw.rect(self.screen, PARCHMENT, box, border_radius=9)
                pygame.draw.rect(self.screen, (150, 122, 84), box, 2, border_radius=9)
                draw_product_icon(self.screen, product, box.centerx, box.centery,
                                  0.68 * s)
        elif visitor.state == "queue" and visitor.queue_index == 0 and visitor.basket:
            text = "%d з" % visitor.basket_total()
            font = get_font(17 * s, True)
            img = font.render(text, True, (46, 36, 26))
            pill = pygame.Rect(0, 0, img.get_width() + int(46 * s), int(30 * s))
            pill.midleft = (int(px + 26 * s), int(py - 4 * s))
            pygame.draw.rect(self.screen, PARCHMENT, pill, border_radius=12)
            pygame.draw.rect(self.screen, (150, 122, 84), pill, 2, border_radius=12)
            draw_coin(self.screen, pill.left + 16 * s, pill.centery, max(4, int(8 * s)))
            self.screen.blit(img, img.get_rect(midleft=(pill.left + 29 * s,
                                                        pill.centery)))

    def draw_grid(self):
        s = self.world_scale
        r = self.wrect(ROOM_A)
        layer = pygame.Surface((r.width, r.height), pygame.SRCALPHA)
        step = CELL * s
        i = 0
        while i * step <= r.width:
            x = int(i * step)
            pygame.draw.line(layer, (255, 240, 210, 58), (x, 0), (x, r.height), 1)
            pygame.draw.line(layer, (255, 240, 210, 58), (0, x), (r.width, x), 1)
            i += 1
        self.screen.blit(layer, r.topleft)

    def draw_ghost(self):
        if not self.build_mouse_in:
            return
        ok = self.ghost_ok()
        s = self.world_scale
        rect = self.wrect(cell_rect(self.build_kind, self.build_cell[0],
                                    self.build_cell[1], self.build_rot))
        color = (120, 200, 126) if ok else (206, 96, 84)
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(layer, color + (60,), layer.get_rect(), border_radius=8)
        pygame.draw.rect(layer, color + (230,), layer.get_rect(), 3, border_radius=8)
        self.screen.blit(layer, rect.topleft)
        if self.build_kind == "desk":
            zone = self.wrect(behind_zone(cell_rect(self.build_kind, self.build_cell[0],
                                                    self.build_cell[1], self.build_rot),
                                          self.build_rot))
            zlayer = pygame.Surface(zone.size, pygame.SRCALPHA)
            pygame.draw.rect(zlayer, (120, 200, 126, 30), zlayer.get_rect(), border_radius=6)
            pygame.draw.rect(zlayer, (120, 200, 126, 110), zlayer.get_rect(), 2,
                             border_radius=6)
            self.screen.blit(zlayer, zone.topleft)
        fx, fy = FRONT[self.build_rot]
        cx, cy = rect.center
        tip = (cx + fx * (rect.width / 2 + 16), cy + fy * (rect.height / 2 + 16))
        pygame.draw.line(self.screen, color, (cx, cy), tip, 4)
        pygame.draw.circle(self.screen, color, (int(tip[0]), int(tip[1])), 5)

    def draw_table(self, table):
        s = self.world_scale
        rect = self.wrect(table.rect())
        pygame.draw.rect(self.screen, (82, 55, 35), rect.move(int(4 * s), int(6 * s)),
                         border_radius=10)
        pygame.draw.rect(self.screen, (92, 59, 38), rect.inflate(int(8 * s), int(8 * s)),
                         border_radius=9)
        upgraded = table.level >= 2
        body = (104, 68, 44) if upgraded else (124, 82, 50)
        pygame.draw.rect(self.screen, body, rect, border_radius=7)
        inner = rect.inflate(int(-16 * s), int(-14 * s))
        pygame.draw.rect(self.screen, (146, 100, 62) if upgraded else WOOD_TOP,
                         inner, border_radius=5)
        pygame.draw.rect(self.screen, (70, 46, 28) if upgraded else (88, 58, 38),
                         rect, 2, border_radius=7)
        if upgraded:
            top_area0 = rect.top + int(28 * s)
            bottom0 = rect.bottom - int(32 * s)
            cloth = pygame.Rect(inner.left + int(2 * s), top_area0 - int(12 * s),
                                inner.width - int(4 * s),
                                bottom0 - top_area0 + int(24 * s))
            pygame.draw.rect(self.screen, (128, 52, 58), cloth, border_radius=6)
            pygame.draw.rect(self.screen, (196, 158, 92), cloth, 2, border_radius=6)
            pygame.draw.rect(self.screen, (150, 66, 70), cloth.inflate(-int(10 * s),
                                                                       -int(10 * s)),
                             border_radius=4)
            for cx0, cy0 in ((rect.left + int(6 * s), rect.top + int(6 * s)),
                             (rect.right - int(6 * s), rect.top + int(6 * s)),
                             (rect.left + int(6 * s), rect.bottom - int(6 * s)),
                             (rect.right - int(6 * s), rect.bottom - int(6 * s))):
                draw_coin(self.screen, cx0, cy0, max(2, int(3 * s)))

        if table.product is None:
            draw_text(self.screen, "пусто", get_font(17 * s, True), (134, 100, 70),
                      (rect.centerx, rect.centery - int(14 * s)), "center")
            draw_text(self.screen, "положи товар", get_font(14 * s), (156, 118, 84),
                      (rect.centerx, rect.centery + int(10 * s)), "center")
            return

        p = PRODUCTS[table.product]
        draw_text(self.screen, "%s%s · %d/%d" % ("★ " if upgraded else "",
                                                 p["name"].upper(), table.stock,
                                                 table.capacity()),
                  get_font(12 * s, True), (86, 58, 36),
                  (rect.centerx, rect.top + int(13 * s)), "center")

        chip_h = int(22 * s)
        top_area = rect.top + int(30 * s)
        bottom_area = rect.bottom - chip_h - int(12 * s)
        landscape = rect.width >= rect.height
        if landscape:
            cols, rows = 4, (3 if upgraded else 2)
        else:
            cols, rows = 2, (4 if upgraded else 3)
        count = min(table.stock, cols * rows)
        if count and bottom_area > top_area:
            cell_w = inner.width / cols
            cell_h = (bottom_area - top_area) / rows
            for i in range(count):
                col = i % cols
                row = i // cols
                ix = inner.left + cell_w * (col + 0.5)
                iy = top_area + cell_h * (row + 0.5)
                draw_product_icon(self.screen, table.product, ix, iy,
                                  0.62 * s, shadow=True)

        # ценник — аккуратная плашка внизу стола
        chip = pygame.Rect(0, 0, int(76 * s), chip_h)
        chip.midbottom = (rect.centerx, rect.bottom - int(5 * s))
        pygame.draw.rect(self.screen, (74, 48, 30), chip, border_radius=5)
        pygame.draw.rect(self.screen, GOLD if upgraded else (196, 158, 92),
                         chip, 2, border_radius=5)
        plate = chip.inflate(int(-6 * s), int(-6 * s))
        pygame.draw.rect(self.screen, (246, 236, 214), plate, border_radius=3)
        draw_text(self.screen, "%d з" % table.price, get_font(13 * s, True),
                  (72, 50, 26), plate.center, "center")

    def draw_desk(self, desk):
        s = self.world_scale
        rect = self.wrect(desk.rect())
        fx, fy = desk.front()
        pygame.draw.ellipse(self.screen, (44, 32, 24),
                            (rect.left + int(10 * s), rect.bottom - int(8 * s),
                             rect.width - int(20 * s), int(26 * s)))
        pygame.draw.rect(self.screen, (84, 55, 33), rect.inflate(int(12 * s), int(12 * s)),
                         border_radius=10)
        pygame.draw.rect(self.screen, (118, 79, 48), rect, border_radius=8)
        top = rect.inflate(int(-10 * s), int(-10 * s))
        pygame.draw.rect(self.screen, (170, 122, 80), top, border_radius=6)
        pygame.draw.rect(self.screen, (96, 64, 40), top, 2, border_radius=6)

        edge = int(14 * s)
        if fy > 0:
            strip = pygame.Rect(rect.left + int(4 * s), rect.bottom - edge,
                                rect.width - int(8 * s), edge - 2)
        elif fy < 0:
            strip = pygame.Rect(rect.left + int(4 * s), rect.top + 2,
                                rect.width - int(8 * s), edge - 2)
        elif fx > 0:
            strip = pygame.Rect(rect.right - edge, rect.top + int(4 * s),
                                edge - 2, rect.height - int(8 * s))
        else:
            strip = pygame.Rect(rect.left + 2, rect.top + int(4 * s),
                                edge - 2, rect.height - int(8 * s))
        pygame.draw.rect(self.screen, (104, 70, 44), strip, border_radius=4)

        plate = pygame.Rect(0, 0, int(80 * s), int(22 * s))
        if fy > 0:
            plate.midbottom = (rect.centerx, rect.bottom - int(3 * s))
        elif fy < 0:
            plate.midtop = (rect.centerx, rect.top + int(3 * s))
        elif fx > 0:
            plate.midright = (rect.right - int(3 * s), rect.centery)
        else:
            plate.midleft = (rect.left + int(3 * s), rect.centery)
        pygame.draw.rect(self.screen, (206, 170, 98), plate, border_radius=4)
        pygame.draw.rect(self.screen, (132, 98, 48), plate, 2, border_radius=4)
        draw_text(self.screen, "КАССА", get_font(13 * s, True), (84, 56, 22),
                  plate.center, "center")

        if fy:
            by = rect.top + int(16 * s) if fy > 0 else rect.bottom - int(16 * s)
            for i in range(3):
                draw_coin(self.screen, rect.centerx + (i - 1) * 13 * s, by,
                          max(4, int(7 * s)))
        else:
            bx = rect.left + int(16 * s) if fx > 0 else rect.right - int(16 * s)
            for i in range(3):
                draw_coin(self.screen, bx, rect.centery + (i - 1) * 13 * s,
                          max(4, int(7 * s)))

        front_visitor = self.front_ready()
        if front_visitor is not None and front_visitor.basket:
            items = front_visitor.basket[:3]
            perp = (-fy, fx)
            step = 34 * s
            start = -(len(items) - 1) * step / 2
            for i, (product, qty, _) in enumerate(items):
                cx = rect.centerx + perp[0] * (start + i * step)
                cy = rect.centery + perp[1] * (start + i * step)
                draw_product_icon(self.screen, product, cx, cy, 0.62 * s)

    # ── меню и интерфейс ────────────────────────────────────────────────────
    def draw_menu(self):
        self.update_view()
        s = self.world_scale
        self.screen.blit(self.bg_scaled,
                         (int(-self.view.x * s), int(-self.view.y * s)))
        overlay = pygame.Surface((CANVAS_W, CANVAS_H), pygame.SRCALPHA)
        overlay.fill((8, 7, 6, 165))
        self.screen.blit(overlay, (0, 0))

        options = []
        if has_save():
            options.append(("continue", "Продолжить", (108, 140, 96)))
        options.append(("new", "Новая игра", (108, 140, 96) if not options else (118, 92, 62)))
        options.append(("quit", "Выход", (118, 92, 62)))
        panel_h = 470 + (84 if len(options) == 3 else 0)
        panel = pygame.Rect(0, 0, 760, panel_h)
        panel.center = (CANVAS_W // 2, CANVAS_H // 2 - 20)
        shadow = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(shadow, (0, 0, 0, 130), shadow.get_rect(), border_radius=22)
        self.screen.blit(shadow, panel.move(10, 12))

        pygame.draw.rect(self.screen, (92, 64, 42), panel, border_radius=20)
        pygame.draw.rect(self.screen, (58, 40, 26), panel, 4, border_radius=20)
        inner = panel.inflate(-26, -26)
        pygame.draw.rect(self.screen, (238, 227, 204), inner, border_radius=14)
        pygame.draw.rect(self.screen, (150, 118, 78), inner, 2, border_radius=14)

        draw_text(self.screen, "ShopKeeper", get_font(88, True), (74, 48, 28),
                  (panel.centerx, panel.top + 96), "center")
        pygame.draw.line(self.screen, (168, 138, 96),
                         (panel.left + 90, panel.top + 158),
                         (panel.right - 90, panel.top + 158), 2)
        draw_text(self.screen, "средневековая лавка", get_font(26),
                  (122, 96, 70), (panel.centerx, panel.top + 176), "center")
        draw_text(self.screen, "WASD · E · B · R · Z · ЛКМ", get_font(17),
                  (150, 126, 96), (panel.centerx, panel.top + 216), "center")

        self.menu_buttons = []
        bx = panel.centerx - 150
        by = panel.top + 250
        for action, label, base in options:
            r = pygame.Rect(bx, by, 300, 66)
            pygame.draw.rect(self.screen, base, r, border_radius=12)
            pygame.draw.rect(self.screen, (74, 58, 40), r, 3, border_radius=12)
            draw_text(self.screen, label, get_font(27, True), (250, 246, 236),
                      r.center, "center")
            self.menu_buttons.append((action, r))
            by += 84

    def action_hint(self):
        if self.transition:
            return "", None
        if self.panel:
            return "закрыть меню", "Esc"
        if self.moving is not None:
            return "Z — поставить · R — поворот", "Z"
        if self.build:
            return "R — поворот · ЛКМ — поставить · B — выйти", "B"
        if not self.carrying and not self.offer_bought \
                and (self.player_pos - OFFER_POS).length() <= 120:
            if self.money >= OFFER_PRICE:
                return "купить лавку · %d з" % OFFER_PRICE, "E"
            return "нужно %d з" % OFFER_PRICE, None
        if self.desk is None and self.desk_inv > 0:
            return "поставь кассу", "B"
        if not self.tables() and self.table_inv > 0:
            return "расставь столы", "B"
        target = self.target()
        if self.carrying:
            if target and target[0] == "table":
                table = target[1]
                if table.product not in (None, self.carrying.product) and table.stock > 0:
                    return "здесь другой товар", None
                if table.free_space() <= 0:
                    return "стол полон", None
                return "выложить %s" % PRODUCTS[self.carrying.product]["name"].lower(), "E"
            if target and target[0] == "desk":
                return "принять товар", "E"
            return "отнеси к столу · Q — на пол", None
        if target is None:
            if not self.player_behind_desk() and self.desk is not None \
                    and dist_to_rect(self.player_pos, self.desk.rect()) <= 120:
                return "встань за прилавок", None
            if self.crates:
                return "возьми ящик у порога", None
            return "", None
        kind, obj = target
        if kind == "crate":
            return "поднять ящик: %s" % PRODUCTS[obj.product]["name"].lower(), "E"
        if kind == "desk":
            front = self.front_ready()
            if front is not None:
                return "принять товар · %d з" % front.basket_total(), "E"
            return "заказать товар", "E"
        name = PRODUCTS[obj.product]["name"] if obj.product else "стол"
        return "прилавок «%s»" % name, "E"

    def draw_hud(self):
        card = pygame.Rect(24, 20, 274, 108)
        card_surf = pygame.Surface(card.size, pygame.SRCALPHA)
        pygame.draw.rect(card_surf, (28, 23, 20, 210), card_surf.get_rect(), border_radius=14)
        pygame.draw.rect(card_surf, (96, 78, 58, 255), card_surf.get_rect(), 2, border_radius=14)
        self.screen.blit(card_surf, card.topleft)
        draw_coin(self.screen, card.left + 32, card.top + 34, 15)
        draw_text(self.screen, "%d з" % self.money, get_font(32, True), GOLD,
                  (card.left + 58, card.top + 16))
        pygame.draw.line(self.screen, (78, 64, 50), (card.left + 16, card.top + 60),
                         (card.right - 16, card.top + 60), 1)
        for i in range(5):
            fill = max(0.0, min(1.0, self.rating - i))
            draw_star(self.screen, card.left + 30 + i * 26, card.top + 82, 10, fill)
        draw_text(self.screen, "рейтинг %.1f" % self.rating, get_font(16, True),
                  (226, 206, 170), (card.right - 18, card.top + 82), "midright")

        info_y = card.bottom + 12
        if self.carrying:
            text = "в руках: %s · %d шт" % (
                PRODUCTS[self.carrying.product]["name"].lower(), self.carrying.qty)
            draw_text(self.screen, text, get_font(17), (222, 206, 176), (28, info_y))

        text, key = self.action_hint()
        if not text:
            return
        font = get_font(20, True)
        img = font.render(text, True, (246, 238, 222))
        width = img.get_width() + (74 if key else 44)
        pill = pygame.Rect(0, 0, width, 46)
        pill.center = (CANVAS_W // 2, 44)
        pill_surf = pygame.Surface(pill.size, pygame.SRCALPHA)
        pygame.draw.rect(pill_surf, (26, 21, 18, 220), pill_surf.get_rect(), border_radius=14)
        pygame.draw.rect(pill_surf, (104, 84, 62, 255), pill_surf.get_rect(), 2, border_radius=14)
        self.screen.blit(pill_surf, pill.topleft)
        tx = pill.left + 22
        if key:
            key_w = 46 if len(key) > 1 else 32
            key_rect = pygame.Rect(pill.left + 14, pill.top + 7, key_w, 32)
            pygame.draw.rect(self.screen, (228, 210, 170), key_rect, border_radius=7)
            pygame.draw.rect(self.screen, (120, 96, 64), key_rect, 2, border_radius=7)
            draw_text(self.screen, key, get_font(16, True), (52, 40, 30),
                      key_rect.center, "center")
            tx = key_rect.right + 14
        self.screen.blit(img, img.get_rect(midleft=(tx, pill.centery)))

    def draw_build_ui(self):
        self.palette_buttons = []
        bar = pygame.Rect(1178, 596, 390, 268)
        surf = pygame.Surface(bar.size, pygame.SRCALPHA)
        pygame.draw.rect(surf, (26, 21, 18, 230), surf.get_rect(), border_radius=16)
        pygame.draw.rect(surf, (112, 90, 66, 255), surf.get_rect(), 2, border_radius=16)
        self.screen.blit(surf, bar.topleft)

        draw_text(self.screen, "РАССТАНОВКА", get_font(15, True), (196, 176, 146),
                  (bar.left + 18, bar.top + 14))
        y = bar.top + 44
        for kind, label, count, key_hint in (
                ("desk", "Касса", self.desk_inv, "1"),
                ("table", "Стол", self.table_inv, "2")):
            r = pygame.Rect(bar.left + 14, y, bar.width - 28, 66)
            selected = self.build_kind == kind
            enabled = count > 0
            base = (108, 140, 96) if selected else ((74, 62, 50) if enabled else (52, 47, 41))
            pygame.draw.rect(self.screen, base, r, border_radius=10)
            pygame.draw.rect(self.screen, GOLD if selected else (110, 90, 68), r, 2,
                             border_radius=10)
            text_color = (250, 246, 236) if enabled else (116, 106, 96)
            draw_text(self.screen, label, get_font(20, True), text_color,
                      (r.left + 50, r.centery), "midleft")
            draw_text(self.screen, "× %d" % count, get_font(20, True),
                      text_color, (r.right - 20, r.centery), "midright")
            pygame.draw.rect(self.screen, (226, 208, 168),
                             (r.left + 12, r.centery - 14, 28, 28), border_radius=6)
            draw_text(self.screen, key_hint, get_font(15, True), (52, 40, 30),
                      (r.left + 26, r.centery), "center")
            self.palette_buttons.append({"rect": r, "kind": kind, "enabled": enabled})
            y += 76
        draw_text(self.screen, "R — поворот", get_font(14), (170, 154, 130),
                  (bar.left + 18, bar.bottom - 46))
        draw_text(self.screen, "ЛКМ — поставить · B — выйти", get_font(14),
                  (170, 154, 130), (bar.left + 18, bar.bottom - 26))

    def draw_panel(self):
        rect = self.panel_rect
        if rect is None:
            return
        overlay = pygame.Surface((CANVAS_W, CANVAS_H), pygame.SRCALPHA)
        overlay.fill((10, 8, 7, 165))
        self.screen.blit(overlay, (0, 0))
        shadow = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(shadow, (0, 0, 0, 120), shadow.get_rect(), border_radius=18)
        self.screen.blit(shadow, rect.move(8, 10))
        pygame.draw.rect(self.screen, PARCHMENT, rect, border_radius=16)
        pygame.draw.rect(self.screen, (120, 94, 66), rect, 3, border_radius=16)
        header = pygame.Rect(rect.left + 3, rect.top + 3, rect.width - 6, 100)
        pygame.draw.rect(self.screen, (86, 62, 42), header,
                         border_top_left_radius=14, border_top_right_radius=14)
        pygame.draw.line(self.screen, (120, 94, 66),
                         (rect.left + 3, header.bottom), (rect.right - 3, header.bottom), 2)

        if self.panel == "supply":
            title = "Поставки"
            subtitle = "Ящики с товаром и новые столы"
        else:
            table = self.panel_key
            name = PRODUCTS[table.product]["name"] if table.product else "пустой"
            title = "Прилавок: %s" % name
            subtitle = "Товар и цена"

        draw_text(self.screen, title, get_font(30, True), (244, 232, 208),
                  (rect.left + 28, rect.top + 20))
        draw_text(self.screen, subtitle, get_font(17), (206, 186, 156),
                  (rect.left + 28, rect.top + 62))

        rows = self.panel_rows()
        by = rect.top + 108
        for title_text, info, buttons in rows:
            draw_text(self.screen, title_text, get_font(22, True), INK,
                      (rect.left + 28, by + 14))
            draw_text(self.screen, info, get_font(18), INK_SOFT,
                      (rect.left + 28, by + 46))
            by += 78

        for button in self.panel_buttons:
            r = button["rect"]
            enabled = button["enabled"]
            if button["action"] == ("close",):
                base = (122, 92, 62)
                text_color = (245, 236, 218)
            else:
                base = (108, 140, 96) if enabled else (178, 168, 152)
                text_color = (250, 248, 240) if enabled else (122, 114, 102)
            pygame.draw.rect(self.screen, base, r, border_radius=8)
            pygame.draw.rect(self.screen, (86, 66, 46), r, 2, border_radius=8)
            draw_text(self.screen, button["text"], get_font(19, True), text_color,
                      r.center, "center")

    # ── цикл ────────────────────────────────────────────────────────────────
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 1.0 / 30.0)
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
            pygame.display.flip()
        self.save_game()
        pygame.quit()


def main():
    game = Game()
    game.run()


if __name__ == "__main__":
    main()
