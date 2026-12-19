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

  /* ---------------- keyboard access to boxes that scroll ---------------- */
  const scrollers = new ResizeObserver((entries) => {
    for (const { target: el } of entries) {
      if (el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight) el.tabIndex = 0;
      else el.removeAttribute('tabindex');
    }
  });
  for (const el of document.querySelectorAll('pre, .table, .flows')) scrollers.observe(el);

  /* ---------------- generic accessible tablists ---------------- */
  for (const list of document.querySelectorAll('[role="tablist"]')) {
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

  /* ---------------- dialogs: the launch film and the enlarged screenshots ---------------- */
  const openDialog = (link) => {
    const dialog = document.getElementById(link.dataset.dialog);
    const video = dialog.querySelector('video');
    if (video) video.poster = video.dataset.poster;
    const shot = link.querySelector('img');
    if (shot) {
      const img = new Image(shot.width, shot.height);
      img.src = link.href;
      img.alt = shot.alt;
      dialog.querySelector('.dialog-scroll').replaceChildren(img);
      dialog.querySelector('h2').textContent = link.dataset.title;
    }
    dialog.showModal();
  };
  for (const link of document.querySelectorAll('[data-dialog]')) {
    link.addEventListener('click', (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault();
      openDialog(link);
    });
  }
  for (const dialog of document.querySelectorAll('dialog')) {
    dialog.addEventListener('close', () => dialog.querySelector('video')?.pause());
    dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
  }
  const film = document.getElementById('film');
  if (film && location.hash === '#film') openDialog(film);

  /* ---------------- demo: CSS shows the chosen state, this keeps the controls consistent ---------------- */
  const demo = document.querySelector('[data-demo]');
  if (demo) {
    const inspect = demo.querySelector('#demo-inspect');
    const stage = demo.querySelector('[data-stage]');
    inspect.addEventListener('change', () => {
      if (inspect.checked) {
        demo.querySelector('#day-today').checked = true;
        demo.querySelector('#monot-on').checked = true;
      }
    });
    for (const radio of demo.querySelectorAll('[name="day"], [name="monot"]')) {
      radio.addEventListener('change', () => { inspect.checked = false; });
    }
    demo.querySelector('[data-replay]').addEventListener('click', () => {
      inspect.checked = false;
      stage.classList.remove('is-replaying');
      void stage.offsetWidth;
      stage.classList.add('is-replaying');
    });
  }
})();
