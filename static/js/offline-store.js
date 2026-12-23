/**
 * GDS - Offline Store & Sync Manager
 * Manages IndexedDB for local drafts and automatic synchronization.
 */

const DB_NAME = 'GDS_Offline_DB';
const DB_VERSION = 1;

const GDSStore = {
    db: null,

    async init() {
        if (this.db) return this.db;
        return new Promise((resolve, reject) => {
            const request = indexedDB.open(DB_NAME, DB_VERSION);
            request.onupgradeneeded = (e) => {
                const db = e.target.result;
                if (!db.objectStoreNames.contains('reports')) db.createObjectStore('reports', { keyPath: 'id', autoIncrement: true });
                if (!db.objectStoreNames.contains('surveys')) db.createObjectStore('surveys', { keyPath: 'id', autoIncrement: true });
            };
            request.onsuccess = (e) => {
                this.db = e.target.result;
                resolve(this.db);
            };
            request.onerror = (e) => reject(e.target.error);
        });
    },

    async saveDraft(type, data) {
        await this.init();
        return new Promise((resolve, reject) => {
            const tx = this.db.transaction([type], 'readwrite');
            const store = tx.objectStore(type);
            const request = store.add({ data, timestamp: new Date().getTime(), status: 'pending' });
            request.onsuccess = () => resolve(true);
            request.onerror = (e) => reject(e.target.error);
        });
    },

    async getDrafts(type) {
        await this.init();
        return new Promise((resolve, reject) => {
            const tx = this.db.transaction([type], 'readonly');
            const store = tx.objectStore(type);
            const request = store.getAll();
            request.onsuccess = () => resolve(request.result);
            request.onerror = (e) => reject(e.target.error);
        });
    },

    async getDraft(type, id) {
        await this.init();
        return new Promise((resolve, reject) => {
            const tx = this.db.transaction([type], 'readonly');
            const store = tx.objectStore(type);
            const request = store.get(id);
            request.onsuccess = () => resolve(request.result);
            request.onerror = (e) => reject(e.target.error);
        });
    },

    async deleteDraft(type, id) {
        await this.init();
        return new Promise((resolve, reject) => {
            const tx = this.db.transaction([type], 'readwrite');
            const store = tx.objectStore(type);
            const request = store.delete(id);
            request.onsuccess = () => resolve(true);
            request.onerror = (e) => reject(e.target.error);
        });
    },

    async checkAndSync() {
        if (!navigator.onLine) return;
        const reports = await this.getDrafts('reports');
        const surveys = await this.getDrafts('surveys');
        if (reports.length === 0 && surveys.length === 0) return;

        for (const r of reports) await this.uploadRecord('reports', r.id);
        for (const s of surveys) await this.uploadRecord('surveys', s.id);
    },

    async uploadRecord(type, id) {
        const record = await this.getDraft(type, id);
        if (!record) return;

        return new Promise((resolve) => {
            const endpoint = type === 'reports' ? '/reportes/store/' : '/site-survey/store/';
            const formData = new FormData();
            for (const [key, value] of Object.entries(record.data)) {
                if (Array.isArray(value)) value.forEach(v => formData.append(key, v));
                else formData.append(key, value);
            }

            const xhr = new XMLHttpRequest();
            xhr.open('POST', endpoint, true);
            xhr.withCredentials = true; 
            xhr.setRequestHeader('X-Requested-With', 'XMLHttpRequest');

            const csrfTokenMeta = document.querySelector('meta[name="csrf-token"]');
            if (csrfTokenMeta) {
                xhr.setRequestHeader('X-CSRF-TOKEN', csrfTokenMeta.getAttribute('content'));
                xhr.setRequestHeader('X-CSRFToken', csrfTokenMeta.getAttribute('content'));
            }

            xhr.upload.onprogress = (e) => {
                if (e.lengthComputable) {
                    const pct = Math.round((e.loaded / e.total) * 100);
                    window.dispatchEvent(new CustomEvent('gds-sync-progress', { detail: { type, id, pct } }));
                }
            };

            xhr.onload = async () => {
                // Éxito real del controlador (OK o Creado)
                if (xhr.status === 200 || xhr.status === 201) {
                    await this.deleteDraft(type, id);
                    window.dispatchEvent(new CustomEvent('gds-sync-complete', { detail: { type, id, success: true } }));
                } 
                // Fallo de sesión (Redirección o No autorizado)
                else if (xhr.status === 401 || xhr.status === 302 || xhr.status === 419) {
                    window.dispatchEvent(new CustomEvent('gds-sync-complete', { detail: { type, id, success: false, status: xhr.status, auth_error: true } }));
                }
                // Otros fallos
                else {
                    window.dispatchEvent(new CustomEvent('gds-sync-complete', { detail: { type, id, success: false, status: xhr.status } }));
                }
                resolve();
            };

            xhr.onerror = () => {
                window.dispatchEvent(new CustomEvent('gds-sync-complete', { detail: { type, id, success: false, status: 0, error: 'Error de red' } }));
                resolve();
            };

            xhr.send(formData);
        });
    }
};

window.GDSStore = GDSStore;
window.addEventListener('online', () => GDSStore.checkAndSync());
GDSStore.init();
