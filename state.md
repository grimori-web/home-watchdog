# STATE — бортовой журнал вахтёра

Правило: любое изменение параметров системы сначала попадает сюда, потом в память.
Если этот файл и память/чат расходятся — прав файл. Обновляется при каждом изменении.

## Версии (на 31.12.2026)
- `watchdog.py` (GitHub) — **v5.16** (в бою с 31.12 10:50; 56875 байт; py_compile OK,
  проверен по API; база v5.15 + счётчик «сбой API»: API_FAIL_PUSH_AFTER=3 в hs-ветке —
  пуш «вахтёр не может прочитать состояние» после 3 подряд; state.json: api_fail_streak,
  api_fail_pushed; ms-ветка не тронута). Кандидат из инцидента 30.12 реализован.
- `watchdog.py` (GitHub) — **v5.15** (в бою с 24.12 16:10; коммит ec228deeab; live md5
  828150411e447f93cf4b7581b5815644, 69643 байт): база v5.14 + распределение ролей —
  письма с маркером [ntfy:ok] не дублируются в TG (квитируются как раньше), [ntfy:fail]
  и письма без маркера доставляются прежним путём; свет-ветки сверяются с mail-outbox
  (OUTBOX_SIGHT=1800, фразы «Свет отрублен»/«Свет вернулся»/«Свет тоже вернулся») —
  при докладе роутера вахтёр молчит, событие с пометкой via_outbox. Первый прогон
  16:12 success. База v5.14 (14.12 13:01, коммит 3524b3d741): home-state на прямое
  GitHub-чтение.
- `wake-report.sh` (роутер) — **v3.6.2** (в бою с 31.12 11:27 МСК; md5 2787779a71ba214c8d3094a97942415e,
  39824 байт; база v3.6.1 — с 25.12 09:19, md5 475a89e4c6050a596d70fc8f4f10c29f, 39159 байт, фикс:
  tags в JSON — массив ["house"], не строка; баг v3.6 дал ntfy HTTP 400 на световых пуши 08:03/08:15,
  резерв [ntfy:fail]→вахтёр отработал — + v3.6.2: терминология «Сеть вернулась» → «Питание вернулось»
  (парное к «Питание пропало»); оси питание (mains) / свет / интернет (WAN) не смешиваются; логика не тронута;
  свет-фразы дедупликации вахтёра не менялись — совместимость с v5.16 полная; деплой по решению Димы 31.12
  после повторного вскрытия путаницы «сеть = кабель vs электросеть»).
  Бэкап bak-v3.6 создан ДО перезаписи (правило 1 соблюдено). Состав v3.6 сохранён:
  (1) notify_all() — единая точка всех бытовых докладов: ntfy POST JSON (3 попытки, пауза 2 с,
  Bearer из ntfy.token) И письмо в outbox с маркером [ntfy:ok]/[ntfy:fail]; TG с роутера больше не дёргается;
  (2) свет-триггеры на роутере: 2 тика подряд off (антидребезг), при MAINS_OK=0 молчание, при живой сети —
  доклады «Свет отрублен»/«Свет вернулся, не был ~N мин»; LIGHT_PEND/LIGHT_OFF_TS в net-state;
  (3) начало темноты при сессии АКБ = UPS_BATT_TS (закрывает кейс «168 vs 152»);
  (4) финал питания 0→1 — один пуш со строкой света; MAINS_RETURNED гасит свет-доклад при одновременном возврате;
  (5) приоритеты ntfy: 4=звук/вибрация, 3=тихая; (6) канал включается файлом ntfy.url (первая строка — URL);
  нет файла → поведение v3.5.1; check_secrets проверяет ntfy.token (chmod 600, иначе стоп с письмом rc=1).
  Бэкап на роутере: wake-report.sh.bak-v3.5.1 (md5 8ac7cb4cef8e52f87e1f94206becaf2f, 32051 байт).
  Фичи базы v3.5 сохранены: ups_record_min=1594 мин (26,5 ч) — легитимный рекорд тестового разряда АКБ 19.12
  (старт 310 от 06→07.12); вопрос «проверка логики обновления рекорда» закрыт 25.12. и ups_remaining_min = рекорд − elapsed; расчёт вынесен
  из пуш-блока — рекорд ведётся и без gh.token; net_ok (1/0) в home-state.json → метрика
  home_net_ok (для волны 2 дашборда); MAINS_OK определяется по измеренной мощности (POWER_W > 1);
  PLUG_IP=192.168.1.141; фикс черновика: доклад рекорда — notify || add_mail, флаг гасится
  после доставки; RECORD_PREV гасится после доклада.
  `watchdog.yml` — с 12.12 16:50 (md5 c841f3a9b79dcd2f8a3cc083130f9488, 6893 байт):
  шаг «Сохранить состояние» if: ${{ !cancelled() }}, git add с явным списком
  (state.json events.log mail-ack.json reports/), actions закреплены по SHA
  (checkout v4.4.0, setup-python v5.6.0). Страховка vahter-backup (12.12): перед fallback
  reset --hard незакоммиченные отчёты копируются в /tmp/vahter-backup, после reset
  возвращаются в reports/ и коммитятся следующим прогоном. Первый бой — пульс 13.12 21:00,
  штатно.
- `bkup-config.sh` (роутер) — **v2.8** (в бою с 27.12 15:28; md5 68aeaf7b30b9bac0d8ded987be9087be,
  11078 байт; деплой 15:28, резерв bak-v2.7 до перезаписи, md5 на роутере сверена 15:30)
  База v2.8: тело PUT через временный файл (printf '%s' "$BODY" > BODY_FILE,
  curl --data-binary "@$BODY_FILE") — running-config вырос до 113871 байт,
  base64-тело ~152 КиБ превысило MAX_ARG_STRLEN (128 КиБ на аргумент) → exec curl
  падал E2BIG, stderr подавлен, CODE пуст — «HTTP нет» (аларм 27.12 04:17 и ручные
  прогоны). GET-тест подтвердил живость DNS/TLS/токена/URL. Ручной прогон 27.12
  создал config-2026-12-27.txt — дыра за 27-е закрыта. Первый автоматический крон
  на v2.8: 28.12 04:17 (контроль).
