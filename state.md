# STATE — бортовой журнал вахтёра

Правило: любое изменение параметров системы сначала попадает сюда, потом в память.
Если этот файл и память/чат расходятся — прав файл. Обновляется при каждом изменении.

## Версии (на 15.12.2026)
- `wake-report.sh` (роутер) — **v3.5** (в бою с 15.12 ~22:47; сборка: боевая база
  v3.4.4 + фичи черновика 11.12; apply: бэкап wake-report.sh.bak-v3.4.3, scp -O -P 222,
  ручной прогон rc=0; md5 3ba508af0b702e9a19025c6ac20f377d, 28814 байт):
  ups_record_min (старт 310: ночь 06→07.12) и ups_remaining_min = рекорд − elapsed;
  расчёт вынесен из пуш-блока — рекорд ведётся и без gh.token;
  net_ok (1/0) в home-state.json → метрика home_net_ok (для волны 2 дашборда);
  MAINS_OK определяется по измеренной мощности (POWER_W > 1);
  PLUG_IP=192.168.1.141; фикс черновика: доклад рекорда — notify || add_mail,
  флаг гасится после доставки; RECORD_PREV гасится после доклада.
  `watchdog.yml` — с 12.12 16:50 (md5 c841f3a9b79dcd2f8a3cc083130f9488, 6893 байт):
  шаг «Сохранить состояние» if: ${{ !cancelled() }}, git add с явным списком
  (state.json events.log mail-ack.json reports/), actions закреплены по SHA
  (checkout v4.4.0, setup-python v5.6.0). Страховка vahter-backup (12.12): перед fallback
  reset --hard незакоммиченные отчёты копируются в /tmp/vahter-backup, после reset
  возвращаются в reports/ и коммитятся следующим прогоном. Первый бой — пульс 13.12 21:00,
  штатно.
- `bkup-config.sh` (роутер) — **v2.7** (в бою с 12.12 09:40; md5 e78c9fcd5dadd3e7f2a4a486d30018ed,
  10683 байт): база внешнего v2.6 — PAT в приватном curl-config (не argv), проверка rc ndmc,
  TG подтверждается по ok:true, mktemp + trap; уведомление (TG или письмо) при любом отказе —
  pre-flight и загрузка. В v2.7: lock удалён (сценарий сбоя питания), проверка прав gh.token
  через ls -l (busybox stat не умеет -c '%a') с лазейкой ALLOW_WIDE_TOKEN=1. Бэкап: bak-v2.4.
- `monitor-report.py` (Beget) — **v3** (в бою с 12.12): строгая проверка прав на секреты.
- Хранилище версий боевых файлов — приватный репо **home-scripts** (12.12): README
  с реестром (версии, размеры, md5) + боевые копии wake-report, bkup-config и 6
  файлов мониторинга; alerts.yml — 12.12 (md5 3d215da65c2416cdcd331a02e38f0eb5,
  2553 байта; SiteSlow порог 2 с + фильтр job="blackbox_http").
- Мониторинг-кит (Beget) — **v4**: пины prom v3.16.0 / AM v0.35.1 / grafana 13.3.2 + digest трёх экспортеров,
  logging 10m×3, алерты for:12m, inhibit SiteDown→SiteSlow, fail2ban (ipset, %6Cogin-вариант в filter.d).
- TG-токен перегенерирован 07.12 (GitHub Secrets + alertmanager.yml + роутер tg.token).

### Forgejo (TCC, 45.83.26.50) — с 13.12
- Forgejo 15.0.13 (взята выстоянная; последняя 17.0.3), Docker; Caddy auto-HTTPS:
  git.grimori-home.ru; raw/api/v1 без токена (проверено из песочницы).
- Зеркало: pull-mirror dima/home-watchdog, синк 10 мин (GitHub = источник правды,
  Forgejo = приёмник).
- Бэкап: restic-репозиторий на Beget (sftp), ключ id_ed25519_forgejo на Beget,
  таймер forgejo-backup 04:30 UTC (07:30 МСК), ретеншн 7d+4w, env-файл 600.
- Приватное репо vault — для личного (перенос с публичного home-watchdog, решение 12.12).

## Ритм и пороги
- Роутер пушит `home-state.json` каждые **3 мин** (cron */3 в Entware).
- Вахтёр запускается **cron-job.org → workflow_dispatch каждые 3 мин** (custom «*/3», с 08.12 вечером);
  schedule-блок в watchdog.yml — мёртвый груз (триггеры только с cron-job.org).
- bkup-config — 04:17 ежедневно; пульс — воскресенье 21:00 МСК (cron-job.org).
- `FAIL_THRESHOLD=7` — при 3-минутном ритме **до ~21 мин** до аларма (не 35).
- `LIGHT_THRESHOLD=2` (пуша home-state) — детекция света ≈ **10–15 мин**.
- `HB_STALE=30 мин`, `SRV_STALE=90 мин`; `LIGHT_STATE_MAX_AGE=20 мин` и
  `HOME_STALE_MIN=20 мин` (оба подняты v5.12 под зеркало Forgejo, синк 10 мин).
- Роутер не достаёт до api.telegram.org (блокировка) — тревоги только с GitHub-раннеров и Beget.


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
- [ ] Волна 2 (дашборд, 16–17.12): сводная панель дома — math-expr с приоритетной
      лестницей 0 «🟢 Дом в порядке» / 1 «🌐 Интернета нет (все каналы)» / 2 «⚡ Света нет
      (на АКБ)» / 3 «🚨 Света нет + интернета нет» / 4 «⚠️ Вахтёр молчит»;
      патч json-exporter-config.yml → home_net_ok (net_ok уже в v3.5).
