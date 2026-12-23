# gitstrip.github.io

The website for [GitStrip](https://github.com/GitStrip/gitstrip): protection from fake job interview malware.

Pages are fragments in `pages/<language>/`; `python3 build.py` wraps them in the shared layout and writes `site/`, which GitHub Actions publishes on every push to `main`. Preview locally with `python3 build.py && python3 -m http.server -d site 8000`.

`static/jetbrains/updatePlugins.xml` (the JetBrains custom plugin repository) and `static/vscode/latest.json` (the VS Code extension's update feed) are written by GitStrip's release script.

Fonts: Atkinson Hyperlegible, © Braille Institute of America, SIL Open Font Licence 1.1 (`assets/fonts/OFL.txt`), served from this site.