- `monitor-report.py` (Beget) — **v3** (в бою с 12.12): строгая проверка прав на секреты.
- Хранилище версий боевых файлов — приватный репо **home-scripts** (12.12): README
  с реестром (версии, размеры, md5) + боевые копии wake-report, bkup-config и 6
  файлов мониторинга; alerts.yml — 12.12 (md5 3d215da65c2416cdcd331a02e38f0eb5,
  2553 байта; SiteSlow порог 2 с + фильтр job="blackbox_http").
- Мониторинг-кит (Beget) — **v4**: пины prom v3.16.0 / AM v0.35.1 / grafana 13.3.2 + digest трёх экспортеров,
  logging 10m×3, алерты for:12m, inhibit SiteDown→SiteSlow, fail2ban (ipset, %6Cogin-вариант в filter.d).
- TG-токен перегенерирован 07.12 (GitHub Secrets + alertmanager.yml + роутер tg.token);
  утечка в лог отладки 22.12 (вместе с gh.token): PAT перегенерирован 25.12
  (+ Forgejo-зеркала 26.12), tg-токен — решение Димы 29.12: НЕ ротировать
  («утечки нет»); проскок в лог зафиксирован.
- wake-report v3.5.1 (23.12 00:03): fallback при потере связи Шелли закрыт — недоступен →
  mains_ok=0/power_w=0 публикуются (метрика не стейлится); триггер АКБ и рекорд — по питанию,
  не по свету; доклады переходов питания 1→0 и 0→1 (PREV_MAINS в net-state, первый тик молчит).
  md5 8ac7cb4c, rc=0, тесты 5/5.

### Forgejo (TCC, 45.83.26.50) — с 13.12
- Forgejo 15.0.13 (взята выстоянная; последняя 17.0.3), Docker; Caddy auto-HTTPS:
  git.grimori-home.ru; raw/api/v1 без токена (проверено из песочницы).
- Зеркало: pull-mirror dima/home-watchdog, синк 10 мин (GitHub = источник правды,
  Forgejo = приёмник).
- Бэкап: restic-репозиторий на Beget (sftp), ключ id_ed25519_forgejo на Beget,
  таймер forgejo-backup 04:30 UTC (07:30 МСК), ретеншн 7d+4w, env-файл 600.
- Приватное репо vault — для личного (перенос с публичного home-watchdog, решение 12.12).

### ntfy-канал (Beget) — с 24.12
- DNS: ntfy.grimori-home.ru → 85.198.100.79 (панель Beget, A-запись).
- Сервис: docker ~/ntfy, binwiederhier/ntfy:v2.39.0, 127.0.0.1:8081→80 (listen-http по умолчанию :80),
  cache 48h, auth-file users.db, auth-default-access deny-all, user dima (admin), токен на роутере
  ntfy.token (chmod 600). Логи json-file 10m×3.
- Caddy СИСТЕМНЫЙ (не docker), /etc/caddy/Caddyfile: блок ntfy.grimori-home.ru → reverse_proxy
  127.0.0.1:8081; бэкап Caddyfile.bak-ntfy-20261224. Public health: HTTP 200 {"healthy":true}.
- Темы: `home` — бытовые события роутера; `servers` — зарезервировано под алерты серверов.
- Тест-пуш с Beget и с роутера доходит на телефон (3 доставки подряд 24.12 ~20:22).
- SevStar блокировал только api.telegram.org — ntfy проходит, канал снимает ограничение Telegram.

### SSH-хаб Ghost Hub (Beget, 159.194.198.176) — с 29.12
- Beget-подсеть (тот же аккаунт), Ubuntu 26.04, 1/1/10, 264 ₽/мес;
  hostname ghost-hub (hostnamectl + /etc/hosts, 30.12 09:29).
- День 0 завершён 29.12 (19:11–20:53): юзер dima+sudo по ключу id_ed25519_ghost (ПК),
  root мёртв (PermitRootLogin no), порт 22222, ufw, fail2ban (backend systemd,
  Journal matches ssh.service), journald 300M. Emergency-дверь: пароль+TOTP
  (pam_google_authenticator, секрет в vault).
- Алиасы ПК: mon/u1/tcc/ghost (сквозной вход ПК→хаб→beget/tcc/u1host одним словом);
  хаб-алиасы: mon/u1/tcc. Ключи per-target: id_ed25519_hub_beget/exp/tcc.
  Полным комплектом в vault (30.12 09:50) — аварийный сценарий замкнут: emergency-дверь
  → vault → ключ → целевые. На emergency на хабе постоянно лежат все 3 ключа hub→серверы
  (30.12 12:04) — риск компрометации двери = доступ ко всем трём; смягчено passphrase
  на id_ed25519 (ПК) и u1test_key + ssh-agent автозапуск (30.12 16:20).
- Мониторинг: node-exporter (apt) 9100 — job ghost-hub (instance ghost-hub, group hub,
  1m) + blackbox_tcp_ghost (tcp_connect 22222, group hub, 30s); оба UP (29.12 20:07).
  ExporterDown покрывает обе джобы;
  SiteDown исключает group=hub; смерть двери — отдельный алерт GhostDoorDown
  (critical, for 2m, TCP 22222), добавлен 30.12 12:55, promtool SUCCESS 13 rules.
  md5: prometheus.yml 82474ce8fa61d9c19786532a002ed6bf (восстановлен после порчи
  UTF-8+CRLF 16:34), alerts.yml 2357957db9def73c525f1956bc6e46d4 — обе внесены
  в реестр home-scripts 30.12 16:36.

