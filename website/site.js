(() => {
  const live = document.getElementById('live');
  const announce = (msg) => {
    if (!live) return;
    live.textContent = '';
    requestAnimationFrame(() => { live.textContent = msg; });
  };

  /* ---------------- copy buttons ---------------- */
  for (const button of document.querySelectorAll('.copy')) {
    let timer;
    button.addEventListener('click', async () => {
      const code = button.closest('[data-copy-root]')?.querySelector('code');
      if (!code) return;
      const text = code.textContent;
      let copied = true;
      try {
        await navigator.clipboard.writeText(text);
      } catch {
        try {
          const ta = document.createElement('textarea');
          ta.value = text;
          ta.setAttribute('readonly', '');
          ta.style.position = 'fixed';
          ta.style.opacity = '0';
          document.body.append(ta);
          ta.select();
          copied = document.execCommand('copy');
          ta.remove();
        } catch {
          copied = false;
        }
      }
      const label = button.querySelector('.copy-b');
      if (label) label.textContent = copied ? 'copied' : 'copy manually';
      button.toggleAttribute('data-failed', !copied);
      button.dataset.copied = '';
      announce(copied ? 'Copied to clipboard' : 'Copy failed; select the text and copy it manually');
      clearTimeout(timer);
      timer = setTimeout(() => {
        delete button.dataset.copied;
      }, copied ? 1600 : 3500);
    });
  }

  /* ---------------- generic accessible tablists ---------------- */
  for (const list of document.querySelectorAll('[role="tablist"]:not([data-demo-scenarios])')) {
    const tabs = [...list.querySelectorAll('[role="tab"]')];
    const select = (tab, focus) => {
      for (const t of tabs) {
        const on = t === tab;
        t.setAttribute('aria-selected', String(on));
        t.tabIndex = on ? 0 : -1;
        const panel = document.getElementById(t.getAttribute('aria-controls'));
        if (panel) {
          panel.hidden = !on;
          panel.removeAttribute('data-tab-hidden');
        }
      }
      if (focus) tab.focus();
    };
    tabs.forEach((tab, i) => {
      tab.addEventListener('click', () => select(tab, false));
      tab.addEventListener('keydown', (e) => {
        const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
        if (e.key === 'Home' || e.key === 'End' || step) {
          e.preventDefault();
          const next = e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : (i + step + tabs.length) % tabs.length;
          select(tabs[next], true);
        }
      });
    });
    const initial = tabs.find((t) => t.getAttribute('aria-selected') === 'true') || tabs[0];
    if (initial) select(initial, false);
  }

  /* ---------------- mobile nav drawer close ---------------- */
  for (const details of document.querySelectorAll('.nav-mobile')) {
    for (const link of details.querySelectorAll('a')) {
      link.addEventListener('click', () => { details.open = false; });
    }
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && details.open) {
        details.open = false;
        details.querySelector('summary')?.focus();
      }
    });
    document.addEventListener('click', (e) => {
      if (details.open && !details.contains(e.target)) details.open = false;
    });
  }

  /* ---------------- interactive product demonstration ---------------- */
  const demoRoot = document.querySelector('[data-demo]');
  if (demoRoot) {
    const SCENARIOS = {
      unfinished: {
        title: '[ fig. 1 · fix/ABC-12-empty-rows · illustrative example ]',
        branch: 'fix/ABC-12-empty-rows',
        yesterday: {
          userPrompt: 'Fix ABC-12 so CSV exports stop failing on empty rows, then open the PR and wait for CI.',
          claudeReply: 'Fixed empty-row handling in src/export.rs and added tests/export.rs. Opened PR #48. Linux and macOS pass, but the Windows job times out in `cargo test export`. Next: find out why Windows is slow.',
          hookNote: 'Stop hook updated ~/.monot/repos/github.com/acme/exporter/handoffs/fix--ABC-12-empty-rows.md (no LLM call). SessionEnd queued background extraction.',
          closeNote: 'Session closed. Tomorrow starts with a fresh context window.'
        },
        today: {
          prompt: 'pick up ABC-12, the Windows job still times out',
          hookSep: 'monot hook · UserPromptSubmit · local search (no LLM wait)',
          handoff: {
            badge: 'BRANCH HANDOFF · route: alias ABC-12',
            rows: [
              ['Goal', 'Fix ABC-12 so exports stop failing on empty rows'],
              ['Identifiers', 'tickets: ABC-12 · prs: #48 · paths: src/export.rs, tests/export.rs'],
              ['Command', 'cargo test export'],
              ['Last answer', 'Opened #48. CI passes except the Windows job, which times out in `cargo test export`. Next: find out why Windows is slow.']
            ]
          },
          memory: {
            badge: 'RECALLED MEMORY · gotcha · score >= 1.50',
            address: 'github.com/acme/exporter/windows-runner-timeout',
            text: 'The Windows CI runner kills any single test that runs longer than 60 s.'
          },
          claudeOn: 'PR #48 is ready except for the Windows CI timeout in `cargo test export`. The Windows runner kills any test over 60 s, so I will inspect `tests/export.rs` and check why the export test runs slow on Windows.',
          claudeOff: 'Which ticket is ABC-12, and which PR or test command is timing out? Let me search git log and the test suite first to see where things stand.',
          offHint: 'Without Monot, a fresh session does not know PR #48, src/export.rs, cargo test export, or the 60 s Windows runner limit until you type them again.',
          raw: `Handoff record for branch fix/ABC-12-empty-rows, last written 2026-09-30T17:42:08Z by an earlier session on this task (github.com/acme/exporter/handoffs/fix--ABC-12-empty-rows). It reflects what was true then; check the working tree before acting on it.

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
Opened #48. CI passes except the Windows job, which times out in \`cargo test export\`. Next: find out why Windows is slow.

Recalled memories from earlier sessions (Monot). They reflect what was true when written. Full text: mcp__plugin_monot_monot__recall with \`query\` set to the address.
- gotcha 2026-09-28 github.com/acme/exporter/windows-runner-timeout: The Windows CI runner kills any single test that runs longer than 60 s.`
        }
      },
      branches: {
        title: '[ fig. 1 · feat/PAY-44-retries · illustrative example ]',
        branch: 'feat/PAY-44-retries',
        yesterday: {
          userPrompt: 'Implement exponential backoff for PAY-44 in src/payments/retry.rs, then pause — I need to jump to fix/PAY-51-webhook for a signature bug.',
          claudeReply: 'Added retry schedule in src/payments/retry.rs and opened draft PR #91. Remaining: add the jitter upper-bound test in tests/retry.rs. You switched to fix/PAY-51-webhook in the next session; each branch kept its own handoff file.',
          hookNote: 'Two isolated records on disk: handoffs/feat--PAY-44-retries.md and handoffs/fix--PAY-51-webhook.md.',
          closeNote: 'Webhook fix shipped. Today you check out feat/PAY-44-retries in a fresh session.'
        },
        today: {
          prompt: 'continue PAY-44, finish the backoff test in src/payments/retry.rs',
          hookSep: 'monot hook · UserPromptSubmit · branch handoff restored',
          handoff: {
            badge: 'BRANCH HANDOFF · route: alias PAY-44',
            rows: [
              ['Goal', 'Add exponential backoff for payment retries (PAY-44)'],
              ['Identifiers', 'tickets: PAY-44 · prs: #91 · paths: src/payments/retry.rs, tests/retry.rs'],
              ['Command', 'cargo test payments::retry'],
              ['Last answer', 'Added retry schedule in src/payments/retry.rs and opened draft PR #91. Remaining: add the jitter upper-bound test in tests/retry.rs.']
            ]
          },
          memory: {
            badge: 'RECALLED MEMORY · decision · identifier match',
            address: 'github.com/acme/billing/retry-jitter-cap',
            text: 'Payment retries use full jitter capped at 30 s so webhook bursts do not herd the processor.'
          },
          claudeOn: 'Picking up PAY-44 on PR #91 — the retry schedule is in `src/payments/retry.rs`, and we still need the jitter upper-bound test in `tests/retry.rs` asserting the 30 s cap. I will write that test and run `cargo test payments::retry`.',
          claudeOff: 'I see `src/payments/retry.rs`, though I do not know which PR or remaining test cases PAY-44 covers or whether there is a cap on backoff jitter. Should I read the diff from main first?',
          offHint: 'Switching back from fix/PAY-51-webhook without branch handoffs means reconstructing PR #91, the pending test, and the 30 s jitter rule manually.',
          raw: `Handoff record for branch feat/PAY-44-retries, last written 2026-10-04T15:18:22Z by an earlier session on this task (github.com/acme/billing/handoffs/feat--PAY-44-retries). It reflects what was true then; check the working tree before acting on it.

## Goal
Add exponential backoff for payment retries (PAY-44)
## Identifiers
tickets: PAY-44
prs: #91
paths: src/payments/retry.rs, tests/retry.rs
commands:
- cargo test payments::retry
## Last ask
pause before the jitter test so I can fix PAY-51 on another branch
## Last answer
Added retry schedule in src/payments/retry.rs and opened draft PR #91. Remaining: add the jitter upper-bound test in tests/retry.rs.

Recalled memories from earlier sessions (Monot). They reflect what was true when written. Full text: mcp__plugin_monot_monot__recall with \`query\` set to the address.
- decision 2026-09-19 github.com/acme/billing/retry-jitter-cap: Payment retries use full jitter capped at 30 s so webhook bursts do not herd the processor.`
        }
      },
      decision: {
        title: '[ fig. 1 · feat/invoice-export · illustrative example ]',
        branch: 'feat/invoice-export',
        yesterday: {
          userPrompt: 'Skip Redis locks for deduplicating jobs — requests can hit either region. Let us rely on a database uniqueness constraint instead.',
          claudeReply: 'Removed the Redis lock draft and added a unique index on `(tenant_id, idempotency_key)` in migrations/018_jobs.sql. When that session ended, extraction saved the decision and rationale as a repo memory.',
          hookNote: 'SessionEnd extracted github.com/acme/exporter/no-redis-locks (type: decision, scope: repo).',
          closeNote: 'Weeks later, a fresh session on a new branch faces the same concurrency problem.'
        },
        today: {
          prompt: 'How should we prevent duplicate invoice exports across concurrent workers?',
          hookSep: 'monot hook · UserPromptSubmit · repo memory recalled',
          handoff: null,
          memory: {
            badge: 'RECALLED MEMORY · decision · score >= 1.50',
            address: 'github.com/acme/exporter/no-redis-locks',
            text: 'Rejected Redis locks because requests can reach different regions. Use a database-backed uniqueness constraint instead.'
          },
          claudeOn: 'Since this repo avoids Redis locks for multi-region traffic, let us add a unique constraint on `(tenant_id, invoice_id, export_window)` in Postgres and handle conflict retries in the worker — matching the pattern from `migrations/018_jobs.sql`.',
          claudeOff: 'The quickest option is a short-TTL Redis lock keyed by `invoice_id` around the export worker so two workers do not run the same invoice concurrently. Want me to wire that up?',
          offHint: 'Without the extracted decision, a fresh session suggests Redis locks again and you have to re-explain the multi-region constraint.',
          raw: `Recalled memories from earlier sessions (Monot). They reflect what was true when written. Full text: mcp__plugin_monot_monot__recall with \`query\` set to the address.
- decision 2026-09-14 github.com/acme/exporter/no-redis-locks: Rejected Redis locks because requests can reach different regions. Use a database-backed uniqueness constraint instead.`
        }
      }
    };

    const state = {
      scenario: 'unfinished',
      day: 'today',
      monotOn: true,
      inspect: false,
      playing: false,
      paused: false,
      step: 99,
      timer: null
    };

    const elTitle = demoRoot.querySelector('[data-demo-title]');
    const elBranch = demoRoot.querySelector('[data-demo-branch]');
    const elStage = demoRoot.querySelector('[data-demo-stage]');
    const btnYesterday = demoRoot.querySelector('[data-demo-day="yesterday"]');
    const btnToday = demoRoot.querySelector('[data-demo-day="today"]');
    const btnMonot = demoRoot.querySelector('[data-demo-monot]');
    const btnInspect = demoRoot.querySelector('[data-demo-inspect]');
    const btnReplay = demoRoot.querySelector('[data-demo-replay]');
    const scenTabs = [...demoRoot.querySelectorAll('[data-demo-scenario]')];
    const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

    const h = (tag, attrs = {}, ...children) => {
      const node = document.createElement(tag);
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === 'class') node.className = v;
        else node.setAttribute(k, String(v));
      }
      for (const c of children) {
        if (c == null || c === false) continue;
        node.append(typeof c === 'string' ? document.createTextNode(c) : c);
      }
      return node;
    };

    const clearPlayback = () => {
      clearTimeout(state.timer);
      state.timer = null;
      state.playing = false;
      state.paused = false;
      state.step = 99;
      if (btnReplay) {
        btnReplay.textContent = 'replay';
        btnReplay.setAttribute('aria-pressed', 'false');
      }
    };

    const applyBeatVisibility = () => {
      const beats = [...elStage.querySelectorAll('.demo-beat')];
      beats.forEach((b, i) => {
        b.dataset.state = i <= state.step ? 'shown' : 'hidden';
      });
    };

    const render = () => {
      const sc = SCENARIOS[state.scenario];
      if (elTitle) elTitle.textContent = sc.title;
      if (elBranch) elBranch.textContent = sc.branch;

      scenTabs.forEach((t) => {
        const on = t.dataset.demoScenario === state.scenario;
        t.setAttribute('aria-selected', String(on));
        t.tabIndex = on ? 0 : -1;
      });
      if (btnYesterday) btnYesterday.setAttribute('aria-pressed', String(state.day === 'yesterday'));
      if (btnToday) btnToday.setAttribute('aria-pressed', String(state.day === 'today'));
      if (btnMonot) {
        btnMonot.setAttribute('aria-pressed', String(state.monotOn));
        const lbl = btnMonot.querySelector('[data-monot-label]');
        if (lbl) lbl.textContent = state.monotOn ? 'monot: on' : 'monot: off';
      }
      if (btnInspect) {
        btnInspect.setAttribute('aria-pressed', String(state.inspect));
        btnInspect.disabled = state.day === 'yesterday' || !state.monotOn;
      }

      elStage.replaceChildren();

      if (state.day === 'yesterday') {
        const y = sc.yesterday;
        elStage.append(
          h('div', { class: 'demo-beat demo-msg demo-msg-user' },
            h('div', { class: 'demo-msg-head' },
              h('span', { class: 'tag tag-accent' }, 'you'),
              h('span', { class: 'tag tag-dim' }, 'session 1 · yesterday')
            ),
            h('p', { class: 'demo-msg-text' }, y.userPrompt)
          ),
          h('div', { class: 'demo-beat demo-msg demo-msg-claude' },
            h('div', { class: 'demo-msg-head' },
              h('span', { class: 'tag tag-dim' }, 'claude')
            ),
            h('p', { class: 'demo-msg-text' }, y.claudeReply)
          ),
          h('div', { class: 'demo-beat demo-card' },
            h('div', { class: 'demo-msg-head' },
              h('span', { class: 'tag tag-accent' }, 'monot · background capture')
            ),
            h('p', { class: 'demo-msg-text' }, y.hookNote)
          ),
          h('div', { class: 'demo-beat demo-sep' }, y.closeNote)
        );
      } else {
        const td = sc.today;
        elStage.append(
          h('div', { class: 'demo-beat demo-msg demo-msg-user' },
            h('div', { class: 'demo-msg-head' },
              h('span', { class: 'tag tag-accent' }, 'you'),
              h('span', { class: 'tag tag-dim' }, 'session 2 · fresh context window')
            ),
            h('p', { class: 'demo-msg-text' }, td.prompt)
          )
        );

        if (state.monotOn) {
          elStage.append(h('div', { class: 'demo-beat demo-sep' }, td.hookSep));

          const injectedWrap = h('div', { class: 'demo-beat demo-injected' });
          if (td.handoff) {
            const dl = h('dl', { class: 'demo-kv' });
            for (const [k, v] of td.handoff.rows) {
              dl.append(
                h('div', { class: 'demo-kv-row' },
                  h('dt', {}, k),
                  h('dd', {}, v)
                )
              );
            }
            injectedWrap.append(
              h('div', { class: 'demo-card' },
                h('div', { class: 'demo-msg-head' },
                  h('span', { class: 'tag tag-accent' }, td.handoff.badge)
                ),
                dl
              )
            );
          }
          if (td.memory) {
            injectedWrap.append(
              h('div', { class: 'demo-card demo-card-muted' },
                h('div', { class: 'demo-msg-head' },
                  h('span', { class: 'tag tag-ok' }, td.memory.badge)
                ),
                h('p', { class: 'demo-recall-line' },
                  h('span', { class: 'demo-recall-addr' }, td.memory.address + ': '),
                  td.memory.text
                )
              )
            );
          }
          if (state.inspect) {
            injectedWrap.append(
              h('div', {},
                h('p', { class: 'demo-raw-label' }, '# exact hookSpecificOutput.additionalContext sent to claude'),
                h('pre', { class: 'demo-raw' }, td.raw)
              )
            );
          }
          elStage.append(injectedWrap);

          elStage.append(
            h('div', { class: 'demo-beat demo-msg demo-msg-claude' },
              h('div', { class: 'demo-msg-head' },
                h('span', { class: 'tag tag-ok' }, 'claude · with monot')
              ),
              h('p', { class: 'demo-msg-text' }, td.claudeOn)
            )
          );
        } else {
          elStage.append(
            h('div', { class: 'demo-beat demo-sep' }, 'monot off · no branch handoff or recalled memories'),
            h('div', { class: 'demo-beat demo-msg demo-msg-claude' },
              h('div', { class: 'demo-msg-head' },
                h('span', { class: 'tag tag-dim' }, 'claude · without monot')
              ),
              h('p', { class: 'demo-msg-text' }, td.claudeOff)
            ),
            h('div', { class: 'demo-beat demo-off-note' }, td.offHint)
          );
        }
      }

      applyBeatVisibility();
    };

    const advancePlayback = () => {
      const total = elStage.querySelectorAll('.demo-beat').length;
      if (state.step >= total - 1) {
        clearPlayback();
        applyBeatVisibility();
        announce('Demonstration replay finished');
        return;
      }
      state.timer = setTimeout(() => {
        state.step += 1;
        applyBeatVisibility();
        advancePlayback();
      }, 650);
    };

    const toggleReplay = () => {
      if (reducedMotion()) {
        clearPlayback();
        render();
        announce('Showing full demonstration state (reduced motion active)');
        return;
      }
      if (state.playing && !state.paused) {
        clearTimeout(state.timer);
        state.paused = true;
        btnReplay.textContent = 'resume';
        btnReplay.setAttribute('aria-pressed', 'false');
        announce('Demonstration paused');
        return;
      }
      if (state.playing && state.paused) {
        state.paused = false;
        btnReplay.textContent = 'pause';
        btnReplay.setAttribute('aria-pressed', 'true');
        advancePlayback();
        announce('Demonstration resumed');
        return;
      }
      state.playing = true;
      state.paused = false;
      state.step = 0;
      btnReplay.textContent = 'pause';
      btnReplay.setAttribute('aria-pressed', 'true');
      applyBeatVisibility();
      advancePlayback();
      announce('Replaying demonstration');
    };

    scenTabs.forEach((tab, i) => {
      tab.addEventListener('click', () => {
        clearPlayback();
        state.scenario = tab.dataset.demoScenario;
        state.day = 'today';
        render();
      });
      tab.addEventListener('keydown', (e) => {
        const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
        if (e.key === 'Home' || e.key === 'End' || step) {
          e.preventDefault();
          const next = e.key === 'Home' ? 0 : e.key === 'End' ? scenTabs.length - 1 : (i + step + scenTabs.length) % scenTabs.length;
          scenTabs[next].click();
          scenTabs[next].focus();
        }
      });
    });

    btnYesterday?.addEventListener('click', () => {
      clearPlayback();
      state.day = 'yesterday';
      render();
    });
    btnToday?.addEventListener('click', () => {
      clearPlayback();
      state.day = 'today';
      render();
    });
    btnMonot?.addEventListener('click', () => {
      clearPlayback();
      state.monotOn = !state.monotOn;
      if (state.day === 'yesterday') state.day = 'today';
      render();
      announce(state.monotOn ? 'Monot enabled in demonstration' : 'Monot disabled in demonstration');
    });
    btnInspect?.addEventListener('click', () => {
      state.inspect = !state.inspect;
      render();
    });
    btnReplay?.addEventListener('click', toggleReplay);

    render();
  }

  /* ---------------- GitHub stars (cached 1h, zero CLS) ---------------- */
  const starSlots = document.querySelectorAll('[data-stars]');
  if (!starSlots.length) return;
  const showStars = (n) => {
    const text = n >= 1000 ? (n / 1000).toFixed(1).replace(/\.0$/, '') + 'k' : String(n);
    for (const slot of starSlots) {
      slot.textContent = '★ ' + text;
      const sr = document.createElement('span');
      sr.className = 'sr-only';
      sr.textContent = ' stars';
      slot.append(sr);
    }
  };
  const KEY = 'monot-stars';
  try {
    const cached = JSON.parse(localStorage.getItem(KEY));
    if (cached && typeof cached.n === 'number' && Date.now() - cached.at < 3600000) return showStars(cached.n);
    if (cached && cached.n === null && Date.now() - cached.at < 900000) return;
  } catch {}
  fetch('https://api.github.com/repos/rajnandan1/monot')
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then((repo) => {
      const n = repo.stargazers_count;
      if (typeof n !== 'number') return;
      try { localStorage.setItem(KEY, JSON.stringify({ n, at: Date.now() })); } catch {}
      showStars(n);
    })
    .catch(() => {
      try { localStorage.setItem(KEY, JSON.stringify({ n: null, at: Date.now() })); } catch {}
    });
})();
