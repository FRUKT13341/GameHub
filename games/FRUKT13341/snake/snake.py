import math
import random
import sys

import pygame

CELL = 25
COLS, ROWS = 30, 20
WIDTH, HEIGHT = COLS * CELL, ROWS * CELL
FPS = 60
MOVE_EVERY = 6
BORDER = 3

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GRAY = (140, 140, 140)
DARK = (70, 70, 70)
GOLD = (255, 215, 0)
RED = (230, 50, 50)

UNLOCK_GOLDEN = 20
UNLOCK_WALLS = 35
UNLOCK_EXPLOSIVE = 55
THRESHOLDS = [UNLOCK_GOLDEN, UNLOCK_WALLS, UNLOCK_EXPLOSIVE]
ACTIVE_COLORS = [GOLD, WHITE, RED]

GOLDEN_CHANCE = 0.25
EXPLOSIVE_CHANCE = 0.25
WALL_COUNT = 3
WALL_MIN = 3
WALL_MAX = 5
EXPLOSION_SIZE = 4
EXPLOSION_DURATION = 0.35

MENU = "menu"
SETTINGS = "settings"
PLAYING = "playing"
GAMEOVER = "gameover"


def menu_items():
    return ["ИГРАТЬ", "НАСТРОЙКИ ЗАБЕГА", "ВЫЙТИ"]


class Food:
    __slots__ = ("pos", "kind", "timer")

    def __init__(self, pos, kind="normal", timer=None):
        self.pos = pos
        self.kind = kind
        self.timer = timer


class Snake:
    def __init__(self):
        start_x = COLS // 2
        start_y = ROWS // 2
        self.body = [(start_x, start_y), (start_x - 1, start_y), (start_x - 2, start_y)]
        self.direction = (1, 0)
        self.next_direction = (1, 0)
        self.queue = []
        self.grow = False

    def turn(self, direction):
        if len(self.queue) < 2:
            self.queue.append(direction)

    def move(self):
        while self.queue:
            d = self.queue.pop(0)
            if (d[0] * -1, d[1] * -1) != self.direction:
                self.next_direction = d
                break
        self.direction = self.next_direction
        head = self.body[0]
        new_head = (head[0] + self.direction[0], head[1] + self.direction[1])
        self.body.insert(0, new_head)
        if self.grow:
            self.grow = False
        else:
            self.body.pop()

    def collides(self, walls=()):
        head = self.body[0]
        if head[0] < 0 or head[0] >= COLS or head[1] < 0 or head[1] >= ROWS:
            return True
        if head in walls:
            return True
        if head in self.body[1:]:
            return True
        return False

    def draw(self, screen):
        for x, y in self.body:
            rect = pygame.Rect(x * CELL, y * CELL, CELL, CELL)
            pygame.draw.rect(screen, WHITE, rect, border_radius=6)
            pygame.draw.rect(screen, BLACK, rect, 1, border_radius=6)
        head = self.body[0]
        cx = head[0] * CELL + CELL // 2
        cy = head[1] * CELL + CELL // 2
        pygame.draw.circle(screen, BLACK, (cx, cy), 4)


def explosion_cells(center, size=EXPLOSION_SIZE):
    cx, cy = center
    x0 = cx - size // 2
    y0 = cy - size // 2
    return {
        (x, y)
        for x in range(x0, x0 + size)
        for y in range(y0, y0 + size)
        if 0 <= x < COLS and 0 <= y < ROWS
    }


def pick_kind(golden_on, explosive_on):
    if explosive_on and random.random() < EXPLOSIVE_CHANCE:
        return "explosive"
    if golden_on and random.random() < GOLDEN_CHANCE:
        return "golden"
    return "normal"


def spawn_food(snake, foods, walls, golden_on, explosive_on):
    occupied = set(snake.body)
    occupied.update(f.pos for f in foods)
    occupied.update(walls)
    free = [(x, y) for x in range(COLS) for y in range(ROWS) if (x, y) not in occupied]
    if not free:
        return None
    pos = random.choice(free)
    kind = pick_kind(golden_on, explosive_on)
    timer = random.uniform(5.0, 8.0) if kind == "explosive" else None
    return Food(pos, kind, timer)


