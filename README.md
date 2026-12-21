<p align="center">
  <img src="assets/logo/monot-symbol.svg" alt="The Monot symbol" width="120">
</p>

# Monot

**New session. Same train of thought.**

About the name: from Assamese *mon* (মন, mind) + locative *-ot* — *monot* (মনত) means "in mind", the root of everyday phrases for remembering (*monot rakha*).

Monot is a branch-aware memory plugin for Claude Code, shipped as one Rust binary (`monot`). It remembers what you were building, what you tried, and where you left off so you can start a fresh Claude Code session and get the context of your Git branch back with your prompt. A task is one feature branch of one repo; `main` and `master` are never tasks.

Without Monot, opening a fresh context window means re-typing the ticket, PR number, commands, and debugging lessons. `claude --resume` helps when you want to continue an old conversation: it restores that session's history, or its compacted summary and the messages after it. Monot helps when you want a fresh one. It works alongside `CLAUDE.md` and Claude Code's built-in auto memory (indexing built-in topic files read-only).

Everything Monot writes lives as plain Markdown files under `~/.monot/`, or under the folder named by `MONOT_HOME`. The paths below assume `~/.monot/`.

- **Per-branch handoff records**: At the end of each turn (`Stop` hook, no LLM), Monot updates the handoff record of the active branch with the goal, identifiers (tickets, PRs, commits, paths, commands), last ask, and last answer. When a new session continues the task, Monot supplies that handoff record.
- **Post-session extraction**: After a session ends (or goes quiet for 30 minutes), a background worker extracts lasting facts (`decision`, `preference`, `pointer`, `state`, `gotcha`), deduplicates repeats, and reconciles outdated memories.
- **Selective prompt recall**: On each prompt (`UserPromptSubmit`), Monot searches its local SQLite cache in milliseconds and adds up to 3 matching memories (~400 tokens) — plus up to 1 optional background model pick on Claude's next tool call. Outdated `state` facts expire after 14 days, and `pointer` facts drop automatically when their cited file or symbol disappears.

Full documentation and guides live at https://monot.dev/docs/ (including [Auto memory vs Monot](https://monot.dev/docs/claude-code-memory-comparison.html), [Branches & fresh sessions](https://monot.dev/docs/branch-memory.html), [Privacy & tokens](https://monot.dev/docs/privacy-and-tokens.html), and [FAQ](https://monot.dev/docs/faq.html)).

## What Claude sees

This example is made up. Yesterday a session worked on ticket ABC-12, on the branch `abc-12-empty-rows`. Today you open a new session in the same repo. You type `pick up ABC-12, the Windows job still times out`. Before Claude reads your prompt, Monot adds this text to its context:

```
Handoff record for branch abc-12-empty-rows, last written 2026-09-30T17:42:08Z by an earlier session on this task (github.com/acme/exporter/handoffs/abc-12-empty-rows). It reflects what was true then; check the working tree before acting on it.

## Goal
Fix ABC-12 so exports stop failing on empty rows
## Identifiers
tickets: ABC-12
prs: #48
paths: src/export.rs, tests/export.rs
commands:
- cargo test export
## Last ask
open the PR and wait for CI
## Last answer
Opened #48. CI passes except the Windows job, which times out in `cargo test export`. Next: find out why Windows is slow.

Recalled memories from earlier sessions (Monot). They reflect what was true when written. Full text: mcp__plugin_monot_monot__recall with `query` set to the address.
- gotcha 2026-09-28 github.com/acme/exporter/windows-runner-timeout: The Windows CI runner kills any single test after 60 s, so the export test can time out on large files.
```

The first part is the handoff record for the branch. The last line is one recalled memory. Claude now starts with the PR number, the failing command and a likely cause. You did not type any of it again.

## Install

Prebuilt release binaries support **macOS on Apple silicon** (`Darwin arm64`) and **Linux on x86_64 or arm64** (native Windows is not supported; Linux/WSL works). Monot is built specifically for **Claude Code** and ships as a plugin plus one Rust binary, `monot`.

```sh
# Download the latest release of the monot binary into ~/.local/bin.
curl -fsSL https://raw.githubusercontent.com/rajnandan1/monot/main/install.sh | sh

# Add this repo as a plugin marketplace, so Claude Code can find the plugin.
claude plugin marketplace add rajnandan1/monot

# Install the plugin: the hooks and the MCP server. They all run the binary.
claude plugin install monot@monot
```

The first command verifies the release's SHA-256 hash and needs no Rust. `~/.local/bin` must be on your `PATH`. Start a new Claude Code session after the install so hooks load. Extraction and picks are on by default and call Anthropic through your existing `claude` login (local storage is not offline processing, and no separate API key is not zero tokens): see [What leaves your machine](#what-leaves-your-machine) for exact disclosures and off switches.

To verify the install, start a new Claude Code session so hooks load, then run this in a Git repo:

