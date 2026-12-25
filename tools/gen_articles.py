#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сборка статей сайта из markdown-источников.

Источник правды — `content/articles/<slug>.md` (фронтматтер + markdown).
Раньше источником был `news.js`, теперь он наоборот генерируется отсюда.

Что делает:
  1. читает все .md, отбирает те, у кого `publish_at` <= сегодня (капельная публикация);
  2. рендерит `<slug>.html` в корне (шапка/подвал/Метрика из tools/partials);
  3. пишет `news.js` (window.NEWS) — им живут blog.html и index.html;
  4. вставляет статический список карточек в blog.html (между маркерами articles:auto),
     чтобы статьи видел поисковик, а не только браузер с JS;
  5. обновляет sitemap.xml с lastmod;
  6. складывает URL страниц, появившихся в этот запуск, в `tools/indexnow-new.txt`
     — их пингует drip.sh на сервере.

Запуск:  python3 tools/gen_articles.py [--all]
  --all  — игнорировать publish_at (собрать всё, для локального просмотра)
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from md import frontmatter, md_to_html, md_to_text  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "content" / "articles"
DOMAIN = "https://bim-pulse.ru"
SITE = "BIM Pulse Ufa"

HEADER = (ROOT / "tools/partials/header.html").read_text(encoding="utf-8").strip()
FOOTER = (ROOT / "tools/partials/footer.html").read_text(encoding="utf-8").strip()
YM = (ROOT / "tools/partials/metrika.html").read_text(encoding="utf-8").strip()

RU_MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня",
             "июля", "августа", "сентября", "октября", "ноября", "декабря"]
COVERS = ["Bim.webp", "Bim1.webp", "Bim2.webp", "bim-model-1.webp",
          "bim-model-2.webp", "bim-case-1.webp", "bim-case-2.webp"]


def page_title(headline: str, site: str = SITE, limit: int = 70) -> str:
    """Заголовок вкладки: бренд добавляем, только если он влезает.

    Поисковик обрезает title примерно на 70 знаках. Раньше суффикс « — BIM Pulse Ufa»
    приклеивался всегда, и у длинных заголовков в выдаче отваливался конец фразы.
    """
    full = f"{headline} — {site}"
    return full if len(full) <= limit else headline


def ru_date(iso: str) -> str:
    d = datetime.strptime(iso, "%Y-%m-%d").date()
    return f"{d.day:02d} {RU_MONTHS[d.month - 1]} {d.year}"


def load() -> list[dict]:
    arts = []
    for f in sorted(SRC.glob("*.md")):
        meta, body = frontmatter(f.read_text(encoding="utf-8"))
        if not meta.get("slug"):
            meta["slug"] = f.stem
        meta.setdefault("publish_at", date.today().isoformat())
        meta.setdefault("category", "BIM")
        meta.setdefault("title", meta["slug"])
        text = md_to_text(body)
        meta.setdefault("description", text[:157].rsplit(" ", 1)[0] + "…")
        meta["_body"] = body
        meta["_words"] = len(text.split())
        # hash() в Python рандомизируется при каждом запуске, поэтому обложка менялась
        # на каждой сборке: сервер собирает раз в 10 минут, видел изменившиеся страницы,
        # коммитил и пушил — сотня пустых коммитов в сутки. Берём устойчивый хеш.
        digest = hashlib.md5(meta["slug"].encode("utf-8")).hexdigest()
        meta.setdefault("image", COVERS[int(digest, 16) % len(COVERS)])
        arts.append(meta)
    arts.sort(key=lambda a: (a["publish_at"], a["slug"]), reverse=True)
    return arts


def faq_schema(body_html: str) -> dict | None:
    """Собирает FAQPage из блоков «**Вопрос?** ответ».

    Так копирайтеры оформляют мини-FAQ в конце статьи. Разметка FAQPage даёт
    в поиске раскрывающиеся вопросы под сниппетом — заметно поднимает кликабельность.
    """
    pairs = re.findall(r"<p><strong>([^<]{10,180}\?)</strong>\s*(.{40,600}?)</p>", body_html, re.S)
    if len(pairs) < 2:
        return None
    clean = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": clean(q),
             "acceptedAnswer": {"@type": "Answer", "text": clean(a)}}
            for q, a in pairs[:8]
        ],
    }


