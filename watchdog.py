#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Вахтёр дома: проверяет доступность сети (KeenDNS) и классифицирует события.

Уведомления (канал выбирается автоматически по заданным секретам):
    Telegram: TELEGRAM_TOKEN + TELEGRAM_CHAT_ID
    MAX:      MAX_TOKEN + MAX_USER_ID

Режимы:
    python watchdog.py          — обычная проверка (по расписанию, каждые 5 минут)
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
                   чтобы поднять 🚨 (по умолчанию 3 ≈ 15–20 мин). Более короткие
                   сбои («мигания» релея) пишутся в журнал как BLIP без тревоги.

    --- слой «датчик света» (необязательно) ---
    KEEN_HOST    — адрес роутера (по умолчанию = домен из WATCH_URL)
    KEEN_SSH_USER / KEEN_SSH_PASS — логин и пароль админа роутера (используются для HTTPS RCI)
    LIGHT_DEVICES — светозависимые устройства через запятую, например:
                   Yandex-Station3
                   Логика: роутер жив, но светозависимых нет в списке клиентов
                   (3 проверки подряд = ~15 мин) → «свет отрублен, роутер на ИБП».
"""

import json
import base64
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

WATCH_URL = os.environ.get("WATCH_URL", "").strip()
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
MAX_TOKEN = os.environ.get("MAX_TOKEN", "").strip()
MAX_USER_ID = os.environ.get("MAX_USER_ID", "").strip()
MAX_API_BASE = (os.environ.get("MAX_API_BASE") or "https://platform-api.max.ru").strip().rstrip("/")
STATE_FILE = os.environ.get("STATE_FILE", "state.json")
EVENTS_FILE = os.environ.get("EVENTS_FILE", "events.log")
TIMEOUT = int(os.environ.get("TIMEOUT", "20"))

KEEN_HOST = os.environ.get("KEEN_HOST", "").strip()
KEEN_SSH_USER = os.environ.get("KEEN_SSH_USER", "").strip()
KEEN_SSH_PASS = os.environ.get("KEEN_SSH_PASS", "").strip()
LIGHT_DEVICES = os.environ.get("LIGHT_DEVICES", "").strip()
LIGHT_THRESHOLD = int(os.environ.get("LIGHT_THRESHOLD", "3"))  # проверок подряд (~15 мин)
DEVICES_FILE = os.environ.get("DEVICES_FILE", "devices.json")   # MAC → человеческое имя устройства
PULSE_ROTATE = os.environ.get("PULSE_ROTATE", "") == "1"        # форсировать архивацию недели (для теста)
GH_REPO = os.environ.get("GH_REPO", "grimori-web/home-watchdog")
FAIL_THRESHOLD = int(os.environ.get("FAIL_THRESHOLD", "4"))  # неудачных проверок ПОДРЯД до тревоги; поднято с 3 (04.12): 4 окна SSL по 8/8/13/19 мин за один день — порог 4 отсеивает мелочь, реальный простой дома проходит и через 5+

# Перекрёстная самопроверка дома (вариант А, 04.12): wake-report на роутере раз в 5 минут
# сам дергает дом-адрес изнутри и пишет home-state.json в репозиторий. Вахтёр при пороге
# сверяется: если роутер жив и подтверждает дом — снаружи сбой только на пути GitHub→релей,
# аларм НЕ отправляем (философия пользователя: роутер работает — пушей нет).
HOME_STATE_FILE = os.environ.get("HOME_STATE_FILE", "home-state.json")
HOME_STALE_MIN = int(os.environ.get("HOME_STALE_MIN", "12"))  # свежесть самопроверки: пуш каждые 5 мин, протухшим считаем старше 12
# Dead man's switch для отчётов самого роутера: если home-state.json появился (wake-report
# установлен) и перестал обновляться на HB_STALE_MIN минут — значит умер канал отчётов
# (роутер, сеть или Entware-крон). Предупреждаем один раз, повтор — после восстановления.
HB_STALE_MIN = int(os.environ.get("HB_STALE_MIN", "30"))


def home_state_raw():
    """dict или None: home-state.json как есть, без проверки свежести.
    None — файла действительно нет (404, контроль неактивен).
    Строка "error" — прочитать не удалось (рейт-лимит/сеть) — НЕ считать отсутствием файла.
    Без этого сбой API тихо перезаряжал бы heartbeat и съедал сообщение о восстановлении (05.12)."""
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{GH_REPO}/contents/{HOME_STATE_FILE}",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "home-watchdog/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        return json.loads(base64.b64decode(data["content"]))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        return "error"
    except Exception:
        return "error"


def home_state():
    """dict или None: свежий (≤ HOME_STALE_MIN мин) home-state.json от роутера.
    None = данных нет или протухли (роутер умер / сети нет / пуш не прошёл)."""
    payload = home_state_raw()
    if not isinstance(payload, dict):
        return None
    age = int(time.time()) - int(payload.get("ts") or 0)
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


def classify_cause(reason, light_state):
    """Первичная классификация причины недоступности (снаружи мы не всё можем узнать).

    питание — светозависимые устройства отрублены (возможно, сел ИБП или выключен автомат);
    релей   — зависание TLS на облачном релейе KeenDNS (характерные окна);
    канал   — сеть недостижима целиком (провайдер, DNS);
    сеть    — прочее, уточнить нечем."""
    if light_state == "OFF":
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
        return time.strftime("%d.%m %H:%M", time.localtime(ts, ZoneInfo("Europe/Moscow")))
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

    downs = [(_mins(parts), ts, _cause(parts)) for ts, parts in events if parts[1] == "UP"]
    lights = [(_mins(parts), ts) for ts, parts in events if parts[1] == "LIGHT_ON"]
    blips = [(_mins(parts), _cause(parts), ts) for ts, parts in events if parts[1] == "BLIP"]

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
    ongoing_cause = ""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                st = json.load(f)
            if st.get("status") == "DOWN" and st.get("down_since"):
                ds = st["down_since"]
                if ds > window_start.timestamp():
                    net_ongoing = int((now.timestamp() - ds) / 60)
                    ongoing_cause = st.get("last_cause", "") or "сеть"
            if st.get("light_state") == "OFF" and st.get("light_off_since"):
                ls = st["light_off_since"]
                if ls > window_start.timestamp():
                    light_ongoing = int((now.timestamp() - ls) / 60)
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
            parts.append(f"• Самый долгий простой: {_fmt_minutes(worst[0])} — "
                         f"{local_time(worst[1].timestamp())[:5]}{extra}")
        listing = "; ".join(
            f"{local_time(ts.timestamp())[:5]} ({_fmt_minutes(m)}"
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

    send(text)


# ---------------- датчик света (список клиентов через HTTPS RCI API) ----------------

def _collect_macs(node):
    """Собрать MAC-адреса из ответа RCI любой формы: плоский список, словарь с ключами
    (например {"station": [...]}) или вложенные структуры. Учитываются только
    элементы со статусом не «down». """
    macs = []
    if isinstance(node, dict):
        mac = str(node.get("mac", "")).lower().replace("-", ":")
        link = str(node.get("link", "")).lower()
        if mac and link != "down":
            macs.append(mac)
        for value in node.values():
            macs.extend(_collect_macs(value))
    elif isinstance(node, list):
        for item in node:
            macs.extend(_collect_macs(item))
    return macs


def get_clients():
    """Живые Wi-Fi-подключения через RCI API по HTTPS (тот же канал, что и у базовой проверки).
    SSH через облачный релей KeenDNS не проксируется, поэтому опираемся на HTTPS.
    Авторизация: GET /auth (X-NDM-Challenge/X-NDM-Realm) -> POST /auth с sha256(challenge+md5(login:realm:password)).
    """
    raw = KEEN_HOST or WATCH_URL
    host = raw.split("//", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0].strip()
    if not host:
        raise ValueError("не задан адрес роутера (KEEN_HOST/WATCH_URL)")
    import urllib.request, urllib.error, http.cookiejar, hashlib
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    def http_call(method, path, data=None, ctype=None, tries=3):
        last = None
        for _ in range(tries):
            try:
                req = urllib.request.Request(f"https://{host}{path}", data=data, method=method)
                if ctype:
                    req.add_header("Content-Type", ctype)
                with opener.open(req, timeout=10) as resp:
                    return resp.status, dict(resp.headers), resp.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers), e.read().decode("utf-8", "replace")
            except Exception as e:
                last = e
                time.sleep(3)
        raise ConnectionError(f"{path}: {type(last).__name__}: {last}")

    st, hdr, _ = http_call("GET", "/auth")
    challenge = hdr.get("X-NDM-Challenge", "")
    realm = hdr.get("X-NDM-Realm", "")
    if st != 200:  # 200 = уже авторизованы; иначе входим
        if st != 401:
            raise ConnectionError(f"/auth ответил {st}")
        md5_hex = hashlib.md5(f"{KEEN_SSH_USER}:{realm}:{KEEN_SSH_PASS}".encode()).hexdigest()
        pw_hash = hashlib.sha256((challenge + md5_hex).encode()).hexdigest()
        payload = json.dumps({"login": KEEN_SSH_USER, "password": pw_hash}).encode()
        st2, _, _ = http_call("POST", "/auth", payload, "application/json")
        if st2 != 200:
            raise PermissionError(f"вход в роутер не удался (HTTP {st2}) — проверь KEEN_SSH_USER/KEEN_SSH_PASS")

    last_err = None
    # Только ассоциации: таблица ip/hotspot/host — это DHCP-кэш, записи живут часами
    # после отключения питания и дезинформируют датчик света. При недоступности
    # ассоциаций (окно пути) свет берётся из home-state.json (самопроверка роутера).
    # Если когда-нибудь появится проводное светозависимое устройство — вернём отдельный путь.
    for path in ("/rci/show/associations",):
        try:
            st3, _, body3 = http_call("GET", path)
        except Exception as e:
            last_err = str(e)[:120]
            continue
        if st3 != 200:
            last_err = f"HTTP {st3} на {path}"
            continue
        try:
            data = json.loads(body3)
        except Exception:
            last_err = f"ответ не JSON ({path}): {body3[:100]}"
            continue
        macs = _collect_macs(data)
        print(f"RCI: список ассоциаций получен (формат: {type(data).__name__}), клиентов: {len(macs)}")
        return " ".join(macs)
    raise RuntimeError(f"RCI не дал список клиентов ({last_err})")


import re

def _looks_like_mac(s):
    return bool(re.fullmatch(r"([0-9a-f]{2}[:-]){5}[0-9a-f]{2}", s.lower()))


def check_light():
    """None = проверка не настроена/не удалась; True/False = свет, по мнению датчика."""
    if not (LIGHT_DEVICES and KEEN_SSH_USER and KEEN_SSH_PASS):
        return None
    try:
        out = get_clients().lower()
    except Exception as e:
        print("Проверка света пропущена:", str(e)[:120])
        return None
    try:
        with open(DEVICES_FILE, encoding="utf-8") as f:
            names_map = {str(k).lower(): str(v) for k, v in json.load(f).items()}
    except Exception:
        names_map = {}
    names, macs = [], []
    for d in LIGHT_DEVICES.split(","):
        d = d.strip()
        if not d:
            continue
        if _looks_like_mac(d):
            macs.append(d.lower().replace("-", ":"))
        else:
            names.append(d.lower())
    out_norm = out.replace("-", ":")  # MAC может прийти с дефисами вместо двоеточий
    matched = [n for n in names if n in out] + [m for m in macs if m in out_norm]
    pretty = [names_map.get(x, x) for x in matched]
    print(f"Датчик света: из {len(names) + len(macs)} светозависимых устройств в сети {len(matched)}: "
          f"{', '.join(pretty) or '—'}")
    return len(matched) > 0


def devices_label():
    """Человекочитаемые имена светозависимых устройств (или MAC'и, если карты нет)."""
    try:
        with open(DEVICES_FILE, encoding="utf-8") as f:
            m = json.load(f)
        return ", ".join(str(v) for v in m.values()) or LIGHT_DEVICES
    except Exception:
        return LIGHT_DEVICES


def _recipient_ok(value):
    """Проверка адресата: должно быть натуральное число (заглушки вроде '0' не считаются)."""
    try:
        return int(str(value).strip()) > 0
    except (TypeError, ValueError):
        return False


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("whoami", "test", "pulse"):
        if sys.argv[1] == "test":
            if not channel():
                print("Канал не задан — заполните токены в секретах")
                return
            send("🔔 Тест вахтёра: связь с GitHub есть, канал уведомлений работает. Дом на связи.")
        elif sys.argv[1] == "pulse":
            pulse()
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

    state = {"status": None, "down_since": None, "fail_count": 0, "first_fail_ts": None}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            pass

    prev_status = state.get("status")
    down_since = state.get("down_since")
    fail_count = int(state.get("fail_count") or 0)
    first_fail_ts = state.get("first_fail_ts")

    if prev_status is None:
        # первый запуск: фиксируем состояние, сообщаем разово
        if alive:
            send(f"👋 Вахтёр запущен. Дом: в сети ({info}).")
        else:
            send(f"👋 Вахтёр запущен. Первая проверка не прошла ({info}). "
                 f"Тревога — после {FAIL_THRESHOLD} неудач подряд.")
        state["status"] = "UP"
        if not alive:
            fail_count, first_fail_ts = 1, now_ts
        append_event("START", reason=info)
    elif alive:
        if prev_status == "DOWN" and down_since:
            mins = max(1, (now_ts - down_since) // 60)
            # пушим «вернулся» только если аларм реально уходил в Telegram;
            # подавленное окно пути закрывается молча — но с событием в журнале
            if state.get("alarm_pushed", True):
                send(f"✅ Дом вернулся в сеть в {local_time(now_ts)}. Недоступен был ~{mins} мин "
                     f"(с {local_time(down_since)}).")
            append_event("UP", mins=mins, cause=state.get("last_cause", ""))
        elif fail_count > 0:
            # сбой был, но до тревоги не дотянул — «мигание» транспорта, без тревоги
            blip = max(1, (now_ts - (first_fail_ts or now_ts)) // 60)
            append_event("BLIP", mins=blip, reason=str(state.get("last_fail_reason", "")),
                         cause=state.get("last_cause", ""))
            print(f"Мигание закрылось без тревоги: серия ~{blip} мин (счётчик был {fail_count}/{FAIL_THRESHOLD}).")
        # обновляем поля, не стирая световые (light_state/light_checks/light_off_since)
        state["status"] = "UP"
        state["down_since"] = None
        state["alarm_pushed"] = False
        fail_count, first_fail_ts = 0, None
    else:
        fail_count += 1
        first_fail_ts = first_fail_ts or now_ts
        if fail_count == 1 or not state.get("last_cause"):
            # классификация причины: свет — по последнему известному состоянию датчика,
            # остальное — по тексту ошибки (снаружи точнее не узнать)
            state["last_cause"] = classify_cause(info, state.get("light_state"))
        if prev_status == "DOWN":
            # тревога уже объявлена: фиксируем продолжение простоя
            state["down_since"] = down_since or first_fail_ts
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
                append_event("DOWN", reason=info, cause="путь (дом жив изнутри)")
                print("Аларм подавлен: изнутри дом жив (самопроверка роутера свежая) — "
                      "сбой на пути GitHub→релей. В Telegram тишина, факт в журнале.")
            else:
                state["alarm_pushed"] = True
                send(f"🚨 Дом недоступен с {local_time(first_fail_ts)}: {WATCH_URL} не отвечает ({info}). "
                     f"Неудачных проверок подряд: {fail_count}.")
                append_event("DOWN", reason=info, cause=state.get("last_cause", ""))
                state["status"] = "DOWN"
                state["down_since"] = first_fail_ts
        else:
            print(f"Неудачная проверка {fail_count}/{FAIL_THRESHOLD}: {info} — ждём, тревога по порогу {FAIL_THRESHOLD}")
        # обновляем поля, не стирая световые

    # сквозные счётчики сбоев (перезаписываются в любом сценарии)
    state["fail_count"] = fail_count
    state["first_fail_ts"] = first_fail_ts
    state["last_fail_reason"] = "" if alive else info

    # --- датчик света (работает только когда дом жив) ---
    if alive:
        light_on = check_light()
        light_src = "RCI"
        if light_on is None:
            # RCI недоступен (окно пути у релея) — берём локальное мнение роутера:
            # wake-report определяет свет ndmq'ом изнутри и пушит в home-state.json
            hs = home_state()
            if hs is not None and hs.get("light") in ("on", "off"):
                light_on = (hs.get("light") == "on")
                light_src = "роутер (home-state)"
                print("RCI недоступен — свет взят из самопроверки роутера.")
        if light_on is not None:
            prev_light = state.get("light_state")
            if light_on:
                if prev_light == "OFF" and state.get("light_off_since"):
                    mins = max(1, (now_ts - state["light_off_since"]) // 60)
                    send(f"💡 Свет вернулся в {local_time(now_ts)}. Не было ~{mins} мин. "
                         f"Всё восстановилось.")
                    append_event("LIGHT_ON", mins=mins)
                state.update(light_state="ON", light_checks=0, light_off_since=None)
            else:
                checks = state.get("light_checks", 0) + 1
                state["light_checks"] = checks
                print(f"Счётчик света ({light_src}): {checks}/{LIGHT_THRESHOLD}")
                if checks >= LIGHT_THRESHOLD:
                    state["light_state"] = "OFF"
                    state["light_off_since"] = state.get("light_off_since") or now_ts
                    if prev_light != "OFF":
                        send(f"💡 Свет отрублен: роутер работает от ИБП — светозависимые "
                             f"устройства ({devices_label()}) не видны ~{LIGHT_THRESHOLD * 5} мин. "
                             f"Сеть жива, отрезан только свет.")
                        append_event("LIGHT_OFF", reason="router_on_ups")

    # --- heartbeat: жив ли канал отчётов самого роутера (home-state.json) ---
    # Активен только когда wake-report установлен и файл есть. Если дом мёртв (DOWN
    # уже объявлен) — дублировать пуши не нужно, факт пишем в журнал молча.
    if alive:
        hs_raw = home_state_raw()
        if hs_raw is None:
            state["hb_warned"] = False   # файла нет — контроль неактивен (wake-report не установлен)
        elif not isinstance(hs_raw, dict):
            print("Heartbeat: не смог прочитать home-state.json (сбой API) — контроль пропускает прогон, состояние не трогаем")
        else:
            hb_age = max(0, (now_ts - int(hs_raw.get("ts") or 0)) // 60)
            if hb_age > HB_STALE_MIN:
                if not state.get("hb_warned"):
                    append_event("HB_STALE", mins=hb_age)
                    if state.get("status") != "DOWN":
                        send(f"⏰ Роутер перестал отчитываться: самопроверка не обновляется ~{hb_age} мин "
                             f"(сеть дома или крон wake-report?).")
                    state["hb_warned"] = True
            else:
                if state.get("hb_warned"):
                    send("🔄 Роутер снова отчитывается (самопроверка свежая).")
                    append_event("HB_OK")
                state["hb_warned"] = False

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    final_status = state.get("status") or "UP"
    print(f"Состояние: {final_status}; проверка: {'успех' if alive else 'неудача'} ({info}); "
          f"неудач подряд: {fail_count}/{FAIL_THRESHOLD}; сохранено в {STATE_FILE}")


if __name__ == "__main__":
    main()