```sh
monot doctor
```

It prints one line per check: `ok`, `fail`, or `skip` (the check could not run). Each `fail` line ends with the fix. To watch Monot live, run `monot dashboard` in your own terminal ([dashboard docs](https://monot.dev/docs/dashboard.html)); to inspect added context tokens and Monot's own model tokens, run `monot stats`.

Monot updates its binary and plugin in the background at most once every 24 hours. The [install docs](https://monot.dev/docs/install.html) cover updates, troubleshooting, and a pasteable prompt that lets Claude Code run the install for you.

### Build from source

You need Rust. Run this command, then the two `claude plugin` commands from the block above. A source build never updates itself.

```sh
cargo install --locked --git https://github.com/rajnandan1/monot --root ~/.local
```

## What leaves your machine

Claude's answer never waits for a model call from Monot. Three parts of Monot go online:

- Extraction is on by default. After a session ends, it sends the short form of the session to Anthropic through your own `claude` program: your prompts, Claude's text and one line per tool call. It also sends the stored memories that are most like the new facts, so that Monot does not store one fact twice. To turn extraction off, put `extract = false` in `~/.monot/extract.toml`.
- Picks are on by default. A pick sends the short form of the session so far, your prompt, and the name and description of each memory that it can choose from, through the same `claude` program. An LLM reads them and can add one more memory, one that the words of the prompt do not match. When your prompt has 10 words or fewer besides file paths and names a document, such as a `.md` file, the pick also sends the text of that document. To turn picks off, put `pick = false` in `~/.monot/extract.toml`.
- The update check asks github.com for the latest release when a session starts, at most once in 24 hours. It sends no prompt, memory or session text. To turn it off, put `update = false` in `~/.monot/extract.toml`. `MONOT_UPDATE=0` still works too.

Before Monot sends session text or a document, it replaces each secret it finds with `[REDACTED:<rule-id>]`. It finds secrets with the rules of gitleaks, a secret scanner, and with a rule of its own for passwords in URLs, and for passwords and tokens in `NAME=value`. A secret that no rule matches is sent as it is. Extraction and picks need no API key. If your `claude` program is logged in with a Claude plan, their calls count against the usage limits of your plan, and `monot stats` shows the tokens they used. If it is logged in with an Anthropic Console account, the calls are billed as API usage. Nothing else leaves your machine.

When one owner, such as `acme` in `github.com/acme/web`, has a public repo and a private repo, a handoff record of the private repo can reach a session of the public repo. Claude could then repeat private text in a commit, a PR or an issue of the public repo. This can happen when a prompt names a ticket or a document that a record of the private repo also names. Monot cannot see which repo is public. The [handoff record docs](https://monot.dev/docs/handoff-records.html#when-monot-injects-a-record) list when this happens.

## Turn Monot off or remove it

To disable Monot for one session, start Claude with `MONOT=0 claude`. Monot then adds no memory or handoff record to Claude's context, writes no handoff record, starts no pick and does not queue the session for extraction. The MCP tools, which let Claude read, store, delete and flag memories, show daily counts and search past sessions, still answer when Claude calls them.

To remove Monot completely, run the three commands below. The last command deletes the whole folder that `MONOT_HOME` names in your shell, else `~/.monot`. It deletes every memory, handoff record and setting that Monot wrote there, and also any other file in that folder. You cannot undo it. So look into the folder before you run the command. If you set `MONOT_HOME` only in the `env` key of `~/.claude/settings.json`, your shell does not see it, so run `export MONOT_HOME=<the same folder>` first.

```sh
claude plugin uninstall monot@monot
rm ~/.local/bin/monot
rm -rf "${MONOT_HOME:-$HOME/.monot}"      # every fact, handoff record and setting Monot wrote
```

## Docs

The [docs](https://monot.dev/docs/) explain when Monot gives a session a handoff record, how Monot chooses memories, the MCP tools that Claude can call, extraction, picks, every setting in `extract.toml`, the text that Monot can add to your Claude Code status line, and where Monot keeps its files.

## Working on Monot

```sh
cargo test                         # Runs the unit tests and the hook tests of the binary.
cargo build --release              # Builds target/release/monot, which the eval tests run.
(cd eval && python3 -m unittest)   # Runs the tests of the eval scripts.
python3 tests/repo_rules.py        # Checks the rules of the repo: names, docs, site and private text.
```

`GLOSSARY.md` defines the words that the code and the docs use, such as memory, fact, handoff record, extraction and pick.

## Sponsor

You can support the work on Monot through [GitHub Sponsors](https://github.com/sponsors/rajnandan1).

## License

Monot uses the MIT license. The text is in `LICENSE`. `third_party/gitleaks/` holds the default rules of gitleaks v8.30.1. These rules also use the MIT license, and their license text is in `third_party/gitleaks/` too.