def strip_unpublished_links(body_html: str, live_slugs: set[str]) -> str:
    """Снимает ссылки на статьи, которые ещё не вышли.

    Статьи ссылаются друг на друга, а выходят по одной в день — до выхода соседа
    ссылка вела бы в 404. Разметку снимаем, текст оставляем; на следующей сборке,
    когда сосед опубликован, ссылка вернётся сама.
    """
    def repl(m: re.Match) -> str:
        href, text = m.group(1), m.group(2)
        slug = href[:-5]
        if href.endswith(".html") and "/" not in href and slug not in live_slugs:
            # страницы услуг тоже живые, но лежат не в content/articles — без них
            # ссылки со статей на коммерческие страницы молча превращались в текст
            service_slugs = {f.stem for f in (ROOT / "content" / "services").glob("*.md")}
            static = {"index", "blog", "services", "cases", "about", "faq", "contacts",
                      "404", "article", "ai-in-bim", "revit-automation", "dynamo-scripts",
                      "bim-coordination", "kollizii-demo", "slovar", "test",
                      "ii-bim-proektirovanie"} | service_slugs
            if slug not in static:
                return text
        return m.group(0)

    return re.sub(r'<a href="([^"]+)">(.*?)</a>', repl, body_html, flags=re.S)


def related(art: dict, arts: list[dict], k: int = 3) -> list[dict]:
    """Соседи по категории, затем просто свежие — для перелинковки."""
    same = [a for a in arts if a["slug"] != art["slug"] and a["category"] == art["category"]]
    rest = [a for a in arts if a["slug"] != art["slug"] and a not in same]
    return (same + rest)[:k]


ORG_ID = f"{DOMAIN}/#org"

# О каком ПО речь: ИИ-поиск охотнее связывает материал с известной сущностью,
# чем со свободным текстом. Берём только то, что реально разбирается в статье.
SOFTWARE = [
    (r"navisworks", "Autodesk Navisworks", "https://www.autodesk.com/products/navisworks/"),
    (r"pyrevit", "pyRevit", "https://github.com/pyrevitlabs/pyRevit"),
    (r"dynamo", "Dynamo BIM", "https://dynamobim.org/"),
    (r"revit|specifikac|ifc-export|parametr|shablon|uskorit", "Autodesk Revit", "https://www.autodesk.com/products/revit/"),
    (r"postgresql", "PostgreSQL", "https://www.postgresql.org/"),
    (r"docker", "Docker", "https://www.docker.com/"),
]


def article_about(slug: str, title: str) -> dict | None:
    hay = f"{slug} {title}".lower()
    for pattern, name, url in SOFTWARE:
        if re.search(pattern, hay):
            return {"@type": "SoftwareApplication", "name": name,
                    "applicationCategory": "DesignApplication", "url": url}
    return None


def _inline_md(text: str) -> str:
    """Короткая инлайн-разметка для пунктов «Коротко» (жирный, код, ссылки)."""
    from md import _inline
    return _inline(text)


# Какая услуга стоит за темой статьи. Данные Вебмастера 30.09.2026: люди приходят
# по «как выгрузить спецификацию», «перевод dwg в bim», «проверка коллизий» — то есть
# ровно по тому, что мы делаем на заказ. Общий CTA «нужен похожий процесс?» это не говорил.
SERVICE_CTA = [
    (r"specifikac|excel|dynamo|pyrevit|skript|plagin|parametr|templates|shablon|uskorit|tyazhel",
     ("Настроим это под ваши шаблоны",
      "Пишем Dynamo-скрипты и плагины Revit под задачи отдела: выгрузка спецификаций, "
      "заполнение параметров, нумерация, отчёты. Пришлите пример файла — скажем, что автоматизируется.",
      "razrabotka-dynamo-i-plaginov.html", "Заказать скрипт")),
    (r"kolliz|navisworks|proverk|priemk|audit|reglament|clash",
     ("Проверку моделей можно не делать руками",
      "Настраиваем автоматическую проверку по стандарту вашей компании: параметры, имена, "
      "геометрия, коллизии по адресным правилам. Отчёт уходит проектировщику до выдачи.",
      "avtomatizaciya-proverki-modeley.html", "Заказать проверку")),
    (r"2d|dwg|chertezh|perevod",
     ("Переведём ваши чертежи в модель",
      "DWG, PDF и сканы — в BIM-модель с заполненными параметрами и отчётом о расхождениях "
      "в исходниках. Пришлите папку с чертежами: оценим объём, срок и стоимость.",
      "perevod-2d-v-bim.html", "Оценить перевод чертежей")),
    (r"ifc|postgresql|dannye|api|docker|cde|sreda",
     ("Свяжем модель с вашими системами",
      "Выгрузка объёмов и данных модели в 1С, смету и снабжение, обмен по IFC, база на PostgreSQL. "
      "Без Excel посередине и ручного переноса.",
      "bim-avtomatizaciya-api.html", "Обсудить интеграцию")),
    (r"^ii-|llm|generativ|^ai-|raspoznavan|anomal",
     ("ИИ в вашем проектировании: что реально сработает",
      "Разбираем задачу и говорим честно, где языковая модель даёт результат сегодня, "
      "а где остаётся демо. Пилот делаем на ваших данных, а не на презентации.",
      "ii-v-proektirovanii.html", "Обсудить пилот")),
    (r"upravlen|dashboard|koordinac|coordination|vnedren|implementation|roadmap|menedzh|avtomatiziruet",
     ("Соберём управление проектом на данных модели",
      "Задачи с привязкой к элементам, статусы разделов по фактическим данным, "
      "контроль сроков и отчёты руководителю — из модели, а не из устных совещаний.",
      "upravlenie-bim-proektami.html", "Обсудить внедрение")),
]


