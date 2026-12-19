---
version: "alpha"
name: "Monot"
description: "Lowercase mono on dark graphite graph paper: hairline figure frames, dotted grids, square buttons, a light orange as ink and one apricot call to action."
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

> An engineering notebook for a memory plugin: lowercase monospace on dark graphite graph paper, every product visual drawn as a numbered figure in a hairline frame, a light orange as the one ink colour, and one apricot install button.

Monot is a Claude Code plugin that gives a new session the state of the last session on the same branch, plus a few matching memories.

Terms used below: the *hero* is the first screen of the landing page; the *install band* is the full-width orange section near the end; the *column rules* are the six faint vertical lines at sixths of the 1180px column (a *k/6 rule* is the line k sixths of the way across from the column's left edge: the *middle rule* is the 3/6 rule, and the *4/6 rule* is one sixth to its right); the *rail* is the tab list beside the dashboard screenshots; a *numbered figure* is a framed product picture labelled `fig. N`; the *primary button* is the light "read the docs" button and the *install button* is the apricot "install" button in the nav.

This is the design of the site in `website/`. It uses the "Wrap" flavor (https://flavors.design/f/wrap). The colours come from the Monot logo in the repo's `assets/logo/` folder: orange `#C2410C` and warm ink `#1C1917`. The motion rules follow Emil Kowalski's design engineering skills (github.com/emilkowalski/skills).

To preview the site, open `website/index.html` in a browser, or run `python3 -m http.server -d website` and open http://localhost:8000. There is no build step.

## Files

- `index.html` is the landing page. `docs/*.html` are the docs pages. `style.css` and `site.js` serve every page.
- The docs pages are the full reference, and you edit them by hand. Extra headings give each page its "on this page" list. The README is a short front page that links to them.
- `assets/` holds copies of `monot-symbol.svg` and `favicon.svg`. The wordmark, horizontal and stacked files in `assets/logo/` draw the name OpenRecall, the project's earlier name, so the site sets "monot" as live text beside the symbol.

## Colors

The site is dark: `color-scheme: dark` and `<meta name="theme-color" content="#1f1e1c">` on every page. The table uses the CSS variable names from `style.css`; the front matter uses the DESIGN.md role names for the same values: primary is accent, on-primary is ink, brand is brand, surface is bg, surface-container is bg-2, on-surface is fg, on-surface-variant is fg-muted, fg-dim, cta, cta-hover, key, night and ok keep their names. `night` (graphite-900) is used only to darken the hover of the install tabs on the orange band. The neutrals come from the Graphite scale, `--graphite-50` to `--graphite-900` in `:root` (#f8f7f4, #ecebe8, #d9d7d4, #bfbdbb, #a3a19f, #878683, #6d6c69, #535250, #3b3a38, #1f1e1c). The burnt orange `#c2410c` of the Monot logo fails WCAG AA (4.5:1 for text, 3:1 for large text) as text on graphite-900 (about 3.2:1), so it fills only the install band and the logo; orange text uses the lighter `#fb923c`.

| Role | Value | Use |
| --- | --- | --- |
| bg | `#1f1e1c` (graphite-900) | the page, under the dot grid; the footer |
| bg-2 | `#2a2927` (60% graphite-900, 40% graphite-800) | the nav, figure panels, code blocks, inline code, the selected tab |
| fg | `#f8f7f4` (graphite-50) | headlines, body text, the primary button fill |
| fg-muted | `#bfbdbb` (graphite-300) | ledes, notes, figure bars, code comments, unselected tabs |
| fg-dim | `#878683` (graphite-500) | decoration only, never text |
| ink | `#1f1e1c` (graphite-900) | text on light fills: the primary button, the install button, selections |
| accent | `#fb923c` | eyebrows, numbers, links, figure keys, code keys, the typing caret, focus rings |
| brand | `#c2410c` | the install band fill and the logo; never text on the dark page |
| accent-fg | `#ffffff` | text on the band |
| cta | `#fdba74` | the install button; the band button hovers to it |
| cta-hover | `#fb923c` | install button hover |
| key | `#fff7ed` | the eyebrow on the band |
| ok | `#86b386` | strings in code, the "copied" label |
| border | `color-mix(in srgb, var(--graphite-50) 16%, transparent)` | every frame and rule |
| line | `color-mix(in srgb, var(--graphite-50) 7%, transparent)` | dot grids, column rules, row lines, the selected rail tab |

Contrast: fg on bg is about 15.6:1 and on bg-2 about 13.5:1; fg-muted 8.9:1 and 7.7:1; accent 7.4:1 and 6.4:1; ok 7.0:1 and 6.1:1; ink on cta about 9.9:1 and on accent 7.4:1; white on the band 5.2:1. Text on the band is pure white, because a translucent white falls below AA there.

## Typography

- Two families loaded in one Google Fonts stylesheet request (with metric-adjusted `@font-face` fallbacks to minimize CLS):
  - `"Azeret Mono", "Azeret Mono Fallback", ui-monospace, SFMono-Regular, Menlo, monospace` (400, 500, 600) for display headlines, section headings, eyebrows, navigation, buttons, labels, code blocks, terminal demonstrations, file trees, and technical annotations.
  - `"Inter", "Inter Fallback", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif` (400, 500, 600) for longer body paragraphs, ledes, use-case cards, comparison cells, FAQ answers, and documentation prose (15px / 1.65–1.75) for comfortable reading.
  - Assamese script (`মনত`) uses `"Noto Sans Bengali", "Kohinoor Bangla", "Bangla Sangam MN", sans-serif`.
- Every page loads gtag.js (Google Analytics, measurement ID G-XY8P7ZVPV5) from www.googletagmanager.com.
- Azeret Mono's `fi` ligature loses the dot of the i, so common ligatures are off site-wide. The rule needs `!important`, because each `font` shorthand turns them on again.
- Display headline uses `clamp(34px, 4.2vw, 52px)` (and `clamp(38px, 3.4vw, 45px)` in the two-column desktop hero from `1080px` upward). Section headlines use `clamp(24px, 2.8vw, 34px)`.
- Labels, buttons, nav and eyebrows are lowercase at 12px. Eyebrows read `# section name` in orange.

## Layout

- Max width 1180px with 24px gutters (16px under 760px).
- The landing page sits on graph paper: a 22px dot grid and fixed column rules at sixths of the max width. Docs pages are plain graphite-900, with no grid, for reading.
- Landing sequence: navigation, hero + install, demo, dashboard, memory scopes, comparison with Claude Code, memory explorer, benchmarks, architecture + privacy, FAQ, install band, footer. Each section answers one question. Depth goes behind a disclosure or into the docs: a new section has to replace one.
- Every section has 56px of padding (48px under 760px). The page is about 7,500px tall at 1366x900.
- Zero-CLS progressive enhancement: an inline `<script>document.documentElement.classList.add('js');</script>` in `<head>` hides secondary tab panels (`[data-tab-hidden]`) before first paint while leaving all panels visible when JavaScript is disabled.
- Docs grid: 230px sidebar, the article, a 200px "on this page" list. The "on this page" list drops under 1100px. Under 760px the sidebar becomes a "docs menu" disclosure at the top of the article.

## Components

- **Numbered figure.** A hairline frame, a bg bar `>_ ── [ fig. N · name ] ── ⌗`, then a bg-2 body with its own 26px dot grid. Every product visual is a figure. Under 760px the bar drops its right icon, so keep a title under 35 characters.
- **Install choices.** Two tabs, "in your terminal" and "paste into claude code", over a docs code block each: the three install commands (they wrap at 1100px and narrower, and the copied text stays exact) and the Claude Code install prompt (it wraps). Each block has its own copy button. Arrow keys, Home and End move between tabs; the terminal tab is selected first. Without JavaScript both blocks show. The hero and the band use the same component. The terminal tab ends with three "after installation" steps. Both panels share one height, so a tab change moves nothing below.
- **Choices.** Radio buttons and checkboxes drawn as square buttons. CSS `:has()` shows the matching part, so the demo and the explorer work without JavaScript. The selected choice has more than colour: an orange underline, or a filled square.
- **Stack.** Parts that replace each other share one grid cell, and the hidden ones keep their space. A switch never moves the page.
- **Demo (figure 1).** Three columns: you, Monot remembered, Claude. Monot's column is on bg-2 with an orange label. Three scenarios, yesterday or today, with or without Monot. "inspect injected context" covers the columns with the exact text and its route. The state without Monot stays fair: Claude can search Git and read its own notes.
- **Dashboard (figure 2).** The rail on the left, one screenshot on the right, the command with a copy button under the rail. The screens are drawn by the dashboard's own code from the made-up data of its tests.
- **Dialog.** The native `<dialog>`, for the film and for a larger screenshot. Escape, the close button and a click outside close it, and closing pauses the film. Without JavaScript the same link opens the file.
- **Scopes (figure 3).** Three tabs over one panel: four facts on the left, the Markdown file on the right. Every panel states its limits.
- **Memory explorer (figure 4).** Pick a prompt, see each stored memory with "sent" or "left out" and the reason, then what Claude gets. The results come from the real binary. `python3 eval/site_examples.py` writes them between the `<!-- example:NAME -->` comments, and `--check` says when they are out of date. Never edit them by hand, and never compute a score in the browser.
- **Flow (figure 5).** Boxes for what runs on the machine, and dashed boxes for what is online.
- **Star count.** Off: `SHOW_STARS` in `.github/workflows/pages.yml` is `'false'`, so the deploy does not ask GitHub for it and the nav shows only the link. When it is `'true'`, the nav's github link shows the repo's star count, such as `★ 1.2k`. `pages.yml` writes it into every page at deploy, so it is at most 24 hours old (the deploy also runs daily), and the browser makes no request for it. It shows no number when the count could not be read at deploy. On phones the github link and its count are hidden with the other nav links.
- **Sponsor link.** Plain text, "sponsor ♥", to the author's GitHub Sponsors page: just before the github link in the nav above 900px (the star count's reserved space then ends the row, so the gaps stay even), and last in every footer's links at all widths. No badge image.
- **Claude Code mark.** Anthropic's official Claude Code logo, the Slate version from Anthropic's press kit (`assets/claude-code-logo.svg`, the file exactly as published: never redrawn, recoloured, cropped or combined with the Monot mark). It sits on a light badge that we draw in CSS (graphite-50, 4px radius, the one rounded shape on the site, because the logo is made for light grounds): after "for" in the nav at 11px tall (9px under 760px) and after "# memory plugin for" in the hero eyebrow at 12px tall, always smaller than the 26px Monot symbol.
- **Trademark line.** Every page footer ends with "Claude and Claude Code are trademarks of Anthropic. Monot is not affiliated with or endorsed by Anthropic." in fg-muted at 12px.
- **Copy button.** Square, hairline. On click the label crossfades from "copy" to "copied" for 1.6 s, and a polite live region says "copied".
- **Tabs.** Arrow keys, Home and End move between the tabs of the rail, the scopes and the install choices. Without JavaScript every panel shows.
- **No-API-key line.** One line under the hero subhead in a hairline box on bg-2, 14px fg text with its first clause in accent at 600. The only highlighted line in the hero.
- **Stat cells.** Three hairline cells in a row (one column at 960px and narrower): a 19px orange term, then one plain sentence.
- **Published eval numbers.** Stat cells for precision, prompts that needed no memory but got one, and carry-over, one column only at 760px and narrower: an orange percentage, its name, and one sentence with the counts. Lead with the less flattering rate when two describe the same fault. Below them are the version, the size of the set, what it missed, and the rerun commands behind a disclosure. `pages.yml` fills every `data-eval` element from `eval/public/result.json` at deploy, and the committed HTML holds one published run for a local preview. The deploy runs no benchmark.
- **Band.** Full-bleed brand orange (`#c2410c`) with a white dot grid, a dark (bg) button with accent text that hovers to apricot, and the install choices.
- **Buttons.** Three kinds, all square: the install button (apricot `cta` fill, ink text) in the nav hovers to `cta-hover`; the primary button (fg fill, ink text, "read the docs") hovers to an accent fill with ink text; the band button (bg fill, accent text, "read the install guide") sits on the install band and hovers to apricot with ink text.
- **Docs code block.** A bar with `[ lang ]` and a copy button, then the code. Shell comments are fg-muted, TOML and JSON keys orange, strings in ok (`#86b386`).

## Motion

Values come from Emil Kowalski's skills: `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`, colour changes 150ms `ease`, press feedback `scale(0.97)` over 160ms.

- Nothing plays by itself. The finished state is the default HTML.
- A switched part fades in over 150 to 200ms. Dialogs fade and scale from 0.98 over 200ms.
- "replay" in figure 1 fades the three columns in one after the other. It is the only sequence, it runs only on a click, and with `prefers-reduced-motion: reduce` it only fades.
- Buttons and copy buttons scale to 0.97 on `:active`; reduced motion drops the scale.
- The copy label crossfades with a 2px blur and `scale(0.9)` over 200ms.
- Every hover rule sits inside `@media (hover: hover) and (pointer: fine)`. Hovers recolour; nothing lifts or moves.
- No section entrances and no scroll reveals.

## Do's and don'ts

- Do draw product visuals as numbered figures with real-looking, clearly made-up data.
- Do keep every claim's condition next to it: "macOS on Apple silicon" by the install command, "with a Claude plan login" by "costs nothing extra".
- Do use orange as ink, and fill with it only in the install band.
- Don't round corners, add shadows, or use gradients that read as gradients.
- Don't use mascots, photos or AI imagery.
- Don't hardcode a colour outside `:root`; derive tints with `color-mix()`.
