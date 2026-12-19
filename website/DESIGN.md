---
version: "alpha"
name: "Monot"
description: "The docs pages: lowercase mono on dark graphite, hairline frames, square buttons, a light orange as ink and one apricot call to action. The landing page has its own tokens, in the text below."
scheme: "dark"
colors:
  primary: "#fb923c"
  on-primary: "#1f1e1c"
  brand: "#c2410c"
  surface: "#1f1e1c"
  surface-container: "#2a2927"
  on-surface: "#f8f7f4"
  on-surface-variant: "#bfbdbb"
  fg-dim: "#878683"
  cta: "#fdba74"
  cta-hover: "#fb923c"
  key: "#fff7ed"
  night: "#1f1e1c"
  ok: "#86b386"
typography:
  headline-display:
    fontFamily: "Azeret Mono"
    fontSize: 56px
    fontWeight: 500
    lineHeight: 1.05
    letterSpacing: -2px
  headline-lg:
    fontFamily: "Azeret Mono"
    fontSize: 34px
    fontWeight: 500
    lineHeight: 1.25
    letterSpacing: -1.5px
  body-md:
    fontFamily: "Azeret Mono"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 1.65
  body-docs:
    fontFamily: "Inter"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 1.75
  label-md:
    fontFamily: "Azeret Mono"
    fontSize: 12px
    fontWeight: 600
  script-assamese:
    fontFamily: "Noto Sans Bengali"
rounded:
  none: 0px
spacing:
  unit: 4px
  section: 56px
  max-width: 1180px
---

# Monot

Monot is a Claude Code plugin that gives a new session the state of the last session on the same branch, plus a few matching memories. This file describes the site in `website/`.

The site has two designs. The landing page is light, with black sections and lime notes. The docs pages are dark graphite, with lowercase monospace labels. They share the logo and the words, and no CSS.

To preview the site, open `website/index.html` in a browser, or run `python3 -m http.server -d website` and open http://localhost:8000. There is no build step.

## Files

- `index.html` is the landing page. It uses `home.css` and `home.js`.
- `docs/*.html` are the docs pages. They use `style.css` and `site.js`. Both files also hold landing page rules that no page uses.
- The docs pages are the full reference, and you edit them by hand. Extra headings give each page its "on this page" list. The README is a short front page that links to them.
- `assets/` holds copies of `monot-symbol.svg`, `monot-symbol-white.svg` and `favicon.svg`. The wordmark, horizontal and stacked files in `assets/logo/` draw the name OpenRecall, the project's earlier name, so the site sets "monot" as live text beside the symbol.
- Every page loads gtag.js (Google Analytics, measurement ID G-XY8P7ZVPV5) from www.googletagmanager.com.

# Landing page

The layout follows https://unkey.dev, the colours https://brainsave.ai and the type https://stackblitz.com. Three changes make the layout our own: areas of colour replace its hairline boxes, the headline and the pictures are wider, and the first paragraph sits in the right column above the buttons.

## Colour

| Token | Value | Meaning |
| --- | --- | --- |
| ground | `#FBFEE9` | the page, and text on black |
| ink | `#000000` | text, black sections, the nav bar, a session |
| lime | `#E6FF75` | memory from Monot, the install cell and panel, copy buttons |
| peri | `#829AFF` | your prompt, the selected prompt, button hover |
| peach | `#FFC075` | a caution, a cost or a miss |

Areas and quiet text are `color-mix()` of ground and ink. `.on-ink` swaps the two for a black section. Text contrast is at least 4.5:1 everywhere. Never use lime for something that did not come from Monot, or peach as decoration.

## Type and layout

- Manrope for everything, PT Mono for code, paths, branch names and file contents. Headings are 600. The second sentence of a section heading is 300, on its own line.
- Body text is 16px, labels 14 or 15px. Sentence case.
- The page is up to 1440px wide, with a margin of 16, 32 or 36px and breakpoints at 600, 905 and 1240px. A text and picture split is 5 to 7.
- Corners are square. Panels have a 4px gap and no border. A lime note has one cut corner.
- Sequence: nav, hero, strip, `#how-it-works`, `#demo`, `#selective`, `#privacy`, `#evals`, `#dashboard`, `#compare`, `#faq`, `#install`, footer. The docs pages link to `#how-it-works` and `#evals`.

