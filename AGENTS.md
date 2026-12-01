# AGENTS.md

## Commands
- `hugo server -D` — local dev with drafts at `http://localhost:1313/`.
- `hugo` — build into `public/`.
- Requires Hugo `v0.161.0+extended`.

## Critical Config
- `[markup.goldmark.renderer] unsafe = true` is **enabled** in `hugo.toml`. Raw HTML in markdown content renders as HTML (required for affiliate links, custom markup). Do **not** disable this.
- Taxonomies are remapped: front matter keys are `categoria` and `tag` (not `categories`/`tags`).

## Content Architecture
- Posts must live under one of `params.mainSections` to appear on the homepage: `guias-cultivo`, `huerto-urbano`, `cuidado-mantenimiento`, `reviews-productos`.
- Each section has an `_index.md` for its listing page.
- The default archetype (`archetypes/default.md`) only supplies `date`, `draft`, `title`. Production posts need additional front matter manually (see existing posts for the pattern):
  - `summary` — card/listing excerpt
  - `description` — SEO meta description
  - `categoria` — array, e.g., `["guias-cultivo"]`
  - `tag` — array of strings
  - `cover.image`, `cover.title`, `cover.alt`
  - `featured_image` — same path as `cover.image` (used by layouts)
- Legal pages at root (`about.md`, `aviso-legal.md`, `politica-cookies.md`) must include `noindex: true` and `hiddenInHomeList: true`.
- **`date` must always be the day the post is committed**, never a future date. CI builds with `hugo --gc --minify --baseURL "https://tucultivoencasa.com/"` (no `--buildFuture`), so any post with `date` later than today will be silently ignored by the build and will not publish until some future push or trigger happens. When the user asks for an article, they want it published **right now**, not tomorrow.
- **🛑 STOP — Read the system date BEFORE writing `date:` in front matter.** Run `date` (or `Get-Date` on PowerShell) at the moment of writing and use its output literally. Do NOT trust the `Today's date:` line in the env block from session start — that snapshot is from when the session opened and goes stale in long sessions. Example: if the env says "Jun 21" but `date` returns Jun 27, use Jun 27. The env-block date is informational; the live `date` command is the only authoritative source. **Treat any session where the env-block date is older than 1 day as a fresh start for date calculations.**
- **CJK / non-Latin self-check before committing any long Spanish article.** Long Spanish drafts written in batches have a known failure mode where CJK characters (Chinese, Japanese, Korean) get injected into a Spanish sentence (e.g., "y很有可能" instead of "y muy probablemente"). Before `git add`, scan the file with a regex like `re.findall(r'[\u4e00-\u9fff\u3040-\u309f\u30a0-\u30ff]', content)` — if any matches, fix and re-check. Run from the project root: `python -c "import re; t=open('content/<silo>/<file>.md', encoding='utf-8').read(); print(len(re.findall(r'[\u4e00-\u9fff\u3040-\u309f\u30a0-\u30ff]', t)))"`. Must print `0`.

## Images
- Place images in `static/images/name.webp` (WebP only).
- `layouts/_default/_markup/render-image.html` automatically appends `?v=2`, adds `loading="lazy"`, and hardcodes `width="800" height="450"` on all markdown images. If you need different dimensions or behavior, use raw `<img>` HTML.

## Affiliate Links
- Amazon affiliate links must be raw HTML (not markdown) with:
  ```html
  <a href="..." target="_blank" rel="noopener noreferrer nofollow">...</a>
  ```
- Always include a disclaimer paragraph near the first affiliate link.

## Theme & Styling
- Do not edit `themes/papermod/` directly. Override via root `layouts/`, `assets/css/extended/`, or `static/`.
- `assets/css/extended/custom.css` overrides PaperMod using `!important` throughout — follow this pattern for any new rules.
- Design tokens are defined in `DESIGN.md`.

## Layout Features
- **TOC**: enabled by default (`ShowToc = true`). Custom collapsible styling in `layouts/partials/toc.html`.
- **Breadcrumbs**: enabled (`ShowBreadCrumbs = true`).
- **Cookie consent**: GDPR banner via `layouts/partials/cookie-consent.html`. Categories: necessary, analytics, marketing (affiliates). Do not remove the partial from `footer.html`.
- **Footer**: hardcoded links to `/aviso-legal/` and `/politica-cookies/` in `layouts/partials/footer.html`.

## CI / Deploy
- `.github/workflows/hugo.yml` deploys to GitHub Pages on push to `main`.
- CI builds with: `--gc --minify --baseURL "https://tucultivoencasa.com/"`.
- **No `--buildFuture` flag**: posts with `date` later than the build date are silently dropped from the published site. See "Content Architecture" above.
- Post-deploy job pings Google and Bing sitemaps automatically.
- Custom domain via `static/CNAME` (`tucultivoencasa.com`). Do not remove or rename this file.
- Do not hand-edit `public/`, `resources/_gen/`, or `.hugo_build.lock`. CI regenerates these; local `hugo` runs will dirty the working tree.

## Content Voice & Tone
- **Persona**: "Amigo experto" — cercano, práctico y basado en experiencia real.
- **Register**: Primera persona del plural ("He probado..."). Evitar impersonal ("se recomienda").
- **Style**: Directo, con frases cortas y consejos accionables. Usa emojis con moderación (🌱, 💧, 🍅, ✅, ⚠️) para dinamismo y escaneabilidad.
- **Reviews**: Evitar exageraciones tipo "¡el mejor del mundo!". Ser honesto: pros, contras, y para quién es ideal.
- **Consistency**: Mantener el mismo ritmo, longitud de frases y nivel de detalle entre posts.

## Repo-local Skills
- `.agents/skills/` and `.claude/skills/` contain repo-local skills (e.g., `hugo-content-generator`, `copywriting`, `seo-audit`). Load via the `skill` tool when applicable.

## Image Generation
- Use `fal-ai/flux-2-pro` (Flux 2 Pro) for all new hero images. Never use `fal-ai/flux/dev` unless explicitly requested.
- Standard aspect: `landscape_16_9` (1024x576), output `png`, then convert to `webp` with Pillow (quality 85, method 6) before saving to `static/images/`.
- If the user has consumed their fal.ai credit, reuse the last batch of generated images rather than regenerating.

## Pinterest
- The section RSS feeds (`layouts/rss.xml`, with the cover as `<enclosure>`) are connected to 4 Pinterest boards and auto-publish horizontal pins.
- `.github/workflows/pinterest.yml` also publishes vertical 2:3 pins through the API after each deploy and daily (max 2 per run, newest articles first). Code in `scripts/pinterest/`: `make_pin.py` (image), `publish.py` (feeds → API; `--dry-run --out dir` renders without calling the API), `auth.py` (one-time local OAuth; stores secrets with `gh`).
- Vertical pins link with `utm_campaign=pin-vertical`; that marker is how the publisher knows an article already has one. Board names in `publish.py` must match Pinterest exactly.
- Secrets: `PINTEREST_APP_SECRET`, `PINTEREST_REFRESH_TOKEN` (rotated by the Action on every run) and `GH_SECRETS_TOKEN` (fine-grained PAT with Secrets read/write on this repo). Never print them.
