#!/usr/bin/env python3
"""Builds the GitStrip website into ./site from the page fragments in ./pages.

    python3 build.py

Each page is pages/<lang>/<path>.html: a header block of `key: value` lines (title, description,
and optionally schema: faq), a line `---`, then the page's HTML. pages/<lang>/strings.json holds
the shared words (navigation, footer) for that language. English is the default and lives at the
site root; other languages live under /<lang>/. A page missing from a language is not built for it.
GitHub Actions runs this and publishes ./site (see .github/workflows/pages.yml).
"""
import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parent
SITE = ROOT / "site"
BASE = "https://gitstrip.github.io"
LANGS = {  # code: (name in its own language, html lang, Open Graph locale)
    "en": ("English", "en-GB", "en_GB"),
    "es": ("Español", "es", "es_ES"),
    "pt-br": ("Português (Brasil)", "pt-BR", "pt_BR"),
    "fr": ("Français", "fr", "fr_FR"),
    "de": ("Deutsch", "de", "de_DE"),
    "it": ("Italiano", "it", "it_IT"),
    "hi": ("हिन्दी", "hi", "hi_IN"),
    "uk": ("Українська", "uk", "uk_UA"),
    "zh-hans": ("简体中文", "zh-Hans", "zh_CN"),
    "ja": ("日本語", "ja", "ja_JP"),
    "ko": ("한국어", "ko", "ko_KR"),
}

LOGO = ('<svg viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#D9332A"/><stop offset="1" stop-color="#73121A"/></linearGradient></defs>'
        '<rect width="64" height="64" rx="15" fill="url(#lg)"/><g fill="none" stroke="#fff" stroke-linecap="round" '
        'transform="translate(32 33) scale(0.5)"><path d="M-9 10 L22 -40" stroke-width="9"/><path d="M9 10 L-22 -40" '
        'stroke-width="9"/><circle cx="-17" cy="24" r="12" stroke-width="7"/><circle cx="17" cy="24" r="12" '
        'stroke-width="7"/></g></svg>')


def url_for(lang: str, path: str) -> str:
    """path is 'index' or 'some-page'."""
    prefix = "" if lang == "en" else f"/{lang}"
    return f"{prefix}/" if path == "index" else f"{prefix}/{path}/"


def read_page(file: Path) -> tuple[dict, str]:
    text = file.read_text(encoding="utf-8")
    head, _, body = text.partition("\n---\n")
    meta = {}
    for line in head.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return meta, body


def faq_schema(body: str) -> str:
    """FAQPage structured data from the page's <details><summary>…</summary><p>…</p></details> blocks."""
    items = []
    for q, a in re.findall(r"<details>\s*<summary>(.*?)</summary>(.*?)</details>", body, re.S):
        answer = re.sub(r"<[^>]+>", "", a)
        answer = re.sub(r"\s+", " ", html.unescape(answer)).strip()
        question = html.unescape(re.sub(r"<[^>]+>", "", q)).strip()
        items.append({"@type": "Question", "name": question, "acceptedAnswer": {"@type": "Answer", "text": answer}})
    if not items:
        return ""
    data = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": items}
    return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'


def app_schema(lang: str, description: str) -> str:
    data = {
        "@context": "https://schema.org", "@type": "SoftwareApplication", "name": "GitStrip",
        "operatingSystem": "macOS 14 or later", "applicationCategory": "SecurityApplication",
        "description": description, "url": BASE + url_for(lang, "index"),
        "downloadUrl": "https://github.com/GitStrip/gitstrip/releases/latest",
        "license": "https://opensource.org/licenses/MIT", "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "GBP"},
        "publisher": {"@type": "Organization", "name": "District5 Ltd"},
        "image": BASE + "/assets/gitstrip-social.png",
    }
    return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'