### TCC (45.83.26.50) — с 30.12
- Пользователь dima+sudo (ключи dima-laptop/dima-desktop/hub-to-tcc, docker-группа),
  root мёртв (PermitRootLogin no, sshd -T проверен); временные emergency-ключи удалены.
  Перевод завершён 30.12 11:36; вход отработан на практике через emergency-дверь
  (Дима был на работе — сценарий себя показал).
- SSH-харден (C1, 13:06): MaxAuthTries 3, LoginGraceTime 20, AllowUsers dima,
  ClientAliveInterval 300/2, X11 no, UseDNS no (бэкапы .bak/.bak2-20261230).
- systemd hardening (C3, 15:53): scores node_exporter 5.0, fail2ban 5.7, ssh 6.6,
  cron 6.8, forgejo-backup 5.8 (ручной прогон 2м25с, restic «no errors», 9 снапшотов);
  маски ModemManager/multipathd/fwupd; chrony и docker/containerd сознательно не тронуты;
  cron drop-in — ProtectHome удалён (sed), молчаливый отказ исключён (20:11–20:12).
- Этап C аудита TCC: закрыт полностью 30.12.

### u1host (179.198.50.46) — с 30.12
- Пользователь dima+sudo (ПК-ключ + hub-to-u1host), root мёртв, sshd -T проверен.
- ssh 6.4; node_exporter — docker-контейнер (nobody, --path.rootfs=/host, с 24.12) —
  не тронут по правилу.

### Beget — hardening (30.12 17:00)
- Маски: ModemManager/multipathd/udisks2; ssh 6.4, fail2ban 5.7 (тест бана пройден),
  cron 6.8, caddy 5.4 (ntfy-прокси 200). Весь вахтёр-стек — docker (юнита ntfy нет);
  serial-getty@ttyS0, beget-agent, actions.runner не трогали.
- Инцидент cron (17:20): ProtectHome=read-only в drop-in cron → /home RO →
  monitor-report.py не мог append в report.log → молчаливый отказ ~92 мин
  (алерт ntfy 17:39 «monitor-state не обновлялся ~92 мин»; cron CMD выполнялся,
  ошибка bash отброшена «No MTA»). Фикс: sed '/ProtectHome/d' + restart cron;
  crontab возвращён на «7 * * * *» (20:11, подтверждено crontab -l);
  функциональный тест 17:55:01 прошёл (ts 1798642501) — КРОН ЖИВ.

## Ритм и пороги
- Роутер пушит `home-state.json` каждые **3 мин** (cron */3 в Entware).
- Вахтёр запускается **cron-job.org → workflow_dispatch каждые 3 мин** (custom «*/3», с 08.12 вечером);
  schedule-блок в watchdog.yml — мёртвый груз (триггеры только с cron-job.org).
- bkup-config — 04:17 ежедневно (строка восстановлена 24.12 20:29 после потери при переустановке
  крона 23.12 00:24 — бэкапы за 23.12 не создавались, конфиги не менялись); лог /tmp/bkup.cron.log.
- `FAIL_THRESHOLD=7` — при 3-минутном ритме **до ~21 мин** до аларма (не 35).
- `LIGHT_THRESHOLD=2` (пуша home-state) — детекция света ≈ **1 мин** (v5.14 14.12:
  свет-путь на прямое GitHub-чтение вместо зеркала; факты 14.12 и 21.12).
- `HB_STALE=30 мин`, `SRV_STALE=90 мин`; `LIGHT_STATE_MAX_AGE=20 мин` и
  `HOME_STALE_MIN=20 мин` (оба подняты v5.12 под зеркало Forgejo, синк 10 мин).
- Роутер не достаёт до api.telegram.org (блокировка) — тревоги только с GitHub-раннеров и Beget.
- Метрики json_home (7): home_state_ts, home_up, home_light_on, home_ups_on_battery,
  home_ups_batt_min, home_mains_ok, home_power_w. wake-report публикует каждые ~3 мин.
- monitor-state.json (Beget): пушится РОВНО РАЗ В ЧАС (UTC :07:02, hourly cron),
  а не каждым прогоном; нормальный возраст monitor_state_ts ≈ 0–60 мин + CDN ~5 мин.
  Прогоны вахтёра — каждые 3 мин, success (подтверждено 31.12 12:10).

## В бою / в очереди
- [x] 12.12: аудит VPS — этап A закрыт (веточный `if` на job check, chmod 600
      .credentials, периметр UFW/fail2ban сверен); этап B закрыт: вахтёр v5.5–v5.11 в main
      (6 коммитов) + watchdog.yml (if !cancelled(), явный git add, SHA-pin);
      SiteSlow: порог 2 с + фильтр blackbox_http, reload подтверждён;
      wake-report v3.4.3 и bkup-config v2.7 на роутере; этап 4 закрыт по обеим сторонам.
- [x] 12.12: хранилище версий — приватный репо home-scripts (README + боевые копии).
- [x] v5.3 (08.12) — применён, прогоны зелёные; v5.4 (почтовый ящик) — в бою с 08.12 14:39.
- [x] Runner на Beget (вечер 08.12) — jinpyjxezu, dispatch→старт 4–5 с; runs-on: [self-hosted, beget].
- [x] Калибровка триггера: cron-job.org custom «*/3 * * * *» (роутерский крон остаётся */3).
- [x] «Почтовый ящик» роутера — mail-outbox.txt + mail-ack.json; первое сквозное письмо и живой инцидент 21:12–21:15.
- [x] Вычистить schedule-блок из watchdog.yml (08.12).
- [x] 15.12: п.7 закрыт — wake-report v3.4.4 включён в сборку v3.5, apply единым пакетом
- [x] Строка «⚡ сейчас без света» — уже в пульсе (v5.3, код проверен 09.12;
      письма «💡 Свет вернулся / Свет отрублен» шлются напрямую с Beget, живой цикл 08:03–11:15 отработан).
