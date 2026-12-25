# CLAUDE.md — BIM Pulse Ufa

Памятка для работы над сайтом **[bim-pulse.ru](https://bim-pulse.ru)**.
Статический сайт про BIM, AI и автоматизацию проектирования. Чистый HTML/CSS/JS
без фреймворков и сборщика.

## ⚠️ Где сайт живёт на самом деле (главное)

Домен **не** обслуживается GitHub Pages, хотя Pages в репозитории включён.
DNS ведёт на **наш сервер 5.188.27.237** (NS у Cloudflare, A → 5.188.27.237),
раздаёт **Caddy**: `bim-pulse.ru { root * /srv/bim-pulse-ufa }`,
том `/opt/static:/srv:ro` — то есть файлы лежат в `/opt/static/bim-pulse-ufa`.

**Сайт обновляется из гита** (с 15.08.2026): на сервере лежит клон репозитория
`/opt/drip/bim-pulse-ufa`, скрипт `/opt/drip/bimpulse-publish.sh` по cron (`5 7` ежедневно
и `*/10` — подхват свежих пушей) делает `git fetch` → сборку → `rsync` в
`/opt/static/bim-pulse-ufa` → IndexNow → коммит и пуш обратно. Доступ к приватному
репозиторию — по deploy-ключу (`/root/.ssh/bimpulse_deploy`, SSH через `ssh.github.com:443`,
алиас `github-bimpulse` в `/root/.ssh/config`).

Ручная заливка `infra\scripts\deploy-bim-pulse.ps1` (pscp) — запасной путь, если GitHub
недоступен; после неё всё равно нужен пуш, иначе сервер затрёт правки своей версией.

## ⚠️ Правило: работаем только через git, и всегда сначала подтягиваем

`origin/main` регулярно уходит вперёд твоей копии — сервер сам публикует статьи и пушит
результат. Правка «вслепую» кончается конфликтом при пуше или работой со старыми данными
(типичный симптом: в `published.json` статьи нет, а на сайте она уже открывается).

**Перед любой правкой:** `infra\scripts\sync-saity.ps1` — подтянет оба сайта
(репозиторий с незакоммиченными правками пропустит, чтобы ничего не потерять).
Вручную: `git fetch origin && git reset --hard origin/main`.

**Как выкатывать:** правишь исходники → коммит → `git push`. Через 10 минут сервер подхватит сам.

**Руками не редактировать** (перезапишется при сборке): `<slug>.html`, `news.js`,
`sitemap.xml`, `rss.xml`, `tools/published.json`, блоки между `<!-- articles:auto -->`,
`<!-- services:auto -->`, `<!-- latest:auto -->`.

## Статьи: единственный источник — markdown

`content/articles/<slug>.md` — фронтматтер + текст. Всё остальное генерируется:

```
python tools/gen_articles.py        # страницы + news.js + blog.html + sitemap.xml
python tools/gen_articles.py --all  # собрать и те, чья дата ещё не наступила
python tools/check_links.py         # проверка внутренних ссылок
python tools/rss_covers.py          # JPG-обложки для rss.xml (после новой картинки)
```

Фронтматтер:

```yaml
---
title: до 65 знаков
slug: имя-файла
description: 150-160 знаков
category: Dynamo | Revit | Coordination | Data | AI
keywords: [5-7 ключей]
publish_at: 2026-08-14      # до этой даты страницы не существует (капельная публикация)
updated_at: 2026-08-13      # необязательно, идёт в lastmod и JSON-LD
---
```

`news.js` теперь **генерируется** — руками не править, как и `<slug>.html`.

**Капельная публикация:** на сервере крутится
`/opt/drip/bimpulse-publish.sh` — тянет свежий код из гита, публикует статьи,
у которых наступил `publish_at`, раскладывает статику и пингует IndexNow.

Очередь публикаций заполняется из черновиков:
`python e:\Project\_content\tools\zapolnit-ochered.py --projekt bim-pulse --start 2026-08-14`

## Страницы услуг

`content/services/<slug>.md` → `<slug>.html` в корне, собирает `tools/gen_services.py`
(вызывается из `gen_articles.py`, отдельно запускать не нужно).

Отличия от статей: приоритет 0.9 в sitemap, JSON-LD `Service` + `BreadcrumbList` + `FAQPage`,
блок «Другие услуги», CTA на Telegram и форму. Ссылки на них вставляются в `services.html`
между маркерами `<!-- services:auto -->`.

Фронтматтер: `title` (до 60 знаков), `slug`, `description` (150–160), `h1`, `lead`,
`keywords`, необязательные `service_type` и `updated_at`.

Темы выбраны по разбору рынка `_content\_klyuchi\RYNOK-2026-08-14.md` — там же данные о том,
по каким запросам сайт уже показывается (Google: «автоматизация проверки bim моделей»,
«bim автоматизация api»; Яндекс: Dynamo и массовые операции в Revit).

## Что где лежит

- Страницы, которые правятся руками: `index`, `services`, `cases`, `about`, `blog`,
  `faq`, `contacts`, плюс лендинги `ai-in-bim`, `revit-automation`, `dynamo-scripts`,
  `bim-coordination`, `404.html`.
- Партиалы `tools/partials/` — `header.html`, `footer.html`, `metrika.html`.
  Правишь один → `python tools/apply_shell.py` разносит по страницам,
  затем `python tools/gen_articles.py` (статьи берут партиалы при сборке).
- Стили: `style.css` → точечные (`article.css` и др.) → `global.css` (грузится
  последним и побеждает; типографика лонгридов — в нём).
- Картинки: WebP для контента, `og-image.jpg`, `favicon.png`, `apple-touch-icon.png`.
  JPG-копии обложек для RSS — в `rss-covers/`, готовит `python tools/rss_covers.py`
  (Дзен не берёт WebP из ленты). Запускать при добавлении новой обложки.

## RSS-лента и Дзен

`rss.xml` собирается вместе со статьями (`write_rss` в `tools/gen_articles.py`):
20 последних материалов, полный текст в `content:encoded`, обложки JPG из `rss-covers/`.

Дзен-канал — **dzen.ru/bimpulse**, сайт к нему привязан (файл `zen_fQqdD…H0w.html`
в корне, не удалять). Своего API для публикации у Дзена нет; из двух путей импорта
трансляция по RSS открывается только с 10 подписчиков, а кросспостинг из Telegram
доступен сразу и требует действий владельца в мессенджере. Подробности и порядок —
`e:\Project\_content\_klyuchi\bim-pulse\dzen.md`.

## Telegram-канал

Посты в @bim_pulse_ufa идут сами: очередь заметок — `content/tg/*.md`, воркер
`tools/tg_post.py` на сервере, cron `30 4,8,13 * * *` UTC (09:30/13:30/18:30 Уфа),
один пост за запуск. Анонс новой статьи всегда впереди очереди. Токен бота —
`/opt/drip/tg.env`, состояние отправленного — `/opt/drip/tg-sent.json` (вне репозитория).

Анонс статьи и заметка чередуются (`next_item`): после починки `published.json` 17.09 в хвосте
оказалось 11 непроанонсированных статей. Очередь заметок кончилась 16.09 — пополнена 025–036;
следить, чтобы не пустела (лог на сервере пишет «очередь пуста — постить нечего»).

Пополнять очередь — обычным коммитом: новый файл в `content/tg/` с фронтматтером
`tip:` и текстом в HTML-разметке Telegram (`<b>`, ссылки). Порядок — по имени файла.

## Заявки и чат-консультант (bot/)

Сервис `bot/` — FastAPI + aiogram в одном контейнере `bim-pulse-bot` (общая сеть `web`,
Caddy проксирует `bim-pulse.ru/api/*`). SQLite в volume `bimpulse_data`.

- `POST /api/lead` — заявки со всех форм: контакты, тест, форма аудита на friendlyai.ru
  (CORS разрешён). Заявка пишется в базу, уходит админам в Telegram и письмом на
  `bimaip@yandex.ru`. FormSubmit в формах остался запасным каналом.
- `POST /api/chat`, `GET /api/chat/history` — консультант на DeepSeek (`bot/app/prompt.py`).
  История приватна: токен сессии в localStorage, сервер отдаёт переписку только по нему.
  Контакт, оставленный в диалоге, становится заявкой вместе с последними репликами.
- Личка @bimpulsebot — тот же консультант и **единая точка входа**: все кнопки «Написать
  в Telegram» на сайте ведут сюда с меткой `?start=<откуда>` (main/header/contacts/article/
  service/chat/faq/test); канал @bim_pulse_ufa остаётся только в подвале и `sameAs`.
  Каждый вопрос человека + ответ консультанта копируется админам с тегом `#u<id>`;
  админ отвечает человеку обычным reply на это уведомление (уходит как «Ответ команды»).
  Админ = тот, кто написал `/start` с username из `ADMIN_USERNAMES`; `/leads` — последние.
- Входящая почта `bimaip@yandex.ru` (`app/mail.py`): IMAP раз в `IMAP_POLL_SECONDS` (180),
  непрочитанные письма → админам в Telegram + заявка `source=email`; свои уведомления
  «Заявка №…» пропускаются. Тот же логин/пароль приложения, что для SMTP. Если Яндекс
  снова закроет IMAP — кнопка «Сохранить доступ» в веб-почте (память `yandex-imap-2026-limit`).
- httpx-лог переведён на WARNING: на INFO он печатал URL с токеном бота в `docker logs`.
- Защита от ботов без капчи (`bot/app/antibot.py`): honeypot, время заполнения формы,
  проверка Origin, лимиты по IP и по сессии.
- Виджет на всех страницах: `chat.js` + `chat.css`, подключены через партиал footer.
  Цели Метрики: `chat_open`, `chat_message`.

Деплой: `bash /opt/drip/bim-pulse-ufa/bot/deploy.sh` на сервере (идемпотентно, Caddy только
после validate). `.env` заливается скриптом `infra\scripts\postavit-bimpulse-bot.ps1` из сейфа.
Логи: `docker logs bim-pulse-bot`. `bot/` исключён из rsync статики — наружу не торчит.

## SEO-обвязка (сделано, не сломать)

- Яндекс.Вебмастер: хост подтверждён мета-тегом `yandex-verification` в `index.html`
  (аккаунт аналитики портфеля, `infra\scripts\yandex-webmaster.ps1`), sitemap отправлен.
- Google Search Console: подтверждение файлом `googlebd1c94cea8b05eef.html` в корне,
  скрипт `infra\gsc\verify_file.py`.
- Яндекс.Метрика 111661242 (плюс старый 109103460) — в партиале `tools/partials/metrika.html`.
  Цели только через `ymGoal('имя')` (объявлен там же, шлёт в оба счётчика): `telegram_click`,
  `email_click`, `lead_form_submit`, `chat_open`, `chat_message`, `quiz_start/finish/lead`.
  Отчёты доступны только по 111661242 — прямой `ym(109103460,'reachGoal',…)` не писать.
- IndexNow: ключ-файл `5ce63dcf399ad423cb6f435df02501d4.txt` в корне + `tools/indexnow.py`.
- В каждой статье: JSON-LD `Article` + `BreadcrumbList`, canonical, OG, хлебные крошки,
  блок «Читайте дальше» (перелинковка по категории).

## GEO — чтобы нейросети знали и советовали сайт (02.10.2026)

Сделано по универсальному плейбуку `infra\seo-checks\GEO\GEO-PLAYBOOK-universal.md`
(опыт сессии project-7e, проект Өфө.com).

- **Блок «Коротко»** под H1 — главный рычаг: ИИ-поиск берёт ответ из первых 80–120 слов.
  Пишется полем `kratko:` во фронтматтере (многострочный список), генератор рисует
  `<aside class="kratko">`. Заполнен у 9 трафиковых статей — **дописывать в остальные**.
  Факты только из текста статьи: выдуманную цифру модели растиражируют.
- **Единый узел `#org`** в партиале подвала (на всех страницах), `author`/`publisher`
  статей ссылаются на него по `@id`. На главной — `WebSite #website`. Дубли Organization
  с главной убраны; не возвращать (один из них обещал SearchAction, которого нет).
- **`about`: SoftwareApplication** в статьях (Revit, Navisworks, Dynamo, pyRevit, PostgreSQL,
  Docker) — таблица `SOFTWARE` в `gen_articles.py`.
- **`slovar.html`** — 20 терминов с `DefinedTermSet`, генерится `tools/gen_slovar.py`.
  Под живые запросы Вебмастера («сводная модель это», «файл .cde что такое», «lod bim»).
- **`llms.txt` генерируется** (`write_llms`), ручная часть — `tools/llms_head.txt` и
  `llms_tail.txt`. Руками файл не править: отстанет, как отстал на 20+ статей.
- `CollectionPage` на blog/services/cases, `AboutPage` на about.

**Нулевой замер 02.10.2026** (`infra\seo-checks\GEO\GEO-2026-10-02.md`, DeepSeek без веб-поиска):
в общих вопросах («кто делает автоматизацию BIM», «где заказать перевод DWG в BIM») —
**0 из 2**, нас не называют. На прямой вопрос модель **выдумывает**: «информационный
новостной ресурс о BIM с конференциями и вебинарами». Это неправда — мы команда услуг.
Следующий замер: **02.11.2026**, тем же `infra\scripts\geo-check.py` (бренд уже добавлен).

Чего GEO не решает: память модели обновляется месяцами. Быстрее влияет на ИИ-поиск с вебом
(Алиса/Нейро, Perplexity, ChatGPT с поиском) — но Алиса берёт источники только из топ-30
Яндекса, то есть в рунете GEO начинается с обычного SEO. Внешние упоминания (Хабр, VC, Дзен,
каталоги) — следующий шаг и он за владельцем.

## Сцена «чертёж, дом, коллизии» (25.12.2026)

`bim-scene.js` + `bim-scene.css`: canvas 2D со своей проекцией, без библиотек, около 6 КБ в gzip.
Полная на `kollizii-demo.html` (`data-bim-scene="full"`), малая в первом экране главной (`mini`).
Кадр зависит только от времени `T`; для проверки кадров: `root.bimScene.seek(секунды)`.
Числа 4 812, 340 и 57 взяты из статьи `navisworks-proverka-kolliziy`, свои не добавлять.
Цели Метрики: `scene_finish`, `scene_chapter`.

## Проверять перед деплоем

- `python tools/check_links.py` — битые внутренние ссылки.
- **Баланс скобок в CSS**: `python -c "s=open('global.css',encoding='utf-8').read();print(s.count('{'),s.count('}'))"`.
  Незакрытая `{` из-за нативного CSS-nesting молча уводит весь хвост правил.
- Тексты статей — через ворота `e:\Project\dzen-lab\engine\readability.py` и `mashinnost.py`
  (правила живого текста: `e:\Project\_content\BRIEF-ZHIVOY-TEKST.md`).

## Правила

- Все `.md` — на русском, кратко, с инструкциями.
- Не править сгенерированное: `<slug>.html`, `news.js`, блоки между `<!-- articles:auto -->`.
- Секреты не коммитить. Пароль сервера и токены — только из сейфа.
