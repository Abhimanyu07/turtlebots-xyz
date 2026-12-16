/* Refresh the robot cards while preserving the operator’s release selection. */
(() => {
  const content = document.querySelector('#robot-content');
  const search = document.querySelector('#search');
  let filter = 'all';
  let refreshing = false;
  let stale = false;
  let toastTimer;

  function updateView() {
    const grid = content.querySelector('.robot-grid');
    const query = search.value.trim().toLowerCase();
    let visible = 0;
    content.querySelectorAll('.robot-card').forEach(card => {
      const status = card.dataset.online === 'true' ? 'online' : 'offline';
      const matches = `${card.dataset.name} ${card.dataset.ip}`.toLowerCase().includes(query);
      card.hidden = !matches || (filter !== 'all' && (stale || status !== filter));
      if (!card.hidden) visible++;
    });
    document.querySelector('[data-count="all"]').textContent = grid.dataset.total;
    ['online', 'offline'].forEach(status => {
      document.querySelector(`[data-count="${status}"]`).textContent = stale ? '—' : grid.dataset[status];
    });
    document.querySelector('#no-matches').hidden = visible > 0 || Number(grid.dataset.total) === 0;
    content.querySelectorAll('time').forEach(element => {
      const seconds = Math.max(0, (Date.now() - Date.parse(element.dateTime)) / 1000);
      element.textContent = seconds < 10 ? 'just now' : seconds < 60 ? `${Math.floor(seconds)}s ago` :
        seconds < 3600 ? `${Math.floor(seconds / 60)}m ago` : seconds < 86400 ? `${Math.floor(seconds / 3600)}h ago` : element.title;
    });
  }

  function setFilter(value) {
    filter = value;
    document.querySelectorAll('[data-filter]').forEach(button => {
      button.classList.toggle('active', button.dataset.filter === value);
      button.setAttribute('aria-pressed', String(button.dataset.filter === value));
    });
    updateView();
  }

  async function refresh() {
    if (refreshing || content.contains(document.activeElement) && document.activeElement.matches('select')) return;
    refreshing = true;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 4000);
    try {
      const response = await fetch('/?fragment=robots', {cache: 'no-store', signal: controller.signal});
      if (!response.ok) throw new Error('Dashboard unavailable');
      const html = await response.text();
      const parsed = new DOMParser().parseFromString(html, 'text/html');
      const grid = parsed.querySelector('.robot-grid');
      if (!grid) throw new Error('Invalid dashboard response');
      const focusedRobot = document.activeElement?.dataset.robot;
      for (const select of content.querySelectorAll('select[data-edited]')) {
        const name = select.closest('.robot-card').dataset.name;
        const next = grid.querySelector(`.robot-card[data-name="${name}"] select`);
        if (next && [...next.options].some(option => option.value === select.value)) {
          next.value = select.value;
          next.dataset.edited = 'true';
        }
      }
      content.replaceChildren(grid);
      if (focusedRobot) {
        [...content.querySelectorAll('[data-copy]')].find(button => button.dataset.robot === focusedRobot)?.focus({preventScroll: true});
      }
      stale = false;
      document.body.classList.remove('connection-lost');
      document.querySelector('#feed-label').textContent = 'Live · updates every 5s';
    } catch {
      stale = true;
      document.body.classList.add('connection-lost');
      document.querySelector('#feed-label').textContent = 'Connection lost · retrying';
      content.querySelectorAll('.status-label').forEach(label => { label.textContent = 'Unknown'; });
      content.querySelectorAll('.ip-label').forEach(label => { label.textContent = 'LAST KNOWN IP'; });
    } finally {
      clearTimeout(timeout);
      refreshing = false;
      updateView();
    }
  }

  function notify(message) {
    const toast = document.querySelector('#toast');
    toast.textContent = message;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, 3000);
  }

  async function copyIP(button) {
    const value = button.dataset.copy;
    try {
      // HTTP .local pages usually lack Clipboard API; support that case too.
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(value);
      } else {
        const field = document.createElement('textarea');
        field.value = value;
        field.style.cssText = 'position:fixed;left:-9999px;top:0';
        document.body.append(field);
        field.select();
        try {
          if (!document.execCommand('copy')) throw new Error('Copy unavailable');
        } finally {
          field.remove();
          button.focus({preventScroll: true});
        }
      }
      notify(`Copied ${value}`);
    } catch {
      notify('Copy unavailable. Select and copy the IP address on the card.');
    }
  }

  document.querySelectorAll('[data-filter]').forEach(button => {
    button.addEventListener('click', () => setFilter(button.dataset.filter));
  });
  search.addEventListener('input', updateView);
  document.querySelector('#clear-filters').addEventListener('click', () => {
    search.value = '';
    setFilter('all');
    search.focus();
  });
  content.addEventListener('change', event => {
    if (event.target.matches('.fleet-controls select')) event.target.dataset.edited = 'true';
  });
  content.addEventListener('click', async event => {
    const action = event.target.closest('[data-action]')?.dataset.action;
    if (action) {
      const card = event.target.closest('.robot-card');
      const name = card.dataset.name;
      const path = '/fleet/' + encodeURIComponent(name);
      const select = card.querySelector('select');
      try {
        if (action === 'logs') {
          const response = await fetch(path + '/logs', {cache: 'no-store'});
          if (!response.ok) throw new Error('Could not load logs');
          const dialog = document.querySelector('#fleet-logs');
          dialog.querySelector('h2').textContent = name + ' · latest bringup logs';
          dialog.querySelector('pre').textContent = (await response.json()).logs || 'No logs reported yet.';
          dialog.showModal();
        } else {
          const response = await fetch(path, {method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-Fleet-Control': '1'},
            body: JSON.stringify({action, version: select.value})});
          if (!response.ok) throw new Error((await response.json()).detail || 'Request failed');
          if (action === 'assign') delete select.dataset.edited;
          notify(action === 'assign' ? 'Release assigned' : name + ' · ' + action + ' requested');
          await refresh();
        }
      } catch (error) {
        notify(error.message);
      }
      return;
    }
    const button = event.target.closest('[data-copy]');
    if (button) copyIP(button);
  });
  document.addEventListener('keydown', event => {
    if (event.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      search.focus();
    }
  });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  window.addEventListener('online', refresh);
  updateView();
  setInterval(() => { if (!document.hidden) refresh(); }, 5000);
})();