def spawn_walls(snake, foods, count=WALL_COUNT):
    occupied = set(snake.body)
    occupied.update(f.pos for f in foods)
    segments = []
    head = snake.body[0]
    attempts = 0
    while len(segments) < count and attempts < 1000:
        attempts += 1
        length = random.randint(WALL_MIN, WALL_MAX)
        if random.random() < 0.5:
            x0 = random.randrange(COLS - length + 1)
            y0 = random.randrange(ROWS)
            cells = [(x0 + i, y0) for i in range(length)]
        else:
            x0 = random.randrange(COLS)
            y0 = random.randrange(ROWS - length + 1)
            cells = [(x0, y0 + i) for i in range(length)]
        cellset = set(cells)
        if cellset & occupied:
            continue
        if any(abs(x - head[0]) + abs(y - head[1]) <= 4 for x, y in cells):
            continue
        segments.append(cells)
        occupied |= cellset
    return segments


def present(screen, game_surf):
    screen.blit(game_surf, (0, 0))
    pygame.display.flip()


def draw_button(screen, font, text, center, selected):
    txt = font.render(text, True, BLACK if selected else WHITE)
    rect = txt.get_rect(center=center)
    box = rect.inflate(28, 14)
    pygame.draw.rect(screen, WHITE, box, 0 if selected else 2, border_radius=8)
    if selected:
        pygame.draw.rect(screen, WHITE, box, 2, border_radius=8)
    screen.blit(txt, rect)
    return box


def draw_menu(screen, fonts, index):
    font_title, font_menu, font_small = fonts
    items = menu_items()

    title = font_title.render("ЗМЕЙКА", True, WHITE)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, 130)))

    rects = []
    y = 250
    for i, item in enumerate(items):
        box = draw_button(screen, font_menu, item, (WIDTH // 2, y), i == index)
        rects.append(box)
        y += 80

    return rects


def draw_lock(screen, cx, cy):
    body = pygame.Rect(cx - 11, cy - 2, 22, 17)
    pygame.draw.rect(screen, WHITE, body, border_radius=3)
    pygame.draw.arc(screen, WHITE, pygame.Rect(cx - 9, cy - 14, 18, 20), 0, math.pi, 3)


def draw_modifier_icon(screen, fonts, index, center, locked, active, selected):
    font_small = fonts[2]
    cx, cy = center
    box = pygame.Rect(0, 0, 96, 96)
    box.center = center
    pygame.draw.rect(screen, WHITE if selected else DARK, box, 2, border_radius=14)

    if locked:
        color = (55, 55, 55)
    elif active:
        color = ACTIVE_COLORS[index]
    else:
        color = GRAY

    if index == 0:
        pygame.draw.circle(screen, color, (cx, cy - 2), 20)
        pygame.draw.line(screen, color, (cx, cy - 22), (cx + 9, cy - 30), 3)
    elif index == 1:
        rect = pygame.Rect(0, 0, 50, 24)
        rect.center = (cx, cy)
        pygame.draw.rect(screen, color, rect, border_radius=4)
        pygame.draw.line(screen, BLACK, (rect.left + 8, rect.centery), (rect.right - 8, rect.centery), 2)
        pygame.draw.line(
            screen,
            BLACK,
            (rect.centerx, rect.top + 4),
            (rect.centerx, rect.centery - 2),
            2,
        )
        pygame.draw.line(
            screen,
            BLACK,
            (rect.centerx - 12, rect.centery + 2),
            (rect.centerx - 12, rect.bottom - 4),
            2,
        )
        pygame.draw.line(
            screen,
            BLACK,
            (rect.centerx + 12, rect.centery + 2),
            (rect.centerx + 12, rect.bottom - 4),
            2,
        )
    else:
        pygame.draw.circle(screen, color, (cx, cy - 2), 18)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            pygame.draw.line(
                screen,
                color,
                (cx + dx * 24, cy - 2 + dy * 24),
                (cx + dx * 30, cy - 2 + dy * 30),
                3,
            )

    if locked:
        draw_lock(screen, cx, cy + 12)

    number = font_small.render(str(THRESHOLDS[index]), True, WHITE)
    screen.blit(number, number.get_rect(center=(cx, box.bottom + 24)))


def draw_settings(screen, fonts, unlocked, enabled, index):
    font_title, font_menu, font_small = fonts

    title = font_menu.render("НАСТРОЙКИ ЗАБЕГА", True, WHITE)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, 80)))

    spacing = 130
    start_x = WIDTH // 2 - spacing
    y = HEIGHT // 2 - 15
    for i in range(3):
        threshold = THRESHOLDS[i]
        draw_modifier_icon(
            screen,
            fonts,
            i,
            (start_x + i * spacing, y),
            not unlocked[threshold],
            enabled[threshold],
            i == index,
        )

    arrow = font_title.render("<", True, BLACK)
    back_rect = arrow.get_rect(center=(WIDTH - 45, 40))
    pygame.draw.rect(screen, WHITE, back_rect.inflate(24, 24), 0, border_radius=10)
    pygame.draw.rect(screen, WHITE, back_rect.inflate(24, 24), 2, border_radius=10)
    screen.blit(arrow, back_rect)
    return back_rect


