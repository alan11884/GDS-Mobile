(function () {
  'use strict';

  const config = window.GDS_OFFLINE_CONFIG || {};
  if (!config.reportId || !('indexedDB' in window)) return;

  const DB_NAME = 'gds-report-offline';
  const DB_VERSION = 1;
  const STORE = 'queue';
  let dbPromise = null;
  let flushing = false;

  function eventId() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return window.crypto.randomUUID();
    }
    return 'evt-' + Date.now() + '-' + Math.random().toString(16).slice(2);
  }

  function openDb() {
    if (dbPromise) return dbPromise;
    dbPromise = new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION);
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(STORE)) {
          const store = db.createObjectStore(STORE, { keyPath: 'id' });
          store.createIndex('reportId', 'reportId', { unique: false });
        }
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    return dbPromise;
  }

  async function transaction(mode, callback) {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, mode);
      const store = tx.objectStore(STORE);
      let result;
      try {
        result = callback(store);
      } catch (error) {
        reject(error);
        return;
      }
      tx.oncomplete = () => resolve(result);
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
  }

  async function allForReport() {
    const db = await openDb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly');
      const index = tx.objectStore(STORE).index('reportId');
      const request = index.getAll(Number(config.reportId));
      request.onsuccess = () => resolve(request.result || []);
      request.onerror = () => reject(request.error);
    });
  }

  async function removeItem(id) {
    await transaction('readwrite', store => store.delete(id));
  }

  async function putItem(item) {
    if (item.type === 'autosave' && !item.attempted) {
      const existing = await allForReport();
      const staleDrafts = existing.filter(entry => entry.type === 'autosave' && !entry.attempted);
      for (const draft of staleDrafts) await removeItem(draft.id);
    }
    await transaction('readwrite', store => store.put(item));
    await trimGpsQueue();
    await emitStatus();
  }

  async function trimGpsQueue() {
    const items = (await allForReport())
      .filter(item => item.type === 'gps')
      .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
    while (items.length > 500) {
      const oldest = items.shift();
      await removeItem(oldest.id);
    }
  }

  function makeItem(type, url, payload, extra) {
    return Object.assign({
      id: eventId(),
      reportId: Number(config.reportId),
      type,
      url,
      payload: payload || {},
      capturedAt: new Date().toISOString(),
      createdAt: new Date().toISOString(),
      attempted: false,
    }, extra || {});
  }

  function requestHeaders(item, json) {
    const headers = {
      'X-CSRFToken': config.csrfToken || '',
      'X-Requested-With': 'XMLHttpRequest',
      'X-GDS-Event-ID': item.id,
      'X-GDS-Captured-At': item.capturedAt,
    };
    if (json) headers['Content-Type'] = 'application/json';
    return headers;
  }

  async function parseResponse(response) {
    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      data = { success: false, error: 'Respuesta no válida del servidor.' };
    }
    if (!response.ok || data.success === false) {
      const err = new Error(data.error || 'No se pudo sincronizar el evento.');
      err.status = response.status;
      err.permanent = response.status >= 400 && response.status < 500;
      throw err;
    }
    return data;
  }

  async function perform(item) {
    if (item.type === 'photo') {
      const form = new FormData();
      (item.files || []).forEach((file, index) => {
        form.append('fotos', file.blob, file.name || ('evidencia-' + index + '.jpg'));
      });
      form.append('_offline_event_id', item.id);
      form.append('_offline_captured_at', item.capturedAt);
      const response = await fetch(item.url, {
        method: 'POST',
        credentials: 'same-origin',
        headers: requestHeaders(item, false),
        body: form,
      });
      return parseResponse(response);
    }

    const body = Object.assign({}, item.payload, {
      _offline_event_id: item.id,
      _offline_captured_at: item.capturedAt,
    });
    const response = await fetch(item.url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: requestHeaders(item, true),
      body: JSON.stringify(body),
    });
    return parseResponse(response);
  }

  async function enqueue(item) {
    await putItem(item);
    return { success: true, queued: true, event_id: item.id };
  }

  async function sendJSON(type, url, payload) {
    const item = makeItem(type, url, payload);
    if (!navigator.onLine) return enqueue(item);
    try {
      const data = await perform(item);
      await emitStatus();
      return { success: true, queued: false, data };
    } catch (error) {
      if (error.permanent) throw error;
      item.attempted = true;
      return enqueue(item);
    }
  }

  async function uploadPhotos(url, files) {
    const storedFiles = files.map(file => ({
      blob: file,
      name: file.name || 'evidencia.jpg',
      type: file.type || 'image/jpeg',
    }));
    const item = makeItem('photo', url, {}, { files: storedFiles });
    if (!navigator.onLine) return enqueue(item);
    try {
      const data = await perform(item);
      await emitStatus();
      return { success: true, queued: false, data };
    } catch (error) {
      if (error.permanent) throw error;
      item.attempted = true;
      return enqueue(item);
    }
  }

  async function flush() {
    if (flushing || !navigator.onLine) return;
    flushing = true;
    await emitStatus('syncing');
    try {
      const items = (await allForReport()).sort((a, b) => a.createdAt.localeCompare(b.createdAt));
      for (const item of items) {
        try {
          const data = await perform(item);
          await removeItem(item.id);
          window.dispatchEvent(new CustomEvent('gds-offline-synced', {
            detail: { item, data },
          }));
        } catch (error) {
          if (error.permanent) {
            await emitStatus('attention', error.message);
          }
          break;
        }
      }
    } finally {
      flushing = false;
      await emitStatus();
    }
  }

  function ensureIndicator() {
    let pill = document.getElementById('gdsOfflineSyncPill');
    if (pill) return pill;
    pill = document.createElement('div');
    pill.id = 'gdsOfflineSyncPill';
    pill.setAttribute('role', 'status');
    pill.innerHTML = '<span class="gds-offline-dot"></span><span class="gds-offline-copy">Preparando modo sin conexión...</span><button type="button" class="gds-offline-sync-btn">Sincronizar</button>';
    const style = document.createElement('style');
    style.textContent = [
      '#gdsOfflineSyncPill{position:fixed;right:16px;bottom:16px;z-index:2500;display:flex;align-items:center;gap:8px;max-width:calc(100vw - 32px);padding:9px 12px;border:1px solid rgba(15,23,42,.16);border-radius:8px;background:#fff;color:#172033;box-shadow:0 10px 28px rgba(15,23,42,.18);font:700 12px/1.25 inherit}',
      'body.gds-dark-theme #gdsOfflineSyncPill{background:#152238;color:#f7f9fc;border-color:rgba(148,163,184,.25)}',
      '.gds-offline-dot{width:8px;height:8px;border-radius:50%;background:#10b981;flex:0 0 8px}',
      '.gds-offline-sync-btn{display:none;border:0;border-radius:6px;padding:5px 8px;background:#2f7df1;color:#fff;font:800 11px inherit;cursor:pointer}',
      '#gdsOfflineSyncPill.is-offline .gds-offline-dot{background:#f59e0b}',
      '#gdsOfflineSyncPill.has-pending .gds-offline-sync-btn{display:inline-flex}',
      '#gdsOfflineSyncPill.needs-attention .gds-offline-dot{background:#ef4444}',
      '@media(max-width:640px){#gdsOfflineSyncPill{right:10px;bottom:74px;left:10px;justify-content:center}}',
    ].join('');
    document.head.appendChild(style);
    document.body.appendChild(pill);
    pill.querySelector('.gds-offline-sync-btn').addEventListener('click', flush);
    return pill;
  }

  async function emitStatus(forced, message) {
    const items = await allForReport();
    const count = items.length;
    const pill = ensureIndicator();
    const copy = pill.querySelector('.gds-offline-copy');
    pill.classList.toggle('is-offline', !navigator.onLine);
    pill.classList.toggle('has-pending', count > 0);
    pill.classList.toggle('needs-attention', forced === 'attention');

    if (forced === 'syncing') {
      copy.textContent = 'Sincronizando ' + count + (count === 1 ? ' cambio...' : ' cambios...');
    } else if (forced === 'attention') {
      copy.textContent = message || 'Inicia sesión para sincronizar los cambios.';
    } else if (!navigator.onLine) {
      copy.textContent = 'Sin conexión' + (count ? ' · ' + count + ' pendiente' + (count === 1 ? '' : 's') : '');
    } else if (count) {
      copy.textContent = count + ' cambio' + (count === 1 ? '' : 's') + ' pendiente' + (count === 1 ? '' : 's');
    } else {
      copy.textContent = 'En línea · todo sincronizado';
    }

    window.dispatchEvent(new CustomEvent('gds-offline-status', {
      detail: { online: navigator.onLine, pending: count, state: forced || 'idle' },
    }));
  }

  async function restoreLatestDraft() {
    const drafts = (await allForReport())
      .filter(item => item.type === 'autosave')
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    if (!drafts.length) return;
    const payload = drafts[0].payload || {};
    const form = document.getElementById('formReporte');
    if (!form) return;

    Object.keys(payload).forEach(name => {
      if (name === 'photo_descriptions') return;
      const fields = Array.from(form.querySelectorAll('[name="' + CSS.escape(name) + '"]'));
      if (!fields.length) return;
      const values = Array.isArray(payload[name]) ? payload[name].map(String) : [String(payload[name] == null ? '' : payload[name])];
      fields.forEach((field, index) => {
        if (field.type === 'checkbox' || field.type === 'radio') {
          field.checked = values.includes(String(field.value));
        } else {
          field.value = values[Math.min(index, values.length - 1)] || '';
        }
        field.dispatchEvent(new Event('change', { bubbles: false }));
      });
    });
    window.dispatchEvent(new CustomEvent('gds-offline-draft-restored'));
  }

  async function prepareOfflinePage() {
    if (!('serviceWorker' in navigator) || !(window.isSecureContext || ['localhost', '127.0.0.1'].includes(location.hostname))) return;
    try {
      if (navigator.storage && typeof navigator.storage.persist === 'function') {
        navigator.storage.persist().catch(() => false);
      }
      const registration = await navigator.serviceWorker.register(config.serviceWorkerUrl, { scope: '/' });
      await navigator.serviceWorker.ready;
      const worker = registration.active || registration.waiting || registration.installing;
      const assets = performance.getEntriesByType('resource')
        .map(entry => entry.name)
        .filter(url => {
          try {
            const parsed = new URL(url);
            return url.startsWith(location.origin + '/static/')
              || ['unpkg.com', 'fonts.googleapis.com', 'fonts.gstatic.com'].includes(parsed.hostname);
          } catch (error) {
            return false;
          }
        });
      if (worker) worker.postMessage({ type: 'GDS_CACHE_REPORT', url: location.href, assets });
    } catch (error) {
      console.warn('No se pudo preparar la pantalla para uso sin conexión.', error);
    }
  }

  async function heartbeat() {
    if (!navigator.onLine || !config.autosaveUrl || document.visibilityState === 'hidden') return;
    try {
      const response = await fetch(config.autosaveUrl, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': config.csrfToken || '',
          'X-Requested-With': 'XMLHttpRequest',
        },
        body: '{}',
      });
      if (response.ok) flush();
    } catch (error) {
      // The online/offline events and the next heartbeat will update the UI.
    }
  }

  window.GDSOffline = {
    sendJSON,
    uploadPhotos,
    flush,
    pending: allForReport,
    refreshStatus: emitStatus,
  };

  window.addEventListener('online', () => {
    emitStatus();
    flush();
  });
  window.addEventListener('offline', () => emitStatus());

  document.addEventListener('DOMContentLoaded', () => {
    ensureIndicator();
    emitStatus();
    prepareOfflinePage();
    setTimeout(restoreLatestDraft, 500);
    if (navigator.onLine) flush();
    heartbeat();
    setInterval(heartbeat, 45000);
  });
})();
