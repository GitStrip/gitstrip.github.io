"""Turns the app repository's documentation and rule catalogue into website pages.

build.py calls pages(app_dir) and gets back {path: (meta, body)} for English pages under /docs/ and
/rules/. The app repository is the source: docs/*.md, the editor extensions' READMEs, rules.json,
and screenshots in docs/media/screenshots. data/rule-notes.json in this repository adds the longer
explanations for each rule page.

The Markdown converter handles what the docs use (headings, paragraphs, lists, tables, fenced code,
links, images, bold, italic, inline code) and nothing more, so the site needs no extra packages.
"""
import html
import json
import re
import shutil
from pathlib import Path

REPO_URL = "https://github.com/GitStrip/gitstrip"

# path on the site: (source file in the app repository, short name for the sidebar)
DOCS = {
    "docs": ("docs/README.md", "Overview"),
    "docs/faq": ("docs/faq.md", "Questions people ask"),
    "docs/using-the-app": ("docs/using-the-app.md", "Using the app"),
    "docs/sandbox": ("docs/sandbox.md", "The sandbox"),
    "docs/evidence-and-reporting": ("docs/evidence-and-reporting.md", "Evidence and reporting"),
    "docs/privacy": ("docs/privacy.md", "Privacy"),
    "docs/updates": ("docs/updates.md", "Updates"),
    "docs/how-it-works": ("docs/how-it-works.md", "How it works"),
    "docs/bypasses": ("docs/bypasses.md", "Bypasses found and fixed"),
    "docs/command-line": ("docs/command-line.md", "Command line"),
    "docs/ci": ("docs/ci.md", "GitHub Action and CI"),
    "docs/vscode-extension": ("extensions/vscode/README.md", "VS Code extension"),
    "docs/jetbrains-plugin": ("extensions/jetbrains/README.md", "JetBrains plugin"),
    "docs/building-and-releasing": ("docs/building-and-releasing.md", "Building and releasing"),
}
SECTIONS = [  # sidebar groups
    ("Using GitStrip", ["docs", "docs/faq", "docs/using-the-app", "docs/sandbox", "docs/evidence-and-reporting",
                        "docs/privacy", "docs/updates"]),
    ("How it works", ["docs/how-it-works", "rules", "docs/bypasses"]),
    ("Developers and teams", ["docs/command-line", "docs/ci", "docs/vscode-extension", "docs/jetbrains-plugin",
                              "docs/building-and-releasing"]),
]
NAMES = {**{path: name for path, (_, name) in DOCS.items()}, "rules": "What GitStrip checks"}
SOURCE_TO_PATH = {source: path for path, (source, _) in DOCS.items()}
SOURCE_TO_PATH["docs/rules.md"] = "rules"
SEVERITY_CLASS = {"Critical": "critical", "High risk": "high", "Caution": "caution", "Info": "info",
                  "Not covered": "info"}


# ---------------------------------------------------------------- Markdown

def image_size(file: Path) -> tuple[int, int] | None:
    """Width and height of a WebP or PNG, read from its header."""
    data = file.read_bytes()[:32]
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = data[12:16]
        if kind == b"VP8X":
            return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if kind == b"VP8 ":
            return int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF
        if kind == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
    return None


def figure(source: Path, image_dir: Path, alt: str) -> str:
    """Copies a screenshot to /assets/docs/ (the site has no dark theme, so only light screenshots are used)."""
    image_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(source, image_dir / source.name)
    size = image_size(source)
    dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
    img = f'<img src="/assets/docs/{source.name}" alt="{html.escape(alt)}" loading="lazy"{dims}>'
    return f'<figure class="shot">{img}<figcaption>{html.escape(alt)}</figcaption></figure>'