def service_cta(slug: str) -> tuple[str, str, str, str]:
    for pattern, block in SERVICE_CTA:
        if re.search(pattern, slug):
            return block
    return ("Нужен похожий BIM/AI процесс?",
            "Напишите в Telegram или на email — разберём задачу и предложим архитектуру решения.",
            "services.html", "Посмотреть услуги")


def page(a: dict, arts: list[dict]) -> str:
    e = html.escape
    url = f"{DOMAIN}/{a['slug']}.html"
    iso = a["publish_at"]
    body = strip_unpublished_links(md_to_html(a["_body"]), {x["slug"] for x in arts})
    cta_head, cta_text, cta_link, cta_btn = service_cta(a["slug"])
    kratko = a.get("kratko") or []
    kratko_html = ""
    if kratko:
        items = "".join(f"<li>{_inline_md(x)}</li>" for x in kratko)
        kratko_html = ('    <aside class="kratko" aria-label="Коротко">\n'
                       f'      <h2>Коротко</h2>\n      <ul>{items}</ul>\n    </aside>\n')
    kws = a.get("keywords") or []

    jsonld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": a["title"],
        "description": a["description"],
        "image": f"{DOMAIN}/{a['image']}",
        "datePublished": iso,
        "dateModified": a.get("updated_at", iso),
        "author": {"@id": ORG_ID},
        "publisher": {"@id": ORG_ID},
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "inLanguage": "ru-RU",
    }
    about = article_about(a["slug"], a["title"])
    if about:
        jsonld["about"] = about
    crumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Главная", "item": f"{DOMAIN}/"},
            {"@type": "ListItem", "position": 2, "name": "Блог", "item": f"{DOMAIN}/blog.html"},
            {"@type": "ListItem", "position": 3, "name": a["title"], "item": url},
        ],
    }

    rel = related(a, arts)
    rel_html = "".join(
        f'<li><a href="{r["slug"]}.html">{e(r["title"])}</a></li>' for r in rel
    )
    faq = faq_schema(body)
    faq_ld = (f'\n  <script type="application/ld+json">{json.dumps(faq, ensure_ascii=False)}</script>'
              if faq else "")
    kw_meta = f'\n  <meta name="keywords" content="{e(", ".join(kws))}" />' if kws else ""

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{e(page_title(a["title"]))}</title>
  <meta name="description" content="{e(a['description'])}" />{kw_meta}
  <meta name="robots" content="index, follow" />
  <link rel="canonical" href="{url}" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="{SITE}" />
  <meta property="og:title" content="{e(a['title'])}" />
  <meta property="og:description" content="{e(a['description'])}" />
  <meta property="og:url" content="{url}" />
  <meta property="og:image" content="{DOMAIN}/rss-covers/{Path(a['image']).stem}.jpg" />
  <meta property="article:published_time" content="{iso}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{e(a['title'])}" />
  <meta name="twitter:description" content="{e(a['description'])}" />
  <meta name="twitter:image" content="{DOMAIN}/og-image.jpg" />
  <link rel="stylesheet" href="style.css" />
  <link rel="stylesheet" href="article.css" />
  <link rel="stylesheet" href="global.css" />
  <link rel="icon" type="image/png" href="favicon.png" />
  <link rel="apple-touch-icon" href="apple-touch-icon.png" />
  <script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>
  <script type="application/ld+json">{json.dumps(crumbs, ensure_ascii=False)}</script>{faq_ld}
{YM}
</head>
<body>
  <div class="noise"></div>
  {HEADER}
  <main class="article-page section">
    <nav class="breadcrumbs" aria-label="Хлебные крошки">
      <a href="index.html">Главная</a> · <a href="blog.html">Блог</a> · <span>{e(a['category'])}</span>
    </nav>
    <article class="article-full">
    <div class="meta"><span>{e(a['category'])}</span><span>{ru_date(iso)}</span><span>{a['_words']} слов</span></div>
    <h1>{e(a['title'])}</h1>
    <p class="lead">{e(a['description'])}</p>
    <img class="article-cover" src="{e(a['image'])}" alt="{e(a['title'])}" onerror="this.src='bim-model-1.webp'" />
{kratko_html}    {body}
    <div class="article-cta">
      <h3>{e(cta_head)}</h3>
      <p>{e(cta_text)}</p>
      <a class="btn primary" href="{cta_link}">{e(cta_btn)}</a>
      <a class="btn secondary" href="https://t.me/bimpulsebot?start=article" target="_blank" rel="noreferrer" onclick="ymGoal('telegram_click')">Написать в Telegram</a>
    </div>
    <aside class="article-related">
      <h3>Читайте дальше</h3>
      <ul>{rel_html}</ul>
    </aside>
    </article>
  </main>
  {FOOTER}
