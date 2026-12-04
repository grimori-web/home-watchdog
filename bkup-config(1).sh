#!/bin/sh
# bkup-config.sh — ежедневный бэкап running-config в ПРИВАТНЫЙ репозиторий-приёмник.
# Секрет: gh.token — fine-grained PAT с правом Contents: Read and write на оба репозитория:
#   home-watchdog (публичный, для вахтёра) и home-watchdog-backups (приватный, сюда уходит конфиг).

DIR="/opt/home/watchdog"
REPO="grimori-web/home-watchdog-backups"
TOKEN="$(cat "$DIR/gh.token" 2>/dev/null)"
TMP="/tmp/running-config.txt"

[ -n "$TOKEN" ] || { echo "нет gh.token — выходим"; exit 1; }

NDMQ="$(command -v ndmq || echo /opt/bin/ndmq)"
"$NDMQ" -p 'show running-config' > "$TMP" 2>/dev/null
[ -s "$TMP" ] || { echo "не удалось получить running-config (ndmq найден? $NDMQ)"; exit 1; }

CONTENT=$(base64 "$TMP" | tr -d '\n')
DATE=$(date +%F)
STAMP=$(date '+%Y-%m-%d %H:%M')

CODE=$(curl -4 -s -o /tmp/bkup-resp.json -w "%{http_code}" -X PUT \
  "https://api.github.com/repos/$REPO/contents/backups/config-$DATE.txt" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Accept: application/vnd.github+json" \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"backup config $STAMP\",\"content\":\"$CONTENT\"}")

if [ "$CODE" = "201" ]; then
    echo "бэкап загружен: backups/config-$DATE.txt"
else
    MSG=$(head -c 200 /tmp/bkup-resp.json 2>/dev/null)
    echo "ошибка загрузки (HTTP $CODE): $MSG"
    # сообщить в Telegram, если секреты на месте
    TGT="$(cat "$DIR/tg.token" 2>/dev/null)"
    TGC="$(cat "$DIR/tg.chat" 2>/dev/null)"
    if [ -n "$TGT" ] && [ -n "$TGC" ]; then
        curl -4 -s -m 10 -o /dev/null "https://api.telegram.org/bot$TGT/sendMessage" \
            -d chat_id="$TGC" --data-urlencode "text=⚠️ bkup-config: не смог загрузить конфиг в $REPO (HTTP $CODE). Проверь gh.token/права и доступ к GitHub."
    fi
fi
rm -f /tmp/bkup-resp.json
