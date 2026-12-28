/**
 * GDS - Lógica de Reportes Professional
 * Manejo de personal, materiales, fotos y validación.
 */

(function () {
    console.log("GDS: Script reportes-create.js inicializado.");

    // Ensure we can call these from onclick attributes in Blade
    window.GDS = window.GDS || {};

    let PEOPLE = {
        tecnicos: [],
        proyectista: [],
        cotizado: [],
        visita: [],
        drivers: [],
        photos: {}
    };

    const FALLAS = [
        { title: 'Fallo de sistema de CCTV en general', desc: 'Falla global del sistema' },
        { title: 'Fallo de cámara de CCTV', desc: 'No se ve, líneas o desenfocada' },
        { title: 'Fallo en sistema de CCTV (Disco Duro)', desc: 'No graba o presenta ruido el DD' },
        { title: 'Fallo de visualización de cámaras por HDMI', desc: 'Monitor sin imagen' },
        { title: 'Fallo de nodo de datos en cableado', desc: 'Problema en punto de red' },
        { title: 'Fallo de red WI-FI', desc: 'No emite red o equipo no prende' },
        { title: 'Fallo en conmutador telefónico en general', desc: 'Falla central de telefonía' },
        { title: 'Fallo en línea telefónica', desc: 'Especifique el número abajo' },
        { title: 'Fallo en extensión telefónica', desc: 'Especifique el número abajo' },
        { title: 'Fallo en cerco eléctrico', desc: 'Cerca perimetral' },
        { title: 'Fallo en conexión eléctrica', desc: 'Toma de corriente o alimentación' },
        { title: 'Fallo de alarma alámbrica', desc: 'Sensores con cable' },
        { title: 'Fallo de alarma inalámbrica', desc: 'Sensores de batería' },
        { title: 'Fallo en conmutador telefónico en general', desc: 'Falla central de telefonía' },
        { title: 'Fallo en cableado de fibra óptica', desc: 'Daño físico o atenuación' },
        { title: 'Fallo en aire acondicionado (clima)', desc: 'Equipo de enfriamiento' },
        { title: 'Fallo en impresoras, multifuncionales o escáner', desc: 'Equipo de oficina' },
        { title: 'Fallo en PC’s o Laptop', desc: 'Equipo de cómputo' },
        { title: 'Fallo en TV de monitoreo', desc: 'Pantalla de supervisión' },
        { title: 'Fallo en ups, no break o regulador', desc: 'Respaldo de energía' },
        { title: 'Fallo en videoportero', desc: 'Cámara y audio de puerta' },
        { title: 'Fallo en interfon', desc: 'Solo audio de puerta' },
        { title: 'Fallo en chapa eléctrica', desc: 'Cerradura electromagnética/eléctrica' },
        { title: 'Fallo en biométrico', desc: 'Lector de huella/facial' },
        { title: 'Fallo en control de acceso', desc: 'Controladora o software' },
        { title: 'Fallo de luminaria', desc: 'Iluminación en sitio' },
        { title: 'Otros / Específicos', desc: 'Falla manual (describir abajo)' }
    ];

    let selections = { tecnicos: new Set(), proyectista: new Set(), cotizado: new Set(), visita: new Set() };
    let currentRole = null;
    let currentVisitRow = null;
    let selectedPhotos = [];

    const ensurePhotoState = (file) => {
        if (!file) return;
        if (typeof file.__gdsIncludeInDocument === 'undefined') file.__gdsIncludeInDocument = true;
        if (typeof file.__gdsDiscarded === 'undefined') file.__gdsDiscarded = false;
    };

    const photoDocumentLabel = (file) => {
        ensurePhotoState(file);
        if (file.__gdsDiscarded) return 'Descartada';
        return file.__gdsIncludeInDocument ? 'Documento' : 'Respaldo';
    };

    const syncPhotoMetaForSubmit = () => {
        const form = document.getElementById('formReporte');
        if (!form) return;

        form.querySelectorAll('input[data-photo-meta-hidden="1"]').forEach((input) => input.remove());

        document.querySelectorAll('#photosPreview .photo-card').forEach((card) => {
            const input = card.querySelector('.photo-desc-input');
            if (input) input.removeAttribute('name');

            [
                ['foto_descripcion', input ? (input.value || '') : ''],
                ['foto_incluir_documento', card.dataset.includeDocument === '0' ? '0' : '1'],
                ['foto_descartada', card.dataset.discarded === '1' ? '1' : '0'],
            ].forEach(([name, value]) => {
                const hidden = document.createElement('input');
                hidden.type = 'hidden';
                hidden.name = name;
                hidden.value = value;
                hidden.dataset.photoMetaHidden = '1';
                form.appendChild(hidden);
            });
        });
    };

    const normalizePersonnelPayload = (payload) => {
        const grouped = {
            tecnicos: [],
            proyectista: [],
            cotizado: [],
            visita: [],
            drivers: [],
            photos: {}
        };

        if (!Array.isArray(payload)) {
            grouped.tecnicos = payload?.tecnicos || [];
            grouped.proyectista = payload?.proyectista || payload?.proyectistas || [];
            grouped.cotizado = payload?.cotizado || payload?.cotizador || payload?.cotizadores || [];
            grouped.visita = payload?.visita || [
                ...grouped.tecnicos,
                ...grouped.proyectista,
                ...(payload?.soporte || payload?.soporte_tecnico || [])
            ];
            grouped.drivers = payload?.drivers || [];
            grouped.photos = payload?.photos || {};
            return grouped;
        }

        payload.forEach((user) => {
            const name = (user.name || '').trim();
            if (!name) return;

            const role = String(user.role || '').toLowerCase();
            if (user.photo) grouped.photos[name] = user.photo;

            if (!['cliente'].includes(role) && user.id) {
                grouped.drivers.push({ id: user.id, name, role });
            }

            if (['tecnico', 'tecnicos', 'technical'].includes(role)) {
                grouped.tecnicos.push(name);
                grouped.visita.push(name);
            } else if (['proyectista', 'proyectistas', 'project'].includes(role)) {
                grouped.proyectista.push(name);
                grouped.visita.push(name);
            } else if (['soporte_tecnico', 'soporte', 'support'].includes(role)) {
                grouped.visita.push(name);
            } else if (['cotizador', 'cotizadores', 'cotizado'].includes(role)) {
                grouped.cotizado.push(name);
            } else if (role === 'admin') {
                grouped.proyectista.push(name);
                grouped.cotizado.push(name);
            }
        });

        return grouped;
    };

    // ===== Helpers =====
    const $ = (s) => document.querySelector(s);
    const $$ = (s) => Array.from(document.querySelectorAll(s));
    const escapeAttr = (value) => String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/"/g, '&quot;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');

    // Restore old values if any (from hidden inputs)
    const restoreSelections = () => {
        const t = $('#tecnicosInput')?.value;
        const p = $('#proyectistaInput')?.value;
        const c = $('#cotizadoInput')?.value;

        if (t) t.split(',').forEach(v => selections.tecnicos.add(v.trim()));
        if (p) p.split(',').forEach(v => selections.proyectista.add(v.trim()));
        if (c) c.split(',').forEach(v => selections.cotizado.add(v.trim()));

        renderChips();
    };

    const openModal = (id) => {
        const m = document.getElementById(id);
        if (m) {
            m.classList.add('show');
            m.setAttribute('aria-hidden', 'false');
            document.body.style.overflow = 'hidden';
        }
    };

    const closeModal = () => {
        $$('.modal').forEach(m => {
            m.classList.remove('show');
            m.setAttribute('aria-hidden', 'true');
        });
        document.body.style.overflow = '';
    };

    const updateProgress = () => {
        const reqs = $$('.req').filter(el => {
            // Check if it's inside a hidden .conditional box
            const box = el.closest('.conditional');
            if (box && box.style.display === 'none') return false;

            // If it's type hidden, it's ok if its section is visible (above check)
            if (el.type === 'hidden') return true;

            // Otherwise check normal visibility
            return el.offsetParent !== null;
        });

        let filled = 0;
        reqs.forEach(el => {
            if (el.tagName === 'SELECT') {
                if (el.value !== "") filled++;
            } else if ((el.value || '').trim() !== '') {
                filled++;
            }
        });
        const pct = Math.round((filled / Math.max(reqs.length, 1)) * 100);

        const fill = document.getElementById('progressFill');
        const text = document.getElementById('progressText');
        if (fill) fill.style.width = `${pct}%`;
        if (text) text.textContent = `${pct}% completo`;
    };

    const updateHiddenInputs = () => {
        const t = document.getElementById('tecnicosInput');
        const p = document.getElementById('proyectistaInput');
        const c = document.getElementById('cotizadoInput');

        if (t) t.value = Array.from(selections.tecnicos).join(',');
        if (p) p.value = Array.from(selections.proyectista).join(',');
        if (c) c.value = Array.from(selections.cotizado).join(',');
        updateProgress();
    };

    const renderChips = () => {
        const map = {
            tecnicos: { chips: 'chipsTecnicos', count: 'countTecnicos' },
            proyectista: { chips: 'chipsProyectista', count: 'countProyectista' },
            cotizado: { chips: 'chipsCotizado', count: 'countCotizado' }
        };

        Object.keys(map).forEach(role => {
            const chipsEl = document.getElementById(map[role].chips);
            const countEl = document.getElementById(map[role].count);
            if (!chipsEl || !countEl) return;

            const arr = Array.from(selections[role]);
            countEl.textContent = arr.length;
            chipsEl.innerHTML = '';

            arr.forEach(name => {
                const chip = document.createElement('span');
                chip.className = 'chip';
                chip.innerHTML = `<span>${name}</span><button type="button" class="chip-remove" data-role="${role}" data-name="${name}">×</button>`;
                chipsEl.appendChild(chip);
            });
        });
    };

    const renderPeople = (role, filter = '') => {
        const listEl = document.getElementById('peopleList');
        if (!listEl || !PEOPLE[role]) return;

        listEl.innerHTML = '';
        const list = PEOPLE[role].filter(n => n.toLowerCase().includes(filter.toLowerCase()));

        if (list.length === 0) {
            listEl.innerHTML = `<div class="photo-empty">Sin resultados</div>`;
            return;
        }

        list.forEach(name => {
            const slug = name.toLowerCase().replace(/\s+/g, '-').replace(/\./g, '');
            const isActive = selections[role].has(name);
            const card = document.createElement('label');
            card.className = `person-card ${isActive ? 'active' : ''}`;
            
            // Determinar rol amigable
            let roleLabel = "Personal";
            if (role === 'tecnicos') roleLabel = "Técnico";
            if (role === 'proyectista') roleLabel = "Proyectista";
            if (role === 'cotizado') roleLabel = "Cotizador";
            if (role === 'visita') roleLabel = "Personal de visita";

            const photoUrl = PEOPLE.photos[name] || `/assets/img/personal/default.jpg`;

            card.innerHTML = `
                <input type="checkbox" value="${name}" ${isActive ? 'checked' : ''} class="person-check" data-role="${role}" data-name="${name}" style="display:none;">
                <div class="selection-check">
                    <i data-lucide="check" style="width:14px; height:14px;"></i>
                </div>
                <div class="avatar-wrapper">
                    <img src="${photoUrl}" onerror="this.src='/assets/img/personal/default.jpg'">
                </div>
                <div style="display:flex; flex-direction:column; gap:2px;">
                    <span class="person-name">${name}</span>
                    <span class="person-role">${roleLabel}</span>
                </div>
            `;
            
            // Toggle active class on change
            card.querySelector('input').onclick = (e) => {
                card.classList.toggle('active', e.target.checked);
            };

            listEl.appendChild(card);
        });
        if (window.lucide) window.lucide.createIcons();
    };

    const roleTitle = (role) => {
        const titles = {
            tecnicos: 'tecnicos',
            proyectista: 'proyectista',
            cotizado: 'cotizador',
            visita: 'personal de la visita'
        };
        return titles[role] || 'personal';
    };

    const setVisitSelectionFromRow = (row) => {
        selections.visita = new Set();
        const raw = row?.querySelector('.visit-personnel-input')?.value || '';
        raw.split(',').map(v => v.trim()).filter(Boolean).forEach(name => selections.visita.add(name));
    };

    const renderVisitChipsForRow = (row) => {
        if (!row) return;
        const chipsEl = row.querySelector('.visit-personnel-chips');
        const input = row.querySelector('.visit-personnel-input');
        const buttonText = row.querySelector('.visit-personnel-picker span');
        if (!chipsEl || !input) return;

        const names = (input.value || '').split(',').map(v => v.trim()).filter(Boolean);
        chipsEl.innerHTML = '';
        names.forEach(name => {
            const chip = document.createElement('span');
            chip.className = 'chip visit-chip';
            chip.innerHTML = `<span>${name}</span><button type="button" class="chip-remove visit-chip-remove" data-name="${name}">×</button>`;
            chipsEl.appendChild(chip);
        });

        if (buttonText) {
            buttonText.textContent = names.length
                ? `${names.length} persona${names.length !== 1 ? 's' : ''} seleccionada${names.length !== 1 ? 's' : ''}`
                : 'Seleccionar personal de la visita';
        }
    };

    const syncVisitSelectionToRow = () => {
        if (!currentVisitRow) return;
        const input = currentVisitRow.querySelector('.visit-personnel-input');
        if (input) input.value = Array.from(selections.visita).join(',');
        renderVisitChipsForRow(currentVisitRow);
        updateProgress();
    };

    const renderAllVisitChips = () => {
        document.querySelectorAll('.g-day-row').forEach(renderVisitChipsForRow);
    };

    const populateDriverSelect = (select) => {
        if (!select) return;
        const selected = String(select.value || select.dataset.selected || '');
        select.innerHTML = '';

        const empty = document.createElement('option');
        empty.value = '';
        empty.textContent = 'Sin conductor asignado';
        select.appendChild(empty);

        (PEOPLE.drivers || []).forEach((driver) => {
            const option = document.createElement('option');
            option.value = String(driver.id);
            option.textContent = driver.name;
            option.selected = option.value === selected;
            select.appendChild(option);
        });
    };

    const populateDriverSelects = (root = document) => {
        root.querySelectorAll('.visit-driver-select').forEach(populateDriverSelect);
    };

    // ===== Materiales =====
    window.addMaterial = (name = "", qty = 1) => {
        const list = document.getElementById('matList');
        if (!list) return;

        if (list.querySelector('.material-empty')) list.innerHTML = '';

        const item = document.createElement('div');
        item.className = 'material-item animate-in';
        item.innerHTML = `
            <div class="mat-info">
                <i data-lucide="package" style="width: 18px; height: 18px; color: var(--muted); flex-shrink: 0;"></i>
                <input type="text" name="mat_nombre" class="input" placeholder="Nombre del material o insumo..." value="${escapeAttr(name)}">
            </div>
            <div class="mat-qty">
                <button type="button" class="qty-btn btn-qty-minus">
                    <i data-lucide="minus" style="width: 14px; height: 14px; margin: 0;"></i>
                </button>
                <input type="number" name="mat_qty" value="${qty}" min="1" class="qty-input">
                <button type="button" class="qty-btn btn-qty-plus">
                    <i data-lucide="plus" style="width: 14px; height: 14px; margin: 0;"></i>
                </button>
            </div>
            <button type="button" class="rm" title="Eliminar">
                <i data-lucide="trash-2" style="width: 15px; height: 15px; margin: 0;"></i>
            </button>
        `;
        list.appendChild(item);

        // Bind delete button locally (accesses local IIFE scope variables safely)
        const deleteBtn = item.querySelector('.rm');
        if (deleteBtn) {
            deleteBtn.onclick = () => {
                item.remove();
                if (list.children.length === 0) {
                    list.innerHTML = '<div class="photo-empty material-empty">No hay materiales agregados</div>';
                }
                updateProgress();
            };
        }

        // Bind quantity buttons locally
        const minusBtn = item.querySelector('.btn-qty-minus');
        const plusBtn = item.querySelector('.btn-qty-plus');
        const qtyInput = item.querySelector('.qty-input');

        if (minusBtn && qtyInput) {
            minusBtn.onclick = () => {
                let val = parseInt(qtyInput.value) - 1;
                if (isNaN(val) || val < 1) val = 1;
                qtyInput.value = val;
                updateProgress();
            };
        }

        if (plusBtn && qtyInput) {
            plusBtn.onclick = () => {
                let val = parseInt(qtyInput.value) + 1;
                if (isNaN(val)) val = 1;
                qtyInput.value = val;
                updateProgress();
            };
        }

        if (qtyInput) {
            qtyInput.oninput = () => {
                updateProgress();
            };
        }

        if (window.lucide) window.lucide.createIcons();
        updateProgress();
    };

    let quoteMaterialSuggestions = [];

    const getSelectedSurveyId = () => {
        return (
            document.getElementById('surveyIdHidden')?.value ||
            document.getElementById('siteSurveySelectHidden')?.value ||
            document.querySelector('[name="site_survey_id"]')?.value ||
            ''
        ).trim();
    };

    const setQuoteMaterialsState = (message, isError = false) => {
        const state = document.getElementById('quoteMaterialsState');
        const list = document.getElementById('quoteMaterialsList');
        const count = document.getElementById('quoteMaterialsCount');
        if (state) {
            state.style.display = message ? 'block' : 'none';
            state.textContent = message || '';
            state.style.borderColor = isError ? 'rgba(248, 113, 113, .34)' : 'rgba(142, 197, 255, .2)';
            state.style.background = isError ? 'rgba(248, 113, 113, .09)' : 'rgba(47, 140, 255, .08)';
        }
        if (list && message) list.innerHTML = '';
        if (count) count.textContent = `${quoteMaterialSuggestions.length} material${quoteMaterialSuggestions.length !== 1 ? 'es' : ''}`;
    };

    const renderQuoteMaterials = (materials) => {
        quoteMaterialSuggestions = Array.isArray(materials) ? materials : [];
        const list = document.getElementById('quoteMaterialsList');
        const count = document.getElementById('quoteMaterialsCount');
        if (!list) return;

        if (!quoteMaterialSuggestions.length) {
            setQuoteMaterialsState('No se detectaron materiales claros en el PDF. Puedes capturarlos manualmente en la lista del reporte.', true);
            return;
        }

        setQuoteMaterialsState('');
        list.innerHTML = '';
        quoteMaterialSuggestions.forEach((mat, index) => {
            const item = document.createElement('label');
            item.className = 'quote-material-item';
            item.innerHTML = `
                <input type="checkbox" class="quote-material-check" checked>
                <input type="text" class="quote-material-name" value="${escapeAttr(mat.name || '')}" aria-label="Material detectado ${index + 1}">
                <input type="number" class="quote-material-qty" value="${Math.max(parseInt(mat.qty, 10) || 1, 1)}" min="1" aria-label="Cantidad">
            `;
            list.appendChild(item);
        });
        if (count) count.textContent = `${quoteMaterialSuggestions.length} material${quoteMaterialSuggestions.length !== 1 ? 'es' : ''}`;
    };

    const existingMaterialNames = () => {
        return new Set(
            Array.from(document.querySelectorAll('input[name="mat_nombre"]'))
                .map(input => input.value.trim().toLowerCase())
                .filter(Boolean)
        );
    };

    const importQuoteMaterials = async () => {
        const surveyId = getSelectedSurveyId();
        const button = document.getElementById('btnImportQuoteMaterials');
        quoteMaterialSuggestions = [];
        openModal('modalQuoteMaterials');

        if (!surveyId) {
            setQuoteMaterialsState('Primero selecciona un Site Survey. Solo se pueden importar materiales cuando existe una cotización PDF vinculada.', true);
            return;
        }

        const template = window.QUOTE_MATERIALS_URL_TEMPLATE || '/reportes/site-survey/0/cotizacion-materiales/';
        const url = template.replace('/0/', `/${surveyId}/`);
        if (button) {
            button.disabled = true;
            button.dataset.originalText = button.innerHTML;
            button.innerHTML = '<i data-lucide="loader-circle" style="width:15px;"></i> Leyendo PDF...';
            if (window.lucide) window.lucide.createIcons();
        }
        setQuoteMaterialsState('Leyendo la cotización vinculada. Esto puede tardar unos segundos si el PDF tiene varias páginas.');

        try {
            const response = await fetch(url, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' }
            });
            const data = await response.json();
            if (!response.ok || !data.success) {
                throw new Error(data.error || 'No fue posible leer la cotización.');
            }
            const subtitle = document.getElementById('quoteMaterialsSubtitle');
            if (subtitle) {
                subtitle.textContent = `Cotización #${data.cotizacion_id}. Ajusta nombres o cantidades antes de agregarlos.`;
            }
            renderQuoteMaterials(data.materials || []);
        } catch (error) {
            setQuoteMaterialsState(error.message || 'No fue posible importar materiales desde la cotización.', true);
        } finally {
            if (button) {
                button.disabled = false;
                button.innerHTML = button.dataset.originalText || '<i data-lucide="file-search" style="width:15px;"></i> Importar desde cotización';
                if (window.lucide) window.lucide.createIcons();
            }
        }
    };

    const applyQuoteMaterials = () => {
        const rows = Array.from(document.querySelectorAll('#quoteMaterialsList .quote-material-item'));
        const seen = existingMaterialNames();
        let added = 0;

        rows.forEach(row => {
            const checked = row.querySelector('.quote-material-check')?.checked;
            const name = row.querySelector('.quote-material-name')?.value.trim();
            const qty = parseInt(row.querySelector('.quote-material-qty')?.value, 10) || 1;
            if (!checked || !name) return;
            const key = name.toLowerCase();
            if (seen.has(key)) return;
            seen.add(key);
            addMaterial(name, qty);
            added++;
        });

        closeModal();
        if (!added) {
            setTimeout(() => alert('No se agregaron materiales nuevos. Revisa si ya estaban en la lista o si no seleccionaste ninguno.'), 50);
        }
    };

    // ===== Fotos =====
    let photoDescriptions = [];

    const saveDescriptionsFromDOM = () => {
        document.querySelectorAll('.photo-desc-input').forEach(input => {
            const idx = parseInt(input.dataset.index);
            if (!isNaN(idx)) photoDescriptions[idx] = input.value;
        });
    };

    const renderPhotos = () => {
        saveDescriptionsFromDOM(); // Guardar lo que haya en pantalla antes de borrar

        const preview = document.getElementById('photosPreview');
        const count = document.getElementById('countFotos');
        if (!preview || !count) return;

        count.textContent = selectedPhotos.length;
        preview.innerHTML = '';

        if (selectedPhotos.length === 0) {
            preview.innerHTML = '<div class="photo-empty">Sin fotos todavía</div>';
            return;
        }

        selectedPhotos.forEach((file, index) => {
            ensurePhotoState(file);
            const url = URL.createObjectURL(file);
            const card = document.createElement('div');
            card.className = 'photo-card';
            card.dataset.includeDocument = file.__gdsIncludeInDocument ? '1' : '0';
            card.dataset.discarded = file.__gdsDiscarded ? '1' : '0';
            card.classList.toggle('is-backup-only', !file.__gdsIncludeInDocument && !file.__gdsDiscarded);
            card.classList.toggle('is-discarded', !!file.__gdsDiscarded);
            const desc = photoDescriptions[index] || '';
            const authorName = escapeAttr(window.CURRENT_USER_NAME || 'Usuario actual');
            card.innerHTML = `
                <div class="photo-img">
                    <img src="${url}" alt="Evidencia ${index + 1}">
                    <button type="button" class="photo-del" onclick="removePhoto(${index})">✕</button>
                </div>
                <div class="photo-meta">
                    <span class="photo-author" title="Subida por ${authorName}">
                        <i data-lucide="user" style="width:11px;height:11px;flex-shrink:0;"></i>
                        ${authorName}
                    </span>
                </div>
                <div class="photo-desc">
                    <input type="text" class="input input-xs photo-desc-input"
                           placeholder="Pie de foto #${index + 1}..."
                           data-index="${index}"
                           value="${desc.replace(/"/g, '&quot;')}">
                </div>
                <div class="photo-state-panel">
                    <div class="photo-state-status" data-photo-status>${photoDocumentLabel(file)}</div>
                    <div class="photo-state-actions">
                        <button type="button" class="photo-state-btn ${file.__gdsIncludeInDocument && !file.__gdsDiscarded ? 'active' : ''}" data-photo-document="${index}">
                            <i data-lucide="file-check-2" style="width:13px;height:13px;"></i>
                            <span>Documento</span>
                        </button>
                        <button type="button" class="photo-state-btn ${!file.__gdsIncludeInDocument && !file.__gdsDiscarded ? 'active' : ''}" data-photo-backup="${index}">
                            <i data-lucide="archive" style="width:13px;height:13px;"></i>
                            <span>Respaldo</span>
                        </button>
                        <button type="button" class="photo-state-btn danger ${file.__gdsDiscarded ? 'active' : ''}" data-photo-discard="${index}">
                            <i data-lucide="trash-2" style="width:13px;height:13px;"></i>
                            <span>Descartar</span>
                        </button>
                    </div>
                </div>
            `;
            preview.appendChild(card);
        });
        if (window.lucide) window.lucide.createIcons();
        updateProgress();
    };

    window.setReportPhotoState = (index, mode) => {
        const file = selectedPhotos[index];
        if (!file) return;
        ensurePhotoState(file);
        if (mode === 'document') {
            file.__gdsIncludeInDocument = true;
            file.__gdsDiscarded = false;
        } else if (mode === 'backup') {
            file.__gdsIncludeInDocument = false;
            file.__gdsDiscarded = false;
        } else if (mode === 'discard') {
            file.__gdsIncludeInDocument = false;
            file.__gdsDiscarded = true;
        }
        renderPhotos();
    };

    window.removePhoto = (index) => {
        selectedPhotos.splice(index, 1);
        photoDescriptions.splice(index, 1); // También quitar la descripción
        syncFileInput();
        renderPhotos();
    };

    const syncFileInput = () => {
        const input = document.getElementById('fotoInput');
        const dataTransfer = new DataTransfer();
        selectedPhotos.forEach(file => dataTransfer.items.add(file));
        input.files = dataTransfer.files;
    };

    const fetchPersonnel = async () => {
        try {
            const resp = await fetch(window.PERSONNEL_URL || '/api/personnel/');
            const data = await resp.json();
            PEOPLE = normalizePersonnelPayload(data);
            populateDriverSelects();
            console.log("GDS: Personal cargado dinámicamente", PEOPLE);
        } catch (err) {
            console.error("GDS: Error al cargar personal", err);
        }
    };

    // ===== Inicialización =====
    const init = async () => {
        await fetchPersonnel();
        restoreSelections();
        renderAllVisitChips();

        // Clics Globales
        document.addEventListener('click', (e) => {
            const target = e.target;

            // Picker
            const picker = target.closest('.picker[data-role]');
            if (picker) {
                currentRole = picker.dataset.role;
                currentVisitRow = currentRole === 'visita' ? picker.closest('.g-day-row') : null;
                if (currentRole === 'visita') setVisitSelectionFromRow(currentVisitRow);
                $('#modalTitle').textContent = `Seleccionar ${roleTitle(currentRole)}`;
                $('#peopleSearch').value = '';
                renderPeople(currentRole);
                openModal('modalPeople');
            }

            // Aplicar Personal
            if (target.id === 'btnPeopleApply') {
                closeModal();
                if (currentRole === 'visita') {
                    syncVisitSelectionToRow();
                } else {
                    renderChips();
                    updateHiddenInputs();
                }
            }

            if (target.classList.contains('visit-chip-remove')) {
                const row = target.closest('.g-day-row');
                const input = row?.querySelector('.visit-personnel-input');
                const name = target.dataset.name;
                if (input && name) {
                    const names = input.value.split(',').map(v => v.trim()).filter(Boolean).filter(v => v !== name);
                    input.value = names.join(',');
                    renderVisitChipsForRow(row);
                }
                updateProgress();
                return;
            }

            // Quitar Chip
            if (target.classList.contains('chip-remove')) {
                const { role, name } = target.dataset;
                selections[role].delete(name);
                renderChips();
                updateHiddenInputs();
            }

            // Seleccionar Todos
            if (target.id === 'btnSelectAllPeople') {
                const boxes = $$('#peopleList .person-check');
                const anyUnchecked = boxes.some(b => !b.checked);
                boxes.forEach(b => {
                    b.checked = anyUnchecked;
                    const parent = b.closest('.person-card');
                    if (parent) parent.classList.toggle('active', anyUnchecked);
                    
                    const { role, name } = b.dataset;
                    if (!selections[role]) selections[role] = new Set();
                    if (anyUnchecked) selections[role].add(name);
                    else selections[role].delete(name);
                });
            }

            // Cerrar
            if (target.closest('[data-close]')) closeModal();
        });

        // Cambios en checkboxes
        document.addEventListener('change', (e) => {
            if (e.target.classList.contains('person-check')) {
                const { role, name } = e.target.dataset;
                if (!selections[role]) selections[role] = new Set();
                if (e.target.checked) selections[role].add(name);
                else selections[role].delete(name);
            }
        });

        // Búsqueda
        $('#peopleSearch')?.addEventListener('input', (e) => {
            if (currentRole) renderPeople(currentRole, e.target.value);
        });

        const reportGpsButton = $('#btnGPS');
        reportGpsButton?.addEventListener('click', async function (event) {
            event.preventDefault();
            event.stopImmediatePropagation();

            if (!navigator.geolocation) return alert('GPS no disponible');

            const btn = this;
            const originalContent = btn.innerHTML;
            const latInput = $('#lat');
            const lngInput = $('#lng');
            const direccionField = document.querySelector('[name="direccion"]');
            const gpsStatus = $('#gpsStatus');
            const setStatus = (message) => {
                if (gpsStatus) gpsStatus.textContent = message;
            };
            const setButtonLabel = (message) => {
                btn.textContent = message;
            };
            const fallbackAddress = (lat, lng, accuracy) => {
                const meters = Number.isFinite(accuracy) ? `, precision aprox. ${Math.round(accuracy)} m` : '';
                return `Coordenadas GPS exactas: ${lat}, ${lng}${meters}`;
            };
            const readableAddress = (address) => {
                const parts = [];
                if (address.road) parts.push(address.road + (address.house_number ? ' ' + address.house_number : ''));
                const colonia = address.neighbourhood || address.suburb || address.residential || address.quarter;
                if (colonia) parts.push('Col. ' + colonia);
                const city = address.city || address.town || address.village || address.municipality || address.county;
                if (city) parts.push(city);
                const stateZip = [address.state, address.postcode].filter(Boolean).join(' ');
                if (stateZip) parts.push(stateZip);
                if (address.country && parts.length < 2) parts.push(address.country);
                return parts.join(', ');
            };
            const applyBestPosition = async (position) => {
                const lat = position.coords.latitude.toFixed(6);
                const lng = position.coords.longitude.toFixed(6);
                const accuracy = position.coords.accuracy;
                const generatedFallback = fallbackAddress(lat, lng, accuracy);

                if (latInput) latInput.value = lat;
                if (lngInput) lngInput.value = lng;
                if (typeof window.__gdsSyncReportMapPin === 'function') {
                    window.__gdsSyncReportMapPin(lat, lng);
                }

                const shouldFillAddress = direccionField && !direccionField.value.trim();
                const ciudadField = document.querySelector('[name="ciudad"]');
                const shouldFillCity = ciudadField && !ciudadField.value.trim();
                if (shouldFillAddress) direccionField.value = generatedFallback;
                updateProgress();

                setStatus(`Coordenadas capturadas. Precision aprox.: ${Math.round(accuracy || 0)} m.`);

                if (!shouldFillAddress && !shouldFillCity) return;

                setButtonLabel('Buscando direccion...');
                try {
                    const response = await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=json&addressdetails=1`);
                    const data = await response.json();
                    const addr = data && data.address ? data.address : null;
                    const resolved = addr ? readableAddress(addr) : '';
                    const city = addr ? (addr.city || addr.town || addr.village || addr.municipality || addr.county || '') : '';
                    if (shouldFillAddress && resolved) {
                        direccionField.value = resolved;
                    }
                    if (shouldFillCity && city) {
                        ciudadField.value = city;
                    }
                    updateProgress();
                    if (resolved || city) {
                        setStatus(`Direccion sugerida por GPS. Coordenadas exactas: ${lat}, ${lng}.`);
                    }
                } catch (error) {
                    setStatus(`Se guardo la ubicacion con coordenadas exactas: ${lat}, ${lng}.`);
                }
            };

            btn.disabled = true;
            setButtonLabel('Obteniendo GPS...');
            setStatus('Buscando la ubicacion mas precisa disponible...');

            const samples = [];
            let finished = false;
            let watchId = null;

            const finish = async () => {
                if (finished) return;
                finished = true;
                if (watchId !== null) navigator.geolocation.clearWatch(watchId);

                const best = samples
                    .filter((sample) => Number.isFinite(sample.coords.latitude) && Number.isFinite(sample.coords.longitude))
                    .sort((a, b) => (a.coords.accuracy || Infinity) - (b.coords.accuracy || Infinity))[0];

                if (!best) {
                    setButtonLabel('Error GPS');
                    setStatus('No se pudo obtener la ubicacion. Revisa permisos y vuelve a intentar.');
                    btn.disabled = false;
                    btn.innerHTML = originalContent;
                    if (window.lucide) window.lucide.createIcons();
                    return;
                }

                await applyBestPosition(best);
                setButtonLabel('Ubicacion capturada');
                setTimeout(() => {
                    btn.disabled = false;
                    btn.innerHTML = originalContent;
                    if (window.lucide) window.lucide.createIcons();
                }, 1200);
            };

            watchId = navigator.geolocation.watchPosition((position) => {
                samples.push(position);
                const accuracy = Math.round(position.coords.accuracy || 0);
                setStatus(`Muestra ${samples.length}/5 recibida. Precision aprox.: ${accuracy} m.`);
                if (samples.length >= 5 || accuracy <= 12) finish();
            }, () => {
                finish();
            }, {
                enableHighAccuracy: true,
                timeout: 20000,
                maximumAge: 0
            });

            setTimeout(finish, 22000);
        }, true);

        // ===== Ubicación interactiva en mapa + Historial de clientes (igual que app móvil) =====
        (function setupReportLocationAndClientHistory() {
            const latInput = $('#lat');
            const lngInput = $('#lng');
            const clienteInput = document.querySelector('input[name="cliente"]');
            const direccionInput = document.querySelector('input[name="direccion"]');
            const ciudadInput = document.querySelector('input[name="ciudad"]');
            const telefonoInput = document.querySelector('input[name="cliente_telefono"]');
            const contactoInput = document.querySelector('input[name="cliente_contacto"]');
            const mapHint = $('#mapLookupStatus');
            const mapEl = $('#reportLocationMap');
            const btnSearchMap = $('#btnSearchAddressMap');
            const btnOpenMaps = $('#btnOpenExternalMaps');
            const btnClearPin = $('#btnClearPin');
            const defaultHint = 'Escribe la dirección y ciudad para ubicar el pin o toca el mapa para completar ambos campos.';

            let map = null;
            let marker = null;
            let forwardTimer = null;
            let lookupToken = 0;

            const parsePoint = (latRaw, lngRaw) => {
                const y = Number.parseFloat(String(latRaw || '').trim());
                const x = Number.parseFloat(String(lngRaw || '').trim());
                if (!Number.isFinite(y) || !Number.isFinite(x)) return null;
                if (y < -90 || y > 90 || x < -180 || x > 180) return null;
                return { lat: y, lng: x };
            };

            const setHint = (text, warn = false) => {
                if (!mapHint) return;
                mapHint.textContent = text || defaultHint;
                mapHint.classList.toggle('is-warn', Boolean(warn));
            };

            const updateMapActionButtons = () => {
                const pt = parsePoint(latInput?.value, lngInput?.value);
                if (btnOpenMaps) {
                    if (pt) {
                        btnOpenMaps.href = `https://www.google.com/maps?q=${pt.lat.toFixed(6)},${pt.lng.toFixed(6)}`;
                        btnOpenMaps.style.display = 'inline-flex';
                    } else {
                        btnOpenMaps.href = '#';
                        btnOpenMaps.style.display = 'none';
                    }
                }
                if (btnClearPin) {
                    btnClearPin.style.display = pt ? 'inline-flex' : 'none';
                }
            };

            const syncMapPin = (latVal, lngVal, pan = true) => {
                const pt = parsePoint(latVal, lngVal);
                updateMapActionButtons();
                if (!map) return;
                if (!pt) {
                    if (marker) {
                        map.removeLayer(marker);
                        marker = null;
                    }
                    return;
                }
                if (marker) {
                    marker.setLatLng([pt.lat, pt.lng]);
                } else {
                    marker = L.marker([pt.lat, pt.lng], { draggable: true }).addTo(map);
                    marker.on('dragend', () => {
                        const pos = marker.getLatLng().wrap();
                        const newLat = pos.lat.toFixed(6);
                        const newLng = pos.lng.toFixed(6);
                        if (latInput) latInput.value = newLat;
                        if (lngInput) lngInput.value = newLng;
                        updateMapActionButtons();
                        updateProgress();
                        reverseGeocode(pos.lat, pos.lng, false);
                    });
                }
                if (pan) map.setView([pt.lat, pt.lng], Math.max(map.getZoom(), 16));
            };

            window.__gdsSyncReportMapPin = syncMapPin;

            const buildAddressString = (addr) => {
                if (!addr) return '';
                const parts = [];
                if (addr.road) {
                    const num = addr.house_number ? ` ${addr.house_number}` : '';
                    parts.push(`${addr.road}${num}`);
                }
                const area = addr.neighbourhood || addr.suburb || addr.residential || addr.quarter;
                if (area) parts.push(area);
                return parts.join(', ');
            };

            const reverseGeocode = async (lat, lng, missingOnly = false) => {
                const token = ++lookupToken;
                setHint('Buscando dirección y ciudad del punto seleccionado…');
                try {
                    const res = await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}&format=json&addressdetails=1&accept-language=es`);
                    if (token !== lookupToken) return;
                    const data = await res.json();
                    const addr = data && data.address ? data.address : {};
                    const road = buildAddressString(addr) || (data && data.display_name ? String(data.display_name).split(',').slice(0, 2).join(', ').trim() : '');
                    const city = addr.city || addr.town || addr.village || addr.municipality || addr.county || '';

                    if (direccionInput && road && (!missingOnly || !direccionInput.value.trim())) {
                        direccionInput.value = road;
                    }
                    if (ciudadInput && city && (!missingOnly || !ciudadInput.value.trim())) {
                        ciudadInput.value = city;
                    }
                    updateProgress();
                    if (road && city) {
                        setHint('');
                    } else {
                        setHint('Se fijó el punto. Revisa y completa la dirección y la ciudad.', true);
                    }
                } catch (_) {
                    if (token !== lookupToken) return;
                    setHint('Búsqueda no disponible. Revisa el pin y la dirección antes de guardar.', true);
                }
            };

            const buildClientQuery = (address, city) => {
                const street = String(address || '').trim();
                const town = String(city || '').trim();
                if (street.length < 3) return null;
                return (!town || street.toLowerCase().includes(town.toLowerCase())) ? street : `${street}, ${town}`;
            };

            const forwardGeocode = async (query, fillCity = false) => {
                if (!query) return;
                const token = ++lookupToken;
                setHint('Buscando la dirección en el mapa…');
                try {
                    const res = await fetch(`https://nominatim.openstreetmap.org/search?q=${encodeURIComponent(query)}&format=json&addressdetails=1&limit=3&countrycodes=mx&accept-language=es`);
                    if (token !== lookupToken) return;
                    const rows = await res.json();
                    const first = Array.isArray(rows) ? rows[0] : null;
                    const pt = first ? parsePoint(first.lat, first.lon) : null;
                    if (!pt) {
                        setHint('No se encontró la dirección. Revisa la ciudad o marca el punto en el mapa.', true);
                        return;
                    }
                    if (latInput) latInput.value = pt.lat.toFixed(6);
                    if (lngInput) lngInput.value = pt.lng.toFixed(6);
                    const addr = first.address || {};
                    const city = addr.city || addr.town || addr.village || addr.municipality || addr.county || '';
                    if (fillCity && ciudadInput && !ciudadInput.value.trim() && city) {
                        ciudadInput.value = city;
                    }
                    syncMapPin(pt.lat, pt.lng, true);
                    updateProgress();
                    setHint('');
                } catch (_) {
                    if (token !== lookupToken) return;
                    setHint('Búsqueda no disponible. Revisa el pin y la dirección antes de guardar.', true);
                }
            };

            const scheduleForwardLookup = () => {
                clearTimeout(forwardTimer);
                const query = buildClientQuery(direccionInput?.value, ciudadInput?.value);
                if (!query) {
                    setHint('');
                    return;
                }
                forwardTimer = setTimeout(() => {
                    forwardGeocode(query, !ciudadInput?.value?.trim());
                }, 700);
            };

            if (mapEl && window.L) {
                const initialPt = parsePoint(latInput?.value, lngInput?.value);
                map = L.map(mapEl).setView(initialPt ? [initialPt.lat, initialPt.lng] : [19.4326, -99.1332], initialPt ? 16 : 12);
                map.attributionControl.setPrefix(false);
                L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
                    maxZoom: 19,
                    attribution: 'Tiles &copy; Esri'
                }).addTo(map);
                if (initialPt) syncMapPin(initialPt.lat, initialPt.lng, true);

                map.on('click', (e) => {
                    const p = e.latlng.wrap();
                    const newLat = p.lat.toFixed(6);
                    const newLng = p.lng.toFixed(6);
                    if (latInput) latInput.value = newLat;
                    if (lngInput) lngInput.value = newLng;
                    syncMapPin(p.lat, p.lng, false);
                    updateProgress();
                    reverseGeocode(p.lat, p.lng, false);
                });
                setTimeout(() => map && map.invalidateSize(), 250);
            }

            updateMapActionButtons();

            [latInput, lngInput].forEach((inp) => {
                inp?.addEventListener('input', () => {
                    clearTimeout(forwardTimer);
                    syncMapPin(latInput?.value, lngInput?.value, true);
                });
            });

            [direccionInput, ciudadInput].forEach((inp) => {
                inp?.addEventListener('input', () => {
                    if (latInput) latInput.value = '';
                    if (lngInput) lngInput.value = '';
                    syncMapPin('', '', false);
                    scheduleForwardLookup();
                });
            });

            btnSearchMap?.addEventListener('click', () => {
                clearTimeout(forwardTimer);
                const query = buildClientQuery(direccionInput?.value, ciudadInput?.value);
                if (!query) {
                    setHint('Escribe al menos la calle o dirección antes de buscar en el mapa.', true);
                    return;
                }
                forwardGeocode(query, !ciudadInput?.value?.trim());
            });

            btnClearPin?.addEventListener('click', () => {
                clearTimeout(forwardTimer);
                lookupToken++;
                if (latInput) latInput.value = '';
                if (lngInput) lngInput.value = '';
                syncMapPin('', '', false);
                setHint('');
                updateProgress();
            });

            // Autocompletado de historial de clientes (cliente / dirección)
            const applyClientRow = (row) => {
                clearTimeout(forwardTimer);
                if (clienteInput) clienteInput.value = row.cliente || '';
                if (direccionInput) direccionInput.value = row.direccion || '';
                if (ciudadInput) ciudadInput.value = row.ciudad || '';
                if (telefonoInput) telefonoInput.value = row.cliente_telefono || '';
                if (contactoInput) contactoInput.value = row.cliente_contacto || '';

                const saved = parsePoint(row.lat, row.lng);
                if (latInput) latInput.value = saved ? saved.lat.toFixed(6) : '';
                if (lngInput) lngInput.value = saved ? saved.lng.toFixed(6) : '';
                syncMapPin(saved ? saved.lat : '', saved ? saved.lng : '', true);
                updateProgress();

                if (!saved) {
                    const q = buildClientQuery(row.direccion, row.ciudad);
                    if (q) forwardGeocode(q, !String(row.ciudad || '').trim());
                    else setHint('Completa la dirección o selecciona el punto en el mapa.', true);
                } else if (!row.ciudad || !row.direccion) {
                    reverseGeocode(saved.lat, saved.lng, true);
                } else {
                    setHint('');
                }
            };

            const setupClientAutocomplete = (inputEl, menuEl, field) => {
                if (!inputEl || !menuEl || !window.CLIENT_SUGGESTIONS_URL) return;
                let timer = null;
                let reqSeq = 0;

                const closeMenu = () => {
                    menuEl.classList.remove('is-open');
                    menuEl.innerHTML = '';
                };

                inputEl.addEventListener('input', () => {
                    clearTimeout(timer);
                    const q = inputEl.value.trim();
                    if (q.length < 2) {
                        closeMenu();
                        return;
                    }
                    timer = setTimeout(async () => {
                        const seq = ++reqSeq;
                        try {
                            const url = `${window.CLIENT_SUGGESTIONS_URL}?field=${encodeURIComponent(field)}&q=${encodeURIComponent(q)}`;
                            const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
                            if (!res.ok || seq !== reqSeq) return;
                            const payload = await res.json();
                            const items = Array.isArray(payload.items) ? payload.items : [];
                            if (!items.length) {
                                closeMenu();
                                return;
                            }
                            menuEl.innerHTML = '';
                            items.forEach((row) => {
                                const btn = document.createElement('button');
                                btn.type = 'button';
                                btn.className = 'g-client-suggestion-item';
                                const title = document.createElement('span');
                                title.className = 'g-client-suggestion-title';
                                title.textContent = row.cliente || 'Cliente';
                                const sub = document.createElement('span');
                                sub.className = 'g-client-suggestion-sub';
                                const place = [row.direccion, row.ciudad].filter(Boolean).join(', ');
                                sub.textContent = place || 'Sin dirección registrada';
                                btn.appendChild(title);
                                btn.appendChild(sub);
                                btn.addEventListener('mousedown', (e) => {
                                    e.preventDefault();
                                    closeMenu();
                                    applyClientRow(row);
                                });
                                menuEl.appendChild(btn);
                            });
                            menuEl.classList.add('is-open');
                        } catch (_) {
                            closeMenu();
                        }
                    }, 350);
                });

                inputEl.addEventListener('blur', () => setTimeout(closeMenu, 150));
                inputEl.addEventListener('keydown', (e) => {
                    if (e.key === 'Escape') closeMenu();
                });
            };

            setupClientAutocomplete(clienteInput, $('#clienteSuggestions'), 'cliente');
            setupClientAutocomplete(direccionInput, $('#direccionSuggestions'), 'direccion');

            window.__gdsApplySurveyLocation = (latVal, lngVal, direccion, ciudad) => {
                const saved = parsePoint(latVal, lngVal);
                if (saved) {
                    if (latInput) latInput.value = saved.lat.toFixed(6);
                    if (lngInput) lngInput.value = saved.lng.toFixed(6);
                    syncMapPin(saved.lat, saved.lng, true);
                    if (!direccion || !ciudad) reverseGeocode(saved.lat, saved.lng, true);
                } else {
                    syncMapPin('', '', false);
                    const q = buildClientQuery(direccion, ciudad);
                    if (q) forwardGeocode(q, !String(ciudad || '').trim());
                }
            };
        })();

        // Helper de compresión de imagen
        const compressImage = (file, maxWidth = 1280, maxHeight = 1280, quality = 0.7) => {
            return new Promise((resolve) => {
                if (!file.type.startsWith('image/')) {
                    resolve(file);
                    return;
                }
                const reader = new FileReader();
                reader.onload = (e) => {
                    const img = new Image();
                    img.onload = () => {
                        let width = img.width;
                        let height = img.height;

                        if (width > height) {
                            if (width > maxWidth) {
                                height = Math.round((height * maxWidth) / width);
                                width = maxWidth;
                            }
                        } else {
                            if (height > maxHeight) {
                                width = Math.round((width * maxHeight) / height);
                                height = maxHeight;
                            }
                        }

                        const canvas = document.createElement('canvas');
                        canvas.width = width;
                        canvas.height = height;

                        const ctx = canvas.getContext('2d');
                        ctx.drawImage(img, 0, 0, width, height);

                        canvas.toBlob((blob) => {
                            if (!blob) {
                                resolve(file);
                                return;
                            }
                            const compressedFile = new File([blob], file.name, {
                                type: 'image/jpeg',
                                lastModified: Date.now()
                            });
                            if (compressedFile.size < file.size) {
                                resolve(compressedFile);
                            } else {
                                resolve(file);
                            }
                        }, 'image/jpeg', quality);
                    };
                    img.onerror = () => resolve(file);
                    img.src = e.target.result;
                };
                reader.onerror = () => resolve(file);
                reader.readAsDataURL(file);
            });
        };
        window.compressImage = compressImage;

        // Fotos (Modo estandar / Creacion de reporte)
        const handleLocalPhotosChange = async function(inputEl) {
            // Si estamos en pantalla de edicion en vivo, edit.html gestiona la subida en tiempo real
            if (window.IS_LIVE_EDIT_MODE) return;
            const files = Array.from(inputEl.files || []);
            if (!files.length) return;

            const label = document.querySelector('label[for="fotoInput"]') || inputEl;
            const originalText = label.textContent;
            label.textContent = "Comprimiendo fotos...";

            try {
                const compressedPromises = files.map(file => compressImage(file));
                const compressedFiles = await Promise.all(compressedPromises);

                selectedPhotos = [...selectedPhotos, ...compressedFiles].slice(0, 150);
                syncFileInput();
                renderPhotos();
            } finally {
                label.textContent = originalText;
                inputEl.value = '';
            }
        };

        $('#fotoInput')?.addEventListener('change', function() { handleLocalPhotosChange(this); });
        $('#cameraInput')?.addEventListener('change', function() { handleLocalPhotosChange(this); });

        document.addEventListener('click', (e) => {
            const documentBtn = e.target.closest('[data-photo-document]');
            const backupBtn = e.target.closest('[data-photo-backup]');
            const discardBtn = e.target.closest('[data-photo-discard]');
            if (documentBtn) {
                e.preventDefault();
                window.setReportPhotoState(parseInt(documentBtn.dataset.photoDocument, 10), 'document');
            } else if (backupBtn) {
                e.preventDefault();
                window.setReportPhotoState(parseInt(backupBtn.dataset.photoBackup, 10), 'backup');
            } else if (discardBtn) {
                e.preventDefault();
                window.setReportPhotoState(parseInt(discardBtn.dataset.photoDiscard, 10), 'discard');
            }
        });

        // Fallas - MULTI-SELECT
        let selectedFallas = new Set();
        window.__fallaSet = selectedFallas;

        const updateFallaCounter = () => {
            const count = selectedFallas.size;
            const counter = $('#fallaCount');
            if (counter) {
                counter.textContent = count === 0
                    ? '0 seleccionadas'
                    : `${count} seleccionada${count > 1 ? 's' : ''}`;
                counter.style.color = count > 0 ? '#3ce88a' : 'var(--muted)';
            }
        };

        const renderFallas = (filter = '') => {
            const fGrid = $('#fallaGrid');
            if (!fGrid) return;
            fGrid.innerHTML = '';
            
            const filtered = FALLAS.filter(f => 
                f.title.toLowerCase().includes(filter.toLowerCase()) || 
                f.desc.toLowerCase().includes(filter.toLowerCase())
            );

            if (filtered.length === 0) {
                fGrid.innerHTML = '<div class="photo-empty">No se encontraron fallas que coincidan</div>';
                return;
            }

            filtered.forEach(f => {
                const isSelected = selectedFallas.has(f.title);
                const el = document.createElement('div');
                el.className = 'falla-pill' + (isSelected ? ' selected' : '');
                el.dataset.title = f.title;
                el.innerHTML = `
                    <div class="falla-icon-wrap">
                        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
                    </div>
                    <div class="falla-content">
                        <span class="falla-title">${f.title}</span>
                        <span class="falla-desc">${f.desc}</span>
                    </div>
                    <div class="falla-check">
                        <svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                    </div>
                `;
                el.onclick = () => {
                    if (selectedFallas.has(f.title)) {
                        selectedFallas.delete(f.title);
                        el.classList.remove('selected');
                    } else {
                        selectedFallas.add(f.title);
                        el.classList.add('selected');
                    }
                    updateFallaCounter();
                };
                fGrid.appendChild(el);
            });
        };

        const applyFallaSelection = () => {
            const arr = Array.from(selectedFallas);
            const label = $('#fallaLabel');
            const hidden = $('#fallaHidden');
            if (!label || !hidden) return;

            if (arr.length === 0) {
                label.textContent = 'Seleccionar...';
                hidden.value = '';
            } else if (arr.length === 1) {
                label.textContent = arr[0];
                hidden.value = arr[0];
            } else {
                label.textContent = `${arr.length} fallas seleccionadas`;
                hidden.value = JSON.stringify(arr);
            }

            // Show "otras" box if any selected item needs specification
            const needsSpec = arr.some(t => t.includes('Otros') || t.includes('telefónica'));
            const boxOtra = $('#boxOtraFalla');
            if (boxOtra) boxOtra.style.display = needsSpec ? 'block' : 'none';

            closeModal();
            updateProgress();
        };

        const syncFallaHiddenInput = () => {
            const arr = Array.from(selectedFallas);
            const hidden = $('#fallaHidden');
            if (!hidden) return;

            if (arr.length === 0) {
                hidden.value = '';
            } else if (arr.length === 1) {
                hidden.value = arr[0];
            } else {
                hidden.value = JSON.stringify(arr);
            }
        };

        $('#fallaSearch')?.addEventListener('input', (e) => {
            renderFallas(e.target.value);
        });

        $('#btnFalla')?.addEventListener('click', () => {
            $('#fallaSearch').value = '';
            renderFallas();
            updateFallaCounter();
            openModal('modalFallas');
        });

        $('#btnFallasConfirm')?.addEventListener('click', applyFallaSelection);

        $('#btnFallasClear')?.addEventListener('click', () => {
            selectedFallas.clear();
            updateFallaCounter();
            // Visually deselect all visible pills
            document.querySelectorAll('#fallaGrid .falla-pill.selected').forEach(el => {
                el.classList.remove('selected');
            });
        });

        // Materiales
        $('#matAdd')?.addEventListener('click', () => {
            const val = $('#matSearch').value.trim();
            addMaterial(val);
            $('#matSearch').value = '';
        });
        $('#btnImportQuoteMaterials')?.addEventListener('click', importQuoteMaterials);
        $('#btnApplyQuoteMaterials')?.addEventListener('click', applyQuoteMaterials);

        // Visitas Dinámicas
        let visitaCount = document.querySelectorAll('.g-day-row').length || 1;
        $('#btnAddVisita')?.addEventListener('click', () => {
            const container = $('#visitasContainer');
            if (!container) return;

            visitaCount++;
            const row = document.createElement('div');
            row.className = 'g-day-row animate-in';
            row.dataset.index = visitaCount;

            row.innerHTML = `
                <input type="hidden" name="visita_id[]" value="">
                <div class="g-day-head">
                    <div style="display:flex;align-items:center;gap:8px;">
                        <i data-lucide="calendar" style="width:15px;height:15px;color:#5f6368;"></i>
                        <span class="g-day-label"><span class="visita-num">Día ${visitaCount} de visita</span></span>
                    </div>
                    <button type="button" class="btn-remove-visita" title="Eliminar visita"
                        style="width:26px;height:26px;border-radius:50%;border:1px solid #dadce0;background:#fff;color:#5f6368;display:flex;align-items:center;justify-content:center;cursor:pointer;transition:all .15s;"
                        onmouseover="this.style.background='rgba(47, 140, 255, .16)';this.style.color='#dceaff';this.style.borderColor='rgba(142, 197, 255, .38)';"
                        onmouseout="this.style.background='rgba(142, 197, 255, .10)';this.style.color='#dceaff';this.style.borderColor='rgba(142, 197, 255, .22)';">
                        <i data-lucide="x" style="width:14px;height:14px;"></i>
                    </button>
                </div>
                <div class="g-grid-3">
                    <div class="g-field" style="margin-bottom:0">
                        <label>Fecha programada <span class="req">*</span></label>
                        <input type="date" name="visita_fecha[]" class="g-input req visita-fecha-input" value="${new Date().toISOString().split('T')[0]}">
                    </div>
                    <div class="g-field" style="margin-bottom:0">
                        <label>Inicio programado <span class="req">*</span></label>
                        <input type="time" name="visita_inicio[]" class="g-input req visita-inicio-input">
                    </div>
                    <div class="g-field" style="margin-bottom:0">
                        <label>Fin programado <span class="req">*</span></label>
                        <input type="time" name="visita_fin[]" class="g-input req visita-fin-input">
                    </div>
                </div>
                <div class="g-field visit-personnel-field" style="margin:14px 0 0;">
                    <label>Personal de esta visita <span class="g-chip g-chip-opt" style="margin-left:6px;">Técnicos, proyectistas y soporte</span></label>
                    <button type="button" class="g-picker-btn btn picker visit-personnel-picker" data-role="visita">
                        <span>Seleccionar personal de la visita</span>
                        <i data-lucide="users" style="width:16px;color:#5f6368;"></i>
                    </button>
                    <div class="chips visit-personnel-chips" style="margin-top:8px;"></div>
                    <input type="hidden" name="visita_personal[]" class="visit-personnel-input">
                </div>
                <div class="g-field g-visit-driver-box">
                    <label class="g-visit-label-row">
                        <span class="g-visit-label-title">
                            <i data-lucide="car" style="width:14px;height:14px;color:var(--g-primary,#1a73e8);"></i>
                            Conductor de esta visita
                        </span>
                        <span class="g-chip g-chip-opt">Opcional</span>
                    </label>
                    <select name="visita_conductor_id[]" class="g-input visit-driver-select">
                        <option value="">Sin conductor asignado</option>
                    </select>
                    <p class="g-helper">Este identificador se comparte con Parque Vehicular para coordinar el traslado.</p>
                </div>
                <div class="g-field" style="margin:14px 0 0;">
                    <label>Colaboradores externos de esta visita</label>
                    <textarea name="visita_colaboradores_externos[]" class="g-textarea" style="min-height:80px;" placeholder="Nombre, empresa, contacto o función de apoyo"></textarea>
                </div>
            `;

            if (!window.CAN_ASSIGN_VISIT_PERSONNEL) {
                const visitPersonnelField = row.querySelector('.visit-personnel-field');
                if (visitPersonnelField) visitPersonnelField.remove();
            }
            container.appendChild(row);
            renderVisitChipsForRow(row);
            if (!document.querySelector('select[name="visita_conductor_id"]')) {
                row.querySelector('.visit-driver-select')?.closest('.g-field')?.remove();
            }
            populateDriverSelects(row);
            if (window.lucide) window.lucide.createIcons();
            updateProgress();
        });

        document.addEventListener('click', (e) => {
            if (e.target.closest('.btn-remove-visita')) {
                e.target.closest('.g-day-row').remove();
                // Renumber remaining visits
                const rows = document.querySelectorAll('.g-day-row');
                rows.forEach((r, i) => {
                    const num = r.querySelector('.visita-num');
                    if (num) num.textContent = `Día ${i + 1} de visita`;
                    r.dataset.index = i + 1;
                });
                visitaCount = rows.length;
                updateProgress();
            }
        });

        // Inputs forms changes to update progress bar
        document.addEventListener('input', (e) => {
            if (e.target.classList.contains('photo-desc-input')) {
                const idx = parseInt(e.target.dataset.index);
                photoDescriptions[idx] = e.target.value;
            }
            if (e.target.matches('input, textarea, select')) updateProgress();
        });

        // ===== AI Refinement =====
        window.refineField = async (id) => {
            const textarea = document.getElementById(id);
            const btn = document.querySelector(`[onclick="refineField('${id}')"]`);
            if (!textarea || !btn) return;

            const originalText = textarea.value.trim();
            if (!originalText) return alert("Escribe algo primero para poder refinarlo con IA.");

            const originalHtml = btn.innerHTML;
            btn.disabled = true;
            btn.innerHTML = '<i data-lucide="loader-2" class="animate-spin"></i> <span>Procesando...</span>';
            if (window.lucide) lucide.createIcons();

            try {
                const response = await fetch(window.AI_REFINE_URL || '/ai/refine', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRF-TOKEN': document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || window.CSRF_TOKEN || '',
                        'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || window.CSRF_TOKEN || ''
                    },
                    body: JSON.stringify({ text: originalText })
                });

                const raw = await response.text();
                if (raw.includes('<html')) {
                    throw new Error('Sesión expirada o respuesta HTML del servidor. Recarga la página e intenta de nuevo.');
                }
                const data = raw ? JSON.parse(raw) : {};
                if (!response.ok && !data.success) {
                    throw new Error(data.message || `Error HTTP ${response.status}`);
                }
                if (data.success) {
                    textarea.value = data.refined_text;
                    textarea.dispatchEvent(new Event('input', { bubbles: true }));
                    textarea.dispatchEvent(new Event('change', { bubbles: true }));
                    btn.innerHTML = '<i data-lucide="check" style="color: var(--ok);"></i> <span>Refinado</span>';
                    setTimeout(() => {
                        btn.innerHTML = originalHtml;
                        if (window.lucide) lucide.createIcons();
                        btn.disabled = false;
                    }, 2000);
                    updateProgress();
                } else {
                    throw new Error(data.message || 'Error al refinar');
                }
            } catch (err) {
                alert("Error de IA: " + err.message);
                btn.innerHTML = originalHtml;
                btn.disabled = false;
                if (window.lucide) lucide.createIcons();
            }
        };

        let currentAudioTarget = null;
        window.processAudioField = (id) => {
            const input = document.getElementById('audioInput');
            if (!input) return;
            currentAudioTarget = id;
            input.click();
        };

        document.getElementById('audioInput')?.addEventListener('change', async function(e) {
            if (!this.files.length || !currentAudioTarget) return;
            
            const file = this.files[0];
            const textarea = document.getElementById(currentAudioTarget);
            const btn = document.querySelector(`[onclick="processAudioField('${currentAudioTarget}')"]`);
            if (!textarea || !btn) return;

            const originalHtml = btn.innerHTML;
            btn.disabled = true;
            btn.innerHTML = '<i data-lucide="loader-2" class="animate-spin"></i> <span>Transcribiendo...</span>';
            if (window.lucide) lucide.createIcons();

            const formData = new FormData();
            formData.append('audio', file);

            try {
                const response = await fetch(window.AI_AUDIO_URL || '/ai/process-audio/', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'X-CSRF-TOKEN': document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || window.CSRF_TOKEN || '',
                        'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || window.CSRF_TOKEN || ''
                    },
                    body: formData
                });

                const raw = await response.text();
                if (raw.includes('<html')) {
                    throw new Error('Sesión expirada o respuesta HTML del servidor. Recarga la página e intenta de nuevo.');
                }
                const data = raw ? JSON.parse(raw) : {};
                if (!response.ok && !data.success) {
                    throw new Error(data.message || `Error HTTP ${response.status}`);
                }
                if (data.success) {
                    textarea.value = (textarea.value ? textarea.value + '\n\n' : '') + data.transcription;
                    textarea.dispatchEvent(new Event('input', { bubbles: true }));
                    textarea.dispatchEvent(new Event('change', { bubbles: true }));
                    btn.innerHTML = '<i data-lucide="check" style="color: var(--ok);"></i> <span>Listo</span>';
                    if (window.lucide) lucide.createIcons();
                    updateProgress();
                } else {
                    throw new Error(data.message || 'Error al procesar audio');
                }
            } catch (err) {
                alert("Error de Audio IA: " + err.message);
            } finally {
                setTimeout(() => {
                    btn.innerHTML = originalHtml;
                    btn.disabled = false;
                    if (window.lucide) lucide.createIcons();
                }, 2000);
                this.value = ''; // Reset input
                currentAudioTarget = null;
            }
        });

        // Form Interception for Offline Mode
        $('#formReporte')?.addEventListener('submit', async function (e) {
            updateHiddenInputs();
            syncFallaHiddenInput();
            saveDescriptionsFromDOM();
            syncPhotoMetaForSubmit();
            syncFileInput();

            const isLocalHost = ['127.0.0.1', 'localhost'].includes(window.location.hostname);
            if (!isLocalHost && !navigator.onLine && window.GDSStore && typeof window.GDSStore.saveDraft === 'function') {
                e.preventDefault();
                const formData = new FormData(this);
                const data = {};
                
                // Convert FormData to object for IndexedDB
                // Files remain as Blobs/Files which IndexedDB handles fine
                formData.forEach((value, key) => {
                    if (data[key]) {
                        if (!Array.isArray(data[key])) data[key] = [data[key]];
                        data[key].push(value);
                    } else {
                        data[key] = value;
                    }
                });

                try {
                    await window.GDSStore.saveDraft('reports', data);
                    alert("⚠️ Estás sin conexión. El reporte se ha guardado localmente en tu teléfono y se subirá automáticamente cuando vuelvas a tener señal.");
                    window.location.href = '/dashboard';
                } catch (err) {
                    console.error("Error al guardar borrador", err);
                    alert("Error al guardar el reporte localmente.");
                }
            }
        });

        // ===== Site Survey Preloading Logic =====
        const populateSurveyData = (data) => {
            if (!data) return;

            // 1. Basic Fields
            const inputCliente = $('input[name="cliente"]');
            if (inputCliente) inputCliente.value = data.cliente_nombre || '';

            const inputDireccion = $('[name="direccion"]');
            if (inputDireccion) inputDireccion.value = data.cliente_direccion || '';

            const inputCiudad = $('input[name="ciudad"]') || $('input[name="municipio"]');
            if (inputCiudad) inputCiudad.value = data.ciudad || '';

            const inputTelefono = $('input[name="cliente_telefono"]') || $('input[name="telefono"]');
            if (inputTelefono) inputTelefono.value = data.cliente_telefono || '';

            const inputContacto = $('input[name="cliente_contacto"]') || $('input[name="contacto"]');
            if (inputContacto) inputContacto.value = data.cliente_contacto || '';

            const inputLat = $('#lat');
            const inputLng = $('#lng');
            if (inputLat) inputLat.value = data.lat || '';
            if (inputLng) inputLng.value = data.lng || '';
            if (typeof window.__gdsApplySurveyLocation === 'function') {
                window.__gdsApplySurveyLocation(data.lat, data.lng, data.cliente_direccion, data.ciudad);
            }

            // 2. Personnel
            selections.proyectista.clear();
            if (data.proyectista) {
                selections.proyectista.add(data.proyectista);
            }

            selections.tecnicos.clear();
            if (data.tecnico_nombre) {
                String(data.tecnico_nombre).split(',').forEach(name => {
                    const clean = name.trim();
                    if (clean) selections.tecnicos.add(clean);
                });
            }

            selections.cotizado.clear();
            if (data.cotizador_nombre) {
                selections.cotizado.add(data.cotizador_nombre);
            }

            renderChips();
            updateHiddenInputs();

            // 3. Service Type
            if (typeof window.setTipo === 'function') {
                window.setTipo('Programado');
            }

            const descInput = document.getElementById('inst_descripcion');
            if (descInput && !descInput.value.trim()) {
                descInput.value = data.servicios_propuestos || data.descripcion || '';
            }

            const specInput = document.querySelector('input[name="inst_especificacion"]');
            if (specInput && !specInput.value.trim()) {
                specInput.value = data.titulo_proyecto || '';
            }

            const cotizacionInput = document.querySelector('input[name="cotizacion_numero"]');
            if (cotizacionInput && !cotizacionInput.value.trim() && data.id) {
                cotizacionInput.value = `Site Survey #${data.id}`;
            }

            const extrasInput = document.querySelector('[name="materiales_extras"]');
            if (extrasInput && !extrasInput.value.trim()) {
                extrasInput.value = data.materiales_sugeridos || (Array.isArray(data.materiales) ? data.materiales.join('\n') : '');
            }

            // 4. Materials
            const matList = document.getElementById('matList');
            if (matList) {
                // Clear existing materials
                const items = matList.querySelectorAll('.material-item');
                items.forEach(el => el.remove());
                matList.innerHTML = '<div class="photo-empty material-empty">No hay materiales agregados</div>';

                // Add preloaded materials
                if (data.materiales && data.materiales.length > 0) {
                    data.materiales.forEach(matName => {
                        if (typeof window.addMaterial === 'function') {
                            window.addMaterial(matName, 1);
                        }
                    });
                }
            }

            // 5. Info panel
            const infoBox = document.getElementById('preloadInfoBox');
            const surveyIdText = document.getElementById('preloadSurveyIdText');
            const clearBtn = document.getElementById('btnClearPreload');
            if (surveyIdText) surveyIdText.textContent = data.id;
            if (infoBox) infoBox.style.display = 'block';
            if (clearBtn) clearBtn.style.display = 'inline-flex';

            if (window.lucide) window.lucide.createIcons();
            updateProgress();
        };

        // ===== Custom Dropdown Interactive Logic =====
        const trigger = document.getElementById('customDropdownTrigger');
        const menu = document.getElementById('customDropdownMenu');
        const chevron = document.getElementById('customDropdownChevron');
        const hiddenInput = document.getElementById('preloadSurveySelect');
        const surveyIdInput = document.getElementById('surveyIdHidden');
        const label = document.getElementById('customDropdownLabel');

        if (trigger && menu) {
            trigger.addEventListener('click', (e) => {
                e.stopPropagation();
                const isOpen = menu.style.display === 'block';
                menu.style.display = isOpen ? 'none' : 'block';
                if (chevron) {
                    chevron.style.transform = isOpen ? 'rotate(0deg)' : 'rotate(180deg)';
                }
            });

            document.addEventListener('click', (e) => {
                if (!trigger.contains(e.target) && !menu.contains(e.target)) {
                    menu.style.display = 'none';
                    if (chevron) chevron.style.transform = 'rotate(0deg)';
                }
            });

            menu.querySelectorAll('.custom-dropdown-item').forEach(item => {
                item.addEventListener('click', function(e) {
                    e.stopPropagation();
                    const val = this.getAttribute('data-value');
                    
                    if (hiddenInput) {
                        hiddenInput.value = val;
                        if (surveyIdInput) surveyIdInput.value = val;
                        hiddenInput.dispatchEvent(new Event('change'));
                    }

                    if (label) {
                        if (val === "") {
                            label.textContent = "— Crear reporte independiente —";
                        } else {
                            const nameText = this.querySelector('span')?.textContent || '';
                            const dateText = this.querySelector('span:nth-child(2)')?.textContent || '';
                            label.textContent = `${nameText} (${dateText})`;
                        }
                    }

                    menu.querySelectorAll('.custom-dropdown-item').forEach(i => i.classList.remove('active'));
                    if (val !== "") this.classList.add('active');

                    menu.style.display = 'none';
                    if (chevron) chevron.style.transform = 'rotate(0deg)';
                });
            });
        }

        // ===== Survey Filter Logic (text + month) =====
        const filterSurveyOptions = () => {
            const searchVal = (document.getElementById('surveySearchText')?.value || '').toLowerCase().trim();
            const monthVal  = document.getElementById('surveyFilterMonth')?.value || '';
            const menuEl    = document.getElementById('customDropdownMenu');
            const countEl   = document.getElementById('surveyFilterCount');
            const pill      = document.getElementById('surveyFilterPill');
            if (!menuEl) return;

            const options = menuEl.querySelectorAll('.custom-dropdown-item.survey-option');
            const hasFilter = searchVal || monthVal;
            if (pill) pill.style.display = hasFilter ? 'flex' : 'none';

            let visible = 0;
            options.forEach(opt => {
                const matchText  = !searchVal || (opt.dataset.cliente || '').includes(searchVal);
                const matchMonth = !monthVal  || (opt.dataset.fecha || '') === monthVal;
                const show = matchText && matchMonth;
                opt.style.display = show ? 'flex' : 'none';
                if (show) visible++;
            });

            if (countEl && hasFilter) {
                countEl.textContent = `${visible} levantamiento${visible !== 1 ? 's' : ''} encontrado${visible !== 1 ? 's' : ''}`;
            }

            if (hiddenInput && hiddenInput.value) {
                const currentActive = menuEl.querySelector(`.custom-dropdown-item.survey-option[data-value="${hiddenInput.value}"]`);
                if (currentActive && currentActive.style.display === 'none') {
                    hiddenInput.value = '';
                    if (surveyIdInput) surveyIdInput.value = '';
                    if (label) label.textContent = "— Crear reporte independiente —";
                    menuEl.querySelectorAll('.custom-dropdown-item').forEach(i => i.classList.remove('active'));
                    hiddenInput.dispatchEvent(new Event('change'));
                }
            }
        };

        document.getElementById('surveySearchText')?.addEventListener('input', filterSurveyOptions);
        document.getElementById('surveyFilterMonth')?.addEventListener('change', filterSurveyOptions);
        document.getElementById('btnClearSurveyFilters')?.addEventListener('click', () => {
            const searchEl = document.getElementById('surveySearchText');
            const monthEl  = document.getElementById('surveyFilterMonth');
            if (searchEl) searchEl.value = '';
            if (monthEl)  monthEl.value  = '';
            filterSurveyOptions();
        });

        // Event listener for select changes
        hiddenInput?.addEventListener('change', async function() {
            const surveyId = this.value;
            if (surveyIdInput) surveyIdInput.value = surveyId || '';
            if (!surveyId) {
                const infoBox = document.getElementById('preloadInfoBox');
                const clearBtn = document.getElementById('btnClearPreload');
                if (infoBox) infoBox.style.display = 'none';
                if (clearBtn) clearBtn.style.display = 'none';
                return;
            }

            // Deshabilitar gatillo visualmente durante la carga
            if (trigger) trigger.style.opacity = '0.6';
            try {
                const response = await fetch(`/api/site-survey/${surveyId}`);
                const res = await response.json();
                if (res.success && res.data) {
                    populateSurveyData(res.data);
                } else {
                    alert("No se pudieron obtener los detalles de este levantamiento.");
                }
            } catch (err) {
                console.error("Error al obtener levantamiento:", err);
                alert("Error de comunicación al buscar datos del Site Survey.");
            } finally {
                if (trigger) trigger.style.opacity = '1';
            }
        });

        // Event listener for clear button
        document.getElementById('btnClearPreload')?.addEventListener('click', function() {
            if (hiddenInput) {
                hiddenInput.value = '';
                if (surveyIdInput) surveyIdInput.value = '';
                hiddenInput.dispatchEvent(new Event('change'));
            }
            
            if (label) label.textContent = "— Crear reporte independiente —";
            
            if (menu) {
                menu.querySelectorAll('.custom-dropdown-item').forEach(i => i.classList.remove('active'));
            }

            const infoBox = document.getElementById('preloadInfoBox');
            if (infoBox) infoBox.style.display = 'none';
            this.style.display = 'none';
        });

        // Trigger immediate preload if present in global window variable
        if (window.GDS_PRELOADED_SURVEY) {
            console.log("GDS: Preloading from GDS_PRELOADED_SURVEY", window.GDS_PRELOADED_SURVEY);
            const survey = window.GDS_PRELOADED_SURVEY;
            const materialsList = [];
            if (survey.materiales_sugeridos) {
                survey.materiales_sugeridos.split('\n').forEach(line => {
                    const l = line.trim().replace(/^[\s•\-\*]+/, '');
                    if (l) materialsList.push(l);
                });
            }
            const data = {
                id: survey.id,
                cliente_nombre: survey.cliente_nombre,
                cliente_direccion: survey.cliente_direccion,
                cliente_telefono: survey.cliente_telefono,
                cliente_contacto: survey.cliente_contacto,
                ciudad: survey.ciudad,
                lat: survey.lat,
                lng: survey.lng,
                proyectista: survey.proyectista,
                tecnico_nombre: survey.tecnico_nombre,
                cotizador_nombre: survey.cotizador_nombre,
                servicios_propuestos: survey.servicios_propuestos,
                descripcion: survey.descripcion,
                titulo_proyecto: survey.titulo_proyecto,
                materiales_sugeridos: survey.materiales_sugeridos,
                materiales: materialsList,
                photos: (survey.photos || []).map(p => ({
                    id: p.id,
                    path: `/storage/${p.path}`,
                    descripcion: p.descripcion
                }))
            };
            populateSurveyData(data);
        }

        updateProgress();
    };

    // Globales Window
    window.setTipo = (v) => {
        const hid = $('#tipoHidden');
        if (!hid) return;
        hid.value = v;
        $$('#tipoSegment .g-seg-btn, #tipoSegment .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.value === v));
        const boxP = $('#boxProgramado');
        const boxF = $('#boxFalla');
        if (boxP) boxP.style.display = (v === 'Programado') ? 'block' : 'none';
        if (boxF) boxF.style.display = (v === 'Falla') ? 'block' : 'none';
        updateProgress();
    };

    window.abrirCamara = () => {
        const cam = document.getElementById('cameraInput');
        if (cam) {
            cam.value = '';
            cam.click();
        } else {
            const input = document.getElementById('fotoInput');
            if (input) { input.value = ''; input.click(); }
        }
    };
    window.abrirGaleria = () => {
        const gal = document.getElementById('fotoInput');
        if (gal) {
            gal.value = '';
            gal.click();
        }
    };
    window.limpiarFotos = () => { 
        selectedPhotos = []; 
        photoDescriptions = []; 
        syncFileInput(); 
        const preview = document.getElementById('photosPreview');
        if (preview) preview.innerHTML = '<div class="photo-empty">Sin fotos todavía</div>';
        const count = document.getElementById('countFotos');
        if (count) count.textContent = '0';
        updateProgress();
    };
    window.scrollToTop = () => window.scrollTo({ top: 0, behavior: 'smooth' });
    window.goTo = (id) => {
        const el = document.getElementById(id);
        if (el) {
            const offset = 120; // Compensar sticky bar
            const bodyRect = document.body.getBoundingClientRect().top;
            const elementRect = el.getBoundingClientRect().top;
            const elementPosition = elementRect - bodyRect;
            const offsetPosition = elementPosition - offset;

            window.scrollTo({
                top: offsetPosition,
                behavior: 'smooth'
            });
        }
    };

    // Debounced Progress Update
    let progressTimer;
    const debouncedUpdate = () => {
        clearTimeout(progressTimer);
        progressTimer = setTimeout(updateProgress, 100);
    };

    // Boot
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    // Global helper: pre-populate selectedFallas from an existing DB value (comma-separated string)
    window.preloadFallas = (value) => {
        if (!value) return;
        const parts = value.split(',').map(s => s.trim()).filter(Boolean);
        parts.forEach(p => {
            if (p) window.__fallaSet?.add(p);
        });
        const label = document.getElementById('fallaLabel');
        if (label && parts.length > 0) {
            label.textContent = parts.length === 1 ? parts[0] : `${parts.length} fallas seleccionadas`;
        }
    };
})();
