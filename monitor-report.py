#!/usr/bin/env python3
"""Dead man's switch мониторинг-сервера: раз в час пушит monitor-state.json в репо вахтёра.
Вахтёр (GitHub Actions) следит за свежестью файла — если протух на MON_STALE_MIN,
в Telegram уйдёт «🖥 Мониторинг-сервер перестал отчитываться».

Токен: PAT с правом Contents R/W на репозиторий (можно тот же, что у вахтёра),
хранится в файле ~/.gh.monitor-pat (chmod 600).

v2 (07.12.2026): повторы PUT с перезапросом sha (409/сетевые сбои больше не роняют скрипт),
проверка токена на старте (есть/непуст, мягкое предупреждение о правах), явный код выхода."""
import base64, json, os, sys, time, urllib.error, urllib.request

REPO = "grimori-web/home-watchdog"
FILE = "monitor-state.json"
PAT_FILE = os.path.expanduser("~/.gh.monitor-pat")


def get_token():
    """Проверка токена один раз на старте: наличие, непустота, мягкое предупреждение о правах."""
    if not os.path.exists(PAT_FILE):
        raise SystemExit(f"Файл токена не найден: {PAT_FILE}")
    st = os.stat(PAT_FILE)
    if st.st_mode & 0o077:
        print(f"ПРЕДУПРЕЖДЕНИЕ: права на {PAT_FILE} широкие ({oct(st.st_mode & 0o777)}) — рекомендуется 600")
    with open(PAT_FILE) as f:
        token = f.read().strip()
    if not token:
        raise SystemExit(f"Файл токена пуст: {PAT_FILE}")
    return token


TOKEN = get_token()


def gh(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/contents/{path}",
        data=data, method=method,
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": f"Bearer {TOKEN}",
                 "User-Agent": "monitor-report/1.0",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


uptime_s = int(float(open("/proc/uptime").read().split()[0]))
mem_avail_kb = next(int(l.split()[1]) for l in open("/proc/meminfo") if l.startswith("MemAvailable"))
st = os.statvfs("/")
disk_used = round(100 * (1 - st.f_bavail / st.f_blocks), 1)

state = {
    "self_ok": True,
    "ts": int(time.time()),
    "uptime_hours": uptime_s // 3600,
    "mem_avail_mb": mem_avail_kb // 1024,
    "disk_used_pct": disk_used,
}


def push_with_retry(attempts=3):
    """PUT с повторами. Перед каждой попыткой — свежий sha: если предыдущий запрос
    всё же дошёл до GitHub, повторный PUT с новым sha безопасно перезапишет файл
    (contents-API это перезапись, дублей быть не может)."""
    for i in range(attempts):
        try:
            sha = None
            try:
                sha = gh("GET", FILE).get("sha")
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
            body = {
                "message": "monitor-state " + time.strftime("%Y-%m-%d %H:%M"),
                "content": base64.b64encode(json.dumps(state).encode()).decode(),
            }
            if sha:
                body["sha"] = sha
            gh("PUT", FILE, body)
            return True
        except Exception as e:
            print(f"Попытка {i + 1}/{attempts} не удалась: {e}")
            if i < attempts - 1:
                time.sleep(2 ** i)
    print(f"Не удалось отправить состояние за {attempts} попыток — вахтёр увидит протухший файл")
    return False


if __name__ == "__main__":
    if push_with_retry():
        print("pushed:", json.dumps(state, ensure_ascii=False))
        sys.exit(0)
    sys.exit(1)
