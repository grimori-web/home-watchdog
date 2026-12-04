#!/bin/sh
# wake-report.sh — доклад от лица дома (v2).
# Теперь умеет три режима: main (основной канал), reserve (свисток/резерв), down (интернета нет).
# Ставится в /opt/home/watchdog/ (Entware), запускается cron каждые 5 минут.
# Секреты рядом (chmod 600): tg.token — токен бота, tg.chat — chat_id.

DIR="${WAKE_DIR:-/opt/home/watchdog}"     # переопределяется только для тестов
STATE="$DIR/net-state"
WATCH_URL="https://grimori.netcraze.link/"   # дом-адрес, за которым следит вахтёр
LIGHT_MAC="60:3d:61:c3:93:08"                # светозависимое устройство (Яндекс Станция 3)
MAIN_WAN="GigabitEthernet1"                  # основной WAN — из 'show internet status' (gateway.interface)

TOKEN="$(cat "$DIR/tg.token" 2>/dev/null)"
CHAT="$(cat "$DIR/tg.chat" 2>/dev/null)"
now=$(date +%s)
PREV_MODE="main"
DOWN_TS=0
DOWN_LIGHT="unknown"
RESERV_TS=0
[ -f "$STATE" ] && . "$STATE"

notify() {
    if [ -n "$TOKEN" ] && [ -n "$CHAT" ]; then
        curl -4 -s -m 10 -o /dev/null "https://api.telegram.org/bot$TOKEN/sendMessage" \
            -d chat_id="$CHAT" --data-urlencode "text=$1"
    else
        echo "[notify] $1"
    fi
}

# --- 1. состояние интернета: сначала собственное мнение роутера (ndmq), затем ручная проверка ---
NET_OK=""
CUR_WAN=""
NDMQ=""
if command -v ndmq >/dev/null 2>&1 || [ -x /opt/bin/ndmq ]; then
    NDMQ="$(command -v ndmq || echo /opt/bin/ndmq)"
    OUT=$("$NDMQ" -p 'show internet status' 2>/dev/null)
    NET_OK=$(printf '%s' "$OUT" | tr ',{}' '\n\n\n' | grep '"internet"' | head -1 | sed 's/.*: *//')
    CUR_WAN=$(printf '%s' "$OUT" | tr ',{}' '\n\n\n' | grep '"interface"' | head -1 | sed 's/.*"\([^"]*\)".*/\1/')
fi
if [ -z "$NET_OK" ]; then
    # ndmq нет — проверяем сами
    if curl -4 -s -m 8 -o /dev/null "https://1.1.1.1"; then NET_OK=true; else NET_OK=false; fi
fi

# --- 2. свет: светозависимое устройство видно в Wi-Fi-клиентах? ---
LIGHT_STATE="unknown"
if [ -n "$NDMQ" ]; then
    if "$NDMQ" -p 'show associations' 2>/dev/null | grep -qi "$LIGHT_MAC"; then
        LIGHT_STATE="on"
    else
        LIGHT_STATE="off"
    fi
fi

# --- 3. режим ---
if [ "$NET_OK" = "false" ]; then
    MODE="down"
elif [ -n "$CUR_WAN" ] && [ "$CUR_WAN" != "$MAIN_WAN" ]; then
    MODE="reserve"
else
    MODE="main"
fi

# --- 4. переходы и доклады ---
case "$MODE" in
down)
    if [ "$PREV_MODE" != "down" ] || [ "$DOWN_TS" = "0" ]; then
        DOWN_TS=$now
        DOWN_LIGHT=$LIGHT_STATE
    fi
    ;;
reserve)
    RESERV_TS=$now
    if [ "$PREV_MODE" = "down" ] && [ "$DOWN_TS" != "0" ]; then
        mins=$(( (now - DOWN_TS) / 60 ))
        notify "🏠 Дом снова в сети: простой ~${mins} мин. Интернет сейчас идёт через РЕЗЕРВ (${CUR_WAN:-свисток})."
    elif [ "$PREV_MODE" != "reserve" ]; then
        notify "🔄 Интернет перешёл на резерв: активный WAN ${CUR_WAN:-неизвестен} (с $(date '+%H:%M')). Основной канал недоступен."
    fi
    ;;
main)
    if [ "$PREV_MODE" = "down" ] && [ "$DOWN_TS" != "0" ]; then
        mins=$(( (now - DOWN_TS) / 60 ))
        if [ "$DOWN_LIGHT" = "off" ]; then
            CAUSE="во время сбоя свет был отрублен — вероятно питание/ИБП"
        elif [ "$DOWN_LIGHT" = "unknown" ]; then
            if curl -4 -s -m 8 -o /dev/null "$WATCH_URL"; then
                CAUSE="интернет у роутера есть, дом-адрес жив — сбой был коротким или на пути GitHub"
            else
                CAUSE="интернет есть, но дом-адрес не отвечает — вероятно релей KeenDNS"
            fi
        else
            CAUSE="свет был в норме — вероятно канал/провайдер"
        fi
        notify "🏠 Дом снова в сети: простой ~${mins} мин. Причина со стороны роутера: ${CAUSE}."
    fi
    if [ "$PREV_MODE" = "reserve" ] && [ "$RESERV_TS" != "0" ]; then
        rmins=$(( (now - RESERV_TS) / 60 ))
        notify "🔄 Основной канал вернулся: резерв держал ~${rmins} мин."
    fi
    RESERV_TS=0
    ;;
esac

# --- 5. сохранить состояние (на флешке — переживает отключение питания) ---
{
    echo "PREV_MODE=$MODE"
    echo "DOWN_TS=$DOWN_TS"
    echo "DOWN_LIGHT=$([ "$MODE" = "down" ] && echo "$LIGHT_STATE" || echo unknown)"
    echo "RESERV_TS=$RESERV_TS"
} > "$STATE"
