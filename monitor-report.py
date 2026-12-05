#!/usr/bin/env python3
"""Dead man's switch мониторинг-сервера: раз в час пушит monitor-state.json в репо вахтёра.
Вахтёр (GitHub Actions) следит за свежестью файла — если протух на MON_STALE_MIN,
в Telegram уйдёт «🖥 Мониторинг-сервер перестал отчитываться».

Токен: PAT с правом Contents R/W на репозиторий (можно тот же, что у вахтёра),
хранится в файле ~/.gh.monitor-pat (chmod 600)."""
import base64, json, os, time, urllib.error, urllib.request

REPO = "grimori-web/home-watchdog"
FILE = "monitor-state.json"
PAT_FILE = os.path.expanduser("~/.gh.monitor-pat")


def gh(method, path, payload=None):
    token = open(PAT_FILE).read().strip()
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/contents/{path}",
        data=data, method=method,
        headers={"Accept": "application/vnd.github+json",
                 "Authorization": f"Bearer {token}",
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
print("pushed:", json.dumps(state, ensure_ascii=False))
