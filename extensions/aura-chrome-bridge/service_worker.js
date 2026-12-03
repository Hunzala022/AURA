// AURA Chrome Bridge — service worker.
// Strictly no reasoning inside the extension. It only (a) answers explicit
// commands from the AURA native messaging host and (b) reports a subtle badge
// while AURA is actively interacting. Page content is treated as untrusted
// data; no cookie/password APIs exist anywhere in this extension.

'use strict';

let port = null;
let reconnectTimer = null;

// ---------------------------------------------------------------- bootstrap
function connect() {
  if (port) {
    return;
  }
  try {
    port = chrome.runtime.connectNative('com.aura.chrome_bridge');
    port.onMessage.addListener(handleHostMessage);
    port.onDisconnect.addListener(() => {
      port = null;
      scheduleReconnect();
    });
  } catch (err) {
    port = null;
    scheduleReconnect();
  }
}

function scheduleReconnect() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
  }
  reconnectTimer = setTimeout(connect, 2000);
}

chrome.runtime.onInstalled.addListener(() => {
  connect();
});

// Top-level: reconnect if the service worker was restarted by the browser.
if (!port) {
  connect();
}

// ---------------------------------------------------------------- host bridge
function reply(seq, obj) {
  if (!port || seq === undefined || seq === null) {
    return;
  }
  try {
    port.postMessage(Object.assign({ seq }, obj));
  } catch (err) {
    // SW may be dying; nothing else we can do.
  }
}

function handleHostMessage(msg) {
  if (!msg || typeof msg.action !== 'string') {
    return;
  }
  const seq = msg.seq;
  execute(msg.action, msg.params || {})
    .then((data) => reply(seq, { ok: true, data }))
    .catch((err) => reply(seq, { ok: false, error: String((err && err.message) || err) }));
}

async function execute(action, params) {
  switch (action) {
    case 'ping':
      return {
        extensionId: chrome.runtime.id,
        name: 'AURA Chrome Bridge',
        version: chrome.runtime.getManifest().version,
      };
    case 'getTabs':
      return getTabs();
    case 'getActiveTab':
      return getActiveTab();
    case 'activateTab':
      return activateTab(params);
    case 'navigate':
      return navigate(params);
    case 'queryInteractiveElements':
      return queryInteractiveElements(params);
    case 'clickElement':
      return clickElement(params);
    case 'fillText':
      return fillText(params);
    case 'scroll':
      return scrollPage(params);
    case 'getLoginWallHint':
      return getLoginWallHint(params);
    case 'setActive':
      setActiveBadge(!!params.active);
      return { ok: true };
    default:
      throw new Error('Unknown action: ' + action);
  }
}

function setActiveBadge(on) {
  try {
    chrome.action.setBadgeText({ text: on ? 'AURA' : '' });
    chrome.action.setBadgeBackgroundColor({ color: '#b3371b' });
  } catch (err) {
    // badge setting is best-effort
  }
}

// ---------------------------------------------------------------- tabs
async function getTabs() {
  const tabs = await chrome.tabs.query({});
  const list = [];
  for (const t of tabs) {
    if (!t.url || !/^(https?|file):/.test(t.url)) {
      continue;
    }
    list.push({
      id: t.id,
      windowId: t.windowId,
      active: t.active,
      pinned: t.pinned,
      url: t.url,
      title: t.title || '',
    });
  }
  return { count: list.length, tabs: list };
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab) {
    return null;
  }
  return {
    id: tab.id,
    windowId: tab.windowId,
    url: tab.url,
    title: tab.title || '',
  };
}

async function activateTab(params) {
  const tabId = parseInt(params.tabId, 10);
  if (!Number.isInteger(tabId)) {
    throw new Error('activateTab requires an integer tabId');
  }
  const tab = await chrome.tabs.get(tabId);
  await chrome.tabs.update(tabId, { active: true });
  if (tab.windowId !== undefined) {
    try {
      await chrome.windows.update(tab.windowId, { focused: true });
    } catch (err) {
      // window focus may be denied; tab activation still succeeded
    }
  }
  return { tabId, focused: true };
}

async function navigate(params) {
  const tabId = parseInt(params.tabId, 10);
  const url = String(params.url || '');
  if (!Number.isInteger(tabId) || !url) {
    throw new Error('navigate requires tabId and url');
  }
  if (!/^(https?):\/\//.test(url)) {
    throw new Error('navigate only accepts http(s) URLs');
  }
  await chrome.tabs.update(tabId, { url });
  return { tabId, url };
}

// ---------------------------------------------------------------- page actions
function withScript(tabId, fn, args) {
  if (!Number.isInteger(parseInt(tabId, 10))) {
    return Promise.reject(new Error('a numeric tabId is required'));
  }
  return chrome.scripting.executeScript({
    target: { tabId: parseInt(tabId, 10) },
    func: fn,
    args: args || [],
  }).then((results) => (results && results[0] && results[0].result) || null);
}

async function queryInteractiveElements(params) {
  return withScript(params.tabId, extractInteractiveElements, []);
}