def draw_walls(screen, segments):
    for seg in segments:
        for x, y in seg:
            rect = pygame.Rect(x * CELL, y * CELL, CELL, CELL)
            pygame.draw.rect(screen, GRAY, rect)


def draw_foods(screen, foods, game_time):
    for f in foods:
        cx = f.pos[0] * CELL + CELL // 2
        cy = f.pos[1] * CELL + CELL // 2
        r = CELL // 2 - 2
        if f.kind == "golden":
            pygame.draw.circle(screen, GOLD, (cx, cy), r)
            pygame.draw.circle(screen, WHITE, (cx, cy), r, 2)
        elif f.kind == "explosive":
            intensity = 0.5 + 0.5 * math.sin(game_time * 2.5)
            color = (255, int(255 * (1 - intensity)), int(255 * (1 - intensity)))
            pygame.draw.circle(screen, color, (cx, cy), r)
        else:
            pygame.draw.circle(screen, WHITE, (cx, cy), r)


def draw_explosions(screen, explosions):
    for e in explosions:
        for x, y in e["cells"]:
            rect = pygame.Rect(x * CELL, y * CELL, CELL, CELL)
            pygame.draw.rect(screen, RED, rect, border_radius=4)


def draw_world(screen, snake, foods, wall_blocks, explosions, game_time):
    draw_walls(screen, wall_blocks)
    snake.draw(screen)
    draw_foods(screen, foods, game_time)
    draw_explosions(screen, explosions)


