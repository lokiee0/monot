# Security

Monot is a memory plugin for Claude Code and Codex. It saves memories (facts from your past sessions) and handoff records (a note per branch of where the work stopped), and adds the ones that match your prompt to the context of a new session. Two of its features call a model through your own `claude` or `codex` program. Extraction saves facts after a session ends, and a pick lets a model choose one more memory for a prompt. [README.md](README.md) has the rest, and [GLOSSARY.md](GLOSSARY.md) defines every term.

## Report a vulnerability

Do not open a public issue for a security problem. Report it privately on GitHub instead: https://github.com/rajnandan1/monot/security/advisories/new

Include:

- the output of `monot version`, and your coding agent (Claude Code or Codex) with its version
- the steps that show the problem
- what an attacker gets: which text leaves your machine, which file changes, or which command runs

Use made-up text in the report, and leave out real secrets, memories and session text.

## Supported versions

Only the latest [release](https://github.com/rajnandan1/monot/releases) gets security fixes. A release binary checks for a new release when a session starts, at most once every 24 hours, and installs it, unless you turned the update check off with `update = false` or `MONOT_UPDATE=0`. If an update fails, the old binary stays in place. To update a release binary by hand, run:

```sh
curl -fsSL https://raw.githubusercontent.com/rajnandan1/monot/main/install.sh | sh
```

A build from source never updates itself, so run its install command again:

```sh
cargo install --locked --git https://github.com/rajnandan1/monot --root ~/.local
```

## In scope

Report it when Monot does one of these:

- It sends a secret that the secret scan (the gitleaks rules plus Monot's own rule) finds, instead of replacing it with `[REDACTED:<rule-id>]`.
- It makes a network request other than extraction, picks, the update check and the GitHub check, or makes one of the first three after you turned it off with `extract = false`, `pick = false` or `update = false` in `extract.toml`. That file is in `~/.monot/`, or in the folder that `MONOT_HOME` names when it is set.
- The GitHub check looks up an issue or a pull request of a repo that the `github` line of `extract.toml` does not list, or puts anything besides the host, the owner, the repo and the number into the arguments or the input of `gh`. `gh` itself runs with your environment variables, as every program that you start, because it needs your login, proxy and certificate settings. When an issue has moved to another repo, `gh` follows GitHub's own redirect, even to a repo that the line does not list; Monot then shows no status.
- Extraction or a pick sends text of a Claude Code session to OpenAI, or text of a Codex session to Anthropic.
- It adds a memory of one repo to a session of another repo, or a handoff record to a session of a repo with another owner. Global habits, the memories that apply in every repo, reach every session by design.
- The update check or `install.sh` (the install script at the root of this repo) installs a binary that does not match the `.sha256` file of the same Monot release.
- Text in a session, a memory or a handoff record makes the `monot` binary itself run a command that an attacker chooses.

## Known limits

You do not need to report these. README.md explains the first three under [What leaves your machine](README.md#what-leaves-your-machine).

- The secret scan misses a secret that no rule matches, and Monot sends it unchanged.
- A handoff record of a private repo can reach a session of a public repo with the same owner, because Monot cannot see which repo is public. The assistant could then repeat private text in a public commit or PR.
- With Monot installed in both coding agents, the `history` tool, which the assistant calls to search past sessions, can return text of a Claude Code session to a Codex session, where it reaches OpenAI, and the reverse. The secret scan runs on that text first. To keep the two apart, install Monot in only one of them.
- An attacker who already runs code as your user can read and change everything under `~/.monot/`.
