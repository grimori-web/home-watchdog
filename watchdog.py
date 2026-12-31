#!/usr/bin/env python3
# v5.16 (31.12.2026): счётчик «сбой API» — после API_FAIL_PUSH_AFTER прогонов подряд без чтения
# home-state.json вахтёр пушит «слеп» вместо молчаливого пропуска (инцидент 30.12: GH_TOKEN пуст).
# v5.15 (24.12.2026): распределение ролей с wake-report v3.6 — свет теперь публикует
# роутер (ntfy + письмо в outbox с маркером [ntfy:ok]/[ntfy:fail]); вахтёр — внешний
# свидетель, а не дубль:
# (a) process_mail(): письма с маркером [ntfy:ok] НЕ дублируются в Telegram (ntfy уже
#     доставил на телефон), но квитуются как доставленные — строка не потеряется и не
#     повторится; [ntfy:fail] и письма без маркера доставляются как раньше (маркер из
#     текста перед отправкой убирается);
# (b) свет-алармы сверяются с mail-outbox: если роутер уже доложил «Свет отрублен» /
#     «Свет вернулся» / «Свет тоже вернулся» не более 30 мин до детекции вахтёром
#     (роутер докладывает сразу, вахтёр — после порога в 2 пуша home-state), свой пуш
#     не дублируем — состояние фиксируется событием с reason via_outbox; если outbox
#     не читается или доклада нет — вахтёр действует как раньше: дубль возможен только
#     при сбое чтения outbox, потеря сообщения — невозможна.
# v5.11 (12.12.2026): аудит 12.12, этап B-4 — пульс: недоставка отчёта красит workflow
# (exit 1); состояние и отчёты коммитятся даже при провале (yml, if: !cancelled()).
# v5.10 (12.12.2026): аудит 12.12, этап B-3 — MAX_API_BASE ограничен allowlist'ом
# hostname (platform-api.max.ru): токен MAX не уходит на подменённый хост.
# v5.9 (12.12.2026): аудит 12.12, этап B-2 — режим test проверяет доставку:
# недоставка тестового сообщения = exit 1, зелёный workflow при сломанной доставке исключён.
# v5.8 (12.12.2026): аудит 12.12, этап B-1 — local_time() без исключения на каждом
# вызове (datetime.fromtimestamp + ZoneInfo); fallback gmtime+3ч остаётся страховкой.
# v5.7 (12.12.2026): аудит 12.12, этап 4 — квитанция почты стала счётной...
# доставленных строк с этим id. Коллизия id (две строки в одну секунду, аудит 12.12)
# больше не приводит к потере: сбой одной строки не квитирует другую. Формат id
# роутера не важен: принимаются и старый «ts», и будущий «ts-счётчик».
# v5.6 (12.12.2026): аудит 12.12, часть 2 — process_mail(): сбой чтения mail-ack.json
# НЕ считается пустой квитанцией (иначе пересыл дублировал бы уже доставленное);
# pulse(): неудачная доставка отчёта фиксируется событием TG_FAIL вместо тихого успеха.
# v5.5 (12.12.2026): аудит надёжности — valid_timestamp() против ts из будущего и мусора
# (home-state / monitor-state / свет больше не считаются «свежими» при сбитых часах);
# send() без настроенного канала или адресата = недоставка (False), а не успех;
# max_send() проверяет тело ответа (пустой / не-JSON = недоставка, повтор);
# MAX_API_BASE принимается только https без логина/пароля (токен MAX не утекает на чужой хост).
# v5.4 (08.12.2026): почтовый ящик — process_mail() в конце прогона: читает mail-outbox.txt
# (исходящие роутера, строки «<unix_ts>|<текст>»), доставляет недоставленное в канал и пишет
# квитанцию mail-ack.json {"read":[...]} (до 500 последних id; git-пуш увезёт её в репо).
# Владение файлами: outbox пишет только роутер, квитанцию — только вахтёр; гонок нет.
# Недоставленное не квитуется — повтор на следующем прогоне. Почта — ПОСЛЕ тревожной логики.
# v5.3 (08.12.2026): send() разбирает тело ответа канала (ok=false = недоставка, повтор);
# «✅ вернулся» получил сквозной повтор (up_notify_pending); тихие выходы при пустых секретах
# стали sys.exit(1); счётчики пишутся до раннего save; LIGHT_STALE при протухшей самопроверке.
# v5.2 (07.12.2026): гарантия доставки — send() 3 попытки с паузами, критичные сообщения
# (аларм DOWN, свет, heartbeat, сервер, «вернулся») повторяются каждым прогоном, пока не дойдут;
# событие TG_FAIL в журнале; подавление «путь» корректно снимается, если дом помер при живом пути.
# v5.1 (07.12.2026): крон 5→3 мин (workflow), FAIL_THRESHOLD 4→7 (та же задержка тревоги ~21 мин),
# световой порог = 2 РАЗНЫХ пуша home-state (ответ о свете ~5–9 мин вместо 15–20).
# v5 (07.12.2026): атомарная запись state.json (tmp+replace), контроль повреждённого state,
# обрезка длительностей пульса по окну 7 дней, время НАЧАЛА простоя в перечне,
# продолжающиеся простои от границы окна, причина «питание» не ставится, если сеть легла раньше света.
# -*- coding: utf-8 -*-
"""
Вахтёр дома: проверяет доступность сети (KeenDNS) и классифицирует события.

Уведомления (канал выбирается автоматически по заданным секретам):
    Telegram: TELEGRAM_TOKEN + TELEGRAM_CHAT_ID
    MAX:      MAX_TOKEN + MAX_USER_ID

Режимы:
    python watchdog.py          — обычная проверка (по расписанию, каждые 3 минуты)
    python watchdog.py test     — тест доставки сообщения
    python watchdog.py whoami   — показать, кто писал боту (найти chat_id/user_id)
    python watchdog.py pulse    — недельный отчёт: сеть (падения/простой), свет и мигания релея

Переменные окружения:
    WATCH_URL    — адрес дома (KeenDNS), например https://grimori.keenetic.pro
    TELEGRAM_TOKEN  — токен бота из BotFather
    TELEGRAM_CHAT_ID — твой chat_id в Telegram
    MAX_TOKEN / MAX_USER_ID — канал MAX (альтернатива)
    MAX_API_BASE — базовый адрес API MAX (по умолчанию platform-api.max.ru)
    STATE_FILE   — файл состояния (state.json)
    EVENTS_FILE  — журнал событий (events.log)
    FAIL_THRESHOLD — сколько неудачных проверок ПОДРЯД (в разных запусках) нужно,
                   чтобы поднять 🚨 (по умолчанию 7 ≈ 21 мин). Более короткие
                   сбои («мигания» релея) пишутся в журнал как BLIP без тревоги.

    --- слой «датчик света» (необязательно) ---
    Источник света — самопроверка роутера (wake-report пушит home-state.json каждые 5 минут,
    поле light: on/off — ndmc видит Станцию 3 в ассоциациях изнутри). НИКАКИХ входов по паролю
    из гитхаба: каждые 5 минут из Actions не входить на роутер (RCI-слой убран 05.12 — в журнале
    роутера сыпались входы с разных IP раннеров GitHub). Внешняя проверка достижимости дома
    (GET-запрос без авторизации) остаётся — это независимое свидетельство снаружи.
    LIGHT_THRESHOLD — антидребезг: сколько проверок подряд свет «off» считать отключением (~15 мин).
    LIGHT_STATE_MAX_AGE — до какого возраста самопроверка считается свежим источником света (сек, 900=15 мин).
"""