</body>
</html>
"""


def write_news_js(arts: list[dict]) -> None:
    data = [{
        "slug": a["slug"], "category": a["category"], "date": ru_date(a["publish_at"]),
        "title": a["title"], "excerpt": a["description"], "image": a["image"],
    } for a in arts]
    js = "// Файл генерируется: python3 tools/gen_articles.py. Руками не править.\n"
    js += "window.NEWS = " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n"
    (ROOT / "news.js").write_text(js, encoding="utf-8")


def write_rss(arts: list[dict], limit: int = 20) -> None:
    """Лента для Дзена и агрегаторов: rss.xml с полными текстами.

    У Дзена нет открытого API для публикации — единственный способ автопостинга
    это импорт канала из RSS. Он требует полный текст в content:encoded (анонса
    мало: материал уйдёт в черновик), и берёт из ленты только последние записи,
    поэтому старые статьи отсюда постепенно вымываются — это нормально.

    Обложки в ленте отдаём JPG (rss-covers/), хотя на сайте они WebP: Дзен и часть
    агрегаторов WebP из enclosure не берут и оставляют запись без картинки.
    Файлы готовит tools/rss_covers.py.
    """
    fresh = sorted(arts, key=lambda a: a["publish_at"], reverse=True)[:limit]
    items = []
    for a in fresh:
        body = md_to_html(a["_body"])
        # относительные ссылки в RSS не работают — разворачиваем в абсолютные
        body = re.sub(r'href="(?!https?:|mailto:|#)([^"]+)"', rf'href="{DOMAIN}/\1"', body)
        body = re.sub(r'src="(?!https?:)([^"]+)"', rf'src="{DOMAIN}/\1"', body)
        pub = datetime.strptime(a["publish_at"], "%Y-%m-%d").strftime("%a, %d %b %Y 09:00:00 +0500")
        url = f"{DOMAIN}/{a['slug']}.html"
        items.append(f"""    <item>
      <title>{esc(a['title'])}</title>
      <link>{url}</link>
      <guid isPermaLink="true">{url}</guid>
      <pubDate>{pub}</pubDate>
      <author>bimaip@yandex.ru ({SITE})</author>
      <category>{esc(a['category'])}</category>
      <description>{esc(a['description'])}</description>
      <enclosure url="{DOMAIN}/rss-covers/{Path(a['image']).stem}.jpg" type="image/jpeg" length="0"/>
      <content:encoded><![CDATA[{body}]]></content:encoded>
    </item>""")

    # lastBuildDate = дата свежей статьи, а не момент сборки: иначе каждый прогон cron
    # (раз в 10 минут) менял rss.xml и рождал пустой коммит «drip: публикация…»
    newest = max((a["publish_at"] for a in arts[:limit]), default=date.today().isoformat())
    now = datetime.strptime(newest, "%Y-%m-%d").strftime("%a, %d %b %Y 09:00:00 +0500")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"
     xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{SITE}</title>
    <link>{DOMAIN}/</link>
    <atom:link href="{DOMAIN}/rss.xml" rel="self" type="application/rss+xml"/>
    <description>BIM, Revit и Dynamo без воды: как из модели получить смету, график и закуп.</description>
    <language>ru</language>
    <lastBuildDate>{now}</lastBuildDate>
{chr(10).join(items)}
  </channel>
</rss>
"""
    (ROOT / "rss.xml").write_text(xml, encoding="utf-8")


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def update_blog_html(arts: list[dict]) -> None:
    """Статический список статей в blog.html — чтобы его видел робот без JS."""
    f = ROOT / "blog.html"
    txt = f.read_text(encoding="utf-8")
    cards = "".join(
        f'''
      <article class="blog-card">
        <p class="eyebrow">{html.escape(a["category"])} · {ru_date(a["publish_at"])}</p>
        <h2><a href="{a["slug"]}.html">{html.escape(a["title"])}</a></h2>
        <p>{html.escape(a["description"])}</p>
        <a class="btn" href="{a["slug"]}.html">Читать статью</a>
      </article>'''
        for a in arts
    )
    block = f"      <!-- articles:auto -->{cards}\n      <!-- /articles:auto -->"
    if "<!-- articles:auto -->" in txt:
        txt = re.sub(r"      <!-- articles:auto -->.*?<!-- /articles:auto -->", block, txt, flags=re.S)
    else:
        txt = txt.replace('<div class="news-grid" id="newsGrid"></div>',
                          f'{block}\n    <div class="news-grid" id="newsGrid"></div>')
    f.write_text(txt, encoding="utf-8")


