# gitstrip.github.io

The website for [GitStrip](https://github.com/GitStrip/gitstrip): protection from fake job interview malware.

Pages are fragments in `pages/<language>/`; `python3 build.py` wraps them in the shared layout and writes `site/`, which GitHub Actions publishes on every push to `main`. Preview locally with `python3 build.py && python3 -m http.server -d site 8000`.

Pages can sit in folders: `pages/en/guides/x.html` is published at `/guides/x/`. The documentation (`/docs/`) and the rule pages (`/rules/`) are not kept here: `docs.py` generates them from the GitStrip repository's `docs/`, `rules.json` and screenshots, so the two never drift apart. `data/rule-notes.json` adds the longer explanation on each rule page (when the trick runs, an example, how to check by hand). Locally the build reads `../git-strip`, or `$GITSTRIP_APP`; the publishing workflow checks out the repository's `main` branch, and also runs daily to pick up documentation changes.

`static/jetbrains/updatePlugins.xml` (the JetBrains custom plugin repository) and `static/vscode/latest.json` (the VS Code extension's update feed) are written by GitStrip's release script.

Fonts: Atkinson Hyperlegible, © Braille Institute of America, SIL Open Font Licence 1.1 (`assets/fonts/OFL.txt`), served from this site.
