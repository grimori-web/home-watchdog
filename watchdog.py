#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Вахтёр дома: проверяет доступность сети (KeenDNS-адрес) и уведомляет в мессенджер.

Каналы уведомлений (выбирается автоматически по заданным переменным):
    Telegram: TELEGRAM_TOKEN + TELEGRAM_CHAT_ID
    MAX:      MAX_TOKEN + MAX_USER_ID

Режимы:
    python watchdog.py          — обычная проверка (запускается по расписанию)
    python watchdog.py whoami   — показать, кто писал боту (найти свой chat_id/user_id)

Все настройки приходят из переменных окружения:
    WATCH_URL    — адрес дома (KeenDNS), например https://grimori.keenetic.pro
    TELEGRAM_TOKEN  — токен бота из BotFather (секрет!)
    TELEGRAM_CHAT_ID — твой chat_id в Telegram (можно не задавать для первого запуска)
    MAX_TOKEN    — токен бота из MAX (секрет!), если используешь MAX
    MAX_USER_ID  — твой user_id в MAX, если используешь MAX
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
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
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


# ---------------- канал: Telegram ----------------

def telegram_send(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = json.dumps({"chat_id": int(TELEGRAM_CHAT_ID), "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        resp.read()


def telegram_whoami():
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
        data = json.loads(resp.read())
    found = False
    for upd in data.get("result", []):
        msg = upd.get("message")
        if not msg:
            continue
        chat_id = msg["chat"]["id"]
        frm = msg.get("from") or {}
        who = frm.get("username") or frm.get("first_name") or "?"
        found = True
        print(f"ПИСАЛ БОТУ: chat_id={chat_id}  имя={who}")
    if not found:
        print("Никто ещё не писал боту. Открой чат со своим ботом в Telegram, нажми 'Старт' или напиши что-нибудь, потом запусти whoami снова.")


# ---------------- канал: MAX ----------------

def max_send(text):
    url = f"{MAX_API_BASE}/messages?user_id={MAX_USER_ID}"
    data = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Authorization": MAX_TOKEN,
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        resp.read()


def max_whoami():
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
        print("Никто ещё не писал боту. Открой чат со своим ботом, нажми 'Начать', потом запусти whoami снова.")


def max_get(path):
    req = urllib.request.Request(MAX_API_BASE + path, headers={"Authorization": MAX_TOKEN})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read())


# ---------------- общий диспетчер ----------------

def channel():
    if TELEGRAM_TOKEN:
        return "telegram"
    if MAX_TOKEN:
        return "max"
    return None


def send(text):
    """Отправить сообщение в выбранный канал. Без настроек — печать в лог."""
    print("MSG:", text)
    ch = channel()
    if not ch:
        print("(канал не задан — только печать в лог)")
        return
    try:
        if ch == "telegram":
            if not TELEGRAM_CHAT_ID:
                print("(TELEGRAM_CHAT_ID не задан — только печать в лог)")
                return
            telegram_send(text)
        else:
            if not MAX_USER_ID:
                print("(MAX_USER_ID не задан — только печать в лог)")
                return
            max_send(text)
    except Exception as e:
        print("ОШИБКА отправки:", str(e)[:200])


def whoami():
    ch = channel()
    if not ch:
        print("Задай TELEGRAM_TOKEN (или MAX_TOKEN), потом запускай whoami")
        return
    if ch == "telegram":
        telegram_whoami()
    else:
        max_whoami()


def local_time(ts):
    try:
        from zoneinfo import ZoneInfo
        return time.strftime("%H:%M", time.localtime(ts, ZoneInfo("Europe/Moscow")))
    except Exception:
        return time.strftime("%H:%M", time.gmtime(ts + 3 * 3600))


def _recipient_ok(value):
    """Проверка адресата: должно быть натуральное число (заглушки вроде '0' не считаются)."""
    try:
        return int(str(value).strip()) > 0
    except (TypeError, ValueError):
        return False


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("whoami", "test"):
        if sys.argv[1] == "test":
            if not channel():
                print("Канал не задан — заполните токены в секретах")
                return
            send("🔔 Тест вахтёра: связь с GitHub есть, канал уведомлений работает. Дом на связи.")
        else:
            whoami()
        return

    if not WATCH_URL:
        print("WATCH_URL не задан — выходим")
        return

    alive, info = check_home()
    now_ts = int(time.time())

    ch = channel()
    recipient_ok = _recipient_ok(TELEGRAM_CHAT_ID) if ch == "telegram" else _recipient_ok(MAX_USER_ID)
    if ch and not recipient_ok:
        # первый запуск: подсказываем свой chat_id/user_id, чтобы вписать в секреты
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
