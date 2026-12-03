#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Вахтёр дома: проверяет доступность сети (KeenDNS-адрес) и уведомляет в MAX.

Режимы:
    python watchdog.py          — обычная проверка (запускается по расписанию)
    python watchdog.py whoami   — показать, кто писал боту (найти свой user_id)

Все настройки приходят из переменных окружения:
    WATCH_URL    — адрес дома (KeenDNS), например https://grimori.keenetic.pro
    MAX_TOKEN    — токен твоего бота из MAX (секрет!)
    MAX_USER_ID  — твой user_id в MAX (можно оставить пустым для первого запуска)
    MAX_API_BASE — базовый адрес API MAX (по умолчанию platform-api.max.ru)
    STATE_FILE   — файл состояния (по умолчанию state.json)
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

WATCH_URL = os.environ.get("WATCH_URL", "").strip()
MAX_TOKEN = os.environ.get("MAX_TOKEN", "").strip()
MAX_USER_ID = os.environ.get("MAX_USER_ID", "").strip()
MAX_API_BASE = (os.environ.get("MAX_API_BASE") or "https://platform-api.max.ru").strip().rstrip("/")
STATE_FILE = os.environ.get("STATE_FILE", "state.json")
TIMEOUT = int(os.environ.get("TIMEOUT", "20"))


def check_home():
    """Возвращает (жив_ли_дом, причина). Любой HTTP-ответ считается 'жив'."""
    if not WATCH_URL:
        return False, "WATCH_URL не задан"
    try:
        req = urllib.request.Request(WATCH_URL, headers={"User-Agent": "home-watchdog/1.0"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return True, f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        # Сервер ответил, даже если с ошибкой — сеть и роутер живы
        return True, f"HTTP {e.code}"
    except Exception as e:  # таймаут, DNS, отказ в соединении — всё это 'не жив'
        return False, str(e)[:120]


def max_post(path, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        MAX_API_BASE + path,
        data=data,
        method="POST",
        headers={"Authorization": MAX_TOKEN, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def max_get(path):
    req = urllib.request.Request(MAX_API_BASE + path, headers={"Authorization": MAX_TOKEN})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read())


def send(text):
    """Отправить сообщение в MAX. Без токена/user_id — просто печатаем в лог."""
    print("MSG:", text)
    if not MAX_TOKEN:
        print("(токен не задан — только печать в лог)")
        return
    if not MAX_USER_ID:
        print("(MAX_USER_ID не задан — только печать в лог)")
        return
    try:
        max_post(f"/messages?user_id={MAX_USER_ID}", {"text": text})
    except Exception as e:
        print("ОШИБКА отправки в MAX:", str(e)[:200])


def whoami():
    """Найти свой user_id: нажми 'Начать' в чате бота и запусти этот режим."""
    if not MAX_TOKEN:
        print("Задай MAX_TOKEN, потом запускай whoami")
        return
    try:
        data = max_get("/updates?update_types=message_created,bot_started&limit=20")
    except Exception:
        data = max_get("/updates?limit=20")
    found = False
    for u in data.get("updates", []):
        msg = u.get("message") or {}
        sender = msg.get("sender") or {}
        uid = sender.get("user_id") or sender.get("userId")
        if uid:
            found = True
            print(f"ПИСАЛ БОТУ: user_id={uid}  имя={sender.get('name') or sender.get('username') or '?'}")
    if not found:
        print("Никто ещё не писал боту. Открой в MAX чат со своим ботом, нажми 'Начать' или напиши что-нибудь, потом запусти whoami снова.")


def local_time(ts):
    try:
        from zoneinfo import ZoneInfo
        return time.strftime("%H:%M", time.localtime(ts, ZoneInfo("Europe/Moscow")))
    except Exception:
        return time.strftime("%H:%M", time.gmtime(ts + 3 * 3600))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "whoami":
        whoami()
        return

    if not WATCH_URL:
        print("WATCH_URL не задан — выходим")
        return

    alive, info = check_home()
    now_ts = int(time.time())

    if not MAX_USER_ID:
        # первый запуск: подсказываем свой user_id, чтобы вписать его в секреты
        print(f"Сейчас дом: {'в сети' if alive else 'НЕдоступен'} ({info})")
        whoami()
        return

    state = {"status": None, "down_since": None}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            pass

    prev_status = state.get("status")
    down_since = state.get("down_since")

    if prev_status is None:
        # первый запуск: фиксируем состояние, сообщаем разово
        if alive:
            send(f"👋 Вахтёр запущен. Дом: в сети ({info}).")
        else:
            send(f"👋 Вахтёр запущен. Дом сейчас НЕдоступен ({info}).")
        state = {"status": "UP" if alive else "DOWN",
                 "down_since": None if alive else now_ts}
    elif alive:
        if prev_status == "DOWN" and down_since:
            mins = max(1, (now_ts - down_since) // 60)
            send(f"✅ Дом вернулся в сеть в {local_time(now_ts)}. Недоступен был ~{mins} мин "
                 f"(с {local_time(down_since)}).")
        state = {"status": "UP", "down_since": None}
    else:
        if prev_status != "DOWN":
            send(f"🚨 Дом недоступен в {local_time(now_ts)}: {WATCH_URL} не отвечает ({info}).")
            state = {"status": "DOWN", "down_since": now_ts}
        # если и так был DOWN — ничего не шлём, не спамим

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    print(f"Состояние: {'UP' if alive else 'DOWN'} ({info}); сохранено в {STATE_FILE}")


if __name__ == "__main__":
    main()