import json
import re
import base64
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

WATCH_URL = os.environ.get("WATCH_URL", "").strip()
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
MAX_TOKEN = os.environ.get("MAX_TOKEN", "").strip()
MAX_USER_ID = os.environ.get("MAX_USER_ID", "").strip()
MAX_API_BASE = (os.environ.get("MAX_API_BASE") or "https://platform-api.max.ru").strip().rstrip("/")
# Токен MAX отправляется на этот адрес: подмена хоста означала бы утечку секрета.
# Барьер (аудит 12.12): https, без логина/пароля, hostname только platform-api.max.ru.
_base_url = urllib.parse.urlparse(MAX_API_BASE)
if _base_url.scheme != "https" or _base_url.username or _base_url.password \
        or _base_url.hostname != "platform-api.max.ru":
    print(f"ОШИБКА конфигурации: MAX_API_BASE должен быть https://platform-api.max.ru "
          f"без логина/пароля, получено: {MAX_API_BASE}")
STATE_FILE = os.environ.get("STATE_FILE", "state.json")
EVENTS_FILE = os.environ.get("EVENTS_FILE", "events.log")
TIMEOUT = int(os.environ.get("TIMEOUT", "20"))

LIGHT_THRESHOLD = int(os.environ.get("LIGHT_THRESHOLD", "2"))  # РАЗНЫХ пуша home-state подряд (3 мин между пушами)
LIGHT_STATE_MAX_AGE = int(os.environ.get("LIGHT_STATE_MAX_AGE", "1200"))  # сек; свежесть самопроверки как источника света (зеркало Forgejo синк 10 мин — порог 20 мин)
PULSE_ROTATE = os.environ.get("PULSE_ROTATE", "") == "1"        # форсировать архивацию недели (для теста)
GH_REPO = os.environ.get("GH_REPO", "grimori-web/home-watchdog")
FAIL_THRESHOLD = int(os.environ.get("FAIL_THRESHOLD", "7"))  # неудачных проверок ПОДРЯД до тревоги; крон 3 мин (07.12) — 7 прогонов ≈ 21 мин, та же задержка, что была при 4×5

# Перекрёстная самопроверка дома (вариант А, 04.12): wake-report на роутере раз в 5 минут
# сам дергает дом-адрес изнутри и пишет home-state.json в репозиторий. Вахтёр при пороге
# сверяется: если роутер жив и подтверждает дом — снаружи сбой только на пути GitHub→релей,
# аларм НЕ отправляем (философия пользователя: роутер работает — пушей нет).
HOME_STATE_FILE = os.environ.get("HOME_STATE_FILE", "home-state.json")
HOME_STALE_MIN = int(os.environ.get("HOME_STALE_MIN", "20"))  # свежесть самопроверки: пуш каждые 5 мин, зеркало Forgejo синк 10 мин — протухшим считаем старше 20
# Dead man's switch для отчётов самого роутера: если home-state.json появился (wake-report
# установлен) и перестал обновляться на HB_STALE_MIN минут — значит умер канал отчётов
# (роутер, сеть или Entware-крон). Предупреждаем один раз, повтор — после восстановления.
HB_STALE_MIN = int(os.environ.get("HB_STALE_MIN", "30"))

# Dead man's switch для мониторинг-сервера (Beget): сервер раз в час пушит monitor-state.json
# через monitor-report.py; если протух на MON_STALE_MIN минут — умер сервер/сеть/крон.
MONITOR_STATE_FILE = os.environ.get("MONITOR_STATE_FILE", "monitor-state.json")
MON_STALE_MIN = int(os.environ.get("MON_STALE_MIN", "90"))  # час пуша + запас на паузы GitHub
API_FAIL_PUSH_AFTER = int(os.environ.get("API_FAIL_PUSH_AFTER", "3"))  # v5.16: подряд «сбой API» до пуша

# Токен GitHub (секрет GH_TOKEN в workflow): аутентифицированные чтения API — 5000/час
# вместо 60/час без токена. С двумя файлами за прогон уже рискуем рейтинг-лимитом
# общих раннеров (срыв 05.12 01:07) — токен снимает вопрос целиком.
GH_TOKEN = os.environ.get("GH_TOKEN", "").strip()

# Чтение репо (v5.12) — с зеркала Forgejo: raw-файлы без API-квот и без токена.
# Зеркало синк раз в 10 мин, внешние отчёты могут отставать от GitHub до ~10 мин —
# пороги свежести подняты (HOME_STALE_MIN 12→20, LIGHT_STATE_MAX_AGE 900→1200).
FJ_BASE = os.environ.get("FJ_BASE", "https://git.grimori-home.ru/dima/home-watchdog").rstrip("/")

# --- почтовый ящик роутера (v5.4) ---
MAIL_OUTBOX_FILE = os.environ.get("MAIL_OUTBOX_FILE", "mail-outbox.txt")
MAIL_ACK_FILE = os.environ.get("MAIL_ACK_FILE", "mail-ack.json")
MAIL_ACK_KEEP = int(os.environ.get("MAIL_ACK_KEEP", "500"))  # сколько id держать в квитанции