def build() -> None:
    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir()
    shutil.copytree(ROOT / "assets", SITE / "assets")
    for extra in ROOT.glob("static/*"):
        dest = SITE / extra.name
        shutil.copytree(extra, dest) if extra.is_dir() else shutil.copy(extra, dest)

    available = {lang: {p.stem for p in (ROOT / "pages" / lang).glob("*.html")}
                 for lang in LANGS if (ROOT / "pages" / lang).is_dir()}
    sitemap = []
    for lang, pages in available.items():
        strings = json.loads((ROOT / "pages" / lang / "strings.json").read_text(encoding="utf-8"))
        _, html_lang, locale = LANGS[lang]
        for path in sorted(pages):
            meta, body = read_page(ROOT / "pages" / lang / f"{path}.html")
            title = meta["title"]
            description = meta["description"]
            here = url_for(lang, path)
            others = [l for l in available if path in available[l]]
            alternates = "\n".join(
                f'<link rel="alternate" hreflang="{LANGS[l][1]}" href="{BASE}{url_for(l, path)}">' for l in others)
            alternates += f'\n<link rel="alternate" hreflang="x-default" href="{BASE}{url_for("en", path)}">'
            if path == "404":
                meta.setdefault("robots", "noindex")
            nav = "".join(
                f'<a href="{url_for(lang, key)}"{" aria-current=\"page\"" if key == path else ""}>{html.escape(label)}</a>'
                for key, label in strings["nav"] if key in pages)
            options = "".join(
                f'<option value="{url_for(l, path)}"{" selected" if l == lang else ""}>{html.escape(LANGS[l][0])}</option>'
                for l in others)
            switcher = "" if len(others) < 2 else (
                f'<form class="lang" action="#"><label><span class="sr-only">{html.escape(strings["language"])}</span>'
                f'<select aria-label="{html.escape(strings["language"])}" onchange="location.href=this.value">{options}</select></label></form>')
            schemas = app_schema(lang, description) if path == "index" else ""
            if meta.get("schema") == "faq":
                schemas += faq_schema(body)
            page_title = title if path == "index" else f"{title} | GitStrip"
            document = f"""<!DOCTYPE html>
<html lang="{html_lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(page_title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{BASE}{here}">
{alternates}
<link rel="icon" href="/assets/icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/assets/icon-180.png">
<link rel="stylesheet" href="/assets/site.css">
<meta name="theme-color" content="#0f2d4a">{'<meta name="robots" content="noindex">' if path == "404" else ''}
<meta property="og:type" content="website">
<meta property="og:site_name" content="GitStrip">
<meta property="og:locale" content="{locale}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{BASE}{here}">
<meta property="og:image" content="{BASE}/assets/gitstrip-social.png">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:image:alt" content="{html.escape(strings["image_alt"])}">
<meta name="twitter:card" content="summary_large_image">
{schemas}
</head>
<body>
<a class="skip" href="#main">{html.escape(strings["skip"])}</a>
<header class="top">
<a class="brand" href="{url_for(lang, "index")}">{LOGO}<span>GitStrip</span></a>
<nav aria-label="{html.escape(strings["nav_label"])}">{nav}</nav>
{switcher}
</header>
<main id="main">
{body.strip()}
</main>
<footer><div class="inner">
<p>{strings["footer_left"]}</p>
<p><a href="{url_for(lang, "for-business")}">{html.escape(strings["business"])}</a> · <a href="https://github.com/GitStrip/gitstrip">GitHub</a> · <a href="/assets/GitStrip-overview.pdf">{html.escape(strings["pdf"])}</a></p>
</div></footer>
</body>
</html>
"""
            if path == "404":  # GitHub Pages serves /404.html for any missing address
                out = SITE / ("404.html" if lang == "en" else f"{lang}/404.html")
            else:
                out = SITE / here.strip("/") / "index.html" if here != "/" else SITE / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(document, encoding="utf-8")
            if path != "404":
                sitemap.append((here, path, others))

    entries = []
    for here, path, others in sitemap:
        links = "".join(f'<xhtml:link rel="alternate" hreflang="{LANGS[l][1]}" href="{BASE}{url_for(l, path)}"/>' for l in others)
        entries.append(f"<url><loc>{BASE}{here}</loc>{links}</url>")
    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(entries) + "\n</urlset>\n", encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built {len(sitemap)} page(s) into {SITE}")


if __name__ == "__main__":
    build()