def main():
    global screen
    pygame.init()
    pygame.mouse.set_visible(False)
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("Змейка")
    clock = pygame.time.Clock()

    font_title = pygame.font.SysFont("consolas", 72)
    font_menu = pygame.font.SysFont("consolas", 36)
    font_small = pygame.font.SysFont("consolas", 20)
    fonts = (font_title, font_menu, font_small)
    game_surf = pygame.Surface((WIDTH, HEIGHT))

    state = MENU
    menu_index = 0
    settings_index = 0

    unlocked = {UNLOCK_GOLDEN: False, UNLOCK_WALLS: False, UNLOCK_EXPLOSIVE: False}
    enabled = {UNLOCK_GOLDEN: False, UNLOCK_WALLS: False, UNLOCK_EXPLOSIVE: False}

    snake = Snake()
    foods = []
    score = 0
    paused = False
    tick = 0
    running = True

    game_time = 0.0
    wall_blocks = []
    wall_cells = set()
    explosions = []
    notifications = []

    def start_game():
        nonlocal snake, foods, score, paused, tick, state
        nonlocal wall_blocks, wall_cells, explosions, notifications, game_time
        snake = Snake()
        foods = []
        wall_blocks = []
        wall_cells = set()
        explosions = []
        notifications = []
        game_time = 0.0
        score = 0
        paused = False
        tick = 0
        if enabled[UNLOCK_WALLS]:
            wall_blocks = spawn_walls(snake, foods)
            for seg in wall_blocks:
                wall_cells.update(seg)
        f = spawn_food(
            snake, foods, wall_cells, enabled[UNLOCK_GOLDEN], enabled[UNLOCK_EXPLOSIVE]
        )
        if f:
            foods.append(f)
        state = PLAYING

    def activate_menu():
        nonlocal state, running, settings_index
        if menu_index == 0:
            start_game()
        elif menu_index == 1:
            settings_index = 0
            state = SETTINGS
        elif menu_index == 2:
            running = False

    while running:
        dt = min(clock.tick(FPS) / 1000.0, 0.1)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                if state == MENU:
                    if event.key in (pygame.K_w, pygame.K_UP):
                        menu_index = (menu_index - 1) % len(menu_items())
                    elif event.key in (pygame.K_s, pygame.K_DOWN):
                        menu_index = (menu_index + 1) % len(menu_items())
                    elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
                        activate_menu()

                elif state == SETTINGS:
                    if event.key in (pygame.K_a, pygame.K_LEFT, pygame.K_w, pygame.K_UP):
                        settings_index = (settings_index - 1) % 3
                    elif event.key in (pygame.K_d, pygame.K_RIGHT, pygame.K_s, pygame.K_DOWN):
                        settings_index = (settings_index + 1) % 3
                    elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
                        threshold = THRESHOLDS[settings_index]
                        if unlocked[threshold]:
                            enabled[threshold] = not enabled[threshold]
                    elif event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                        state = MENU

                elif state == PLAYING:
                    if event.key == pygame.K_SPACE:
                        paused = not paused
                        tick = 0
                    elif event.key == pygame.K_ESCAPE:
                        state = MENU
                    elif event.key in (pygame.K_w, pygame.K_UP):
                        snake.turn((0, -1))
                    elif event.key in (pygame.K_s, pygame.K_DOWN):
                        snake.turn((0, 1))
                    elif event.key in (pygame.K_a, pygame.K_LEFT):
                        snake.turn((-1, 0))
                    elif event.key in (pygame.K_d, pygame.K_RIGHT):
                        snake.turn((1, 0))

                elif state == GAMEOVER:
                    if event.key == pygame.K_r:
                        start_game()
                    elif event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
                        state = MENU

        if state == PLAYING and not paused:
            game_time += dt
            notifications = [n for n in notifications if n[1] > game_time]
            explosions = [e for e in explosions if e["until"] > game_time]

            for f in list(foods):
                if f.kind == "explosive" and f.timer is not None:
                    f.timer -= dt
                    if f.timer <= 0:
                        foods.remove(f)
                        ex_cells = explosion_cells(f.pos)
                        explosions.append(
                            {"cells": ex_cells, "until": game_time + EXPLOSION_DURATION}
                        )
                        foods[:] = [g for g in foods if g.pos not in ex_cells]
                        if wall_blocks:
                            kept_blocks = []
                            for seg in wall_blocks:
                                kept = [c for c in seg if c not in ex_cells]
                                if kept:
                                    kept_blocks.append(kept)
                            wall_blocks[:] = kept_blocks
                            wall_cells.clear()
                            for seg in wall_blocks:
                                wall_cells.update(seg)
                        if any(seg in ex_cells for seg in snake.body):
                            state = GAMEOVER
                            break

            if state == PLAYING:
                tick += 1
                if tick >= MOVE_EVERY:
                    tick = 0
                    snake.move()
                    if snake.collides(wall_cells):
                        state = GAMEOVER
                    else:
                        for f in list(foods):
                            if snake.body[0] == f.pos:
                                foods.remove(f)
                                snake.grow = True
                                score += 5 if f.kind == "golden" else 1

                        for threshold in THRESHOLDS:
                            if score >= threshold and not unlocked[threshold]:
                                unlocked[threshold] = True
                                notifications.append(
                                    ("ОТКРЫТ МОДИФИКАТОР!", game_time + 2.5)
                                )

                if state == PLAYING:
                    max_foods = 1 + score // 20
                    while len(foods) < max_foods:
                        nf = spawn_food(
                            snake,
                            foods,
                            wall_cells,
                            enabled[UNLOCK_GOLDEN],
                            enabled[UNLOCK_EXPLOSIVE],
                        )
                        if nf is None:
                            break
                        foods.append(nf)

        game_surf.fill(BLACK)
        pygame.draw.rect(game_surf, WHITE, (0, 0, WIDTH, HEIGHT), BORDER)

        if state == MENU:
            draw_menu(game_surf, fonts, menu_index)

        elif state == SETTINGS:
            draw_settings(game_surf, fonts, unlocked, enabled, settings_index)

        elif state == PLAYING:
            draw_world(game_surf, snake, foods, wall_blocks, explosions, game_time)
            text = font_small.render(f"Счёт: {score}", True, WHITE)
            game_surf.blit(text, (12, 12))
            y = 54
            for message, _ in notifications:
                note = font_menu.render(message, True, WHITE)
                game_surf.blit(note, note.get_rect(center=(WIDTH // 2, y)))
                y += 40
            if paused:
                pause = font_title.render("ПАУЗА", True, WHITE)
                game_surf.blit(pause, pause.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 30)))
                hint = font_small.render("ПРОБЕЛ — продолжить", True, GRAY)
                game_surf.blit(hint, hint.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 20)))

        elif state == GAMEOVER:
            draw_world(game_surf, snake, foods, wall_blocks, explosions, game_time)
            over = font_title.render("ИГРА ОКОНЧЕНА", True, WHITE)
            game_surf.blit(over, over.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 40)))
            result = font_menu.render(f"Счёт: {score}", True, WHITE)
            game_surf.blit(result, result.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 15)))
            hint = font_small.render("R — заново, ESC — меню", True, GRAY)
            game_surf.blit(hint, hint.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 70)))

        present(screen, game_surf)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()