"""Пример игры для GameHub. Запускается внешним Python отдельным процессом.

Содержимое игры живёт в своей папке и не влияет на зависимости лаунчера.
"""
import argparse
import os
import sys
import time


def main() -> int:
    parser = argparse.ArgumentParser(description="Пример игры GameHub")
    parser.add_argument("--demo", action="store_true", help="Демонстрационный режим (из паспорта)")
    args = parser.parse_args()

    print("== Hello from GameHub sample game ==")
    print(f"Python path: {sys.executable}")
    print(f"Рабочая папка: {os.getcwd()}")
    print(f"Flags: demo={args.demo}, GAMEHUB_DEMO={os.environ.get('GAMEHUB_DEMO')}")

    for i in range(3):
        print(f"tick {i}")
        time.sleep(1)

    print("Игра завершилась успешно (код 0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
# test