def update_index_html(arts: list[dict], k: int = 3) -> None:
    """Свежие статьи на главной: ссылка с главной ускоряет обход новой страницы."""
    f = ROOT / "index.html"
    txt = f.read_text(encoding="utf-8")
    if "<!-- latest:auto -->" not in txt:
        return
    cards = "".join(f'''
        <a class="news-card" href="{a["slug"]}.html">
          <img src="{a["image"]}" alt="{html.escape(a["title"])}" loading="lazy" onerror="this.src='bim-model-1.webp'">
          <div>
            <div class="meta"><span>{html.escape(a["category"])}</span><span>{ru_date(a["publish_at"])}</span></div>
            <h3>{html.escape(a["title"])}</h3>
            <p>{html.escape(a["description"])}</p>
            <b>Читать →</b>
          </div>
        </a>''' for a in arts[:k])
    block = ('      <!-- latest:auto -->\n'
             '      <p class="eyebrow" style="margin-top:42px">Свежее в блоге</p>\n'
             f'      <div class="news-grid">{cards}\n      </div>\n'
             '      <!-- /latest:auto -->')
    txt = re.sub(r"      <!-- latest:auto -->.*?<!-- /latest:auto -->", block, txt, flags=re.S)
    f.write_text(txt, encoding="utf-8")


def update_sitemap(arts: list[dict], services: list[dict] | None = None) -> None:
    sm = ROOT / "sitemap.xml"
    txt = sm.read_text(encoding="utf-8")
    today = date.today().isoformat()
    # услуги важнее статей: это страницы, ради которых сайт вообще существует
    svc = "".join(
        f"  <url>\n    <loc>{DOMAIN}/{s['slug']}.html</loc>\n"
        f"    <lastmod>{s.get('updated_at', today)}</lastmod>\n"
        f"    <priority>0.9</priority>\n  </url>\n" for s in (services or [])
    )
    block = "  <!-- articles:auto -->\n" + svc + "".join(
        f"  <url>\n    <loc>{DOMAIN}/{a['slug']}.html</loc>\n"
        f"    <lastmod>{a.get('updated_at', a['publish_at'])}</lastmod>\n"
        f"    <priority>0.7</priority>\n  </url>\n" for a in arts
    ) + "  <!-- /articles:auto -->\n"
    txt = re.sub(r"  <!-- articles:auto -->.*?  <!-- /articles:auto -->\n", "", txt, flags=re.S)
    txt = txt.replace("</urlset>", block + "</urlset>")
    sm.write_text(txt, encoding="utf-8")