- [ ] u1host: обход блокировки Telegram на том же сервере (контейнеры независимы;
      после установки — порт + ufw; недельная перепроверка с учётом второго контейнера) — решение Димы 11.12.
- [x] 13.12: день готовности TCC выполнен (13:53–15:53): apt upgrade 15 пакетов, swap 1G
      в fstab, Docker 29.10.2 + compose v5.8.1, Forgejo 15.0.13 + Caddy (auto-HTTPS
      git.grimori-home.ru), pull-mirror dima/home-watchdog (синк 10 мин), приватное репо vault,
      restic-репозиторий на Beget (sftp) + таймер forgejo-backup 04:30 UTC (07:30 МСК),
      ретеншн 7d+4w, env-файл 600. Остатки этапа C аудита (systemd hardening, алерты
      up==0/stale, fail2ban-тест в бою, retention, репетиция восстановления из бэкапа) —
      статус не подтверждён, сверить с Алисой.
- [ ] Этап C аудита (остатки): systemd hardening, алерты up==0/stale, fail2ban-тест
      в бою, retention, репетиция восстановления из бэкапа.
- [ ] Дашборд: жёлтый порог панели «Возраст данных» 360→600 с (решение 14.12 09:31,
      правка в Grafana за Димой); красный 900 остаётся. Причина: кэш raw пульсирует
      0–5 мин, возраст 6–9 мин штатен (крон */3 + кэш); жёлтый горит постоянно = симптом.
- [x] 15.12: node_exporter на TCC — в бою (v1.13.1, systemd,
      9100 с 85.198.100.79; джоба node_tcc scrape 1m; алармы TCC* inactive; дашборд собран)
- [ ] калибровка по вольтметру: полный заряд АКБ → замер покоя → сессия под боевой
      нагрузкой → точки раз в 10–15 мин → таблица «напряжение → остаток» → v3.5.1
- [ ] метрика home_net_ok в json-exporter + дашборд (волна 2) — НЕ срочно
- [x] wake-report п.7 — реализован в v3.4.4 (в составе v3.5)
- [ ] Пинг-панели дашборда: переименовать панели и поставить Min=0 на оси
      (предложение 15.12, статус не подтверждён). Панель «Изумруд (https)» показывает
      probe_duration_seconds{job="blackbox_http"} (HTTP), не ICMP; чистый RTT —
      probe_icmp_duration_seconds{phase="rtt"}. Дубли ICMP — копировщик на входе в
      109.110.64.0/24 (LANCOM), вне контроля Димы; для мониторинга вред negligible;
      заявка СевСтар готова (reports/icmp-duplicates-ticket-draft.md, 10,5 КБ).
      Потери seq — вероятно ICMP-лимитер, не алармить.
- DNS grimori.netcraze.link = 130.255.141.80 — прямой (LANCOM /20), KeenDNS-relay
      снят (15.12); NTP роутера закрыт 15.12 23:41 (Date = UTC, drift −0,3 с;
      отставание ~16,5 ч из наблюдения 14.12 — разовый артефакт старых логов/кэша).


## Открытые вопросы
- container_name json-exporter (имя контейнера без имени — проверить compose).
- Перенос пульса на сервер — «подумаю».
- reset --hard после 3 неудачных пушей — решено 12.12: вариант «страховка» — перед
  reset незакоммиченные отчёты копируются в /tmp; реализация — патч watchdog.yml.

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
- wake-report.sh v3.5 — в бою (с 15.12)»
- bkup-config.sh v2.7 — крон 04:17; при HTTP 409/422: GET sha → PUT с sha (обновление дневного файла);
  при сбое загрузки и любом pre-flight отказе — уведомление (TG ok:true или письмо в mail.outbox)
- откаты: wake-report.sh.bak-v3.4.1, wake-report.sh.bak-v3.4.2, bkup-config.sh.bak-v2.4
- почтовый ящик: mail.outbox на роутере (строки «<unix_ts-N>|<текст>»), mail-ack.json в репо
  home-watchdog (вахтёр v5.7, счётная квитанция {"read": {id: N}}, cap 500 id), MAIL_MAX=20,
  жизнь письма 48 ч, id = «unix_ts-N» (номер внутри секунды)
- знатный шум: grep на роутере ругается на libpcre2-8.so.0 — косметика, не фейл
- откаты: wake-report.sh.bak-v3.4.1, wake-report.sh.bak-v3.4.2, wake-report.sh.bak-v3.4.3, bkup-config.sh.bak-v2.4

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
- прошивка актуальная из коробки; Matter: num_fabrics=1 (Станция 3), облако выключено
  (cloud=false) — контроль только локальный REST (rpc/Shelly.GetStatus)
- холостой ход ИБП ~29–32 Вт (power_w vs apower — расхождение в допуске датчиков)
- на АКБ сессии учитываются рекордом; калибровка вольтметром KWS-DC28 — старт замера
  покоя 11.84 В (АКБ требует полного заряда до ~12.7–13.0 В перед калибровкой)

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

### Инцидент 21:12–21:15 (живое подтверждение)
- ISP умер ~21:12, резерв 3 мин; свет не мигал, ИБП не разряжен (ups_on_battery=0)
- mode=reserve → main; оба доклада доставлены в TG (21:15 и после); прогоны cron не прервались
