(() => {
  const panel = document.querySelector('#drive-panel');
  const status = document.querySelector('#drive-status');
  const keys = {w: 'forward', a: 'left', s: 'reverse', d: 'right', ' ': 'stop'};
  let current = null;

  function show(direction, message) {
    status.textContent = message;
    for (const button of panel.querySelectorAll('[data-direction]')) {
      button.classList.toggle('held', button.dataset.direction === direction);
    }
  }

  function send(session, direction) {
    const sequence = ++session.sequence;
    return fetch(session.path + '/input', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Fleet-Control': '1'},
      keepalive: direction === 'close',
      body: JSON.stringify({session: session.token, sequence, direction})
    }).then(response => {
      if (!response.ok) throw new Error('Control interrupted. Close and reopen to drive.');
    });
  }

  function finish(session, message) {
    if (current !== session) return;
    current = null;
    clearInterval(session.timer);
    if (session.token) send(session, 'close').catch(() => {});
    show('', message);
  }

  function update(session) {
    const direction = session.direction;
    session.pending++;
    send(session, direction).catch(error => finish(session, error.message))
      .finally(() => session.pending--);
  }

  function input(direction, source) {
    if (!current?.token) return;
    current.direction = direction;
    current.source = source;
    show(direction, direction === 'stop' ? 'Stopped' : 'Sending ' + direction);
    update(current);
  }

  document.addEventListener('click', async event => {
    const button = event.target.closest('[data-drive-robot]');
    if (!button || panel.open) return;
    const name = button.dataset.driveRobot;
    const session = {path: '/fleet/' + encodeURIComponent(name) + '/drive',
      sequence: 0, direction: 'stop', pending: 0};
    current = session;
    panel.querySelector('h2').textContent = 'Control ' + name;
    show('', 'Connecting…');
    panel.showModal();
    try {
      const response = await fetch(session.path + '/open', {
        method: 'POST', headers: {'X-Fleet-Control': '1'}
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Control unavailable');
      session.token = result.session;
      if (current !== session) {
        send(session, 'close').catch(() => {});
        return;
      }
      show('', 'Ready');
      session.timer = setInterval(() => {
        if (!session.pending) update(session);
      }, 120);
    } catch (error) {
      finish(session, error.message);
    }
  });

  panel.addEventListener('keydown', event => {
    const key = event.key.toLowerCase();
    if (event.ctrlKey || event.altKey || event.metaKey || !Object.hasOwn(keys, key)) return;
    event.preventDefault();
    if (!event.repeat) input(keys[key], key);
  });
  panel.addEventListener('keyup', event => {
    if (current?.source === event.key.toLowerCase()) input('stop', null);
  });
  panel.addEventListener('pointerdown', event => {
    const button = event.target.closest('[data-direction]');
    if (!button || event.button !== 0 || !event.isPrimary) return;
    button.setPointerCapture(event.pointerId);
    input(button.dataset.direction, event.pointerId);
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    panel.addEventListener(type, event => {
      if (current?.source === event.pointerId) input('stop', null);
    });
  }
  panel.querySelector('[data-direction="stop"]').addEventListener('click', () => input('stop', null));
  panel.addEventListener('close', () => { if (current) finish(current, 'Closed'); });
  function closePanel() {
    if (current) finish(current, 'Closed');
    if (panel.open) panel.close();
  }
  window.addEventListener('blur', closePanel);
  window.addEventListener('pagehide', closePanel);
  document.addEventListener('visibilitychange', () => { if (document.hidden) closePanel(); });
})();