- [x] json_home → raw git.grimori-home.ru (снять CDN-задержку витрины) — v5.12 внесён
      13.12 19:46 (коммит 9300600c5b), live-сверка зелёная: все 5 правок на месте,
      api.github.com — 0 вхождений, живой тест чтения с зеркала пройден. Воскресный пульс
      13.12 21:00 прошёл уже на v5.12.
- [x] u1host: замеры канала iperf3 (10.12) — Fair Use не душит (50 Мбит/с × 24 мин),
      CPU-гарантия 10% не ограничивала (awg burst 70.8%); вердикт: FI-Promo достаточно,
      апгрейд FI-5950X-1 не обоснован. 
- [x] Уборка замеров u1host: на хосте pkill -f iperf3 + ufw delete allow 5201/tcp;
      на ПК Remove-NetFirewallRule -DisplayName "Allow iPerf3".
- [x] 11.12: дашборд пересобран и закрыт: «Вахтёр на Страже» (19 панелей + 3 ряда
      Дом/Сервера/Каналы), бэкап в репо 77 548 байт, «Дом и крепость.json» удалён из корня.
- [x] 30.12: сводная панель дома (лестница v4) — завершена 19:25; все 4 состояния
      подтверждены живьём (тест крон-стоп 18:28 → «⚠️ Вахтёр молчит» с ~18:40,
      возврат 19:21). Финальный expr: ветка 4 первой,
      ((time()-last_over_time(home_state_ts[24h])) > 600) * 0 + 4.
      Хвосты: Тесты 2/3 пройдены 31.12 живьём: правка json ups_on_battery:1 → жёлтая полоса
      ~10:59 (CDN ~5 мин подтверждена снова); Keenetic Drop TCP443 к Beget 2–3 мин →
      🔴 «Мёртв» ~1 мин (probe_success напрямую). ВСЕ 4 состояния v4 подтверждены.
      Остался тест 1 — реальным отключением интернета (отдельный квест);
      HB_STALE_MIN=30 — пуш за молчание по-прежнему не подтверждён (не срабатывал).
- [ ] json-exporter: container_name + home_net_ok (config.yml) — один force-recreate.
- [x] внедрён 27.12; фактически перешли на ntfy — TG-обход вторичен.
- [x] 13.12: день готовности TCC выполнен (13:53–15:53): apt upgrade 15 пакетов, swap 1G
      в fstab, Docker 29.10.2 + compose v5.8.1, Forgejo 15.0.13 + Caddy (auto-HTTPS
      git.grimori-home.ru), pull-mirror dima/home-watchdog (синк 10 мин), приватное репо vault,
      restic-репозиторий на Beget (sftp) + таймер forgejo-backup 04:30 UTC (07:30 МСК),
      ретеншн 7d+4w, env-файл 600. этап C закрыт полностью 30.12
- [x] Этап C аудита (остатки): systemd hardening, алерты up==0/stale, fail2ban-тест
      в бою, retention, репетиция восстановления из бэкапа.
- [x] Дашборд: жёлтый порог панели «Возраст данных» 360→600 с (решение 14.12 09:31,
      правка в Grafana за Димой); красный 900 остаётся. Причина: кэш raw пульсирует
      0–5 мин, возраст 6–9 мин штатен (крон */3 + кэш); жёлтый горит постоянно = симптом.
- [x] 15.12: node_exporter на TCC — в бою (v1.13.1, systemd,
      9100 с 85.198.100.79; джоба node_tcc scrape 1m; алармы TCC* inactive; дашборд собран)
- [x] 27.12: калибровка АКБ — замеры раз в 30 мин, итог 26,5 ч (сходится с рекордом 1594 мин)
- [x] 27.12: last_over_time(home_ups_on_battery{
      instance="https://raw.githubusercontent.com/grimori-web/home-watchdog/main/home-state.json",
      job="json_home"}[15m])
- [x] wake-report п.7 — реализован в v3.4.4 (в составе v3.5)
- [x] 26.12: мелкие правки дашборда внесены (generation 173): panel-14 max убран,
      panel-19 легенда «Изумруд (rtt)» со скобкой, panel-3/18 max:1000 убраны
      (пики таймаутов не режутся); panel-8/14/13 → group=~"exp|forgejo"; panel-12/16
      перепрофилированы в суточную доступность avg_over_time(...[24h])*100, пороги
      0/95/99.5, заголовки «(24 ч)». Live-стат Жив/Мёртв остаётся только в Полосе
      жизни — решение Димы.
- [x] DNS grimori.netcraze.link = 130.255.141.80 — прямой (LANCOM /20), KeenDNS-relay
      снят (15.12); NTP роутера закрыт 15.12 23:41 (Date = UTC, drift −0,3 с;
      отставание ~16,5 ч из наблюдения 14.12 — разовый артефакт старых логов/кэша).
- [x] v3.5.1 применена 23.12 00:03 [verified] (md5 байт-в-байт, rc=0).
      Остались: автостоп через реле в ветке АКБ→роутер (схема — за Димой);
