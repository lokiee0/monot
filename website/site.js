(() => {
  // One mark for each case. The text ("35 of 42") is the only source of the numbers.
  for (const row of document.querySelectorAll('.unit')) {
    const [part, total] = row.querySelector('.num [data-eval$=":of"]').textContent.split(' of ').map(Number);
    if (!total) continue;
    const marks = row.querySelector('.marks');
    const good = marks.dataset.good === 'first' ? part : total - part;
    for (let i = 0; i < total; i++) {
      const m = document.createElement('i');
      m.className = i < good ? 'm' : 'm m-miss';
      marks.append(m);
    }
  }

  // Without JavaScript every panel shows.
  for (const list of document.querySelectorAll('[role="tablist"]')) {
    const tabs = [...list.querySelectorAll('[role="tab"]')];
    const select = (tab, focus) => {
      for (const t of tabs) {
        const on = t === tab;
        t.setAttribute('aria-selected', String(on));
        t.tabIndex = on ? 0 : -1;
        const panel = document.getElementById(t.getAttribute('aria-controls'));
        panel.hidden = !on;
        panel.removeAttribute('data-later');
      }
      if (focus) tab.focus();
    };
    tabs.forEach((tab, i) => {
      tab.addEventListener('click', () => select(tab));
      tab.addEventListener('keydown', (e) => {
        const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
        const next = e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : step && (i + step + tabs.length) % tabs.length;
        if (next === undefined) return;
        e.preventDefault();
        select(tabs[next], true);
      });
    });
    select(tabs[0]);
  }

  const target = location.hash && document.getElementById(location.hash.slice(1));
  const hidden = [];
  for (let p = target && target.closest('[role="tabpanel"][hidden]'); p; p = p.parentElement && p.parentElement.closest('[role="tabpanel"][hidden]')) hidden.unshift(p);
  for (const panel of hidden) document.querySelector(`[aria-controls="${panel.id}"]`).click();
  if (hidden.length) target.scrollIntoView();

  const live = document.getElementById('live');
  for (const button of document.querySelectorAll('.copy')) {
    const label = button.querySelector('span');
    let timer;
    button.addEventListener('click', async () => {
      const code = button.closest('[data-copy-root]').querySelector('code');
      let ok = true;
      try { await navigator.clipboard.writeText(code.textContent); } catch {
        ok = false;
        getSelection().selectAllChildren(code);
      }
      label.textContent = ok ? 'Copied' : 'Selected';
      live.textContent = ok ? 'Copied to clipboard' : 'Copy failed. The text is selected, so you can copy it yourself.';
      clearTimeout(timer);
      timer = setTimeout(() => { label.textContent = 'Copy'; live.textContent = ''; }, 2000);
    });
  }

  const film = document.getElementById('film');
  if (film) {
    const dialog = document.getElementById('film-dialog');
    const video = dialog.querySelector('video');
    const openFilm = () => { video.poster = video.dataset.poster; dialog.showModal(); };
    film.addEventListener('click', (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      e.preventDefault();
      openFilm();
    });
    dialog.addEventListener('close', () => video.pause());
    dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
    if (location.hash === '#film') openFilm();
  }

  // Boxes that scroll take the keyboard focus, so the arrow keys can scroll them.
  const boxes = new ResizeObserver((entries) => {
    for (const { target: box } of entries) {
      if (box.scrollWidth > box.clientWidth) box.tabIndex = 0;
      else box.removeAttribute('tabindex');
    }
  });
  for (const box of document.querySelectorAll('.code pre, .table')) boxes.observe(box);

  const menu = document.querySelector('.nav-menu');
  menu.addEventListener('click', (e) => { if (e.target.closest('a')) menu.open = false; });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && menu.open) { menu.open = false; menu.querySelector('summary').focus(); }
  });
})();