def write_llms(arts: list[dict], services: list[dict]) -> None:
    """llms.txt — карта сайта для нейросетей. Генерируем, иначе список статей устаревает:
    руками он отстал на 20+ материалов, пока его никто не вспоминал."""
    head = (ROOT / "tools" / "llms_head.txt").read_text(encoding="utf-8").rstrip()
    tail = (ROOT / "tools" / "llms_tail.txt").read_text(encoding="utf-8").rstrip()
    out = [head, "", "## Чем занимаемся (страницы услуг)"]
    for sv in services:
        out.append(f"- {sv['title']}: {DOMAIN}/{sv['slug']}.html")
        if sv.get("description"):
            out.append(f"  {sv['description']}")
    out += ["", "## Разборы из практики (статьи блога)"]
    for a in sorted(arts, key=lambda x: x["publish_at"], reverse=True):
        out.append(f"- {a['title']}: {DOMAIN}/{a['slug']}.html")
        if a.get("kratko"):
            out.append("  " + " ".join(a["kratko"])[:300])
        elif a.get("description"):
            out.append(f"  {a['description']}")
    out += ["", "## Разделы и контакты",
            f"- Блог: {DOMAIN}/blog.html",
            f"- Услуги: {DOMAIN}/services.html",
            f"- Кейсы: {DOMAIN}/cases.html",
            f"- Словарь BIM-терминов: {DOMAIN}/slovar.html",
            f"- Анимированный разбор коллизий: {DOMAIN}/kollizii-demo.html",
            f"- О проекте: {DOMAIN}/about.html",
            f"- Частые вопросы: {DOMAIN}/faq.html",
            f"- Тест «BIM на 100%»: {DOMAIN}/test.html",
            f"- Контакты: {DOMAIN}/contacts.html · Telegram-бот: https://t.me/bimpulsebot",
            "", tail, ""]
    (ROOT / "llms.txt").write_text("\n".join(out), encoding="utf-8")

def main() -> None:
    show_all = "--all" in sys.argv
    today = date.today().isoformat()
    arts = load()
    live = arts if show_all else [a for a in arts if a["publish_at"] <= today]

    # что уже было опубликовано — помним списком, а не по наличию файла на диске:
    # деплой заливает готовые страницы, и «файл существует» перестало значить «опубликовано»
    seen_file = ROOT / "tools" / "published.json"
    seen = set(json.loads(seen_file.read_text(encoding="utf-8"))) if seen_file.exists() else set()

    fresh = []
    for a in live:
        name = f"{a['slug']}.html"
        if a["slug"] not in seen:
            fresh.append(f"{DOMAIN}/{name}")
            # пополняем сам набор, а не только файл: ниже он пишется ещё раз (после услуг),
            # и без этого новые статьи из published.json выпадали — каждый прогон снова
            # считал их «новыми», пинговал IndexNow и не давал tg_post их анонсировать
            seen.add(a["slug"])
        (ROOT / name).write_text(page(a, live), encoding="utf-8")
    seen_file.write_text(json.dumps(sorted(seen), ensure_ascii=False, indent=1), encoding="utf-8")

    # страницы услуг собираются тем же прогоном — иначе о них забудут при деплое
    import gen_services
    services = gen_services.load()
    if services:
        for s in services:
            (ROOT / f"{s['slug']}.html").write_text(gen_services.page(s, services), encoding="utf-8")
        gen_services.update_services_html(services)
        for s in services:
            if s["slug"] not in seen:
                fresh.append(f"{DOMAIN}/{s['slug']}.html")
                seen.add(s["slug"])
        seen_file.write_text(json.dumps(sorted(seen), ensure_ascii=False, indent=1), encoding="utf-8")

    import gen_slovar
    gen_slovar.main()
    write_llms(live, services if services else [])
    write_news_js(live)
    write_rss(live)
    update_blog_html(live)
    update_index_html(live)
    update_sitemap(live, services)
    (ROOT / "tools" / "indexnow-new.txt").write_text("\n".join(fresh), encoding="utf-8")

    waiting = len(arts) - len(live)
    print(f"опубликовано страниц: {len(live)} (новых в этот запуск: {len(fresh)}), "
          f"ждут своей даты: {waiting}")
    for a in live[:5]:
        print("  ", a["slug"], a["publish_at"], f"{a['_words']} слов")


if __name__ == "__main__":
    main()
