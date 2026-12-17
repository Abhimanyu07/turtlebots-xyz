// Exercise the keyboard event handlers with a simulated panel and HTTP transport.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');

test('holding, releasing, stopping and losing focus', async () => {
  const panel = new EventTarget();
  const document = new EventTarget();
  const window = new EventTarget();
  const stop = new EventTarget();
  const status = {};
  const inputs = [];
  let heartbeat;
  function fire(target, type, fields = {}) {
    target.dispatchEvent(Object.assign(new Event(type), fields));
  }
  panel.querySelector = query => query === 'h2' ? {} : stop;
  panel.querySelectorAll = () => [];
  panel.showModal = () => { panel.open = true; };
  panel.close = () => { panel.open = false; fire(panel, 'close'); };
  document.querySelector = query => query === '#drive-panel' ? panel : status;
  document.closest = () => ({dataset: {driveRobot: 'timmy'}});
  const fetch = async (url, options) => {
    if (options.body) inputs.push(JSON.parse(options.body));
    return {ok: true, json: async () => ({session: 'session'})};
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/drive.js'), 'utf8'), {
    window, document, fetch, setInterval: fn => { heartbeat = fn; }, clearInterval: () => {}
  });
  const flush = () => new Promise(resolve => setImmediate(resolve));
  fire(document, 'click');
  await flush();
  assert.equal(status.textContent, 'Ready');
  fire(panel, 'keydown', {key: 'w'});
  await flush();
  heartbeat();
  await flush();
  assert.deepEqual(inputs.slice(-2).map(i => i.direction), ['forward', 'forward']);
  fire(panel, 'keyup', {key: 'w'});
  assert.equal(inputs.at(-1).direction, 'stop');
  for (const [key, direction] of [['a', 'left'], ['s', 'reverse'], ['d', 'right']]) {
    fire(panel, 'keydown', {key});
    assert.equal(inputs.at(-1).direction, direction);
  }
  fire(panel, 'keydown', {key: ' '});
  fire(panel, 'keydown', {key: 'd', repeat: true});
  assert.equal(inputs.at(-1).direction, 'stop');
  fire(window, 'blur');
  assert.equal(inputs.at(-1).direction, 'close');
  assert.equal(panel.open, false);
});