// Runs in the page (ISOLATED world). Returns a bounded interactive-element map
// for the top frame only. Registers data-aura-id attributes for later clicking.
function extractInteractiveElements() {
  const selector =
    'a, button, input, select, textarea, [contenteditable="true"], ' +
    '[role="button"], [role="link"], [role="menuitem"], [role="tab"], [role="checkbox"]';
  const els = Array.from(document.querySelectorAll(selector));
  const out = [];
  let n = 1;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  for (const el of els) {
    const r = el.getBoundingClientRect();
    if (r.width < 3 || r.height < 3) {
      continue;
    }
    if (r.right < 0 || r.bottom < 0 || r.left > vw || r.top > vh) {
      continue;
    }
    let label = el.getAttribute('aria-label') || '';
    if (!label) {
      label =
        (el.value && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')
          ? String(el.value)
          : '') ||
        (el.innerText || el.textContent || '').trim().slice(0, 120);
    }
    const aid = 'aura-' + n;
    try {
      el.setAttribute('data-aura-id', aid);
    } catch (err) {
      continue;
    }
    out.push({
      id: aid,
      tag: el.tagName.toLowerCase(),
      role: el.getAttribute('role') || '',
      type: el.getAttribute('type') || '',
      label: label,
      placetext: el.getAttribute('placeholder') || '',
      disabled: el.disabled === true,
      visible: getComputedStyle(el).visibility !== 'hidden',
      rect: {
        x: Math.round(r.x),
        y: Math.round(r.y),
        w: Math.round(r.width),
        h: Math.round(r.height),
        cx: Math.round(r.x + r.width / 2),
        cy: Math.round(r.y + r.height / 2),
      },
    });
    n += 1;
  }
  return {
    count: out.length,
    url: location.href,
    title: document.title,
    elements: out,
  };
}

async function clickElement(params) {
  return withScript(params.tabId, doClick, [
    params.elementId || null,
    params.selector || null,
  ]);
}

function doClick(elementId, selector) {
  let el = null;
  if (elementId) {
    el = document.querySelector('[data-aura-id="' + elementId + '"]');
  }
  if (!el && selector) {
    el = document.querySelector(selector);
  }
  if (!el) {
    throw new Error('element not found (id=' + elementId + ', selector=' + selector + ')');
  }
  if (typeof el.scrollIntoView === 'function') {
    el.scrollIntoView({ block: 'center', behavior: 'instant' });
  }
  el.focus();
  el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
  el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true }));
  el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  if (el.tagName === 'A' && el.href && !el.target) {
    el.click();
  } else if (el.tagName !== 'A') {
    el.click();
  }
  return {
    clicked: true,
    tag: el.tagName.toLowerCase(),
    text: (el.innerText || el.textContent || el.value || '').slice(0, 120),
    href: el.href || '',
  };
}

async function fillText(params) {
  return withScript(params.tabId, doFill, [
    params.elementId || null,
    params.selector || null,
    String(params.text || ''),
    params.typingDelayMs === undefined ? 25 : params.typingDelayMs,
  ]);
}

function setNativeValue(el, value) {
  const proto = el instanceof HTMLTextAreaElement
    ? HTMLTextAreaElement.prototype
    : (el instanceof HTMLInputElement ? HTMLInputElement.prototype : null);
  if (proto) {
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
    if (setter) {
      setter.call(el, value);
    } else {
      el.value = value;
    }
  } else {
    el.textContent = value;
  }
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function doFill(elementId, selector, text, typingDelayMs) {
  let el = null;
  if (elementId) {
    el = document.querySelector('[data-aura-id="' + elementId + '"]');
  }
  if (!el && selector) {
    el = document.querySelector(selector);
  }
  if (!el) {
    throw new Error('fill target not found (id=' + elementId + ', selector=' + selector + ')');
  }
  el.focus();
  setNativeValue(el, '');
  const delay = Math.max(0, Math.min(typingDelayMs, 250));
  let current = '';
  for (const ch of text) {
    current += ch;
    setNativeValue(el, current);
    if (delay > 0) {
      await sleep(delay + Math.random() * delay);
    }
  }
  return { filled: true, length: text.length };
}

async function scrollPage(params) {
  return withScript(params.tabId, doScroll, [
    params.elementId || null,
    params.selector || null,
    params.x || 0,
    params.y || 0,
  ]);
}

function doScroll(elementId, selector, x, y) {
  let el = null;
  if (elementId) {
    el = document.querySelector('[data-aura-id="' + elementId + '"]');
  }
  if (!el && selector) {
    el = document.querySelector(selector);
  }
  if (el && typeof el.scrollIntoView === 'function') {
    el.scrollIntoView({ block: 'center' });
  } else {
    window.scrollTo(x, y);
  }
  return { x: window.scrollX, y: window.scrollY };
}

async function getLoginWallHint(params) {
  return withScript(params.tabId, scanLoginWall, []);
}

function scanLoginWall() {
  const password = document.querySelector('input[type="password"]');
  const text = (document.body && document.body.innerText ? document.body.innerText : '');
  const head = text.slice(0, 800);
  const markers = /(sign in|log in|login|create (an )?account|continue with google|enter your password)/i;
  return {
    loginWall: !!password || markers.test(head),
    hasPassword: !!password,
    url: location.href,
    title: document.title,
  };
}