## Parts

- **Week.** The hero picture: three branches and two facts over five made-up days. Thin black lines are turns, and lime is what Monot carries from one session to the next. `main` has no record.
- **Demo.** Three scenarios, with or without Monot. CSS `:has()` shows the chosen state, and the hidden one keeps its space, so a switch moves nothing. The state without Monot stays fair: Claude can search Git and read its own notes.
- **Memory explorer.** The results come from the real binary. `python3 eval/site_examples.py` writes them, and the exact text in the demo, between the `<!-- example:NAME -->` comments. `--check` says when they are out of date. Never edit them by hand, and never compute a score in the browser.
- **Benchmarks.** One mark for each case. `home.js` draws the marks from the "35 of 42" text beside them. A miss is short and hollow as well as peach, so colour is not the only sign. `pages.yml` fills every `data-eval` element from `eval/public/result.json` at deploy, and the committed HTML holds one published run for a local preview. The deploy runs no benchmark.
- **Film.** A native `<dialog>`. Escape, the close button and a click outside close it, and closing pauses the film. `#film` in the address opens it. Without JavaScript the link opens the file, and the transcript is on the page.
- **Tabs.** Arrow keys, Home and End move between tabs. Without JavaScript every panel shows. `data-later` hides the other panels before the first paint.

## Motion

The lime records of the week grow once, on load. State changes take 150 to 180ms, and a pressed button scales to 0.97. With `prefers-reduced-motion: reduce` nothing moves. Nothing waits for a scroll.

# Docs pages