- [x] панель «Питание дома» → last_over_time(home_ups_on_battery…) — панель подтверждена 27.12.
- [x] 24.12: чистка диска Beget 78%→66,3% (виновники: _diag раннера 1,5 ГБ, ~90 МБ/день —
      неротируемый; journal; apt). Кран закрыт: /etc/cron.d/runner-diag-cleanup (03:30; окно -mtime +3 — сокращено
      25.12 22:04 с +7, бэкап .bak-20261225; равновесие ~270–330 МБ; источник — Worker-логи
      ~69 МБ/день). Ручной прогон 25.12: 484→378 МБ.. Docker 29 хранит образы в /var/lib/containerd
      (containerd snapshotter; /var/lib/docker — только тома) — руками не чистить.
- [x] 24.12: ntfy-контур включён (Beget + DNS + Caddy + токен на роутере), wake-report v3.6 в бою.
- [x] 25.12: bkup отработал 04:17 (config-2026-12-25.txt создан), чистилка отработала
      (окно сокращено до -mtime +3, 484→378 МБ).
- [x] снята 27.12 (устарела: реестр на v3.6.1);
- [x] 24.12: home-scripts — v3.5.1 эталон и v3.6 боевая внесены (diff не нужен).
      md5-сверка raw на ПК — снята 27.12 как устаревшая (реестр на v3.6.1)
- [x] 25.12: Vaultwarden на Beget поднят (v1.37.5, 127.0.0.1:8082, ADMIN_TOKEN argon2,
      Caddy-блок + reload, DNS-запись в панели). bkup-контур для ~/vaultwarden/data.
- [x] Бэкап vault: vault-backup.sh v1.0.2 (Beget, крон 05:00, AES-256, git-data API,
      ретеншн 90д, Forgejo-mirror backups). md5 ba2c06fe067f194893d2675b8cebc440
- [x] PAT-перевыпуск 25.12: trigger (R/W, до 04.03.2027) + repo (R/W code, до 23.02.2027);
      обновлены роутер, cron-job.org, ~/.gh.monitor-pat;
      26.12: Forgejo-зеркала (home-watchdog-backups) чинились из-за пропущенного
      места — невалидный repo-токен в Authorization (diagnostics: docker logs forgejo
      SyncMirrors). Урок: при Regenerate PAT инвентаризировать cron-job.org И
      Forgejo-зеркала.
- [x] 27.12 (плюс контакты и совпадающие пароли — проверены);
- [x] 27.12: убраны, спорные пароли обновлены; вариант Б (merge kdbx) отменён — vault = единственный эталон, исходные kdbx = архив
- [x] 27.12: forgejo-backup подтверждён — 10 снапшотов (7d+4w работает),
      daily 21–27.12, restic check «no errors»; дамп в /tmp/forgejo-dump.zip,
      snapshot 40d6d0f4 47.3 MiB (рост ~2–3 МБ/день). Шум «no $HOME for restic cache» —
      косметика (Environment=HOME=/root при желании).
- [x] 27.12: fail2ban-тест в бою — закрыт: sshd TCC, 718 failed / 34 banned
      суммарно, currently 0. Джейл nginx-noauth не настроен (веб без jail) —
      кандидат на будущее, не блокер.