def _fj_get(path):
    """bytes/None/"error": сырой файл с зеркала Forgejo. None = 404 (файла нет)."""
    try:
        req = urllib.request.Request(
            f"{FJ_BASE}/raw/branch/main/{path}",
            headers={"User-Agent": "home-watchdog/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        return "error"
    except Exception:
        return "error"


def gh_json(path):
    """dict/None/"error": прочитать файл из репо. None = 404 (файла нет).
    "error" — прочитать не удалось (сеть/сервер) — НЕ считать отсутствием файла.
    Читаем с зеркала Forgejo (raw): без API-квот и токена; имя gh_json историческое."""
    raw = _fj_get(path)
    if raw is None or raw == "error":
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return "error"

GH_API_BASE = os.environ.get(
    "GH_API_BASE", "https://api.github.com/repos/grimori-web/home-watchdog")


def gh_blob_github(path):
    """bytes/None/"error": свежий файл напрямую с GitHub (api.github.com contents,
    base64). Для mail-файлов: квитанцию пишет сам вахтёр, и её чтение через зеркало
    Forgejo с отставанием до 10 мин превращало доставку в ретрансляцию (ночь 14.12,
    7 одинаковых пар). v5.13: mail-файлы снова читаются напрямую; зеркало остаётся
    только для state-файлов, где отставание до 10 мин допустимо."""
    tok = os.environ.get("GH_TOKEN", "").strip()
    if not tok:
        return "error"
    try:
        req = urllib.request.Request(
            f"{GH_API_BASE}/contents/{path}",
            headers={"User-Agent": "home-watchdog/1.0",
                     "Authorization": f"Bearer {tok}",
                     "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        return base64.b64decode(data.get("content", ""))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        return "error"
    except Exception:
        return "error"


def gh_json_github(path):
    """dict/None/"error": как gh_json, но напрямую с GitHub — для файлов,
    где свежесть критична (mail-квитанция)."""
    raw = gh_blob_github(path)
    if raw is None or raw == "error":
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return "error"


def gh_text_github(path):
    """str/None/"error": как gh_text, но напрямую с GitHub — для файлов,
    где свежесть критична (mail-outbox)."""
    raw = gh_blob_github(path)
    if raw is None or raw == "error":
        return raw
    try:
        return raw.decode("utf-8")
    except Exception:
        return "error"


def valid_timestamp(value, now=None, future_tolerance=300):
    """True/False: годится ли значение как Unix-время в секундах.
    Мусор (строка, None, bool, ноль, отрицательное, нереалистично большое) — False.
    Из будущего дальше future_tolerance секунд — False: сбившиеся часы роутера
    не должны превращать старые данные в «свежие» (аудит 12.12)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if not (0 < value < 10**12):
        return False
    now = time.time() if now is None else now
    return value <= now + future_tolerance


def home_state_raw():
    """dict или None: home-state.json как есть, без проверки свежести."""
    return gh_json_github(HOME_STATE_FILE)


def home_state():
    """dict или None: свежий (≤ HOME_STALE_MIN мин) home-state.json от роутера.
    None = данных нет или протухли (роутер умер / сети нет / пуш не прошёл)."""
    payload = home_state_raw()
    if not isinstance(payload, dict):
        return None
    ts = payload.get("ts")
    if not valid_timestamp(ts):
        # мусор или ts из будущего — достоверных данных нет, аларм НЕ подавляем (аудит 12.12)
        return None
    age = time.time() - ts
    if age > HOME_STALE_MIN * 60:
        return None
    return payload


def home_self_ok():
    """True/False/None: жив ли дом-адрес по мнению самого роутера (home-state.json).
    None = данных нет или протухли — аларм НЕ подавляем."""
    hs = home_state()
    if hs is None:
        return None
    return bool(hs.get("self_ok"))


def check_home():
    """Возвращает (жив_ли_дом, причина). Любой HTTP-ответ считается 'жив'.
    Облачный релей KeenDNS зависает на рукопожатии примерно в 1 запросе из 5,
    поэтому делаем несколько попыток, прежде чем объявлять DOWN."""
    if not WATCH_URL:
        return False, "WATCH_URL не задан"
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(WATCH_URL, headers={"User-Agent": "home-watchdog/1.0"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return True, f"HTTP {resp.status}"
        except urllib.error.HTTPError as e:
            # 4xx — цель отвечает и явно отказывает: это НЕ живой дом, но и не путь
            # (503-эхо релея Кинетик-облака даёт по недоступной цели — считаем неудачей,
            # а не «жив», иначе вахтёр молчит, пока дом лежит)
            if 500 <= e.code < 600:
                last_err = f"HTTP {e.code} от релея/сервиса"
                if attempt < 2:
                    time.sleep(4)
                continue
            return False, f"HTTP {e.code}"
        except Exception as e:  # таймаут, DNS, отказ в соединении
            last_err = e
            if attempt < 2:
                time.sleep(4)
    return False, str(last_err)[:120]


def classify_cause(reason, light_state, light_off_since=None, fail_ts=None):
    """Первичная классификация причины недоступности (снаружи мы не всё можем узнать).

    питание — светозависимые устройства отрублены (возможно, сел ИБП или выключен автомат);
    релей   — зависание TLS на облачном релейе KeenDNS (характерные окна);
    канал   — сеть недостижима целиком (провайдер, DNS);
    сеть    — прочее, уточнить нечем."""
    if light_state == "OFF":
        # если сеть легла РАНЬШЕ, чем погас свет — причина не питание (свет ушёл следствием)
        if not (fail_ts and light_off_since and fail_ts < light_off_since):
            return "питание"
    r = (reason or "").lower()
    if "handshake" in r or "ssl" in r:
        return "релей"
    if "unreachable" in r or "name or service" in r or "temporary failure" in r:
        return "канал"
    if "http 502" in r or "http 503" in r or "http 504" in r or re.search(r"http 5[0-9][0-9]", r):
        # 5xx от облачного релея KeenDNS (включая 520-529) = релей жив, до дома достучаться не смог
        return "релей"
    return "сеть"


# ---------------- канал: Telegram ----------------

def telegram_send(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    data = json.dumps({"chat_id": int(TELEGRAM_CHAT_ID), "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        body = json.loads(resp.read())
    if body.get("ok") is not True:
        raise RuntimeError(f"Telegram ответил ok=false: {str(body)[:120]}")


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
        raw = resp.read()
    if not raw:
        raise RuntimeError("MAX вернул пустой ответ")
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as e:
        # пустой/битый ответ — не успех: отправка не подтверждена, send() повторит (аудит 12.12)
        raise RuntimeError("MAX вернул некорректный JSON") from e
    if not isinstance(body, dict):
        raise RuntimeError(f"MAX вернул неожиданный формат ответа: {str(body)[:120]}")
    if body.get("ok") is False:
        raise RuntimeError(f"MAX ответил ok=false: {str(body)[:120]}")


def max_get(path):
    req = urllib.request.Request(MAX_API_BASE + path, headers={"Authorization": MAX_TOKEN})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read())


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


# ---------------- общий диспетчер ----------------

def channel():
    if TELEGRAM_TOKEN:
        return "telegram"
    if MAX_TOKEN:
        return "max"
    return None


def send(text):
    """Отправить сообщение в выбранный канал. True — только если канал подтвердил доставку.
    Канал не настроен или адресат пуст — False: это НЕ доставка, и аларм нельзя
    помечать как отправленный (v5.5). False также после 3 неудачных попыток (v5.2)."""
    print("MSG:", text)
    ch = channel()
    if not ch:
        print("ОШИБКА: канал уведомлений не настроен (TELEGRAM_TOKEN/MAX_TOKEN) — сообщение НЕ доставлено")
        return False
    for attempt in range(1, 4):
        try:
            if ch == "telegram":
                if not _recipient_ok(TELEGRAM_CHAT_ID):
                    raise RuntimeError("Некорректный TELEGRAM_CHAT_ID")
                telegram_send(text)
            else:
                if not _recipient_ok(MAX_USER_ID):
                    raise RuntimeError("Некорректный MAX_USER_ID")
                max_send(text)
            return True
        except Exception as e:
            print(f"ОШИБКА отправки (попытка {attempt}/3):", str(e)[:200])
            if attempt < 3:
                time.sleep(2 ** attempt)
    return False


def whoami():
    ch = channel()
    if not ch:
        print("Задай TELEGRAM_TOKEN (или MAX_TOKEN), потом запускай whoami")
        return
    if ch == "telegram":
        telegram_whoami()
    else:
        max_whoami()


def gh_text(path):
    """str/None/"error": содержимое файла как текст. None = 404 (файла нет).
    Читаем с зеркала Forgejo (raw); имя gh_text историческое."""
    raw = _fj_get(path)
    if raw is None or raw == "error":
        return raw
    try:
        return raw.decode("utf-8")
    except Exception:
        return "error"


def local_time(ts):
    try:
        from zoneinfo import ZoneInfo
        return datetime.fromtimestamp(ts, ZoneInfo("Europe/Moscow")).strftime("%d.%m %H:%M")
    except Exception:
        return time.strftime("%d.%m %H:%M", time.gmtime(ts + 3 * 3600))


# ---------------- журнал событий ----------------

def append_event(kind, mins=None, reason="", cause=""):
    """Добавить строку в events.log: <время> <UP|DOWN|START|LIGHT_ON|LIGHT_OFF|BLIP> [минуты] [причина] [класс]"""
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    parts = [ts, kind]
    if mins is not None:
        parts.append(str(mins))
    if reason:
        parts.append(reason.replace(" ", "_")[:60])
    if cause:
        parts.append(cause)
    with open(EVENTS_FILE, "a", encoding="utf-8") as f:
        f.write(" ".join(parts) + "\n")


def _fmt_minutes(m):
    m = int(m)
    h, mm = divmod(m, 60)
    if h:
        return f"{h} ч {mm} мин"
    return f"{mm} мин"


# ---------------- недельный пульс ----------------

def pulse():
    """Недельный отчёт: сеть (падения с причинами), свет и мигания релея.
    В воскресенье (или с env PULSE_ROTATE=1) — архивация недели в archive/ и чистый лист events.log."""
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(days=7)

    events = []
    if os.path.exists(EVENTS_FILE):
        with open(EVENTS_FILE, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 2:
                    continue
                try:
                    ts = datetime.fromisoformat(parts[0])
                except ValueError:
                    continue
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts < window_start:
                    continue
                events.append((ts, parts))

    def _mins(parts):
        try:
            return int(parts[2]) if len(parts) > 2 else 0
        except ValueError:
            return 0

    def _cause(parts, default=""):
        return parts[3] if len(parts) > 3 else default

    # длительность события может выходить за границу окна (падение началось до window_start) —
    # обрезаем до окна, иначе total_net/total_light завышаются (v5)
    def _in_window(m, ts):
        start_ts = ts.timestamp() - m * 60
        if start_ts < window_start.timestamp():
            return max(1, int((ts.timestamp() - window_start.timestamp()) // 60))
        return m

    downs = [(_in_window(_mins(parts), ts), ts, _cause(parts)) for ts, parts in events if parts[1] == "UP"]
    lights = [(_in_window(_mins(parts), ts), ts) for ts, parts in events if parts[1] == "LIGHT_ON"]
    blips = [(_in_window(_mins(parts), ts), _cause(parts), ts) for ts, parts in events if parts[1] == "BLIP"]

    light_windows = []
    last_off = None
    for ts, parts in events:
        if parts[1] == "LIGHT_OFF":
            last_off = ts
        elif parts[1] == "LIGHT_ON" and last_off is not None:
            light_windows.append((last_off, ts))
            last_off = None
    if last_off is not None:
        light_windows.append((last_off, None))

    def in_light(ts):
        for s, e in light_windows:
            if s - timedelta(minutes=5) <= ts and (e is None or ts <= e + timedelta(minutes=5)):
                return True
        return False

    net_ongoing = None
    light_ongoing = None
    light_ongoing_since = None
    ongoing_cause = ""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                st = json.load(f)
            if st.get("status") == "DOWN" and st.get("down_since"):
                ds = st["down_since"]
                # простой мог начаться до начала окна — считаем от границы окна (v5),
                # иначе текущий простой не виден вовсе
                eff = max(ds, window_start.timestamp())
                net_ongoing = int((now.timestamp() - eff) / 60)
                ongoing_cause = st.get("last_cause", "") or "сеть"
            if st.get("light_state") == "OFF" and st.get("light_off_since"):
                ls = st["light_off_since"]
                eff_l = max(ls, window_start.timestamp())
                light_ongoing = int((now.timestamp() - eff_l) / 60)
                light_ongoing_since = ls
        except Exception:
            pass

    total_net = sum(m for m, _, _ in downs) + (net_ongoing or 0)
    total_light = sum(m for m, _ in lights) + (light_ongoing or 0)
    total_blip = sum(m for m, _, _ in blips)

    header = (f"📊 Недельный пульс ({local_time(window_start.timestamp())[:5]} — "
              f"{local_time(now.timestamp())[:5]})")

    if not downs and not net_ongoing and not lights and not light_ongoing and not blips:
        text = f"{header}: дом и свет за неделю без происшествий. Сеть в порядке 100% времени."
    else:
        parts = [header]
        parts.append(f"• Сеть: падений {len(downs) + (1 if net_ongoing else 0)}, "
                     f"простой {_fmt_minutes(total_net)} "
                     f"(в сети {max(0, round(100 - 100 * total_net / (7 * 24 * 60)))}% времени)")
        if downs:
            worst = max(downs, key=lambda x: x[0])
            extra = f" ({worst[2]})" if worst[2] else ""
            start_ts = worst[1] - timedelta(minutes=worst[0])
            parts.append(f"• Самый долгий простой: {_fmt_minutes(worst[0])} — "
                         f"начался {local_time(start_ts.timestamp())[:5]}{extra}")
        listing = "; ".join(
            f"{local_time((ts - timedelta(minutes=m)).timestamp())[:5]} ({_fmt_minutes(m)}"
            + (f", {c}" if c else "")
            + (f", вероятно свет" if not c and in_light(ts) else "") + ")"
            for m, ts, c in sorted(downs, key=lambda x: x[1]))
        if listing:
            parts.append(f"• Перечень падений: {listing}")
        if net_ongoing:
            parts.append(f"• ⚠️ Падение сети продолжается прямо сейчас: {_fmt_minutes(net_ongoing)}"
                         + (f", причина: {ongoing_cause}" if ongoing_cause else "") + ".")
        if lights or light_ongoing:
            parts.append(f"• Свет: отключений {len(lights) + (1 if light_ongoing else 0)}, "
                         f"суммарно без света {_fmt_minutes(total_light)}")
        if light_ongoing:
            parts.append(f"• ⚡ Сейчас без света: {_fmt_minutes(light_ongoing)} и продолжается"
                         + (f" (с {local_time(light_ongoing_since)})" if light_ongoing_since else ""))
        if blips:
            parts.append(f"• Мигания релея: {len(blips)} (суммарно {_fmt_minutes(total_blip)}) — "
                         f"короткие сбои пути GitHub→релей, тревоги не поднимались")
        text = "\n".join(parts)

    # --- воскресная ротация: неделя уходит в archive/, events.log очищается ---
    month_note = ""
    rotate = PULSE_ROTATE or now.weekday() == 6
    if rotate:
        week_key = window_start.strftime("%Y-%m-%d")
        os.makedirs("archive", exist_ok=True)
        month = now.strftime("%Y-%m")
        jpath = f"archive/month-{month}.json"
        try:
            with open(jpath, encoding="utf-8") as f:
                totals = json.load(f)
        except Exception:
            totals = {}
        if week_key not in totals.get("weeks", []):
            totals["weeks"] = totals.get("weeks", []) + [week_key]
            totals["net_mins"] = int(totals.get("net_mins", 0)) + total_net
            totals["net_outages"] = int(totals.get("net_outages", 0)) + len(downs) + (1 if net_ongoing else 0)
            totals["light_mins"] = int(totals.get("light_mins", 0)) + total_light
            totals["light_outages"] = int(totals.get("light_outages", 0)) + len(lights) + (1 if light_ongoing else 0)
            totals["blips"] = int(totals.get("blips", 0)) + len(blips)
            totals["blip_mins"] = int(totals.get("blip_mins", 0)) + total_blip
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump(totals, f, ensure_ascii=False)
            mpath = f"archive/month-{month}.md"
            block = (f"## Неделя {week_key} — {now.strftime('%Y-%m-%d')}\n"
                     f"- Сеть: падений {len(downs) + (1 if net_ongoing else 0)}, "
                     f"простой {_fmt_minutes(total_net)}\n"
                     f"- Свет: отключений {len(lights) + (1 if light_ongoing else 0)}, "
                     f"без света {_fmt_minutes(total_light)}\n"
                     f"- Миганий: {len(blips)} ({_fmt_minutes(total_blip)})\n\n")
            with open(mpath, "a", encoding="utf-8") as f:
                if not os.path.exists(mpath) or os.path.getsize(mpath) == 0:
                    f.write("# Показания работы за месяц\n\n")
                f.write(block)
            month_note = (f"\n\n🗓 За месяц: простой {_fmt_minutes(totals['net_mins'])}, "
                          f"без света {_fmt_minutes(totals['light_mins'])}, "
                          f"миганий {totals['blips']}. Неделя ушла в archive/ — журнал обнулён.")
            if os.path.exists(EVENTS_FILE):
                open(EVENTS_FILE, "w", encoding="utf-8").close()
            print("Ротация: неделя заархивирована, events.log очищен.")
        else:
            print("Ротация: эта неделя уже заархивирована, повтор пропущен.")

    text += month_note
    print(text)

    # отчёт в репозиторий: и история, и защита от 60-дневной приостановки Actions
    os.makedirs("reports", exist_ok=True)
    fname = f"reports/pulse-{now.strftime('%Y-%m-%d')}.md"
    with open(fname, "w", encoding="utf-8") as f:
        f.write(f"# Пульс {local_time(now.timestamp())[:5]}\n\n```\n{text}\n```\n")
    print(f"Отчёт сохранён: {fname}")

    if not send(text):
        # отчёт в канал не ушёл: фиксируем событие, чтобы провал не выглядел успехом (v5.6);
        # отчёт уже сохранён в reports/ и будет закоммичен (шаг сохранения с if: !cancelled());
        # недоставка красит workflow — знать о провале лучше, чем маскировать зелёным (12.12)
        append_event("TG_FAIL", reason="PULSE")
        print("Пульс: отчёт в канал НЕ доставлен — повтор только на следующем пульсе")
        sys.exit(1)


# ---------------- датчик света (только из самопроверки роутера, без RCI-входов) ----------------
# С 05.12: RCI-вход из Actions убран. wake-report на роутере каждые 5 минут сам видит
# свет ndmc'ом и пушит поле light в home-state.json — это первичный источник. Внешний
# вход по паролю больше не нужен: в журнале роутера пропали входы со сменяющихся IP раннеров.


def _recipient_ok(value):
    """Проверка адресата: должно быть натуральное число (заглушки вроде '0' не считаются)."""
    try:
        return int(str(value).strip()) > 0
    except (TypeError, ValueError):
        return False


def save_state_atomic(state):
    """Атомарная запись состояния: tmp + os.replace. Частичный файл появиться не может,
    а состояние переживает любой сбой ниже по коду (v5)."""
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, STATE_FILE)


OUTBOX_SIGHT = 1800  # v5.15: доклад роутера ищется до 30 мин до вахтёровской детекции света


def outbox_reported(since_ts, phrases):
    """v5.15: True — в mail-outbox есть строка с одной из фраз (свет-доклад роутера),
    не старше начала отслеживаемого инцидента: id-время строки >= since_ts - 30 мин.
    (Роутер докладывает сразу после события; вахтёр детектирует позже — после порога
    в 2 пуша home-state, поэтому окно открыто «назад», а не «вперёд».)
    False — outbox прочитан, доклада нет. None — outbox не читается (фильтр молчит:
    вахтёр действует как раньше; дубль возможен только при сбое чтения, потеря — нет)."""
    ob = gh_text_github(MAIL_OUTBOX_FILE)
    if not ob or ob == "error":
        return None
    lo = since_ts - OUTBOX_SIGHT
    for line in ob.splitlines():
        ts, sep, text = line.partition("|")
        if not sep:
            continue
        try:
            row_ts = int(ts.strip().partition("-")[0])
        except ValueError:
            continue
        if row_ts < lo:
            continue
        for p in phrases:
            if p in text:
                return True
    return False


def process_mail():
    """Почтовый ящик (v5.4): доставить исходящие роутера и оставить квитанцию.
    v5.15: [ntfy:ok] — уже доставлено ntfy, в Telegram не дублируем (квитуем).
    mail-outbox.txt — пишет ТОЛЬКО роутер (wake-report/bkup): строки «<unix_ts>|<текст>».
    mail-ack.json — пишет ТОЛЬКО вахтёр: {"read": {"<id>": сколько строк доставлено}}
    (v5.7; старый формат-список конвертируется; в квитанции до MAIL_ACK_KEEP последних).
    Права владения разведены — пуш-гонки исключены. Отправка — тем же send() с 3 попытками;
    недоставленное не квитуется и повторится на следующем прогоне."""
    if channel() is None:
        return
    raw = gh_text_github(MAIL_OUTBOX_FILE)
    if raw is None:
        return
    if raw == "error":
        print("Почта: не смог прочитать mail-outbox.txt (сбой API) — пропуск прогона")
        return
    ack = gh_json_github(MAIL_ACK_FILE)
    if ack == "error":
        # сбой чтения квитанции НЕ равен «квитанции нет»: отослать всё заново —
        # значит продублировать уже доставленные сообщения (аудит 12.12)
        print("Почта: не смог прочитать mail-ack.json (сбой API) — пропуск прогона, отправку не начинаем")
        return
    # Квитанция v5.7 — счётная: id → сколько строк с этим id уже доставлено.
    # При коллизии id (две строки в одну секунду) старый список квитировал обе строки
    # одним успехом — сбой второй означал потерю навсегда. Теперь считаем по вхождениям:
    # содержимое outbox между пушами роутера неизменно, поэтому «n-е вхождение id» —
    # стабильный ключ. Работает и со старым id «ts», и с будущим «ts-счётчик».
    delivered = {}
    if isinstance(ack, dict):
        rd = ack.get("read")
        if isinstance(rd, dict):
            delivered = {str(k): int(v) for k, v in rd.items()
                         if isinstance(v, (int, float)) and v >= 0}
        elif isinstance(rd, list):
            # обратная совместимость v5.4–v5.6: список id → каждое считаем одной строкой
            delivered = {str(int(x)): 1 for x in rd if isinstance(x, (int, float))}

    def _id_key(s):
        pre, _, rest = s.partition("-")
        try:
            seq = int(rest) if rest else 0
        except ValueError:
            seq = 0
        return (int(pre), seq)

    seen = {}   # id → сколько вхождений строк с этим id встречено в текущем outbox
    done = {}   # id → длина непрерывной серии успешных доставок с начала этого outbox
    ok_skipped = 0   # v5.15: строк, доставленных ntfy и потому не дублированных в TG
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        ts, sep, text = line.partition("|")
        if not sep:
            continue
        ts = ts.strip()
        try:
            int(ts.partition("-")[0])
        except ValueError:
            continue
        text = text.strip()
        n = seen.get(ts, 0)
        seen[ts] = n + 1
        if not text or n < delivered.get(ts, 0):
            continue   # это n-е вхождение с таким id уже доставлено ранее
        if "[ntfy:ok]" in text:
            # v5.15: ntfy уже доставил это сообщение на телефон — в Telegram не дублируем.
            # Квитуем по той же логике непрерывной серии: строка не потеряется и не повторится.
            ok_skipped += 1
            if done.get(ts, delivered.get(ts, 0)) == n:
                done[ts] = n + 1
            continue
        if send(text.replace(" [ntfy:fail]", "")):
            # серия успехов непрерывна от базовой линии квитанции — можно увеличить счётчик;
            # после сбоя в середине серии дальнейшие успехи не квитируются: строка повторится
            # дублем, но не потеряется
            if done.get(ts, delivered.get(ts, 0)) == n:
                done[ts] = n + 1
            # если серия прервана сбоем — этот успех в квитанцию не пишем: строка
            # повторится дублем на следующем прогоне, но не потеряется
        # иначе: не квитуем — вахтёр повторит на следующем прогоне
    if not done:
        return
    merged = dict(delivered)
    for k, v in done.items():
        merged[k] = max(merged.get(k, 0), v)
    if len(merged) > MAIL_ACK_KEEP:
        keys = sorted(merged, key=_id_key)[-MAIL_ACK_KEEP:]
        merged = {k: merged[k] for k in keys}
    payload = json.dumps({"read": merged}, ensure_ascii=False)
    tmp = MAIL_ACK_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(payload + "\n")
    os.replace(tmp, MAIL_ACK_FILE)
    new_count = sum(max(0, merged[k] - delivered.get(k, 0)) for k in merged)
    extra = f"; ntfy-ok пропущено (не дублировано): {ok_skipped}" if ok_skipped else ""
    print(f"Почта: доставлено {new_count}{extra}, в квитанции {len(merged)} id.")


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("whoami", "test", "pulse"):
        if sys.argv[1] == "test":
            if not channel():
                print("Канал не задан — заполните токены в секретах")
                sys.exit(1)
            if send("🔔 Тест вахтёра: связь с GitHub есть, канал уведомлений работает. Дом на связи."):
                print("Тестовое сообщение доставлено")
            else:
                print("Тестовое сообщение НЕ доставлено — смотри лог прогона")
                sys.exit(1)
        elif sys.argv[1] == "pulse":
            pulse()
        else:
            whoami()
        return

    if not WATCH_URL:
        print("WATCH_URL не задан — выходим")
        sys.exit(1)

    alive, info = check_home()
    now_ts = int(time.time())

    ch = channel()
    recipient_ok = _recipient_ok(TELEGRAM_CHAT_ID) if ch == "telegram" else _recipient_ok(MAX_USER_ID)
    if ch and not recipient_ok:
        # первый запуск: подсказываем свой chat_id/user_id, чтобы вписать в секреты
        print(f"Сейчас дом: {'в сети' if alive else 'НЕдоступен'} ({info})")
        whoami()
        sys.exit(1)

    state = {"status": None, "down_since": None, "fail_count": 0, "first_fail_ts": None}
    state_corrupt = None
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                state = json.load(f)
            if not isinstance(state, dict):
                raise ValueError("содержимое state.json не объект")
        except Exception as e:
            state_corrupt = str(e)[:120]
            append_event("STATE_CORRUPT", reason=state_corrupt)
            send(f"⚠️ state.json был повреждён ({state_corrupt}) — счётчики пересозданы.")
            
    prev_status = state.get("status")
    down_since = state.get("down_since")
    fail_count = int(state.get("fail_count") or 0)
    first_fail_ts = state.get("first_fail_ts")

    if prev_status is None:
        # первый запуск: фиксируем состояние, сообщаем разово
        corrupt_note = (f"\n⚠️ state.json был повреждён ({state_corrupt}) — история счётчиков потеряна."
                        if state_corrupt else "")
        if alive:
            send(f"👋 Вахтёр запущен. Дом: в сети ({info}).{corrupt_note}")
        else:
            send(f"👋 Вахтёр запущен. Первая проверка не прошла ({info}). "
                 f"Тревога — после {FAIL_THRESHOLD} неудач подряд.{corrupt_note}")
        state["status"] = "UP"
        if not alive:
            fail_count, first_fail_ts = 1, now_ts
        append_event("START", reason=info)
    elif alive:
        if (prev_status == "DOWN" or state.get("up_notify_pending")) and down_since:
            mins = max(1, (now_ts - down_since) // 60)
            # пушим «вернулся» только если аларм реально уходил в Telegram;
            # подавленное окно пути закрывается молча — но с событием в журнале
            if state.get("alarm_pushed", True) or state.get("up_notify_pending"):
                if send(f"✅ Дом вернулся в сеть в {local_time(now_ts)}. Недоступен был ~{mins} мин "
                        f"(с {local_time(down_since)})."):
                    append_event("UP", mins=mins, cause=state.get("last_cause", ""))
                    state["down_since"] = None
                    state["up_notify_pending"] = False
                else:
                    # сообщение не ушло — down_since сохраняем, повтор на следующем прогоне (v5.2)
                    append_event("TG_FAIL", reason="UP")
                    state["up_notify_pending"] = True
            else:
                append_event("UP", mins=mins, cause=state.get("last_cause", ""))
                state["down_since"] = None
        elif fail_count > 0:
            # сбой был, но до тревоги не дотянул — «мигание» транспорта, без тревоги
            blip = max(1, (now_ts - (first_fail_ts or now_ts)) // 60)
            append_event("BLIP", mins=blip, reason=str(state.get("last_fail_reason", "")),
                         cause=state.get("last_cause", ""))
            print(f"Мигание закрылось без тревоги: серия ~{blip} мин (счётчик был {fail_count}/{FAIL_THRESHOLD}).")
        # обновляем поля, не стирая световые (light_state/light_checks/light_off_since)
        state["status"] = "UP"
        if not state.get("up_notify_pending"):
            state["down_since"] = None
        state["alarm_pushed"] = False
        state["alarm_suppressed"] = False
        fail_count, first_fail_ts = 0, None
    else:
        fail_count += 1
        first_fail_ts = first_fail_ts or now_ts
        if fail_count == 1 or not state.get("last_cause"):
            # классификация причины: свет — по последнему известному состоянию датчика,
            # остальное — по тексту ошибки (снаружи точнее не узнать)
            state["last_cause"] = classify_cause(info, state.get("light_state"),
                                                 light_off_since=state.get("light_off_since"),
                                                 fail_ts=now_ts)
        if prev_status == "DOWN":
            # тревога уже объявлена: фиксируем продолжение простоя
            state["down_since"] = down_since or first_fail_ts
            if not state.get("alarm_pushed"):
                # тревога ещё не дошла. Если она была подавлена («путь») и путь жив по-прежнему —
                # тишина; как только подавление снялось (путь ожил, а дом помер) — аларм обязателен (v5.2)
                suppressed_now = state.get("alarm_suppressed") and home_self_ok() is True
                if not suppressed_now:
                    state["alarm_suppressed"] = False
                    alarm_text = (f"🚨 Дом недоступен с {local_time(first_fail_ts)}: {WATCH_URL} не отвечает ({info}). "
                                  f"Неудачных проверок подряд: {fail_count}.")
                    if send(alarm_text):
                        state["alarm_pushed"] = True
                        append_event("DOWN", reason=info, cause=state.get("last_cause", ""))
                    else:
                        append_event("TG_FAIL", reason="DOWN")
            print(f"Простой продолжается: ~{(now_ts - state['down_since']) // 60} мин "
                  f"(неудачных проверок: {fail_count}).")
        elif fail_count >= FAIL_THRESHOLD:
            if home_self_ok() is True:
                # роутер жив и сам подтверждает дом — сбой только на пути GitHub→релей.
                # Пушей нет, факт — в журнале и в пульсе недели.
                state["last_cause"] = "путь"
                state["status"] = "DOWN"
                state["down_since"] = first_fail_ts
                state["alarm_pushed"] = False
                state["alarm_suppressed"] = True
                append_event("DOWN", reason=info, cause="путь (дом жив изнутри)")
                print("Аларм подавлен: изнутри дом жив (самопроверка роутера свежая) — "
                      "сбой на пути GitHub→релей. В Telegram тишина, факт в журнале.")
            else:
                alarm_text = (f"🚨 Дом недоступен с {local_time(first_fail_ts)}: {WATCH_URL} не отвечает ({info}). "
                              f"Неудачных проверок подряд: {fail_count}.")
                if send(alarm_text):
                    state["alarm_pushed"] = True
                    state["alarm_suppressed"] = False
                    append_event("DOWN", reason=info, cause=state.get("last_cause", ""))
                else:
                    # тревога не дошла — alarm_pushed остаётся False, повтор на следующем прогоне (v5.2)
                    append_event("TG_FAIL", reason="DOWN")
                state["status"] = "DOWN"
                state["down_since"] = first_fail_ts
        else:
            print(f"Неудачная проверка {fail_count}/{FAIL_THRESHOLD}: {info} — ждём, тревога по порогу {FAIL_THRESHOLD}")
        # обновляем поля, не стирая световые
   
    # счётчики — до раннего save (v5.3): краш между сохранениями не откатывает счётчик
    # сквозные счётчики сбоев (перезаписываются в любом сценарии)
    state["fail_count"] = fail_count
    state["first_fail_ts"] = first_fail_ts
    state["last_fail_reason"] = "" if alive else info
  
    # раннее сохранение (v5): если ниже что-то упадёт — статус и alarm_pushed уже на диске,
    # повторная тревога при следующем прогоне не отправится
    save_state_atomic(state)
    
    # --- после живой проверки: heartbeat + свет (один запрос к API на оба контроля) ---
    # Работает только когда дом жив: при DOWN дублировать факты не нужно — аларм уже послан.
    if alive:
        hs_raw = home_state_raw()
        if hs_raw != "error":
            # v5.16: чтение живо (dict или честное «файла нет») — гасим счётчик сбоев API
            if state.get("api_fail_pushed"):
                if send("🔄 Чтение home-state.json восстановилось."):
                    append_event("API_OK")
                    state["api_fail_pushed"] = False
                # иначе флаг держим — повтор на следующем прогоне (v5.2)
            state["api_fail_streak"] = 0
        # heartbeat: жив ли канал отчётов самого роутера (home-state.json).
        # Активен только когда wake-report установлен (файл есть). При сбое чтения API
        # контроль пропускает прогон и НЕ перезаряжается (иначе съедает восстановление).
        if hs_raw is None:
            state["hb_warned"] = False   # файла нет — контроль неактивен (wake-report не установлен)
        elif not isinstance(hs_raw, dict):
            state["api_fail_streak"] = state.get("api_fail_streak", 0) + 1
            streak = state["api_fail_streak"]
            if streak >= API_FAIL_PUSH_AFTER and not state.get("api_fail_pushed"):
                append_event("API_FAIL", n=streak)
                if state.get("status") != "DOWN":
                    if send(f"❌ Вахтёр не может прочитать home-state.json уже {streak} прогонов подряд "
                            f"— контроль состояния дома приостановлен (GitHub API или GH_TOKEN)."):
                        state["api_fail_pushed"] = True
                else:
                    state["api_fail_pushed"] = True
            print("Heartbeat: не смог прочитать home-state.json (сбой API) — контроль пропускает прогон, состояние не трогаем")
        else:
            hb_ts = hs_raw.get("ts")
            if not valid_timestamp(hb_ts, now=now_ts):
                # сбитые/мусорные часы — ни «свежие», ни «старые» данные: прогон пропускаем,
                # состояние не трогаем (иначе можно и тревогу проглядеть, и ложный HB_OK послать)
                print("Heartbeat: некорректный ts в home-state.json — контроль пропускает прогон")
            else:
                hb_age = max(0, (now_ts - int(hb_ts)) // 60)
                if hb_age > HB_STALE_MIN:
                    if not state.get("hb_warned"):
                        append_event("HB_STALE", mins=hb_age)
                        # световой слой зависит от живости wake-report: пока самопроверка протухла,
                        # счётчик света заморожен — фиксируем зазор данных (v5.3)
                        append_event("LIGHT_STALE", mins=hb_age)
                        if state.get("status") != "DOWN":
                            if send(f"⏰ Роутер перестал отчитываться: самопроверка не обновляется ~{hb_age} мин "
                                    f"(сеть дома или крон wake-report?)."):
                                state["hb_warned"] = True
                        else:
                            state["hb_warned"] = True
                else:
                    if state.get("hb_warned"):
                        if send("🔄 Роутер снова отчитывается (самопроверка свежая)."):
                            append_event("HB_OK")
                            state["hb_warned"] = False
                        # иначе флаг держим — повтор на следующем прогоне (v5.2)
                    else:
                        state["hb_warned"] = False

        # контроль отчётов мониторинг-сервера (monitor-state.json, пуш ежечасно)
        # по тому же принципу: один раз предупредили — молчим до восстановления
        ms_raw = gh_json(MONITOR_STATE_FILE)
        if ms_raw is None:
            state["srv_warned"] = False   # файла нет — серверный репортер ещё не установлен
        elif not isinstance(ms_raw, dict):
            print("Сервер-контроль: не смог прочитать monitor-state.json (сбой API) — пропуск прогона")
        else:
            srv_ts = ms_raw.get("ts")
            if not valid_timestamp(srv_ts, now=now_ts):
                print("Сервер-контроль: некорректный ts в monitor-state.json — контроль пропускает прогон")
            else:
                srv_age = max(0, (now_ts - int(srv_ts)) // 60)
                if srv_age > MON_STALE_MIN:
                    if not state.get("srv_warned"):
                        append_event("SRV_STALE", mins=srv_age)
                        if send(f"🖥 Мониторинг-сервер перестал отчитываться: monitor-state не обновлялся "
                                f"~{srv_age} мин (сервер, сеть или крон)."):
                            state["srv_warned"] = True
                else:
                    if state.get("srv_warned"):
                        if send("🖥 Мониторинг-сервер снова отчитывается."):
                            append_event("SRV_OK")
                            state["srv_warned"] = False
                        # иначе флаг держим — повтор на следующем прогоне (v5.2)
                    else:
                        state["srv_warned"] = False

        # свет: только из самопроверки роутера (wake-report видит Станцию 3 изнутри).
        if isinstance(hs_raw, dict) and hs_raw.get("light") in ("on", "off") \
                and valid_timestamp(hs_raw.get("ts"), now=now_ts) \
                and 0 <= now_ts - int(hs_raw.get("ts")) <= LIGHT_STATE_MAX_AGE:
            light_on = (hs_raw.get("light") == "on")
            prev_light = state.get("light_state")
            if light_on:
                if prev_light == "OFF" and state.get("light_off_since"):
                    mins = max(1, (now_ts - state["light_off_since"]) // 60)
                    if outbox_reported(state["light_off_since"],
                                       ("Свет вернулся", "Свет тоже вернулся")):
                        # v5.15: роутер уже доложил — свой пуш не дублируем, только фиксация
                        append_event("LIGHT_ON", mins=mins, reason="via_outbox")
                        state.update(light_state="ON", light_checks=0, light_off_since=None, light_seen_ts=None)
                        print(f"Свет ON: доклад роутера уже в outbox — вахтёр молчит (~{mins} мин)")
                    elif send(f"💡 Свет вернулся в {local_time(now_ts)}. Не было ~{mins} мин. "
                            f"Всё восстановилось."):
                        append_event("LIGHT_ON", mins=mins)
                        state.update(light_state="ON", light_checks=0, light_off_since=None, light_seen_ts=None)
                    else:
                        # не дошло — остаёмся в OFF, повтор на следующем прогоне (v5.2)
                        append_event("TG_FAIL", reason="LIGHT_ON")
                else:
                    state.update(light_state="ON", light_checks=0, light_off_since=None, light_seen_ts=None)
            else:
                # v5.1: считаем РАЗНЫЕ пуша home-state (ts меняется), а не прогоны вахтёра —
                # один и тот же пуш не должен насчитывать порог сам на себя при частом кроне
                push_ts = int(hs_raw.get("ts") or 0)
                if push_ts != state.get("light_seen_ts"):
                    checks = state.get("light_checks", 0) + 1
                    state["light_checks"] = checks
                    state["light_seen_ts"] = push_ts
                else:
                    checks = state.get("light_checks", 0)
                print(f"Счётчик света (свежие пуша home-state): {checks}/{LIGHT_THRESHOLD}")
                if checks >= LIGHT_THRESHOLD:
                    state["light_off_since"] = state.get("light_off_since") or now_ts
                    if prev_light != "OFF":
                        if outbox_reported(state["light_off_since"], ("Свет отрублен",)):
                            # v5.15: роутер уже доложил (ntfy/письмо) — свой пуш не дублируем
                            state["light_state"] = "OFF"
                            append_event("LIGHT_OFF", reason="via_outbox")
                            print("Свет OFF: доклад роутера уже в outbox — вахтёр молчит, состояние зафиксировано")
                        # свет «OFF» фиксируем только после доставленного сообщения:
                        # если Telegram не принял — остаёмся в ON и повторяем каждый прогон (v5.2)
                        elif send(f"💡 Свет отрублен: роутер работает от ИБП — светозависимые устройства "
                                f"не видны в Wi-Fi сети. Сеть жива, отрезан только свет."):
                            state["light_state"] = "OFF"
                            append_event("LIGHT_OFF", reason="router_on_ups")
                        else:
                            append_event("TG_FAIL", reason="LIGHT_OFF")
                    else:
                        state["light_state"] = "OFF"
        else:
            print("Свет: самопроверка не читается/протухла/без поля — прогон пропущен, состояние не трогаем")

    # почтовый ящик роутера — ПОСЛЕ тревожной логики: алармы важнее, чем доклады
    process_mail()

    save_state_atomic(state)
    final_status = state.get("status") or "UP"
    print(f"Состояние: {final_status}; проверка: {'успех' if alive else 'неудача'} ({info}); "
          f"неудач подряд: {fail_count}/{FAIL_THRESHOLD}; сохранено в {STATE_FILE}")


if __name__ == "__main__":
    main()