These use the "Wrap" flavor (https://flavors.design/f/wrap). The colours come from the Monot logo in the repo's `assets/logo/` folder: orange `#C2410C` and warm ink `#1C1917`. The *primary button* is the light button, and the *install button* is the apricot "install" button in the nav.

## Colors

The docs pages are dark: `color-scheme: dark` and `<meta name="theme-color" content="#1f1e1c">` on each of them. The table uses the CSS variable names from `style.css`; the front matter uses the DESIGN.md role names for the same values: primary is accent, on-primary is ink, brand is brand, surface is bg, surface-container is bg-2, on-surface is fg, on-surface-variant is fg-muted, fg-dim, cta, cta-hover, key, night and ok keep their names. The neutrals come from the Graphite scale, `--graphite-50` to `--graphite-900` in `:root` (#f8f7f4, #ecebe8, #d9d7d4, #bfbdbb, #a3a19f, #878683, #6d6c69, #535250, #3b3a38, #1f1e1c). The burnt orange `#c2410c` of the Monot logo fails WCAG AA (4.5:1 for text, 3:1 for large text) as text on graphite-900 (about 3.2:1), so only the logo uses it; orange text uses the lighter `#fb923c`.

| Role | Value | Use |
| --- | --- | --- |
| bg | `#1f1e1c` (graphite-900) | the page and the footer |
| bg-2 | `#2a2927` (60% graphite-900, 40% graphite-800) | the nav, figure panels, code blocks, inline code, the selected tab |
| fg | `#f8f7f4` (graphite-50) | headlines, body text, the primary button fill |
| fg-muted | `#bfbdbb` (graphite-300) | ledes, notes, figure bars, code comments, unselected tabs |
| fg-dim | `#878683` (graphite-500) | decoration only, never text |
| ink | `#1f1e1c` (graphite-900) | text on light fills: the primary button, the install button, selections |
| accent | `#fb923c` | eyebrows, numbers, links, figure keys, code keys, the typing caret, focus rings |
| cta | `#fdba74` | the install button |
| cta-hover | `#fb923c` | install button hover |
| ok | `#86b386` | strings in code, the "copied" label |
| border | `color-mix(in srgb, var(--graphite-50) 16%, transparent)` | every frame and rule |
| line | `color-mix(in srgb, var(--graphite-50) 7%, transparent)` | row lines |

Contrast: fg on bg is about 15.6:1 and on bg-2 about 13.5:1; fg-muted 8.9:1 and 7.7:1; accent 7.4:1 and 6.4:1; ok 7.0:1 and 6.1:1; ink on cta about 9.9:1 and on accent 7.4:1.

## Typography

- Two families loaded in one Google Fonts stylesheet request (with metric-adjusted `@font-face` fallbacks to minimize CLS):
  - `"Azeret Mono", "Azeret Mono Fallback", ui-monospace, SFMono-Regular, Menlo, monospace` (400, 500, 600) for display headlines, section headings, eyebrows, navigation, buttons, labels, code blocks, terminal demonstrations, file trees, and technical annotations.
  - `"Inter", "Inter Fallback", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif` (400, 500, 600) for longer body paragraphs, ledes, use-case cards, comparison cells, FAQ answers, and documentation prose (15px / 1.65–1.75) for comfortable reading.
  - Assamese script (`মনত`) uses `"Noto Sans Bengali", "Kohinoor Bangla", "Bangla Sangam MN", sans-serif`.
- Azeret Mono's `fi` ligature loses the dot of the i, so common ligatures are off site-wide. The rule needs `!important`, because each `font` shorthand turns them on again.
- Labels, buttons, nav and eyebrows are lowercase at 12px. Eyebrows read `# section name` in orange.

## Layout

- Max width 1180px with 24px gutters (16px under 760px).
- Docs grid: 230px sidebar, the article, a 200px "on this page" list. The "on this page" list drops under 1100px. Under 760px the sidebar becomes a "docs menu" disclosure at the top of the article.

## Components

- **Star count.** Off: `SHOW_STARS` in `.github/workflows/pages.yml` is `'false'`, so the deploy does not ask GitHub for it and the nav shows only the link. When it is `'true'`, the nav's github link shows the repo's star count, such as `★ 1.2k`. `pages.yml` writes it into every page at deploy, so it is at most 24 hours old (the deploy also runs daily), and the browser makes no request for it. It shows no number when the count could not be read at deploy. The landing page shows it in its GitHub cell. On phones the github link and its count are hidden with the other nav links.
- **Sponsor link.** Plain text, "sponsor ♥", to the author's GitHub Sponsors page: just before the github link in the nav above 900px (the star count's reserved space then ends the row, so the gaps stay even), and last in every footer's links at all widths. No badge image.
- **Claude Code mark.** Anthropic's official Claude Code logo, the Slate version from Anthropic's press kit (`assets/claude-code-logo.svg`, the file exactly as published: never redrawn, recoloured, cropped or combined with the Monot mark). It sits on a light badge that we draw in CSS (graphite-50, 4px radius, the one rounded shape on the site, because the logo is made for light grounds): after "for" in the nav at 11px tall (9px under 760px), always smaller than the 26px Monot symbol.
- **Trademark line.** Every page footer ends with "Claude and Claude Code are trademarks of Anthropic. Monot is not affiliated with or endorsed by Anthropic." in fg-muted at 12px.
- **Copy button.** Square, hairline. On click the label crossfades from "copy" to "copied" for 1.6 s, and a polite live region says "copied".
- **Docs code block.** A bar with `[ lang ]` and a copy button, then the code. Shell comments are fg-muted, TOML and JSON keys orange, strings in ok (`#86b386`).
- **Buttons.** Square. The install button (apricot `cta` fill, ink text) in the nav hovers to `cta-hover`. The primary button (fg fill, ink text) hovers to an accent fill with ink text.

## Motion

Colour changes take 150ms, and press feedback is `scale(0.97)` over 160ms. The copy label crossfades with a 2px blur and `scale(0.9)` over 200ms. Every hover rule sits inside `@media (hover: hover) and (pointer: fine)`. Hovers recolour; nothing lifts or moves.

# Do's and don'ts, on both designs

- Do keep every claim's condition next to it: "macOS on Apple silicon" by the install command, what goes online by "on your disk".
- Do use real-looking, clearly made-up data.
- Don't round corners, add shadows, or use gradients that read as gradients.
- Don't use mascots, photos or AI imagery.
- Don't hardcode a colour outside `:root`; derive tints with `color-mix()`.