- [x] 27.12: алерты — закрыт добавлением ExporterDown (up{job=~"node_(tcc|u1host)|
      json_home|blackbox_..."} == 0, for 5m, warning). Бэкап alerts.yml.bak-20261227.
      Stale дублировать в Prometheus не нужно — вахтёр + панель «Возраст данных».
- [x] 27.12: репетиция восстановления — закрыт: restic restore latest → /tmp/restore-test,
      4714 файлов / 47.3 MiB за 3 с (снапшот 40d6d0f4). Состав полный: backup.sh,
      restic.env (600), docker-compose.yml, caddy/Caddyfile, data/git/repositories
      (bookmarks-sync, home-scripts, home-watchdog-backups), data/gitea, ssh, dumps.
      /tmp/restore-test удалён.
- [x] 30.12: systemd hardening — закрыт полностью (TCC C1–C3 + периметр: Beget, ghost-hub, u1host ssh).
- [x] 27.12: NodeCPUSteal первый живой firing (u1host, фон 3.6–5.9% за 6 ч — шумный
      сосед одноядерного VPS). Порог поднят 0.05 → 0.10, summary поправлен.
      Бэкап: alerts.yml.bak-20261227-2.
- [x] 29.12: контроль крона v2.8 — config-2026-12-28.txt (04:17) и config-2026-12-29.txt
      (04:17) на месте, крон на v2.8 стабилен два дня подряд. Тема bkup закрыта полностью.
- [ ] Хаб: интеграция Ghost Hub в вахтёр; ключ на ноут (id_ed25519_ghost_laptop →
      authorized_keys хаба — Дима заполнит у родителей); Алерт MonitorStateStale —
      НЕ делать пока (ms-ветка вахтёра уже пушит; внешний свидетель — вторым шагом).
- [x] 31.12: монитор_state_ts экспортируется в Prometheus — закрыт:
      json-exporter-config-v2.yml (1360 б, md5 70d2df8abe667787240bf238ad3c7ed0,
      модуль home нетронут + watchdog → monitor_state_ts), prometheus.yml новый
      (5338 б, md5 e3e3f309b18f69377106bc6f18162107, +job json_watchdog
      /probe?module=watchdog на raw …/monitor-state.json, 30s, после json_home),
      alerts.yml новый (5116 б, md5 ec6b3c64afc27ccb48abd702dacf79f9,
      ExporterDown regex + json_watchdog, 13 алертов). Боевые пути:
      ~/monitoring/prometheus/ (монтирование ./prometheus:/etc/prometheus),
      json-конфиг ~/monitoring/json-exporter/config.yml (root:nogroup 640 — замена
      только sudo install, затем force-recreate json-exporter — грабля инода).
      Все три на Диске (md5 сверены); 3 строки md5 — в реестр home-scripts вносит Дима.
      Финал: up{job="json_watchdog"}=1, json-exporter грузит оба модуля.
      Инцидент ~11:50: в mv/rm-цепочке prometheus.yml исчез (restart-loop «no such
      file», 9090 refused ~2 мин) — восстановлен; «Expecting value» от curl был
      refused под -s, не конфигом. Урок: ls /tmp/*.yml ДО mv/rm-цепочек.
- [x] 30.12 16:06: офисный ключ — решение «нет» (emergency-дверь = штатный офисный
      путь; недоверие админу; YubiKey/FIDO2 — будущее).

## Открытые вопросы
- Перенос пульса на сервер — пульс пока не грешил, остаётся на runner'е (решение Димы 27.12).
  
## 08.12.2026 — вечер: кит внедрён, runner в бою

### День 0 TheCrownedClown — выполнен (21:40–22:17)
- Закалка: ключ dima@desktop (root+dima), юзер dima+sudo, hostname,
  apt full-upgrade, unattended-upgrades+fail2ban, ufw 22/80/443,
  drop-in 99-hardening.conf (PermitRootLogin prohibit-password, PasswordAuthentication no).
- Грабля: 50-cloud-init.conf (PasswordAuthentication yes) перебивал 99-файл
  (правило «первое значение выигрывает») — удалён; проверено: парольная дверь закрыта.
- DNS git.grimori-home.ru → 45.83.26.50 резолвится. Ноут-ключ — дописать в оба authorized_keys позже.

### Мониторинг TCC — добавлен (22:25–22:34)
- Джоба blackbox_icmp_tcc: 30s, icmp, 45.83.26.50, label group=forgejo (prometheus.yml).
- SiteDown: expr теперь probe_success{group!="forgejo"} == 0; новый аларм TCCDown (for: 1m, critical).
- Живо: probe_success=1, пинг 26,5 мс Москва→Хельсинки.

### Мониторинг u1host — добавлен (09.12)
- Джоба blackbox_icmp_u1host → переведена на tcp_connect порт 22 (ICMP отрезан
  анти-флудом промо-VPS), RTT ~15.4 мс, группа group=exp.
- Аларм U1Down: for: 2m, warning; SiteDown исключил группу exp.

### 10.12.2026 — u1host: замеры канала VPN (эксперимент)
- Методика: iperf3 3.22.1 — сервер на ПК (win64, порт 5201, правило «Allow iPerf3»),
  клиент внутри контейнера amnezia-awg2 (docker exec; хост туннельную подсеть
  10.8.1.0/24 не видит — штатно для Amnezia).
- Туннель: RTT ~56 мс (наценки к прямому пути нет); VPS→ПК 109 Мбит/с; ПК→VPS 36.8 Мбит/с;
  износ -P 4 ~24 мин — ровные 50.1 Мбит/с (8.43 ГБ), Fair Use не сработал.
- Прямой (VPN off): ПК→VPS 94.5 Мбит/с; VPS→ПК аномально 2.09 Мбит/с — прямой TCP FI→RU
  душится на пути, туннельный в ту же сторону даёт 109. Реальный трафик идёт через туннель.
- CPU (top во время -P 4, 60 с): amneziawg-go 70.8% + ksoftirqd 5% — гарантия 10% не
  ограничивала (burst сверх гарантии на простаивающем хосте).
- MTU туннеля ≤1300 (ping -l 1300 -f проходит, 1472 — «требуется фрагментация»).
- Потери на пути: 51–84 тыс. ретрансмиссий за 30–60 с на аплинке — узкое место канал, не сервер.
  
### Роутер (/opt/home/watchdog)
- wake-report.sh v3.6.2 — в бою (с 31.12 11:27 МСК; терминология «Питание вернулось»,
  md5 2787779a, 39824; решение Димы 31.12 — деплой после повторного вскрытия путаницы
  терминов); терминологическую проверку (пуш «🔋 Питание вернулось») ждём на первом
  реальном 0→1
- откаты: wake-report.sh.bak-v3.6.1, wake-report.sh.bak-v3.5.1, wake-report.sh.bak-v3.6
- bkup-config.sh v2.8 — крон 04:17; при HTTP 409/422: GET sha → PUT с sha (обновление дневного файла);
  при сбое загрузки и любом pre-flight отказе — уведомление (TG ok:true или письмо в mail.outbox)
- откаты: wake-report.sh.bak-v3.4.1, wake-report.sh.bak-v3.4.2, bkup-config.sh.bak-v2.4
- почтовый ящик: mail.outbox на роутере (строки «<unix_ts-N>|<текст>»), mail-ack.json в репо
  home-watchdog (вахтёр v5.7, счётная квитанция {"read": {id: N}}, cap 500 id), MAIL_MAX=20,
  жизнь письма 48 ч, id = «unix_ts-N» (номер внутри секунды)
- знатный шум: grep на роутере ругается на libpcre2-8.so.0 — косметика, не фейл
- откаты: wake-report.sh.bak-v3.4.1, wake-report.sh.bak-v3.4.2, wake-report.sh.bak-v3.4.3, bkup-config.sh.bak-v2.4,
  bkup-config.sh.bak-v2.7

### Runner (Beget 85.198.100.79)
- runner v2.338.2, /opt/runner, юзер ghrunner, имя jinpyjxezu, лейблы beget,vahter
- systemd: actions.runner.grimori-web-home-watchdog.jinpyjxezu.service (enabled, переживает ребут)
- swap: /swapfile 1G (+ fstab)
- watchdog.yml: runs-on: [self-hosted, beget]
- замер 08.12: dispatch → старт джобы = 4–5 с; длительность джобы 17–36 с (облако было ~7 с, не критично)

### Триггер
- cron-job.org: custom cron «*/3 * * * *», зона Europe/Moscow (заменил пресет 5 мин);
  dispatch-джиттер до ~1 мин — норма

### LTE-резерв
- CdcEthernet0 = Huawei E3372-325 (TTK, 250-54), приоритет 350; ISP (GigabitEthernet1) = 700 → failover автоматический
- LTE = CGNAT (wwan 100.64/10): входящих нет; KeenDNS relay работает, внешние проверки зелёные
- policy «ВПН» (mark ffffaaa, table 4096): 0.0.0.0/0 → CdcEthernet0 — удалена 11.12 ~17:33
  (рудимент «по старости»); резерв LTE теперь холодный, модем не греется постоянным трафиком;
  туннельный трафик идёт через основной канал.
- проверено 08.12 21:12: GitHub через LTE доступен (внешний IP 188.128.76.188), api.telegram.org через LTE заблокирован

### Shelly Plug M Gen3 (розетка перед ИБП)
- IP 192.168.1.141 (DHCP-резерв на Keenetic за MAC 4C:11:AE:29:10:C4 — подтвердить закрепление)
- прошивка актуальная из коробки; Matter: num_fabrics=1 (Станция 3), облако включено
  (cloud=enable) — контроль локальный REST (rpc/Shelly.GetStatus) и приложение Shelly
- голосовой тест («Алиса, включи/выключи»): пока не работает — модель Shelly Plug M Gen3
  ещё не в списке поддерживаемых Яндексом Matter-устройств (проверено 18.12 [user];
  ограничение в списке моделей, не в Станции) — управление локальным REST и приложение Shelly
- холостой ход ИБП ~18–20 Вт (Шелли, замер 22.12 после полного заряда; ранее ~29–32 —
  включали хвост зарядки АКБ; power_w vs apower — расхождение в допуске датчиков);
  выход БП при покое 12 В × 0,68 А ≈ 8 Вт → потери БП ~10 Вт (КПД ~45% на холостых,
  норма для дешёвого 60-ваттного блока при малой нагрузке); ток нагрузки АКБ в покое ~0,68 А
- АКБ — Li-ion 3S, 25 А·ч (18650 LG M26): полный заряд 12,6 В (4,14 В/яч ≈ 95–98%, замер 18.12), номинал
  11,1 В, ток нагрузки ~2,5 А (0,1C). Сессии на АКБ учитываются рекордом; калибровка
  вольтметром KWS-DC28 — тест замера: полный заряд → сессия под боевой нагрузкой
  → точки каждые 20–30 мин → ОСТАНОВКА при 10,2 В под нагрузкой (~3,4 В/яч; ниже
  10,0 В кривая обрывается, BMS режет на ~9,0–9,6 — глубокий разряд убивает старые
  ячейки); после теста — сразу на зарядку. Ожидаемое время жизни ~9 ч (реальную
  ёмкость покажет тест: А·ч = 2,5 А × часы).

### Известные ограничения / SPOF
- runner один = SPOF: при смерти runner'а джобы висят в очереди, вахтёр молчит.
  Откат: runs-on: ubuntu-latest (5 мин). Страховочный второй путь — план развития.
- scp на роутер: scp -O -P 222 (sftp-server нет); порт в scp — флагом -P, у ssh — -p
- Dispatch cron-job.org → GitHub API (500/504): счёт сбоев — только ПОТЕРЯННЫЕ циклы
  (не письма; при 504 job создаётся и отрабатывает — в счёт не идёт). Суммарно: 2/10.
  500@ 05:30 10.12 (потерян 1 цикл), 500 @ 18:48 10.12 (потерян 1 цикл);
  504 @ 01:42 11.12 — шум: фиксируем, не считаем.
  Порог: 10 потерянных циклов суммарно → срочный запуск миграции вахтёра на Forgejo (TheCrownedClown).
  При новом потерянном цикле — копнуть глубже (время ответа cron-job.org, повторяемость окна).
  status.github.com: operational — точечные таймауты пути, не глобальная деградация.
- заявка в ТСПУ/СевСтар подана 18.12, ответ ожидается; дубли ICMP не влияют на
  мониторинг (blackbox берёт первый ответ)
- v3.5: при потере связи (сеть упала) стейт не успевает обновиться до mains_ok=0, если последний пуш ушёл ДО отключения
  (пример: 19.12, 14:51–20:51). Требуется fallback: если нет новых пушей >15 мин, принудительно ставить mains_ok=0 и обновлять ups_record_min.
  РЕШЕНО: «нет пушей >15 мин» на роутере нереализуемо — кейс закрывается stat-панелью
  «Питание дома» (No value → «Авария», last_over_time 15 мин).
- v3.5: при недоступном Шелли поля mains_ok/power_w НЕ пишутся в стейт (кейс 20.12 ~12:12):
  метрика home_mains_ok стейлится → граф «Питание дома» обрывается, stat-панель падает
  в «Аварию» вместо «На АКБ». v3.5.1: при недоступности Шелли всегда писать mains_ok=0, power_w=0.
- v3.5: триггер «на батарее» завязан на light (светозависимые устройства в Wi-Fi), а не на питание:
  ночная сессия 20.12 04:57–07:27 (~2,5 ч, mains_ok=0 честный, пуши непрерывны) прошла с
  ups_on_battery=0, batt_min не копился, уведомления в ТГ не было. v3.5.1: триггер и доклад
  по питанию (mains_ok/power_w); push при переходе сети 1→0 и 0→1. Свет-сообщение оставить
  как отдельное информационное.
- cron-job.org: письмо о сбое приходит только о ПЕРВОМ фейле до первого успеха — серия
  повторных фейлов подряд проходит молча (слепое окно повторных фейлов; пример — единичный
  failed dispatch 16.12 21:51 GMT). Контроль: счётчик на Beget или периодическая проверка
  последнего запуска job по API.
- Крон 23.12 00:27: PATH-инцидент закрыт (восстановлено 23.12). bkup 04:17: строка была потеряна
  при переустановке 23.12 00:24, восстановлена 24.12 20:29; живой прогон 20:29 — 201. Контроль
  первого реального крон-прогона: 25.12 утро, backups/config-2026-12-25.txt.
- container_name json-exporter — проверено 27.12: не задан, фактическое имя
  monitoring-json-exporter-1; явное имя задать пакетом волны 2 вместе с
  home_net_ok-патчем config.yml (один force-recreate).
- 30.12 19:40–19:52: при пустом/невалидном GH_TOKEN в окружении прогона все gh_* =
  "error" («сбой API») — hb/свет/почта дезактивированы именно в час события, пуш
  «Роутер перестал отчитываться» не ушёл. api.github.com жив (200 анонимно), токен жив
  (повтор с PAT — 200); причина — секрет GH_TOKEN не доехал до окружения. Дима обновил
  секрет (Settings → Secrets → Actions) — прогон 19:52 чист, «сбой API» исчез.
  End-to-end вахтёр подтверждён: правка ts в home-state.json (−2 ч) → пуш «⏰ Роутер
  перестал отчитываться ~121 мин» 19:57, «🔄 Роутер снова отчитывается» 20:03; полоса
  фиолетовая 20:02:15–20:07:30, возврат 🟢. Кандидат (решение за Димой): счётчик подряд
  «сбой API» по home-state → пуш «вахтёр не может прочитать состояние» после 3–4 прогонов.
- generation 177 (30.12): панель 17 mapping 3→🔴 Мёртв; displayName-оверрайды TCC/Ghost_Hub;
  имена таргетов node-exporter:9100=Beget/TheCrownedClown/u1host/ghost-hub
- Бэкап до перезаписи: `wake-report.sh.bak-v361` (создан 31.12 ~11:26, правило 1 соблюдено).
- Установка: scp с ПК (-O -P 222), md5 боевого = эталону 2787779a71ba214c8d3094a97942415e (байт-в-байт), sh -n чисто, ручной прогон rc=0.
- Грабля установки (повторяющаяся): scp затирает права на 644 → `Permission denied` rc=126 при первом прогоне; лечится `chmod 700`. Внести в камни, если ещё нет.
- Первый крон-тик на v3.6.2: home-state ts 11:28:07 МСК, net_ok=1, mains_ok=1 — конвейер жив.
- generation 186 (31.12 10:26): panel-15 «Питание дома» тоже на v4-expr — обе домашние
  панели (15 stat + 17 timeline) на едином выражении, mappings 1/2/3/4 на месте
  (panel-15 «2» оранжевый vs panel-17 жёлтый — косметика). Панели «Возраст данных» —
  две: левая (home_state_ts) пороги 600/900 родные — ок; правая (monitor_state_ts)
  показала «1 hours» КРАСНЫМ — ЛОЖНЫЙ АЛАРМ: пороги 600/900 скопированы при часовом
  ритме пуша. НУЖНА ПРАВКА: жёлтый 3600 с, красный 5400 с (синхронно с ms-веткой
  вахтёра), unit — минуты (правка в Grafana за Димой).
- 31.12 утро (окно 06:45–07:11): нода Beget потеряла netfilter-модули — ufw
  «Couldn't determine iptables version», iptables-legacy «Module ip_tables not found»
  (ядро 7.0.0-44 с 05.12, контейнер не ребутался), iptables-nft «Address family
  not supported», /proc/net/ip_tables_names пусто. fail2ban с 07:11 «банит в уме»
  (action iptables-ipset-proto6 падает, ipset «Cannot open session to kernel»).
  Локально не чинится (модули — слой хоста). sshd жёсткий (ключ, AllowUsers dima,
  MaxAuthTries 3), брутфорс-фон ~507 неудач за декабрь. Тикет в поддержку Beget
  отправлен; долгосрочно — облачный фаервол панели Beget.
- 01.01.2027 13:02: root-доступ Beget передан поддержке для диагностики netfilter
  (Иван Анатольевич → Павел Александрович; повторно запросили root: состояние ядра,
  пакеты, modprobe ip_tables/nf_tables, namespaces, журналы). Схема: root ТОЛЬКО через
  VNC-консоль панели, SSH root остаётся закрыт (PermitRootLogin no) — критично:
  ufw/fail2ban на VM мертвы, 22 открыт миру.
- 12:59: снапшот до работ снят (прогон по SSH под dima) → /tmp/pre-root-snapshot.txt:
  uname, dpkg linux-image/headers, md5 (prometheus.yml, alerts.yml, json-exporter
  config.yml, sshd_config, fail2ban jail.d, ufw rules), apt history tail, статусы
  prometheus/grafana/alertmanager/fail2ban/ufw.
- 13:02: «Сбросить пароль» в панели Beget (root-пароль генерирует панель, уходит на
  почту; Дима передаёт его в тикет сам). Ответ поддержке: root через панель/VNC,
  SSH закрыт намеренно, по завершении отчитаться.
- План после завершения диагностики: 1) немедленный сброс root-пароля в панели;
  2) сверка: diff /tmp/pre-root-snapshot.txt, apt history за окно работ, ls -lt /etc
  за окно, свежие записи journald; 3) проверка живости prometheus/grafana/fail2ban/ufw;
  4) если netfilter починили — проверить ufw status и счётчики fail2ban.
  Окно работ (скрыто до сверки Димой): 13:02 МСК 01.01.2027.


### Инцидент 21:12–21:15 (живое подтверждение)
- ISP умер ~21:12, резерв 3 мин; свет не мигал, ИБП не разряжен (ups_on_battery=0)
- mode=reserve → main; оба доклада доставлены в TG (21:15 и после); прогоны cron не прервались