def slugify(text: str) -> str:
    """GitHub's heading anchors: lower case, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[`*_]|\[|\]\([^)]*\)", "", text).lower().strip()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


class Converter:
    def __init__(self, source: str, app_dir: Path, image_dir: Path):
        self.source = source  # e.g. docs/ci.md, for resolving relative links
        self.app_dir = app_dir
        self.image_dir = image_dir
        self.headings: list[tuple[int, str, str]] = []
        self.images: list[str] = []
        self.used_ids: set[str] = set()

    # Links and images ---------------------------------------------------

    def link(self, target: str) -> str:
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            return target
        file, _, anchor = target.partition("#")
        resolved = (Path(self.source).parent / file).as_posix()
        parts = []
        for part in resolved.split("/"):
            if part == "..":
                parts.pop() if parts else None
            elif part != ".":
                parts.append(part)
        resolved = "/".join(parts)
        if resolved in SOURCE_TO_PATH:
            url = f"/{SOURCE_TO_PATH[resolved]}/"
        elif resolved.startswith("docs/media/") or resolved.endswith((".html", ".svg", ".png", ".pdf")):
            url = f"{REPO_URL}/blob/main/{resolved}"
        elif (self.app_dir / resolved).is_dir():
            url = f"{REPO_URL}/tree/main/{resolved}"
        else:
            url = f"{REPO_URL}/blob/main/{resolved}"
        return url + (f"#{anchor}" if anchor else "")

    def image(self, alt: str, target: str) -> str:
        source = (self.app_dir / Path(self.source).parent / target).resolve()
        if not source.is_file():
            return ""
        self.images.append(source.name)
        return figure(source, self.image_dir, alt)

    # Inline -------------------------------------------------------------

    def inline(self, text: str) -> str:
        codes: list[str] = []

        def keep_code(m: re.Match) -> str:
            codes.append(f"<code>{html.escape(m.group(1) or m.group(2))}</code>")
            return f"\x00{len(codes) - 1}\x00"

        text = re.sub(r"``\s?(.+?)\s?``|`([^`]+)`", keep_code, text)
        text = html.escape(text, quote=False)
        text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", lambda m: self.image(html.unescape(m.group(1)), m.group(2)), text)

        def link(m: re.Match) -> str:
            return f'<a href="{html.escape(self.link(html.unescape(m.group(2))))}">{m.group(1)}</a>'

        text = re.sub(r"\[((?:[^\[\]]|\x00\d+\x00)+)\]\(([^)\s]+)\)", link, text)
        text = re.sub(r"(?<![\w*])\*\*(?=\S)(.+?)(?<=\S)\*\*(?![\w*])", r"<strong>\1</strong>", text)
        text = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", text)
        text = re.sub(r"(?<![\w])_(?=[^\s_])([^_]+?)(?<=[^\s_])_(?![\w])", r"<em>\1</em>", text)
        return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)

    # Blocks -------------------------------------------------------------

    def heading(self, level: int, text: str) -> str:
        anchor = base = slugify(text)
        n = 1
        while anchor in self.used_ids:
            anchor = f"{base}-{n}"
            n += 1
        self.used_ids.add(anchor)
        rendered = self.inline(text)
        self.headings.append((level, anchor, re.sub(r"<[^>]+>", "", rendered)))
        return f'<h{level} id="{anchor}">{rendered}</h{level}>'

    def table(self, rows: list[str]) -> str:
        def cells(row: str) -> list[str]:
            row = row.strip().strip("|")
            return [c.strip() for c in re.split(r"(?<!\\)\|", row)]

        head = cells(rows[0])
        out = ["<div class=\"table-wrap\"><table><thead><tr>"]
        out += [f"<th>{self.inline(c)}</th>" for c in head]
        out.append("</tr></thead><tbody>")
        for row in rows[2:]:
            out.append("<tr>" + "".join(f"<td>{self.inline(c.replace(chr(92) + '|', '|'))}</td>"
                                        for c in cells(row)) + "</tr>")
        out.append("</tbody></table></div>")
        return "".join(out)

    def lists(self, lines: list[str]) -> str:
        """Lines of one list, possibly nested by indentation, with wrapped continuation lines."""
        items: list[tuple[int, bool, str]] = []  # indent, ordered, text
        for line in lines:
            m = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", line)
            if m:
                items.append((len(m.group(1)), m.group(2)[0].isdigit(), m.group(3)))
            elif items:
                indent, ordered, text = items[-1]
                items[-1] = (indent, ordered, text + " " + line.strip())
        out: list[str] = []
        stack: list[tuple[int, str]] = []
        for indent, ordered, text in items:
            tag = "ol" if ordered else "ul"
            while stack and indent < stack[-1][0]:
                out.append(f"</li></{stack.pop()[1]}>")
            if not stack or indent > stack[-1][0]:
                out.append(f"<{tag}>")
                stack.append((indent, tag))
            else:
                out.append("</li>")
            out.append(f"<li>{self.inline(text)}")
        while stack:
            out.append(f"</li></{stack.pop()[1]}>")
        return "".join(out)

    def convert(self, markdown: str) -> str:
        markdown = re.sub(r"<!--.*?-->", "", markdown, flags=re.S)
        lines = markdown.split("\n")
        out: list[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
            elif line.startswith("```"):
                lang = line[3:].strip()
                i += 1
                code = []
                while i < len(lines) and not lines[i].startswith("```"):
                    code.append(lines[i])
                    i += 1
                i += 1
                cls = f' class="language-{html.escape(lang)}"' if lang else ""
                out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code))}</code></pre>")
            elif m := re.match(r"^(#{1,6})\s+(.*?)\s*#*$", line):
                out.append(self.heading(len(m.group(1)), m.group(2)))
                i += 1
            elif re.match(r"^\s*(---+|\*\*\*+)\s*$", line):
                out.append("<hr>")
                i += 1
            elif line.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
                rows = []
                while i < len(lines) and lines[i].lstrip().startswith("|"):
                    rows.append(lines[i])
                    i += 1
                out.append(self.table(rows))
            elif re.match(r"^\s*([-*+]|\d+[.)])\s+", line):
                block = []
                while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "```", "|")):
                    block.append(lines[i])
                    i += 1
                    # a blank line followed by another item continues the same list
                    if i + 1 < len(lines) and not lines[i].strip() and re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i + 1]):
                        i += 1
                out.append(self.lists(block))
            else:
                para = []
                while (i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", "```"))
                       and not re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i]) and not lines[i].lstrip().startswith("|")):
                    para.append(lines[i].strip())
                    i += 1
                text = " ".join(para)
                if re.fullmatch(r"!\[[^\]]*\]\([^)]+\)", text):
                    out.append(self.inline(text))
                else:
                    out.append(f"<p>{self.inline(text)}</p>")
        return "\n".join(out)


# ---------------------------------------------------------------- Page pieces

def plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def description_from(body: str) -> str:
    """The first real paragraph, cut to about 155 characters at a word boundary."""
    for para in re.findall(r"<p>(.*?)</p>", body, re.S):
        text = plain(para)
        if len(text) > 60:
            if len(text) <= 158:
                return text
            cut = text[:155].rsplit(" ", 1)[0].rstrip(",;:—-")
            return cut + "…"
    return "GitStrip documentation."


def sidebar(current: str) -> str:
    out = ['<nav class="doc-nav" aria-label="Documentation">']
    for title, paths in SECTIONS:
        out.append(f"<h2>{html.escape(title)}</h2><ul>")
        for path in paths:
            here = ' aria-current="page"' if path == current else ""
            out.append(f'<li><a href="/{path}/"{here}>{html.escape(NAMES[path])}</a></li>')
        out.append("</ul>")
    out.append('<h2>Guides</h2><ul><li><a href="/guides/">All guides</a></li></ul>')
    out.append("</nav>")
    return "".join(out)


def crumbs(trail: list[tuple[str, str]]) -> str:
    """trail: (name, path) from the top; the last one is this page."""
    links = [f'<a href="/{path}/">{html.escape(name)}</a>' for name, path in trail[:-1]]
    return (f'<nav class="crumbs" aria-label="Breadcrumb">{" <span aria-hidden=\"true\">›</span> ".join(links)}'
            f'</nav>') if links else ""


def toc(headings: list[tuple[int, str, str]]) -> str:
    items = [(a, t) for level, a, t in headings if level == 2]
    if len(items) < 3:
        return ""
    links = "".join(f'<li><a href="#{a}">{html.escape(t)}</a></li>' for a, t in items)
    return f'<details class="toc" open><summary>On this page</summary><ul>{links}</ul></details>'


def layout(current: str, trail: list[tuple[str, str]], article: str, source: str | None) -> str:
    edit = (f'<p class="quiet source">This page is generated from <a href="{REPO_URL}/blob/main/{source}">'
            f'{html.escape(source)}</a> in the GitStrip repository.</p>') if source else ""
    return (f'<div class="doc-layout">{sidebar(current)}<article class="prose doc">{crumbs(trail)}'
            f'{article}{edit}</article></div>')


# ---------------------------------------------------------------- Pages

def doc_pages(app_dir: Path, image_dir: Path) -> dict:
    result = {}
    for path, (source, name) in DOCS.items():
        file = app_dir / source
        if not file.is_file():
            continue
        conv = Converter(source, app_dir, image_dir)
        body = conv.convert(file.read_text(encoding="utf-8"))
        # A doc's own list of section links before its first section: the "On this page" box replaces it.
        intro, sep, rest = body.partition("<h2")
        for block in re.findall(r"<ul>.*?</ul>|<p>.*?</p>", intro, re.S):
            links = re.findall(r'href="([^"]*)"', block)
            if len(links) >= 3 and all(l.startswith("#") for l in links):
                intro = intro.replace(block, "", 1)
        body = intro + sep + rest
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
        title = plain(h1.group(1)) if h1 else name
        if h1 and (contents := toc(conv.headings)):
            body = body.replace(h1.group(0), h1.group(0) + contents, 1)
        trail = [("Docs", "docs")] + ([] if path == "docs" else [(name, path)])
        meta = {"title": "GitStrip documentation" if path == "docs" else title,
                "description": description_from(body), "kind": "doc", "crumbs": trail}
        result[path] = (meta, layout(path, trail, body, source))
    return result


def rule_pages(app_dir: Path, notes_file: Path, image_dir: Path) -> dict:
    catalogue = json.loads((app_dir / "rules.json").read_text(encoding="utf-8"))
    notes = json.loads(notes_file.read_text(encoding="utf-8")) if notes_file.is_file() else {}
    rules = catalogue["loopholes"]
    by_id = {r["id"]: r for r in rules}
    groups: dict[str, list] = {}
    for rule in rules:
        groups.setdefault(rule["group"], []).append(rule)
    result = {}

    def badge(severity: str) -> str:
        return f'<span class="sev {SEVERITY_CLASS.get(severity, "info")}">{html.escape(severity)}</span>'

    conv = Converter("docs/rules.md", app_dir, Path("/nonexistent"))
    for rule in rules:
        rid = rule["id"]
        note = notes.get(rid, {})
        path = f"rules/{rid}"
        trail = [("Docs", "docs"), ("What GitStrip checks", "rules"), (rule["title"], path)]
        parts = [f'<h1>{html.escape(rule["title"])}</h1>',
                 f'<p class="rule-meta">{badge(rule["severity"])} <span>{html.escape(rule["group"])}</span> '
                 f'<span>Rule <code>{html.escape(rid)}</code></span></p>',
                 f'<p class="lede">{conv.inline(rule["risk"])}</p>']
        if note.get("when"):
            parts += ["<h2>When it runs</h2>", f"<p>{conv.inline(note['when'])}</p>"]
        if ex := note.get("example"):
            parts += ["<h2>What it looks like</h2>",
                      f'<p class="quiet">An illustrative example in <code>{html.escape(ex["file"])}</code>. '
                      f'The address is a placeholder.</p>',
                      f'<pre><code class="language-{html.escape(ex.get("language", "text"))}">'
                      f'{html.escape(ex["code"])}</code></pre>']
        handling = rule["handling"]
        parts += [f"<h2>What GitStrip does</h2>",
                  f'<p><strong>{html.escape(handling)}.</strong> {conv.inline(rule["handlingDetail"])}</p>']
        if note.get("check"):
            parts += ["<h2>Checking by hand</h2>", f"<p>{conv.inline(note['check'])}</p>",
                      '<p class="quiet">Never run git, your editor or the project\'s own commands in a folder '
                      'you are unsure of: they can start the very code you are looking for. '
                      '<a href="/guides/check-a-project-by-hand/">How to look inside a project safely</a>.</p>']
        related = [by_id[r] for r in note.get("related", []) if r in by_id and r != rid]
        if not related:
            related = [r for r in groups[rule["group"]] if r["id"] != rid][:3]
        parts.append("<h2>Related checks</h2><ul>" + "".join(
            f'<li><a href="/rules/{r["id"]}/">{html.escape(r["title"])}</a> {badge(r["severity"])}</li>'
            for r in related) + "</ul>")
        parts.append(f'<p class="quiet">Rule <code>{html.escape(rid)}</code> is defined in '
                     f'<a href="{REPO_URL}/blob/main/Sources/GitStripCore/Loopholes.swift">Loopholes.swift</a> and '
                     f'published in <a href="{REPO_URL}/blob/main/rules.json">rules.json</a>. '
                     f'<a href="/download/">Get GitStrip</a> to check a project for this and every other rule.</p>')
        description = note.get("description") or plain(rule["risk"])[:155]
        meta = {"title": rule["title"], "description": description, "kind": "rule", "crumbs": trail}
        result[path] = (meta, layout("rules", trail, "".join(parts), None))

    # The index: every rule by group, then the content rules.
    parts = ['<h1>What GitStrip checks</h1>',
             f'<p class="lede">GitStrip has {len(rules)} rules for code that runs by itself in a downloaded project, '
             f'and {len(catalogue["contentRules"])} patterns for code that looks malicious. Each rule below has '
             f'its own page: when the trick fires, what GitStrip does about it, and how to check for it by hand.</p>',
             figure(app_dir / "docs/media/screenshots/rules-light.webp", image_dir,
                    "The same catalogue in the app's What GitStrip checks window"),
             '<p>"Removed" means stripped from the clean copy by default. "Warned" means shown for you to read but '
             'not changed. "Not covered" means GitStrip cannot help, and says so.</p>']
    for group, items in groups.items():
        anchor = slugify(group)
        parts.append(f'<h2 id="{anchor}">{html.escape(group)}</h2><ul class="rule-list">')
        for r in items:
            parts.append(f'<li><a href="/rules/{r["id"]}/">{html.escape(r["title"])}</a> {badge(r["severity"])} '
                         f'<span class="quiet">{html.escape(r["handling"])}</span></li>')
        parts.append("</ul>")
    parts.append('<h2 id="content-rules">Code that looks malicious</h2>'
                 '<p>GitStrip also reads every text file for patterns common in this malware. These do not remove '
                 'anything: they rate the risk and point you at the lines to read.</p>'
                 '<div class="table-wrap"><table><thead><tr><th>Pattern</th><th>Risk</th><th>Why it matters</th>'
                 '</tr></thead><tbody>')
    for c in catalogue["contentRules"]:
        parts.append(f'<tr><td><strong>{html.escape(c["title"])}</strong><br><code>{html.escape(c["id"])}</code>'
                     f'</td><td>{badge(c["severity"])}</td><td>{conv.inline(c["detail"])}</td></tr>')
    parts.append("</tbody></table></div>")
    parts.append(f'<p class="quiet">The catalogue is generated from the source and published as '
                 f'<a href="{REPO_URL}/blob/main/rules.json">rules.json</a> for other tools.</p>')
    trail = [("Docs", "docs"), ("What GitStrip checks", "rules")]
    meta = {"title": "What GitStrip checks: every rule",
            "description": f"All {len(rules)} things GitStrip checks for in a downloaded project: git hooks and "
                           f"settings, archives, editor tasks, install scripts and files that hide code.",
            "kind": "doc", "crumbs": trail}
    result["rules"] = (meta, layout("rules", trail, "".join(parts), "rules.json"))
    return result


def pages(app_dir: Path, site_dir: Path, root: Path) -> dict:
    """All generated English pages, keyed by site path."""
    image_dir = site_dir / "assets" / "docs"
    result = doc_pages(app_dir, image_dir)
    result.update(rule_pages(app_dir, root / "data" / "rule-notes.json", image_dir))
    return result
