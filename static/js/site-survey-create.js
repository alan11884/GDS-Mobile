/**
 * GDS - Site Survey Logic
 * Optimizado con Asistente IA, Guías de Levantamiento y Categoría de Fotos.
 */

(function() {
    console.log("GDS: Script site-survey-create.js inicializado.");
    let selectedPhotos = [];
    let photoSeq = 0;

    const ensurePhotoId = (file) => {
        if (!file) return '';
        if (!file.__gdsPhotoId) {
            Object.defineProperty(file, '__gdsPhotoId', {
                value: `photo-${Date.now()}-${photoSeq++}`,
                enumerable: false
            });
        }
        return file.__gdsPhotoId;
    };

    const photoKey = (file) => ensurePhotoId(file) || `${file.name || 'foto'}::${file.size || 0}::${file.lastModified || 0}`;

    const ensurePhotoState = (file) => {
        if (!file) return;
        if (typeof file.__gdsIncludeInDocument === 'undefined') file.__gdsIncludeInDocument = true;
        if (typeof file.__gdsDiscarded === 'undefined') file.__gdsDiscarded = false;
    };

    const isPhotoForDocument = (file) => {
        ensurePhotoState(file);
        return Boolean(file?.__gdsIncludeInDocument) && !Boolean(file?.__gdsDiscarded);
    };

    const collectPhotoDescriptions = () => {
        const values = new Map();
        document.querySelectorAll('#ssPreview .photo-item').forEach((card, index) => {
            const input = card.querySelector('.photo-desc');
            if (!input) return;
            const key = card.dataset.photoKey || String(index);
            values.set(key, input.value || '');
        });
        return values;
    };

    const collectPhotoStates = () => {
        const values = new Map();
        document.querySelectorAll('#ssPreview .photo-item').forEach((card, index) => {
            const key = card.dataset.photoKey || String(index);
            values.set(key, {
                include: card.dataset.includeDocument !== '0',
                discarded: card.dataset.discarded === '1'
            });
        });
        return values;
    };

    const escapeHTML = (value) => String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');

    const fieldValue = (nameOrId) => {
        const el = document.getElementById(nameOrId) || document.querySelector(`[name="${nameOrId}"]`);
        return (el?.value || '').trim();
    };

    const setWordText = (key, value, fallback) => {
        const node = document.querySelector(`[data-ss-word="${key}"]`);
        if (!node) return;
        const text = (value || '').trim();
        node.textContent = text || fallback;
        node.classList.toggle('ss-word-empty', !text);
    };

    const lineItems = (value) => String(value || '')
        .split(/\r?\n/)
        .map(line => line.trim().replace(/^[-•*]\s*/, ''))
        .filter(line => line && !/^---/.test(line))
        .slice(0, 10);

    const renderWordList = (key, value, fallback) => {
        const host = document.querySelector(`[data-ss-word-list="${key}"]`);
        if (!host) return;
        const items = lineItems(value);
        if (!items.length) {
            host.innerHTML = `<li class="ss-word-empty">${escapeHTML(fallback)}</li>`;
            return;
        }
        host.innerHTML = items.map(item => `<li>${escapeHTML(item)}</li>`).join('');
    };

    const updateWordPreview = () => {
        if (!document.getElementById('ssWordPreview')) return;

        const fecha = fieldValue('fecha');
        const horaInicio = fieldValue('hora_inicio');
        const horaFin = fieldValue('hora_fin');
        const fechaMeta = [
            fecha || '',
            horaInicio && horaFin ? `${horaInicio} - ${horaFin}` : ''
        ].filter(Boolean).join(' / ');

        setWordText('titulo', fieldValue('titulo_proyecto'), 'Titulo del proyecto pendiente');
        setWordText('cliente', fieldValue('cliente_nombre'), 'Cliente pendiente');
        setWordText('direccion', fieldValue('cliente_direccion'), 'Direccion pendiente');
        setWordText('fecha', fechaMeta, 'Fecha pendiente');
        setWordText('elaboro', fieldValue('elaboro_nombre') || fieldValue('proyectista'), 'Responsable pendiente');
        setWordText('asistentes', fieldValue('asistentes_levantamiento'), 'Pendiente');
        setWordText('ejecucion', fieldValue('personal_ejecucion'), 'Pendiente');
        setWordText('descripcion', fieldValue('descripcion'), 'La descripcion del levantamiento aparecera aqui.');
        renderWordList('materiales', fieldValue('materiales_sugeridos'), 'Los materiales apareceran aqui.');
        renderWordList('servicios', fieldValue('servicios_propuestos'), 'Los servicios apareceran aqui.');

        const photoHost = document.querySelector('[data-ss-word-photos]');
        if (photoHost) {
            const descriptions = collectPhotoDescriptions();
            const documentPhotos = selectedPhotos.filter(isPhotoForDocument);
            if (!documentPhotos.length) {
                photoHost.innerHTML = '<p class="ss-word-empty">Las fotografias y sus descripciones apareceran aqui.</p>';
            } else {
                const photos = documentPhotos.slice(0, 4).map((file, index) => {
                    const key = photoKey(file);
                    const url = URL.createObjectURL(file);
                    const caption = descriptions.get(key) || `Foto ${index + 1} / evidencia de levantamiento`;
                    return `
                        <div class="ss-word-photo">
                            <img src="${url}" alt="${escapeHTML(caption)}">
                            <span>${escapeHTML(caption)}</span>
                        </div>
                    `;
                }).join('');
                const more = documentPhotos.length > 4
                    ? `<p class="ss-word-empty" style="grid-column:1/-1;">+ ${documentPhotos.length - 4} foto(s) adicional(es) en el Word final.</p>`
                    : '';
                photoHost.innerHTML = photos + more;
            }
        }

        const diagramHost = document.querySelector('[data-ss-word-diagrams]');
        if (diagramHost) {
            const existing = Array.from(document.querySelectorAll('[data-existing-diagram]:not(.is-deleted)'))
                .map((card, index) => ({
                    kind: card.dataset.diagramKind || 'image',
                    src: card.querySelector('img')?.getAttribute('src') || '',
                    caption: card.querySelector('.diagram-existing-meta strong')?.textContent?.trim()
                        || `Plano ${index + 1}`,
                }));
            const selected = Array.from(document.querySelectorAll('.diagram-preview-card'))
                .map((card, index) => ({
                    kind: card.dataset.diagramKind || 'image',
                    src: card.querySelector('img')?.getAttribute('src') || '',
                    caption: card.querySelector('span')?.textContent?.trim()
                        || `Plano nuevo ${index + 1}`,
                }));
            const diagrams = existing.concat(selected).slice(0, 4);

            if (!diagrams.length) {
                diagramHost.innerHTML = '<p class="ss-word-empty">Los planos y diagramas apareceran aqui.</p>';
            } else {
                diagramHost.innerHTML = diagrams.map(item => item.kind === 'pdf'
                    ? `
                        <div class="ss-word-photo">
                            <div class="diagram-pdf-preview"><strong>PDF</strong><small>Documento adjunto</small></div>
                            <span>${escapeHTML(item.caption)}</span>
                        </div>
                    `
                    : `
                        <div class="ss-word-photo">
                            <img src="${item.src}" alt="${escapeHTML(item.caption)}">
                            <span>${escapeHTML(item.caption)}</span>
                        </div>
                    `).join('');
            }
        }
    };

    window.updateSiteSurveyWordPreview = updateWordPreview;

    let annotationState = null;

    const ensureAnnotationModal = () => {
        let modal = document.getElementById('photoAnnotationModal');
        if (modal) return modal;

        modal = document.createElement('div');
        modal.id = 'photoAnnotationModal';
        modal.className = 'photo-annotation-modal';
        modal.setAttribute('aria-hidden', 'true');
        modal.innerHTML = `
            <div class="photo-annotation-dialog" role="dialog" aria-modal="true" aria-label="Editor de anotaciones fotograficas">
                <div class="photo-annotation-head">
                    <div>
                        <strong>Anotar evidencia</strong>
                        <span>Marca trayectorias, equipos, puntos de instalacion u observaciones.</span>
                    </div>
                    <button type="button" class="photo-annotation-close" data-annotation-close aria-label="Cerrar">
                        <i data-lucide="x"></i>
                    </button>
                </div>
                <div class="photo-annotation-toolbar">
                    <button type="button" class="annotation-tool is-active" data-tool="pen"><i data-lucide="pencil"></i><span>Lapiz</span></button>
                    <button type="button" class="annotation-tool" data-tool="arrow"><i data-lucide="arrow-up-right"></i><span>Flecha</span></button>
                    <button type="button" class="annotation-tool" data-tool="rect"><i data-lucide="square"></i><span>Rectangulo</span></button>
                    <button type="button" class="annotation-tool" data-tool="text"><i data-lucide="type"></i><span>Texto</span></button>
                    <label class="annotation-control">Color <input type="color" id="annotationColor" value="#ff334d"></label>
                    <label class="annotation-control">Grosor <input type="range" id="annotationSize" min="2" max="18" value="5"></label>
                    <button type="button" class="annotation-action" data-annotation-undo><i data-lucide="undo-2"></i><span>Deshacer</span></button>
                    <button type="button" class="annotation-action" data-annotation-clear><i data-lucide="eraser"></i><span>Limpiar</span></button>
                </div>
                <div class="photo-annotation-stage">
                    <canvas id="photoAnnotationCanvas"></canvas>
                </div>
                <div class="photo-annotation-foot">
                    <button type="button" class="annotation-cancel" data-annotation-close>Cancelar</button>
                    <button type="button" class="annotation-save" data-annotation-save>
                        <i data-lucide="save"></i> Guardar anotaciones
                    </button>
                </div>
            </div>
        `;
        document.body.appendChild(modal);
        if (window.lucide) window.lucide.createIcons();
        return modal;
    };

    const canvasPoint = (canvas, event) => {
        const rect = canvas.getBoundingClientRect();
        const touch = event.touches?.[0] || event.changedTouches?.[0];
        const clientX = touch ? touch.clientX : event.clientX;
        const clientY = touch ? touch.clientY : event.clientY;
        return {
            x: ((clientX - rect.left) / rect.width) * canvas.width,
            y: ((clientY - rect.top) / rect.height) * canvas.height
        };
    };

    const redrawAnnotation = () => {
        if (!annotationState) return;
        const { canvas, ctx, baseImage, actions, previewAction } = annotationState;
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(baseImage, 0, 0, canvas.width, canvas.height);
        [...actions, previewAction].filter(Boolean).forEach(drawAnnotationAction);
    };

    const drawArrowHead = (ctx, fromX, fromY, toX, toY, size) => {
        const angle = Math.atan2(toY - fromY, toX - fromX);
        const headLength = Math.max(14, size * 4);
        ctx.beginPath();
        ctx.moveTo(toX, toY);
        ctx.lineTo(toX - headLength * Math.cos(angle - Math.PI / 6), toY - headLength * Math.sin(angle - Math.PI / 6));
        ctx.moveTo(toX, toY);
        ctx.lineTo(toX - headLength * Math.cos(angle + Math.PI / 6), toY - headLength * Math.sin(angle + Math.PI / 6));
        ctx.stroke();
    };

    const drawAnnotationAction = (action) => {
        if (!annotationState || !action) return;
        const { ctx } = annotationState;
        ctx.save();
        ctx.strokeStyle = action.color;
        ctx.fillStyle = action.color;
        ctx.lineWidth = action.size;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';

        if (action.type === 'pen' && action.points?.length) {
            ctx.beginPath();
            action.points.forEach((point, index) => {
                if (index === 0) ctx.moveTo(point.x, point.y);
                else ctx.lineTo(point.x, point.y);
            });
            ctx.stroke();
        }

        if (action.type === 'rect') {
            ctx.strokeRect(action.x, action.y, action.w, action.h);
        }

        if (action.type === 'arrow') {
            ctx.beginPath();
            ctx.moveTo(action.x1, action.y1);
            ctx.lineTo(action.x2, action.y2);
            ctx.stroke();
            drawArrowHead(ctx, action.x1, action.y1, action.x2, action.y2, action.size);
        }

        if (action.type === 'text') {
            const fontSize = Math.max(24, action.size * 5);
            ctx.font = `700 ${fontSize}px Arial, sans-serif`;
            ctx.textBaseline = 'top';
            ctx.lineWidth = Math.max(3, action.size);
            ctx.strokeStyle = 'rgba(0,0,0,.65)';
            ctx.strokeText(action.text, action.x, action.y);
            ctx.fillStyle = action.color;
            ctx.fillText(action.text, action.x, action.y);
        }

        ctx.restore();
    };

    const openPhotoAnnotation = (index) => {
        const file = selectedPhotos[index];
        if (!file) return;

        const modal = ensureAnnotationModal();
        const canvas = modal.querySelector('#photoAnnotationCanvas');
        const ctx = canvas.getContext('2d');
        const img = new Image();
        const url = URL.createObjectURL(file);

        img.onload = () => {
            const maxSide = 1600;
            let { width, height } = img;
            if (width > height && width > maxSide) {
                height = Math.round(height * maxSide / width);
                width = maxSide;
            } else if (height >= width && height > maxSide) {
                width = Math.round(width * maxSide / height);
                height = maxSide;
            }

            canvas.width = width;
            canvas.height = height;
            annotationState = {
                index,
                canvas,
                ctx,
                baseImage: img,
                actions: [],
                previewAction: null,
                currentTool: 'pen',
                drawing: false,
                start: null
            };
            redrawAnnotation();
            modal.classList.add('show');
            modal.setAttribute('aria-hidden', 'false');
            document.body.style.overflow = 'hidden';
            URL.revokeObjectURL(url);
        };
        img.onerror = () => {
            URL.revokeObjectURL(url);
            alert('No se pudo abrir esta imagen para anotarla.');
        };
        img.src = url;
    };

    const closePhotoAnnotation = () => {
        const modal = document.getElementById('photoAnnotationModal');
        if (modal) {
            modal.classList.remove('show');
            modal.setAttribute('aria-hidden', 'true');
        }
        annotationState = null;
        document.body.style.overflow = '';
    };

    const savePhotoAnnotation = () => {
        if (!annotationState) return;
        const original = selectedPhotos[annotationState.index];
        const id = ensurePhotoId(original);
        annotationState.canvas.toBlob((blob) => {
            if (!blob) return;
            const baseName = (original.name || `foto-${annotationState.index + 1}.jpg`).replace(/\.[^.]+$/, '');
            const annotated = new File([blob], `${baseName}-anotada.jpg`, {
                type: 'image/jpeg',
                lastModified: Date.now()
            });
            Object.defineProperty(annotated, '__gdsPhotoId', { value: id, enumerable: false });
            selectedPhotos[annotationState.index] = annotated;
            syncFileInput();
            closePhotoAnnotation();
            renderPhotos();
            updateProgress();
        }, 'image/jpeg', 0.88);
    };

    const bindAnnotationEvents = () => {
        document.addEventListener('click', (event) => {
            const annotateBtn = event.target.closest('[data-annotate-photo]');
            if (annotateBtn) {
                openPhotoAnnotation(Number(annotateBtn.dataset.annotatePhoto));
                return;
            }

            const toolBtn = event.target.closest('.annotation-tool[data-tool]');
            if (toolBtn && annotationState) {
                annotationState.currentTool = toolBtn.dataset.tool;
                document.querySelectorAll('.annotation-tool').forEach(btn => btn.classList.toggle('is-active', btn === toolBtn));
                return;
            }

            if (event.target.closest('[data-annotation-close]')) closePhotoAnnotation();
            if (event.target.closest('[data-annotation-save]')) savePhotoAnnotation();
            if (event.target.closest('[data-annotation-undo]') && annotationState) {
                annotationState.actions.pop();
                redrawAnnotation();
            }
            if (event.target.closest('[data-annotation-clear]') && annotationState) {
                annotationState.actions = [];
                annotationState.previewAction = null;
                redrawAnnotation();
            }
        });

        const pointerStart = (event) => {
            if (!annotationState || event.target.id !== 'photoAnnotationCanvas') return;
            event.preventDefault();
            const color = document.getElementById('annotationColor')?.value || '#ff334d';
            const size = Number(document.getElementById('annotationSize')?.value || 5);
            const point = canvasPoint(annotationState.canvas, event);
            annotationState.drawing = true;
            annotationState.start = point;

            if (annotationState.currentTool === 'text') {
                const text = prompt('Texto para colocar sobre la imagen:');
                annotationState.drawing = false;
                if (text && text.trim()) {
                    annotationState.actions.push({ type: 'text', text: text.trim(), x: point.x, y: point.y, color, size });
                    redrawAnnotation();
                }
                return;
            }

            if (annotationState.currentTool === 'pen') {
                annotationState.previewAction = { type: 'pen', points: [point], color, size };
            }
        };

        const pointerMove = (event) => {
            if (!annotationState?.drawing || event.target.id !== 'photoAnnotationCanvas') return;
            event.preventDefault();
            const point = canvasPoint(annotationState.canvas, event);
            const { currentTool, start } = annotationState;
            const color = document.getElementById('annotationColor')?.value || '#ff334d';
            const size = Number(document.getElementById('annotationSize')?.value || 5);

            if (currentTool === 'pen') {
                annotationState.previewAction.points.push(point);
            } else if (currentTool === 'rect') {
                annotationState.previewAction = { type: 'rect', x: start.x, y: start.y, w: point.x - start.x, h: point.y - start.y, color, size };
            } else if (currentTool === 'arrow') {
                annotationState.previewAction = { type: 'arrow', x1: start.x, y1: start.y, x2: point.x, y2: point.y, color, size };
            }
            redrawAnnotation();
        };

        const pointerEnd = (event) => {
            if (!annotationState?.drawing) return;
            event.preventDefault();
            annotationState.drawing = false;
            if (annotationState.previewAction) {
                annotationState.actions.push(annotationState.previewAction);
                annotationState.previewAction = null;
                redrawAnnotation();
            }
        };

        document.addEventListener('mousedown', pointerStart);
        document.addEventListener('mousemove', pointerMove);
        document.addEventListener('mouseup', pointerEnd);
        document.addEventListener('touchstart', pointerStart, { passive: false });
        document.addEventListener('touchmove', pointerMove, { passive: false });
        document.addEventListener('touchend', pointerEnd, { passive: false });
    };

    const syncPhotoDescriptionsForSubmit = () => {
        const form = document.getElementById('formSiteSurvey') || document.querySelector('form');
        if (!form) return;

        form.querySelectorAll('input[data-photo-meta-hidden="1"]').forEach((input) => input.remove());

        document.querySelectorAll('#ssPreview .photo-item').forEach((card) => {
            const input = card.querySelector('.photo-desc');
            if (!input) return;
            input.removeAttribute('name');

            [
                ['foto_descripcion', input.value || ''],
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

    let PEOPLE = {
        tecnicos: [],
        proyectista: [],
        cotizadores: [],
        asistentes: [],
        ejecucion: [],
        photos: {}
    };
    let selections = { tecnicos: new Set(), proyectista: new Set(), cotizadores: new Set(), asistentes: new Set(), ejecucion: new Set() };
    let currentRole = null;

    const $ = (s) => document.querySelector(s);
    const $$ = (s) => Array.from(document.querySelectorAll(s));

    const normalizePersonnelPayload = (payload) => {
        const grouped = {
            tecnicos: [],
            proyectista: [],
            cotizadores: [],
            asistentes: [],
            ejecucion: [],
            photos: {}
        };

        if (!Array.isArray(payload)) {
            grouped.tecnicos = payload?.tecnicos || [];
            grouped.proyectista = payload?.proyectista || payload?.proyectistas || [];
            grouped.cotizadores = payload?.cotizadores || payload?.cotizador || [];
            grouped.asistentes = payload?.asistentes || payload?.personal || [];
            grouped.ejecucion = payload?.ejecucion || payload?.personal || grouped.asistentes;
            grouped.photos = payload?.photos || {};
            return grouped;
        }

        payload.forEach((user) => {
            const name = (user.name || '').trim();
            if (!name) return;

            const role = String(user.role || '').toLowerCase();
            if (user.photo) grouped.photos[name] = user.photo;
            grouped.asistentes.push(name);
            grouped.ejecucion.push(name);

            if (['tecnico', 'tecnicos', 'technical'].includes(role)) {
                grouped.tecnicos.push(name);
            } else if (['proyectista', 'proyectistas', 'project'].includes(role)) {
                grouped.proyectista.push(name);
            } else if (['cotizador', 'cotizadores', 'quote', 'quoting'].includes(role)) {
                grouped.cotizadores.push(name);
            } else if (role === 'admin') {
                grouped.proyectista.push(name);
            }
        });

        return grouped;
    };

    const openModal = (id) => {
        const m = document.getElementById(id);
        if (m) {
            m.classList.add('show');
            m.setAttribute('aria-hidden', 'false');
            document.body.classList.toggle('personnel-picker-open', id === 'modalPeople');
            document.body.style.overflow = 'hidden';
        }
    };

    const closeModal = () => {
        $$('.modal').forEach(m => {
            m.classList.remove('show');
            m.setAttribute('aria-hidden', 'true');
        });
        document.body.classList.remove('personnel-picker-open');
        document.body.style.overflow = '';
    };

    const updateHiddenInputs = () => {
        const t = document.getElementById('tecnicosInput');
        const p = document.getElementById('proyectistaInput');
        const c = document.getElementById('cotizadoresInput');
        const a = document.getElementById('asistentesInput');
        const e = document.getElementById('ejecucionInput');

        if (t) t.value = Array.from(selections.tecnicos).join(',');
        if (p) p.value = Array.from(selections.proyectista).join(',');
        if (c) c.value = Array.from(selections.cotizadores).join(',');
        if (a) {
            const typedAttendees = a.value.split(',').map(v => v.trim()).filter(Boolean);
            typedAttendees.forEach(name => selections.asistentes.add(name));
            a.value = Array.from(selections.asistentes).join(', ');
        }
        if (e) {
            const typedExecution = e.value.split(',').map(v => v.trim()).filter(Boolean);
            typedExecution.forEach(name => selections.ejecucion.add(name));
            e.value = Array.from(selections.ejecucion).join(', ');
        }
        if (typeof updateProgress === 'function') updateProgress();
    };

    const renderChips = () => {
        const map = {
            tecnicos: { chips: 'chipsTecnicos', count: 'countTecnicos' },
            proyectista: { chips: 'chipsProyectista', count: 'countProyectista' },
            cotizadores: { chips: 'chipsCotizadores', count: 'countCotizadores' },
            asistentes: { chips: 'chipsAsistentes', count: 'countAsistentes' },
            ejecucion: { chips: 'chipsEjecucion', count: 'countEjecucion' }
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
                chip.innerHTML = `<span class="chip-name">${name}</span><button type="button" class="chip-remove" data-role="${role}" data-name="${name}" aria-label="Quitar ${name}">×</button>`;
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
            const isActive = selections[role].has(name);
            const card = document.createElement('label');
            card.className = `person-card ${isActive ? 'active' : ''}`;
            
            let roleLabel = "Personal";
            if (role === 'tecnicos') roleLabel = "Técnico";
            if (role === 'proyectista') roleLabel = "Proyectista";
            if (role === 'cotizadores') roleLabel = "Cotizador";
            if (role === 'asistentes') roleLabel = "Colaborador";
            if (role === 'ejecucion') roleLabel = "Ejecución";

            const photoUrl = PEOPLE.photos[name] || '';
            const initials = name
                .split(/\s+/)
                .filter(Boolean)
                .slice(0, 2)
                .map(part => part.charAt(0).toUpperCase())
                .join('') || 'G';
            const avatarMarkup = photoUrl
                ? `<img src="${photoUrl}" alt="${name}" onerror="this.onerror=null;this.outerHTML='<span class=&quot;avatar-initials&quot;>${initials}</span>';">`
                : `<span class="avatar-initials">${initials}</span>`;

            card.innerHTML = `
                <input type="checkbox" value="${name}" ${isActive ? 'checked' : ''} class="person-check" data-role="${role}" data-name="${name}" style="display:none;">
                <div class="selection-check">
                    <i data-lucide="check" style="width:14px; height:14px;"></i>
                </div>
                <div class="avatar-wrapper">
                    ${avatarMarkup}
                </div>
                <div style="display:flex; flex-direction:column; gap:2px;">
                    <span class="person-name">${name}</span>
                    <span class="person-role">${roleLabel}</span>
                </div>
            `;
            
            card.querySelector('input').onclick = (e) => {
                if (role === 'cotizadores' && e.target.checked) {
                    selections.cotizadores.clear();
                    $$('#peopleList .person-check').forEach(box => {
                        if (box !== e.target) {
                            box.checked = false;
                            box.closest('.person-card')?.classList.remove('active');
                        }
                    });
                }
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
            cotizadores: 'cotizador',
            asistentes: 'colaboradores del levantamiento',
            ejecucion: 'personal de ejecucion'
        };
        return titles[role] || 'personal';
    };

    const fetchPersonnel = async () => {
        try {
            const resp = await fetch(window.PERSONNEL_URL || '/api/personnel/');
            const data = await resp.json();
            PEOPLE = normalizePersonnelPayload(data);
            console.log("GDS: Personal cargado dinámicamente", PEOPLE);
        } catch (err) {
            console.error("GDS: Error al cargar personal", err);
        }
    };

    const setClientFieldValue = (name, value) => {
        const field = document.querySelector(`[name="${name}"]`);
        if (!field) return;
        field.value = value || '';
        field.dispatchEvent(new Event('input', { bubbles: true }));
        field.dispatchEvent(new Event('change', { bubbles: true }));
    };

    const setupClientHistory = () => {
        const input = document.querySelector('[data-client-history-input]');
        const panel = document.querySelector('[data-client-history-panel]');
        const clienteId = document.getElementById('clienteId') || document.querySelector('[name="cliente_id"]');
        if (!input || !panel) return;

        let controller = null;
        let timer = null;

        const hidePanel = () => {
            panel.hidden = true;
            panel.innerHTML = '';
        };

        const renderClients = (clients) => {
            if (!clients.length) {
                hidePanel();
                return;
            }

            panel.innerHTML = clients.map((cliente) => {
                return `
                    <button type="button" class="client-history-card"
                        data-client-id="${cliente.id}"
                        data-client-name="${escapeHTML(cliente.nombre)}"
                        data-client-address="${escapeHTML(cliente.direccion)}"
                        data-client-phone="${escapeHTML(cliente.telefono)}"
                        data-client-contact="${escapeHTML(cliente.contacto)}"
                        data-client-city="${escapeHTML(cliente.ciudad)}"
                        data-client-lat="${escapeHTML(cliente.lat || '')}"
                        data-client-lng="${escapeHTML(cliente.lng || '')}">
                        <span>
                            <span class="client-history-name">${escapeHTML(cliente.nombre)}</span>
                            <span class="client-history-meta">${escapeHTML([cliente.direccion, cliente.ciudad].filter(Boolean).join(', ') || 'Cliente registrado')}</span>
                        </span>
                        <span class="client-history-pill">${cliente.surveys_count ? `${cliente.surveys_count} site(s)` : 'Historial'}</span>
                    </button>
                `;
            }).join('');
            panel.hidden = false;
        };

        const searchClients = async () => {
            const query = input.value.trim();
            if (clienteId) clienteId.value = '';
            if (query.length < 2) {
                hidePanel();
                return;
            }

            if (controller) controller.abort();
            controller = new AbortController();

            try {
                const response = await fetch(`/api/site-survey/clientes/?q=${encodeURIComponent(query)}`, {
                    credentials: 'same-origin',
                    signal: controller.signal
                });
                const payload = await response.json();
                renderClients(payload.data || []);
            } catch (err) {
                if (err.name !== 'AbortError') console.warn('GDS: busqueda de clientes fallida', err);
            }
        };

        input.addEventListener('input', () => {
            clearTimeout(timer);
            timer = setTimeout(searchClients, 220);
        });

        input.addEventListener('focus', () => {
            if (input.value.trim().length >= 2) {
                clearTimeout(timer);
                timer = setTimeout(searchClients, 80);
            }
        });

        panel.addEventListener('click', (event) => {
            const card = event.target.closest('.client-history-card');
            if (!card) return;

            if (clienteId) clienteId.value = card.dataset.clientId || '';
            setClientFieldValue('cliente_nombre', card.dataset.clientName);
            setClientFieldValue('cliente_direccion', card.dataset.clientAddress);
            setClientFieldValue('cliente_telefono', card.dataset.clientPhone);
            setClientFieldValue('cliente_contacto', card.dataset.clientContact);
            setClientFieldValue('ciudad', card.dataset.clientCity);
            if (card.dataset.clientLat) setClientFieldValue('lat', card.dataset.clientLat);
            if (card.dataset.clientLng) setClientFieldValue('lng', card.dataset.clientLng);
            hidePanel();
            updateProgress();
        });

        document.addEventListener('click', (event) => {
            if (!event.target.closest('.client-history-field')) hidePanel();
        });
    };

    const setupAddressMapPicker = () => {
        const modal = document.getElementById('addressMapModal');
        const openBtn = document.getElementById('btnOpenAddressMap');
        const closeBtn = document.getElementById('btnCloseAddressMap');
        const cancelBtn = document.getElementById('btnCancelAddressMap');
        const saveBtn = document.getElementById('btnSaveAddressMap');
        const searchBtn = document.getElementById('btnAddressMapSearch');
        const currentBtn = document.getElementById('btnAddressUseCurrent');
        const searchInput = document.getElementById('addressMapSearch');
        const mapCanvas = document.getElementById('addressMapCanvas');
        const resolvedEl = document.getElementById('addressMapResolved');
        const coordsEl = document.getElementById('addressMapCoords');
        const accuracyEl = document.getElementById('addressMapAccuracy');
        const addressInput = document.querySelector('[data-location-address]') || document.querySelector('[name="cliente_direccion"]');
        const cityInput = document.querySelector('[name="ciudad"]');
        const latInput = document.getElementById('ssLat');
        const lngInput = document.getElementById('ssLng');

        if (!modal || !openBtn || !mapCanvas || !addressInput || !latInput || !lngInput) return;

        let map = null;
        let marker = null;
        let selectedLocation = null;

        const dispatchFieldEvents = (field) => {
            field?.dispatchEvent(new Event('input', { bubbles: true }));
            field?.dispatchEvent(new Event('change', { bubbles: true }));
        };

        const setGpsStatus = (message, color = 'var(--muted)') => {
            const status = document.getElementById('ssLocationStatus');
            if (!status) return;
            status.textContent = message;
            status.style.color = color;
        };

        const loadLeaflet = () => new Promise((resolve, reject) => {
            if (window.L) {
                resolve(window.L);
                return;
            }

            if (!document.querySelector('link[data-gds-leaflet]')) {
                const link = document.createElement('link');
                link.rel = 'stylesheet';
                link.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
                link.dataset.gdsLeaflet = 'true';
                document.head.appendChild(link);
            }

            const existingScript = document.querySelector('script[data-gds-leaflet]');
            if (existingScript) {
                existingScript.addEventListener('load', () => resolve(window.L), { once: true });
                existingScript.addEventListener('error', reject, { once: true });
                return;
            }

            const script = document.createElement('script');
            script.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
            script.dataset.gdsLeaflet = 'true';
            script.onload = () => resolve(window.L);
            script.onerror = () => reject(new Error('No se pudo cargar el mapa.'));
            document.body.appendChild(script);
        });

        const formatAddress = (data) => {
            const a = data?.address || {};
            const parts = [];
            if (a.road) parts.push(a.road + (a.house_number ? ` ${a.house_number}` : ''));
            const colonia = a.neighbourhood || a.suburb || a.residential || a.quarter;
            if (colonia) parts.push(`Col. ${colonia}`);
            const ciudad = a.city || a.town || a.village || a.municipality || a.county;
            if (ciudad) parts.push(ciudad);
            const estado = a.state || '';
            const cp = a.postcode || '';
            if (estado || cp) parts.push([estado, cp].filter(Boolean).join(' '));
            return {
                address: parts.join(', ') || data?.display_name || '',
                city: [ciudad, estado].filter(Boolean).join(', ')
            };
        };

        const updateSummary = ({ lat, lng, address, city, accuracy = null }) => {
            selectedLocation = { lat, lng, address: address || '', city: city || '', accuracy };
            if (coordsEl) coordsEl.textContent = `${Number(lat).toFixed(7)}, ${Number(lng).toFixed(7)}`;
            if (resolvedEl) resolvedEl.textContent = address || 'Punto seleccionado. Guarda para usar estas coordenadas.';
            if (accuracyEl) {
                accuracyEl.textContent = Number.isFinite(accuracy)
                    ? `+/- ${Math.round(accuracy)} m`
                    : 'Manual / aproximada';
            }
        };

        const reverseGeocode = async (lat, lng) => {
            try {
                if (resolvedEl) resolvedEl.textContent = 'Buscando direccion aproximada...';
                const response = await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=json&addressdetails=1`, {
                    headers: { 'User-Agent': 'GDS-Technical-Reporting-App' }
                });
                const data = await response.json();
                const parsed = formatAddress(data);
                updateSummary({
                    lat,
                    lng,
                    address: parsed.address,
                    city: parsed.city,
                    accuracy: selectedLocation?.accuracy ?? null
                });
            } catch (error) {
                console.warn('GDS: No se pudo resolver direccion del mapa', error);
                updateSummary({ lat, lng, address: '', city: '', accuracy: selectedLocation?.accuracy ?? null });
            }
        };

        const setMarker = async (lat, lng, zoom = 16, shouldReverse = true, accuracy = null) => {
            if (!map || !window.L) return;
            const point = [Number(lat), Number(lng)];
            if (!marker) {
                marker = window.L.marker(point, { draggable: true }).addTo(map);
                marker.on('dragend', () => {
                    const pos = marker.getLatLng();
                    reverseGeocode(pos.lat, pos.lng);
                });
            } else {
                marker.setLatLng(point);
            }
            map.setView(point, zoom);
            updateSummary({
                lat: point[0],
                lng: point[1],
                address: addressInput.value.trim(),
                city: cityInput?.value.trim() || '',
                accuracy
            });
            if (shouldReverse) await reverseGeocode(point[0], point[1]);
        };

        const useCurrentLocation = () => {
            if (!navigator.geolocation) {
                if (resolvedEl) resolvedEl.textContent = 'Este dispositivo no soporta geolocalizacion.';
                return;
            }

            const TARGET_ACCURACY_M = 10;
            const CAPTURE_WINDOW_MS = 12000;
            let bestPosition = null;
            let sampleCount = 0;
            let watchId = null;
            let finished = false;

            const finish = async () => {
                if (finished) return;
                finished = true;
                if (watchId !== null) navigator.geolocation.clearWatch(watchId);
                if (currentBtn) currentBtn.disabled = false;

                if (!bestPosition) {
                    if (resolvedEl) resolvedEl.textContent = 'No se obtuvo una lectura GPS. Intenta en exterior o activa ubicacion precisa.';
                    if (accuracyEl) accuracyEl.textContent = 'Sin lectura';
                    return;
                }

                const { latitude, longitude, accuracy } = bestPosition.coords;
                await setMarker(latitude, longitude, 18, true, accuracy);
                setGpsStatus(`Ubicacion GPS lista para guardar (+/-${Math.round(accuracy)}m).`, 'var(--ok)');
            };

            if (currentBtn) currentBtn.disabled = true;
            if (resolvedEl) resolvedEl.textContent = 'Obteniendo ubicacion precisa... mantente quieto unos segundos.';
            if (accuracyEl) accuracyEl.textContent = 'Calculando...';

            const timeoutId = setTimeout(finish, CAPTURE_WINDOW_MS);

            watchId = navigator.geolocation.watchPosition(
                (pos) => {
                    const { latitude, longitude, accuracy } = pos.coords || {};
                    if (!Number.isFinite(latitude) || !Number.isFinite(longitude) || !Number.isFinite(accuracy)) return;
                    sampleCount += 1;

                    if (!bestPosition || accuracy < bestPosition.coords.accuracy) {
                        bestPosition = pos;
                    }

                    const bestAccuracy = Math.round(bestPosition.coords.accuracy);
                    if (accuracyEl) accuracyEl.textContent = `+/- ${bestAccuracy} m`;
                    if (resolvedEl) resolvedEl.textContent = `Afinando GPS... ${sampleCount} lectura(s), mejor precision +/-${bestAccuracy}m.`;

                    if (bestPosition.coords.accuracy <= TARGET_ACCURACY_M && sampleCount >= 2) {
                        clearTimeout(timeoutId);
                        finish();
                    }
                },
                (err) => {
                    clearTimeout(timeoutId);
                    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
                    if (currentBtn) currentBtn.disabled = false;
                    const message = err.code === err.PERMISSION_DENIED
                        ? 'Permiso de ubicacion denegado. Activa permisos y ubicacion precisa.'
                        : 'No se pudo obtener GPS: ' + err.message;
                    if (resolvedEl) resolvedEl.textContent = message;
                    if (accuracyEl) accuracyEl.textContent = 'No disponible';
                    setGpsStatus(message, 'var(--danger)');
                },
                {
                    enableHighAccuracy: true,
                    timeout: CAPTURE_WINDOW_MS,
                    maximumAge: 0
                }
            );
        };

        const searchLocation = async () => {
            const query = (searchInput?.value || addressInput.value || '').trim();
            if (!query) {
                if (resolvedEl) resolvedEl.textContent = 'Escribe una direccion o toca un punto en el mapa.';
                return;
            }

            if (searchBtn) searchBtn.disabled = true;
            if (resolvedEl) resolvedEl.textContent = 'Buscando ubicacion...';

            try {
                const cityHint = cityInput?.value ? `, ${cityInput.value}` : '';
                const response = await fetch(`https://nominatim.openstreetmap.org/search?format=json&addressdetails=1&limit=1&q=${encodeURIComponent(query + cityHint)}`, {
                    headers: { 'User-Agent': 'GDS-Technical-Reporting-App' }
                });
                const results = await response.json();
                if (!results?.length) {
                    if (resolvedEl) resolvedEl.textContent = 'No se encontro una coincidencia. Intenta con colonia, ciudad o referencia.';
                    return;
                }
                const hit = results[0];
                const parsed = formatAddress(hit);
                await setMarker(Number(hit.lat), Number(hit.lon), 17, false);
                updateSummary({ lat: Number(hit.lat), lng: Number(hit.lon), address: parsed.address || hit.display_name, city: parsed.city });
            } catch (error) {
                console.warn('GDS: Error al buscar en mapa', error);
                if (resolvedEl) resolvedEl.textContent = 'No se pudo buscar la direccion. Revisa tu conexion e intenta de nuevo.';
            } finally {
                if (searchBtn) searchBtn.disabled = false;
            }
        };

        const openModal = async () => {
            modal.hidden = false;
            modal.setAttribute('aria-hidden', 'false');
            document.body.classList.add('address-map-open');
            if (searchInput) searchInput.value = addressInput.value.trim();

            try {
                const L = await loadLeaflet();
                if (!map) {
                    map = L.map(mapCanvas, { zoomControl: true });
                    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
                        attribution: 'Tiles &copy; Esri',
                        maxZoom: 19,
                        maxNativeZoom: 19
                    }).addTo(map);
                    map.on('click', (event) => setMarker(event.latlng.lat, event.latlng.lng, 17, true));
                }

                setTimeout(() => map.invalidateSize(), 120);
                const hasSavedLat = latInput.value.trim() !== '';
                const hasSavedLng = lngInput.value.trim() !== '';
                const lat = Number(latInput.value);
                const lng = Number(lngInput.value);
                if (hasSavedLat && hasSavedLng && Number.isFinite(lat) && Number.isFinite(lng)) {
                    await setMarker(lat, lng, 17, !addressInput.value.trim());
                } else {
                    const fallbackLat = 19.5438;
                    const fallbackLng = -96.9102;
                    await setMarker(fallbackLat, fallbackLng, 13, false);
                    selectedLocation = null;
                    if (coordsEl) coordsEl.textContent = 'Selecciona un punto';
                    if (accuracyEl) accuracyEl.textContent = 'Pendiente';
                    if (resolvedEl) resolvedEl.textContent = 'Busca una direccion o toca el mapa para colocar el marcador.';
                    if (addressInput.value.trim()) searchLocation();
                }
            } catch (error) {
                mapCanvas.innerHTML = '<div class="address-map-error">No se pudo cargar el mapa. Revisa la conexion a internet e intenta de nuevo.</div>';
                if (resolvedEl) resolvedEl.textContent = error.message || 'Mapa no disponible.';
            }
        };

        const closeModal = () => {
            modal.hidden = true;
            modal.setAttribute('aria-hidden', 'true');
            document.body.classList.remove('address-map-open');
        };

        openBtn.addEventListener('click', openModal);
        closeBtn?.addEventListener('click', closeModal);
        cancelBtn?.addEventListener('click', closeModal);
        searchBtn?.addEventListener('click', searchLocation);
        currentBtn?.addEventListener('click', useCurrentLocation);
        searchInput?.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                searchLocation();
            }
        });

        saveBtn?.addEventListener('click', () => {
            if (!selectedLocation) return;
            const { lat, lng, address, city } = selectedLocation;
            latInput.value = Number(lat).toFixed(7);
            lngInput.value = Number(lng).toFixed(7);
            if (address) addressInput.value = address;
            if (city && cityInput && !cityInput.value.trim()) cityInput.value = city;
            [latInput, lngInput, addressInput, cityInput].forEach(dispatchFieldEvents);
            if (typeof updateProgress === 'function') updateProgress();
            if (typeof updateWordPreview === 'function') updateWordPreview();
            setGpsStatus('Ubicacion guardada desde el mapa.', 'var(--ok)');
            closeModal();
        });

        modal.addEventListener('click', (event) => {
            if (event.target === modal) closeModal();
        });
    };

    const setupTimeMarkers = () => {
        const buttons = Array.from(document.querySelectorAll('[data-time-marker]'));
        if (!buttons.length) return;

        const formatDisplayTime = (value) => {
            const clean = String(value || '').trim();
            if (!clean) return '';
            const match = clean.match(/^(\d{1,2}):(\d{2})/);
            if (!match) return clean;
            return `${match[1].padStart(2, '0')}:${match[2]}`;
        };

        const currentTime = () => {
            const now = new Date();
            return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
        };

        const todayDate = () => {
            const now = new Date();
            const pad = n => String(n).padStart(2, '0');
            return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
        };

        // 1. Auto-fill fecha with today's date if empty
        const fechaInput = document.querySelector('[name="fecha"]');
        if (fechaInput && !fechaInput.value) {
            fechaInput.value = todayDate();
            fechaInput.dispatchEvent(new Event('input', { bubbles: true }));
            fechaInput.dispatchEvent(new Event('change', { bubbles: true }));
        }

        const updateButton = (button, value) => {
            const label = button.querySelector('[data-time-label]');
            const helper = button.querySelector('[data-time-helper]');
            const time = formatDisplayTime(value);
            const emptyLabel = button.dataset.emptyLabel || 'Marcar hora';
            const markedLabel = emptyLabel.replace('Marcar', '').trim() || 'Hora';
            const prettyMarkedLabel = markedLabel.charAt(0).toUpperCase() + markedLabel.slice(1);

            const isMarked = Boolean(time);
            button.classList.toggle('is-marked', isMarked);
            if (label) label.textContent = isMarked ? `${prettyMarkedLabel}: ${time}` : emptyLabel;
            if (helper) helper.textContent = isMarked ? 'Clic para cambiar o actualizar' : 'Tomará la hora actual';
        };

        const validateRange = () => {
            const start = document.querySelector('[name="hora_inicio"]')?.value || '';
            const end = document.querySelector('[name="hora_fin"]')?.value || '';
            const endBtn = document.querySelector('[data-time-marker="hora_fin"]');
            const endHelper = endBtn?.querySelector('[data-time-helper]');

            if (!start || !end || !endBtn || !endHelper) {
                if (endBtn) endBtn.classList.remove('needs-review');
                return;
            }
            const needsReview = end < start;
            endBtn.classList.toggle('needs-review', needsReview);
            if (needsReview) {
                endHelper.textContent = `${formatDisplayTime(end)} · ⚠️ anterior al inicio`;
            } else if (end) {
                endHelper.textContent = 'Clic para cambiar o actualizar';
            }
        };

        // Modal for changing time when already pressed
        const ensureTimeModal = () => {
            let modal = document.getElementById('gTimeModal');
            if (modal) return modal;

            modal = document.createElement('div');
            modal.id = 'gTimeModal';
            modal.className = 'g-time-modal';
            modal.innerHTML = `
                <div class="g-time-modal-dialog">
                    <div class="g-time-modal-head">
                        <div>
                            <h3 id="gTimeModalTitle">Cambiar horario</h3>
                            <small id="gTimeModalSubtitle" style="color:#9fb2ce;font-size:12px;">Hora registrada</small>
                        </div>
                        <button type="button" class="g-time-modal-close" id="gTimeModalClose">&times;</button>
                    </div>
                    <button type="button" class="g-time-modal-now-btn" id="gTimeModalNow">
                        <i data-lucide="refresh-cw" style="width:16px;height:16px;"></i>
                        <span>Tomar hora actual (<strong id="gTimeModalNowVal">--:--</strong>)</span>
                    </button>
                    <div class="g-time-modal-divider"><span>O ingresar hora manual</span></div>
                    <div class="g-time-modal-manual-row">
                        <input type="time" id="gTimeModalInput" class="g-time-modal-manual-input">
                        <button type="button" class="g-time-modal-save-btn" id="gTimeModalSave">Guardar</button>
                    </div>
                    <button type="button" class="g-time-modal-clear-btn" id="gTimeModalClear">🗑️ Limpiar / Borrar hora</button>
                </div>
            `;
            document.body.appendChild(modal);

            const closeModal = () => modal.classList.remove('is-open');
            modal.querySelector('#gTimeModalClose')?.addEventListener('click', closeModal);
            modal.addEventListener('click', (e) => {
                if (e.target === modal) closeModal();
            });

            return modal;
        };

        const openTimeModal = (fieldName, button) => {
            const input = document.querySelector(`[name="${fieldName}"]`);
            if (!input) return;

            const modal = ensureTimeModal();
            const titleEl = modal.querySelector('#gTimeModalTitle');
            const subEl = modal.querySelector('#gTimeModalSubtitle');
            const inputEl = modal.querySelector('#gTimeModalInput');
            const nowValEl = modal.querySelector('#gTimeModalNowVal');
            const nowBtn = modal.querySelector('#gTimeModalNow');
            const saveBtn = modal.querySelector('#gTimeModalSave');
            const clearBtn = modal.querySelector('#gTimeModalClear');

            const isInicio = fieldName === 'hora_inicio';
            if (titleEl) titleEl.textContent = isInicio ? 'Cambiar Hora de Inicio' : 'Cambiar Hora de Fin';
            const currVal = formatDisplayTime(input.value);
            if (subEl) subEl.textContent = currVal ? `Hora registrada: ${currVal}` : 'Sin hora registrada';
            if (inputEl) inputEl.value = currVal || currentTime();
            const nowTime = currentTime();
            if (nowValEl) nowValEl.textContent = nowTime;

            const applyTime = (val) => {
                input.value = val;
                input.dispatchEvent(new Event('input', { bubbles: true }));
                input.dispatchEvent(new Event('change', { bubbles: true }));
                updateButton(button, input.value);
                validateRange();
                if (typeof updateProgress === 'function') updateProgress();
                if (typeof updateWordPreview === 'function') updateWordPreview();
                if (window.lucide) lucide.createIcons();
                modal.classList.remove('is-open');
            };

            nowBtn.onclick = () => applyTime(currentTime());
            saveBtn.onclick = () => {
                if (inputEl && inputEl.value) {
                    applyTime(inputEl.value);
                }
            };
            clearBtn.onclick = () => applyTime('');

            modal.classList.add('is-open');
            if (window.lucide) lucide.createIcons();
            setTimeout(() => inputEl?.focus(), 50);
        };

        buttons.forEach((button) => {
            const fieldName = button.dataset.timeMarker;
            const input = document.querySelector(`[name="${fieldName}"]`);
            if (!input) return;

            updateButton(button, input.value);

            button.addEventListener('click', () => {
                if (!input.value) {
                    // Primer clic: marca la hora actual inmediatamente
                    input.value = currentTime();
                    input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.dispatchEvent(new Event('change', { bubbles: true }));
                    updateButton(button, input.value);
                    validateRange();
                    if (typeof updateProgress === 'function') updateProgress();
                    if (typeof updateWordPreview === 'function') updateWordPreview();
                    if (window.lucide) lucide.createIcons();
                } else {
                    // Volver a presionarlo: abre opciones para cambiar o actualizar
                    openTimeModal(fieldName, button);
                }
            });
        });

        validateRange();
    };

    const renderPhotos = () => {
        const preview = document.getElementById('ssPreview');
        const count = document.getElementById('ssCount');
        const template = document.getElementById('photoItemTemplate');
        if (!preview || !count || !template) return;

        const previousDescriptions = collectPhotoDescriptions();
        count.textContent = selectedPhotos.length;
        preview.innerHTML = '';

        if (selectedPhotos.length === 0) {
            preview.innerHTML = '<div class="photo-empty" style="grid-column: 1/-1; padding: 40px; text-align: center; border: 2px dashed var(--border); border-radius: 20px; color: var(--muted);">Sin fotos todavía</div>';
            updateWordPreview();
            return;
        }

        selectedPhotos.forEach((file, index) => {
            ensurePhotoState(file);
            const url = URL.createObjectURL(file);
            const clone = template.content.cloneNode(true);
            
            const card = clone.querySelector('.photo-item');
            const img = clone.querySelector('img');
            const descInput = clone.querySelector('.photo-desc');
            const key = photoKey(file);
            clone.querySelector('.photo-cat')?.closest('.field')?.remove();

            if (card) {
                card.dataset.photoKey = key;
                card.dataset.includeDocument = file.__gdsIncludeInDocument ? '1' : '0';
                card.dataset.discarded = file.__gdsDiscarded ? '1' : '0';
                card.classList.toggle('is-backup-only', !file.__gdsIncludeInDocument && !file.__gdsDiscarded);
                card.classList.toggle('is-discarded', file.__gdsDiscarded);
            }
            img.src = url;
            descInput.name = `foto_descripcion`;
            descInput.placeholder = `Descripción de foto #${index + 1}`;
            descInput.value = previousDescriptions.get(key) || '';

            // Agregar botón de remover (estilo dinámico para mantener el diseño premium)
            const removeBtn = document.createElement('button');
            removeBtn.type = 'button';
            removeBtn.className = 'photo-del';
            removeBtn.innerHTML = '✕';
            removeBtn.style = 'position: absolute; top: 18px; right: 18px; background: rgba(251, 113, 133, 0.9); color: white; border: none; width: 24px; height: 24px; border-radius: 50%; cursor: pointer; display: flex; align-items: center; justify-content: center; font-size: 12px; z-index: 10;';
            removeBtn.onclick = () => window.removeSSPhoto(index);
            card.style.position = 'relative';
            card.appendChild(removeBtn);

            const annotateBtn = document.createElement('button');
            annotateBtn.type = 'button';
            annotateBtn.className = 'photo-annotate';
            annotateBtn.dataset.annotatePhoto = String(index);
            annotateBtn.innerHTML = '<i data-lucide="pencil-ruler" style="width:14px;height:14px;"></i><span>Anotar</span>';
            card.appendChild(annotateBtn);

            const statePanel = document.createElement('div');
            statePanel.className = 'photo-state-panel';
            statePanel.innerHTML = `
                <div class="photo-state-status" data-photo-status>
                    ${file.__gdsDiscarded ? 'Descartada' : (file.__gdsIncludeInDocument ? 'Documento' : 'Respaldo')}
                </div>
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
            `;
            card.appendChild(statePanel);

            preview.appendChild(clone);
        });
        if (window.lucide) window.lucide.createIcons();
        updateWordPreview();
    };

    window.setSSPhotoState = (index, mode) => {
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
        updateProgress();
    };

    window.removeSSPhoto = (index) => {
        selectedPhotos.splice(index, 1);
        syncFileInput();
        renderPhotos();
        updateProgress();
    };

    const syncFileInput = () => {
        const input = document.getElementById('ssFotoInput');
        const dataTransfer = new DataTransfer();
        selectedPhotos.forEach(file => dataTransfer.items.add(file));
        input.files = dataTransfer.files;
    };

    const updateProgress = () => {
        const reqs = Array.from(document.querySelectorAll('input.req, select.req, textarea.req')).filter(el => {
            const box = el.closest('.conditional');
            if (box && box.style.display === 'none') return false;
            if (el.type === 'hidden') return true;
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
        const ring = document.getElementById('progressRingFill');
        if (fill) fill.style.width = `${pct}%`;
        if (text) text.textContent = `${pct}%`;
        if (ring) ring.style.strokeDashoffset = String(100 - pct);
        updateWordPreview();
    };

    // --- GUIAS TECNICAS ---
    window.addGuide = (category) => {
        const brainDump = document.getElementById('aiBrainDump');
        if (!brainDump) return;

        const guides = {
            'Networking': "\n--- REDES ---\n- Cantidad de APs/Switches:\n- Tipo de montaje (Muro/Plafón):\n- Punto de red disponible:\n- Racks existentes:\n",
            'CCTV': "\n--- VIDEOVIGILANCIA ---\n- Cantidad de cámaras:\n- Resolucion/Tecnología:\n- Altura de montaje:\n- Almacenamiento (Días):\n",
            'Infraestructura': "\n--- CANALIZACIÓN ---\n- Metros aproximados de tubería:\n- Tipo de tubería (Conduit/Pared delgada):\n- ¿Requiere perforaciones en concreto?:\n",
            'Seguridad': "\n--- CONTROL ACCESO ---\n- Tipo de puerta:\n- Método identificación (Biometría/Tarjeta):\n- Salida de emergencia:\n",
            'Cerco': "\n--- CERCO ELÉCTRICO ---\n- Metros lineales totales:\n- Altura del cerco (postes de 5 o 6 hilos):\n- ¿Tiene muros rectos, esquinas o desniveles?:\n- ¿Lugar propuesto para energizador y sirena?:\n- ¿Requiere varillas de tierra física (puesta a tierra)?:\n"
        };

        Object.assign(guides, {
            'CableadoEstructurado': "\n--- CABLEADO ESTRUCTURADO ---\n- Cantidad de nodos de voz/datos:\n- Categoria requerida (Cat6/Cat6A/fibra optica):\n- Racks, patch panels y organizadores requeridos:\n- Canalizacion o charola disponible:\n- Distancias aproximadas y rutas:\n- Certificacion o etiquetado requerido:\n",
            'Energia': "\n--- SISTEMAS DE ENERGIA ---\n- Requiere UPS, regulador o respaldo:\n- Capacidad/carga estimada de equipos:\n- Puesta a tierra existente:\n- Pararrayos o proteccion contra sobretensiones:\n- Tableros, circuitos o contactos dedicados:\n- Normativas o condiciones electricas del sitio:\n",
            'Telefonia': "\n--- TELEFONIA CONVENCIONAL, DIGITAL E IP ---\n- Cantidad de extensiones o usuarios:\n- Tipo de telefonia (analogica/VoIP/SIP):\n- Conmutador existente o requerido:\n- Troncales, enlaces SIP o lineas IP:\n- Integracion con red de datos:\n- Requerimientos de grabacion o IVR:\n",
            'Datacenter': "\n--- DATACENTER ---\n- Equipos a alojar (servidores/storage/switches):\n- Racks, PDUs y organizacion requerida:\n- Virtualizacion o almacenamiento requerido:\n- Respaldo, alta disponibilidad o continuidad:\n- Climatizacion y energia:\n- Seguridad fisica y monitoreo:\n",
            'PlantaExterior': "\n--- RED PUBLICA / PLANTA EXTERIOR ---\n- Tipo de enlace exterior requerido:\n- Trayectoria aerea o subterranea:\n- Postes, registros o canalizacion existente:\n- Cable autosoportado, fibra optica o cobre:\n- Distancia aproximada entre puntos:\n- Permisos, obra civil o cruces necesarios:\n",
            'Firewalls': "\n--- SEGURIDAD DE REDES / FIREWALLS ---\n- Usuarios y sedes a proteger:\n- Internet principal y respaldo:\n- VPN site-to-site o usuarios remotos:\n- Segmentacion de red/VLANs:\n- Filtrado de contenido o prevencion de intrusos:\n- Equipo actual y licenciamiento requerido:\n",
            'AlarmaIntrusion': "\n--- ALARMA DE INTRUSION Y PERIMETRAL ---\n- Areas o zonas a proteger:\n- Sensores de movimiento, contactos o barreras infrarrojas:\n- Panel de control existente o nuevo:\n- Sirenas, estrobos y teclado:\n- Monitoreo remoto o notificacion movil:\n- Integracion con cerco, CCTV o control de acceso:\n",
            'Incendios': "\n--- SISTEMAS CONTRA INCENDIOS ---\n- Areas a cubrir y tipo de riesgo:\n- Detectores de humo, temperatura o estaciones manuales:\n- Panel de deteccion existente o requerido:\n- Alarmas audiovisuales y sirenas:\n- Sistema de supresion requerido:\n- Normativas o requerimientos de proteccion civil:\n",
            'PacienteEnfermera': "\n--- SISTEMAS PACIENTE-ENFERMERA ---\n- Numero de camas, habitaciones o estaciones:\n- Tipo de llamada requerida:\n- Botones de asistencia y cancelacion:\n- Alertamiento visual y sonoro:\n- Intercomunicacion o monitoreo centralizado:\n- Integracion con red o sistemas hospitalarios:\n",
            'Radioenlaces': "\n--- RADIOENLACES ---\n- Punto A y punto B:\n- Distancia aproximada entre sitios:\n- Linea de vista disponible:\n- Ancho de banda requerido:\n- Tipo de enlace (punto a punto/multipunto):\n- Altura de mastil, torre o azotea:\n",
            'AmplificadoresCelular': "\n--- AMPLIFICADORES DE SENAL CELULAR ---\n- Operador(es) a mejorar:\n- Area interior/exterior sin cobertura:\n- Niveles actuales de senal:\n- Antena donadora y antenas interiores:\n- Distribuidores, cableado y repetidores requeridos:\n- Materiales que bloquean la senal:\n",
            'ControlAccesoVehicular': "\n--- CONTROL DE ACCESO PEATONAL Y VEHICULAR ---\n- Accesos peatonales y vehiculares a controlar:\n- Lectores biometricos, tarjetas o reconocimiento de placas:\n- Torniquetes, chapas, electroimanes o barreras:\n- Flujo de usuarios/vehiculos por dia:\n- Software de administracion requerido:\n- Integracion con CCTV, asistencia o alarmas:\n",
            'ControlAsistencia': "\n--- SISTEMAS DE CONTROL DE ASISTENCIA ---\n- Numero de empleados o usuarios:\n- Metodo de registro (biometria/facial/tarjeta/PIN):\n- Ubicacion de relojes checadores:\n- Horarios, turnos y reglas laborales:\n- Plataforma de administracion y reportes:\n- Integracion con control de acceso:\n"
        });

        brainDump.value += guides[category] || "";
        brainDump.focus();
    };

    const originalAddGuide = window.addGuide;
    const guideFieldSuggestions = {
        'Networking': {
            materiales: "--- REDES / NETWORKING ---\n- Access points segun cobertura requerida\n- Switch PoE / switch administrable\n- Patch cords y conectores RJ45\n- Rack, organizadores y patch panel si aplica\n- Cable UTP Cat6/Cat6A segun distancia",
            servicios: "--- REDES / NETWORKING ---\n- Levantamiento de cobertura y puntos de red\n- Instalacion y configuracion de APs/switches\n- Segmentacion de red, VLANs y pruebas de conectividad\n- Etiquetado y documentacion de puertos"
        },
        'CCTV': {
            materiales: "--- VIDEOVIGILANCIA ---\n- Camaras IP/TVI segun necesidad\n- NVR/DVR con capacidad de canales requerida\n- Disco duro para videovigilancia\n- Fuentes, conectores, cajas de registro y soportes\n- Cable UTP/coaxial y canalizacion necesaria",
            servicios: "--- VIDEOVIGILANCIA ---\n- Instalacion y orientacion de camaras\n- Configuracion de grabacion, usuarios y acceso remoto\n- Pruebas de vision nocturna, enfoque y angulo\n- Integracion con red o monitoreo central"
        },
        'Infraestructura': {
            materiales: "--- CANALIZACION / INFRAESTRUCTURA ---\n- Tuberia conduit / pared delgada / canaleta / charola\n- Cajas condulet, registros y accesorios\n- Abrazaderas, taquetes, tornilleria y soporteria\n- Guia, cableado y consumibles de instalacion",
            servicios: "--- CANALIZACION / INFRAESTRUCTURA ---\n- Trazo de rutas y preparacion de trayectoria\n- Instalacion de canalizacion y soporteria\n- Perforaciones, pasos y sellado segun sitio\n- Limpieza, etiquetado y entrega de ruta"
        },
        'Seguridad': {
            materiales: "--- CONTROL DE ACCESO ---\n- Lector biometrico, tarjeta, PIN o facial\n- Controladora de acceso\n- Electroiman, chapa electrica o contrachapa\n- Boton de salida, fuente y respaldo\n- Tarjetas, herrajes y cableado de control",
            servicios: "--- CONTROL DE ACCESO ---\n- Instalacion de lectores y cerraduras\n- Configuracion de usuarios, horarios y permisos\n- Pruebas de apertura, emergencia y respaldo\n- Integracion con software, CCTV o asistencia"
        },
        'Cerco': {
            materiales: "--- CERCO ELECTRICO ---\n- Energizador, bateria y gabinete\n- Postes, aisladores y alambre acerado\n- Sirena, estrobo y letreros de advertencia\n- Varillas y accesorios de tierra fisica\n- Cableado de alimentacion y control",
            servicios: "--- CERCO ELECTRICO ---\n- Instalacion de postes, hilos y aisladores\n- Montaje de energizador y sistema de alarma\n- Puesta a tierra y pruebas de voltaje\n- Configuracion de zonas y entrega operativa"
        },
        'CableadoEstructurado': {
            materiales: "--- CABLEADO ESTRUCTURADO ---\n- Cable UTP Cat6/Cat6A o fibra optica\n- Patch panel, keystones, placas y faceplates\n- Patch cords, organizadores y etiquetado\n- Rack/gabinete y accesorios de montaje\n- Canalizacion, charola o tuberia segun ruta",
            servicios: "--- CABLEADO ESTRUCTURADO ---\n- Tendido, remate y peinado de cableado\n- Certificacion/pruebas de enlaces\n- Etiquetado de nodos y documentacion\n- Ordenamiento de rack y patch panel"
        },
        'Energia': {
            materiales: "--- SISTEMAS DE ENERGIA ---\n- UPS/regulador segun carga requerida\n- Supresores, protecciones y contactos dedicados\n- Cable electrico, tuberia y centro de carga si aplica\n- Sistema de puesta a tierra y varillas\n- Gabinetes o tableros segun alcance",
            servicios: "--- SISTEMAS DE ENERGIA ---\n- Calculo basico de carga y respaldo\n- Instalacion de UPS, tierra fisica o protecciones\n- Adecuacion de circuitos dedicados\n- Pruebas de continuidad, polaridad y operacion"
        },
        'Telefonia': {
            materiales: "--- TELEFONIA CONVENCIONAL, DIGITAL E IP ---\n- Telefonos IP/analogicos segun usuario\n- Gateway, conmutador o licencias SIP\n- Cableado, patch cords y conectores\n- Fuentes PoE o adaptadores si aplica\n- Rack o accesorios de montaje",
            servicios: "--- TELEFONIA CONVENCIONAL, DIGITAL E IP ---\n- Instalacion y configuracion de extensiones\n- Programacion de troncales, IVR y grupos\n- Pruebas de llamadas internas/externas\n- Integracion con red y respaldo"
        },
        'Datacenter': {
            materiales: "--- DATACENTER ---\n- Rack, PDUs, organizadores y charolas\n- Servidores, almacenamiento o equipo de respaldo\n- UPS, sensores y monitoreo ambiental\n- Cableado estructurado y patch cords\n- Accesorios de seguridad fisica",
            servicios: "--- DATACENTER ---\n- Montaje y ordenamiento de rack\n- Instalacion de servidores/storage y respaldo\n- Configuracion basica de virtualizacion o continuidad\n- Pruebas de energia, red y disponibilidad"
        },
        'PlantaExterior': {
            materiales: "--- RED PUBLICA / PLANTA EXTERIOR ---\n- Cable autosoportado, fibra optica o cobre exterior\n- Herrajes, tensores, abrazaderas y registros\n- Tuberia, canalizacion subterranea o posteria\n- Cajas de empalme, mangas y accesorios\n- Identificacion y proteccion de cableado",
            servicios: "--- RED PUBLICA / PLANTA EXTERIOR ---\n- Tendido aereo/subterraneo de cableado\n- Empalmes, remates y pruebas de continuidad\n- Instalacion de registros, herrajes y soporteria\n- Documentacion de trayectoria y puntos"
        },
        'Firewalls': {
            materiales: "--- SEGURIDAD DE REDES / FIREWALLS ---\n- Firewall dimensionado por usuarios/ancho de banda\n- Licenciamiento de seguridad si aplica\n- Switches o accesorios de red necesarios\n- Rack, patch cords y cableado de interconexion\n- Respaldo electrico para equipo critico",
            servicios: "--- SEGURIDAD DE REDES / FIREWALLS ---\n- Configuracion de reglas, NAT, VPN y politicas\n- Segmentacion de red y filtrado de contenido\n- Pruebas de conectividad y seguridad\n- Documentacion de accesos y respaldo de configuracion"
        },
        'AlarmaIntrusion': {
            materiales: "--- ALARMA DE INTRUSION Y PERIMETRAL ---\n- Panel de alarma, teclado y bateria\n- Sensores de movimiento, contactos o barreras\n- Sirena, estrobo y comunicador\n- Cableado, resistencias y accesorios de montaje\n- Gabinete y fuente si aplica",
            servicios: "--- ALARMA DE INTRUSION Y PERIMETRAL ---\n- Instalacion y zonificacion de sensores\n- Programacion de panel, usuarios y notificaciones\n- Pruebas de disparo, armado y respaldo\n- Integracion con monitoreo remoto si aplica"
        },
        'Incendios': {
            materiales: "--- SISTEMAS CONTRA INCENDIOS ---\n- Panel de deteccion de incendio\n- Detectores de humo/temperatura\n- Estaciones manuales, sirenas y estrobos\n- Cable FPL, tuberia y accesorios\n- Modulos, fuentes y baterias segun alcance",
            servicios: "--- SISTEMAS CONTRA INCENDIOS ---\n- Instalacion de dispositivos y cableado FPL\n- Programacion de zonas y eventos\n- Pruebas funcionales de deteccion y alertamiento\n- Documentacion para revision operativa"
        },
        'PacienteEnfermera': {
            materiales: "--- SISTEMAS PACIENTE-ENFERMERA ---\n- Consola o central de enfermeria\n- Botones de llamado y cancelacion\n- Lamparas/indicadores de habitacion\n- Cableado, fuentes y accesorios de montaje\n- Modulos de intercomunicacion si aplica",
            servicios: "--- SISTEMAS PACIENTE-ENFERMERA ---\n- Instalacion de estaciones y botones de llamado\n- Configuracion de habitaciones, zonas y alertas\n- Pruebas de audio, visuales y tiempos de respuesta\n- Capacitacion basica de operacion"
        },
        'Radioenlaces': {
            materiales: "--- RADIOENLACES ---\n- Radios punto a punto o multipunto\n- Antenas, soportes, mastiles y herrajes\n- Cableado exterior, conectores y protecciones\n- Supresores de descarga y tierra fisica\n- Switch/PoE y gabinete si aplica",
            servicios: "--- RADIOENLACES ---\n- Validacion de linea de vista y alineacion\n- Instalacion de radios, antenas y mastiles\n- Configuracion de enlace y pruebas de throughput\n- Documentacion de IPs, SSID y credenciales"
        },
        'AmplificadoresCelular': {
            materiales: "--- AMPLIFICADORES DE SENAL CELULAR ---\n- Repetidor/amplificador compatible\n- Antena donadora exterior\n- Antenas interiores y distribuidores\n- Cable coaxial, conectores y soportes\n- Fuente, protecciones y accesorios",
            servicios: "--- AMPLIFICADORES DE SENAL CELULAR ---\n- Medicion de senal y ubicacion de antenas\n- Instalacion de repetidor, antenas y cableado\n- Ajuste para evitar oscilacion/interferencia\n- Pruebas de cobertura y calidad de llamada/datos"
        },
        'ControlAccesoVehicular': {
            materiales: "--- CONTROL DE ACCESO PEATONAL Y VEHICULAR ---\n- Lectores biometricos/tarjetas o LPR\n- Barrera vehicular, torniquete o cerradura\n- Controladora, fuente y respaldo\n- Botones, sensores y accesorios de seguridad\n- Cableado de datos/control y canalizacion",
            servicios: "--- CONTROL DE ACCESO PEATONAL Y VEHICULAR ---\n- Instalacion de barreras, lectores y controladoras\n- Configuracion de usuarios, permisos y horarios\n- Integracion con CCTV, asistencia o alarmas\n- Pruebas de apertura, cierre y emergencia"
        },
        'ControlAsistencia': {
            materiales: "--- SISTEMAS DE CONTROL DE ASISTENCIA ---\n- Reloj checador biometrico/facial/tarjeta\n- Fuente, respaldo y accesorios de montaje\n- Cableado de red o modulo de comunicacion\n- Licencia/plataforma de administracion si aplica\n- Tarjetas de proximidad si se requieren",
            servicios: "--- SISTEMAS DE CONTROL DE ASISTENCIA ---\n- Instalacion y puesta en red del equipo\n- Alta inicial de usuarios y reglas de horarios\n- Configuracion de reportes y permisos\n- Capacitacion basica para administracion"
        }
    };

    const materialSplitters = /\s*,\s*|\s+y\s+/i;

    const cleanMaterialItem = (value) => String(value || '')
        .trim()
        .replace(/^[-•*]\s*/, '')
        .replace(/[.;]\s*$/, '')
        .trim();

    const expandMaterialSuggestions = (text) => {
        const seen = new Set();
        return String(text || '')
            .split(/\r?\n/)
            .flatMap((line) => {
                const trimmed = line.trim();
                if (!trimmed) return [''];
                if (/^---.*---$/.test(trimmed)) {
                    seen.clear();
                    return [trimmed];
                }
                const item = cleanMaterialItem(trimmed);
                if (!item) return [];
                const parts = item
                    .split(materialSplitters)
                    .map(cleanMaterialItem)
                    .filter(part => part.length > 1);

                const expanded = (parts.length > 1 ? parts : [item])
                    .filter(part => {
                        const key = part.toLowerCase();
                        if (seen.has(key)) return false;
                        seen.add(key);
                        return true;
                    })
                    .map(part => `- ${part}`);
                return expanded;
            })
            .filter((line, index, lines) => line || (index > 0 && lines[index - 1]))
            .join('\n')
            .trim();
    };

    window.addGuide = (category) => {
        if (typeof originalAddGuide === 'function') originalAddGuide(category);

        const guide = guideFieldSuggestions[category];
        if (!guide) return;

        const appendToField = (fieldId, text) => {
            const field = document.getElementById(fieldId);
            if (!field || !text) return;
            const current = (field.value || '').trimEnd();
            field.value = `${current}${current ? '\n\n' : ''}${text.trim()}`;
            field.dispatchEvent(new Event('input', { bubbles: true }));
            field.dispatchEvent(new Event('change', { bubbles: true }));
        };

        appendToField('materiales_sugeridos', expandMaterialSuggestions(guide.materiales));
        appendToField('servicios_propuestos', guide.servicios);
    };

    const guideNotesSuggestions = {
        'Networking': "--- REDES / NETWORKING ---\n- Cantidad de APs/Switches:\n- Tipo de montaje (Muro/Plafon):\n- Punto de red disponible:\n- Racks existentes:\n- VLANs, segmentacion o requerimientos especiales:",
        'CCTV': "--- SISTEMAS DE VIDEOVIGILANCIA ---\n- Cantidad de camaras:\n- Tipo de camara (IP/analogica/PTZ/domo/bala):\n- Resolucion requerida:\n- Altura y tipo de montaje:\n- Dias de almacenamiento requeridos:\n- Monitoreo remoto o analiticos de video:",
        'Infraestructura': "--- CANALIZACION / INFRAESTRUCTURA ---\n- Metros aproximados de tuberia:\n- Tipo de tuberia (Conduit/Pared delgada/Charola):\n- Trayectoria interior/exterior:\n- Requiere perforaciones en concreto:\n- Condiciones de techo, muro o plafon:",
        'Seguridad': "--- CONTROL DE ACCESO ---\n- Tipo de acceso (peatonal/vehicular):\n- Tipo de puerta, porton o barrera:\n- Metodo de identificacion (biometria/tarjeta/PIN/placas):\n- Controladora o software requerido:\n- Salida de emergencia y botones de liberacion:",
        'Cerco': "--- CERCO ELECTRICO / PROTECCION PERIMETRAL ---\n- Metros lineales totales:\n- Altura del cerco (postes de 5 o 6 hilos):\n- Tiene muros rectos, esquinas o desniveles:\n- Lugar propuesto para energizador, sirena y bateria:\n- Requiere varillas de tierra fisica:",
        'CableadoEstructurado': "--- CABLEADO ESTRUCTURADO ---\n- Cantidad de nodos de voz/datos:\n- Categoria requerida (Cat6/Cat6A/fibra optica):\n- Racks, patch panels y organizadores requeridos:\n- Canalizacion o charola disponible:\n- Distancias aproximadas y rutas:\n- Certificacion o etiquetado requerido:",
        'Energia': "--- SISTEMAS DE ENERGIA ---\n- Requiere UPS, regulador o respaldo:\n- Capacidad/carga estimada de equipos:\n- Puesta a tierra existente:\n- Pararrayos o proteccion contra sobretensiones:\n- Tableros, circuitos o contactos dedicados:\n- Normativas o condiciones electricas del sitio:",
        'Telefonia': "--- TELEFONIA CONVENCIONAL, DIGITAL E IP ---\n- Cantidad de extensiones o usuarios:\n- Tipo de telefonia (analogica/VoIP/SIP):\n- Conmutador existente o requerido:\n- Troncales, enlaces SIP o lineas IP:\n- Integracion con red de datos:\n- Requerimientos de grabacion o IVR:",
        'Datacenter': "--- DATACENTER ---\n- Equipos a alojar (servidores/storage/switches):\n- Racks, PDUs y organizacion requerida:\n- Virtualizacion o almacenamiento requerido:\n- Respaldo, alta disponibilidad o continuidad:\n- Climatizacion y energia:\n- Seguridad fisica y monitoreo:",
        'PlantaExterior': "--- RED PUBLICA / PLANTA EXTERIOR ---\n- Tipo de enlace exterior requerido:\n- Trayectoria aerea o subterranea:\n- Postes, registros o canalizacion existente:\n- Cable autosoportado, fibra optica o cobre:\n- Distancia aproximada entre puntos:\n- Permisos, obra civil o cruces necesarios:",
        'Firewalls': "--- SEGURIDAD DE REDES / FIREWALLS ---\n- Usuarios y sedes a proteger:\n- Internet principal y respaldo:\n- VPN site-to-site o usuarios remotos:\n- Segmentacion de red/VLANs:\n- Filtrado de contenido o prevencion de intrusos:\n- Equipo actual y licenciamiento requerido:",
        'AlarmaIntrusion': "--- ALARMA DE INTRUSION Y PERIMETRAL ---\n- Areas o zonas a proteger:\n- Sensores de movimiento, contactos o barreras infrarrojas:\n- Panel de control existente o nuevo:\n- Sirenas, estrobos y teclado:\n- Monitoreo remoto o notificacion movil:\n- Integracion con cerco, CCTV o control de acceso:",
        'Incendios': "--- SISTEMAS CONTRA INCENDIOS ---\n- Areas a cubrir y tipo de riesgo:\n- Detectores de humo, temperatura o estaciones manuales:\n- Panel de deteccion existente o requerido:\n- Alarmas audiovisuales y sirenas:\n- Sistema de supresion requerido:\n- Normativas o requerimientos de proteccion civil:",
        'PacienteEnfermera': "--- SISTEMAS PACIENTE-ENFERMERA ---\n- Numero de camas, habitaciones o estaciones:\n- Tipo de llamada requerida:\n- Botones de asistencia y cancelacion:\n- Alertamiento visual y sonoro:\n- Intercomunicacion o monitoreo centralizado:\n- Integracion con red o sistemas hospitalarios:",
        'Radioenlaces': "--- RADIOENLACES ---\n- Punto A y punto B:\n- Distancia aproximada entre sitios:\n- Linea de vista disponible:\n- Ancho de banda requerido:\n- Tipo de enlace (punto a punto/multipunto):\n- Altura de mastil, torre o azotea:",
        'AmplificadoresCelular': "--- AMPLIFICADORES DE SENAL CELULAR ---\n- Operador(es) a mejorar:\n- Area interior/exterior sin cobertura:\n- Niveles actuales de senal:\n- Antena donadora y antenas interiores:\n- Distribuidores, cableado y repetidores requeridos:\n- Materiales que bloquean la senal:",
        'ControlAccesoVehicular': "--- CONTROL DE ACCESO PEATONAL Y VEHICULAR ---\n- Accesos peatonales y vehiculares a controlar:\n- Lectores biometricos, tarjetas o reconocimiento de placas:\n- Torniquetes, chapas, electroimanes o barreras:\n- Flujo de usuarios/vehiculos por dia:\n- Software de administracion requerido:\n- Integracion con CCTV, asistencia o alarmas:",
        'ControlAsistencia': "--- SISTEMAS DE CONTROL DE ASISTENCIA ---\n- Numero de empleados o usuarios:\n- Metodo de registro (biometria/facial/tarjeta/PIN):\n- Ubicacion de relojes checadores:\n- Horarios, turnos y reglas laborales:\n- Plataforma de administracion y reportes:\n- Integracion con control de acceso:"
    };

    const DEFAULT_TECHNICAL_GUIDES = [
        { key: 'Networking', nombre: 'Networking', icon: 'wifi' },
        { key: 'CCTV', nombre: 'Videovigilancia', icon: 'video' },
        { key: 'Infraestructura', nombre: 'Canalización', icon: 'layers' },
        { key: 'Seguridad', nombre: 'Control Acceso', icon: 'shield-check' },
        { key: 'Cerco', nombre: 'Cerco Eléctrico', icon: 'zap' },
        { key: 'CableadoEstructurado', nombre: 'Cableado Estructurado', icon: 'cable' },
        { key: 'Energia', nombre: 'Energía', icon: 'battery-charging' },
        { key: 'Telefonia', nombre: 'Telefonía IP', icon: 'phone' },
        { key: 'Datacenter', nombre: 'Datacenter', icon: 'database' },
        { key: 'PlantaExterior', nombre: 'Planta Exterior', icon: 'utility-pole' },
        { key: 'Firewalls', nombre: 'Firewalls', icon: 'shield' },
        { key: 'AlarmaIntrusion', nombre: 'Alarma Intrusión', icon: 'siren' },
        { key: 'Incendios', nombre: 'Contra Incendios', icon: 'flame' },
        { key: 'PacienteEnfermera', nombre: 'Paciente-Enfermera', icon: 'heart-pulse' },
        { key: 'Radioenlaces', nombre: 'Radioenlaces', icon: 'radio-tower' },
        { key: 'AmplificadoresCelular', nombre: 'Señal Celular', icon: 'signal' },
        { key: 'ControlAccesoVehicular', nombre: 'Acceso Vehicular', icon: 'door-open' },
        { key: 'ControlAsistencia', nombre: 'Control Asistencia', icon: 'scan-face' }
    ];
    const technicalGuideMeta = {};

    const escapeText = (value) => String(value || '').replace(/[&<>"']/g, char => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
    }[char]));

    const csrfToken = () => document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';

    const renderTechnicalGuides = (guides) => {
        const grids = document.querySelectorAll('[data-guides-grid]');
        if (!grids.length) return;

        Object.keys(technicalGuideMeta).forEach(key => delete technicalGuideMeta[key]);
        const cleanGuides = (guides && guides.length ? guides : DEFAULT_TECHNICAL_GUIDES).filter(Boolean);
        cleanGuides.forEach(guide => {
            technicalGuideMeta[guide.key] = guide;
        });

        grids.forEach(grid => {
            grid.innerHTML = cleanGuides.map(guide => `
                <button type="button" class="g-guide-btn btn btn-outline ai-checklist-btn" data-guide-key="${escapeText(guide.key)}">
                    <i data-lucide="${escapeText(guide.icon || 'wrench')}" style="width:13px;height:13px;flex-shrink:0;"></i>
                    <span>${escapeText(guide.nombre)}</span>
                </button>
            `).join('');
        });
        if (window.lucide) window.lucide.createIcons();
    };

    const setGuideStatus = (panel, message, mode = '') => {
        const status = panel?.querySelector('[data-guide-create-status]');
        if (!status) return;
        status.textContent = message || '';
        status.dataset.mode = mode;
    };

    const setupTechnicalGuides = async () => {
        const panels = document.querySelectorAll('[data-guides-panel]');
        if (!panels.length) return;

        renderTechnicalGuides(DEFAULT_TECHNICAL_GUIDES);

        panels.forEach(panel => {
            const toggle = panel.querySelector('[data-guide-add-toggle]');
            const box = panel.querySelector('[data-guide-create-box]');
            const input = panel.querySelector('[data-guide-name-input]');
            const save = panel.querySelector('[data-guide-save-btn]');

            toggle?.addEventListener('click', () => {
                if (!box) return;
                box.hidden = !box.hidden;
                if (!box.hidden) {
                    input?.focus();
                    setGuideStatus(panel, '');
                }
            });

            panel.querySelector('[data-guides-grid]')?.addEventListener('click', event => {
                const btn = event.target.closest('[data-guide-key]');
                if (!btn) return;
                window.addGuide(btn.dataset.guideKey);
                btn.classList.add('is-active');
                setTimeout(() => btn.classList.remove('is-active'), 650);
            });

            const createGuide = async () => {
                const nombre = (input?.value || '').trim();
                if (nombre.length < 3) {
                    setGuideStatus(panel, 'Escribe al menos 3 caracteres.', 'error');
                    return;
                }
                save.disabled = true;
                setGuideStatus(panel, 'Guardando guia...', 'loading');
                try {
                    const response = await fetch('/api/site-survey/guias/', {
                        method: 'POST',
                        credentials: 'same-origin',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-CSRF-TOKEN': csrfToken(),
                            'X-CSRFToken': csrfToken()
                        },
                        body: JSON.stringify({ nombre })
                    });
                    const payload = await response.json();
                    if (!response.ok || !payload.success) {
                        throw new Error(payload.message || 'No se pudo guardar la guia.');
                    }
                    const merged = Object.values(technicalGuideMeta).filter(guide => guide.key !== payload.data.key);
                    merged.push(payload.data);
                    renderTechnicalGuides(merged);
                    input.value = '';
                    if (box) box.hidden = true;
                    setGuideStatus(panel, payload.message || 'Guia agregada.', 'success');
                } catch (err) {
                    setGuideStatus(panel, err.message, 'error');
                } finally {
                    save.disabled = false;
                }
            };

            save?.addEventListener('click', createGuide);
            input?.addEventListener('keydown', event => {
                if (event.key === 'Enter') {
                    event.preventDefault();
                    createGuide();
                }
            });
        });

        try {
            const response = await fetch('/api/site-survey/guias/', { credentials: 'same-origin' });
            const payload = await response.json();
            if (response.ok && payload.success) {
                renderTechnicalGuides(payload.data);
            }
        } catch (err) {
            console.warn('GDS: guias tecnicas no disponibles, usando lista base.', err);
        }
    };

    const genericGuideNotes = (label) => `--- ${label.toUpperCase()} ---\n- Objetivo del servicio:\n- Alcance requerido:\n- Equipos o materiales principales:\n- Condiciones actuales del sitio:\n- Consideraciones de instalacion:\n- Evidencias o mediciones necesarias:`;

    const genericGuideMaterials = (label) => `--- ${label.toUpperCase()} ---\n- Equipo o material principal por definir\n- Accesorios, cableado o consumibles requeridos\n- Soportes, canalizacion o montaje segun sitio\n- Elementos de energia, proteccion o respaldo si aplica`;

    const genericGuideServices = (label) => `--- ${label.toUpperCase()} ---\n- Levantamiento tecnico y validacion de alcance\n- Suministro e instalacion segun requerimiento\n- Configuracion, pruebas funcionales y entrega de evidencia\n- Documentacion tecnica del servicio realizado`;

    const knowledgeCache = {};
    let activeKnowledge = null;
    let pendingKnowledgeCategory = null;

    const appendToFieldValue = (fieldId, text) => {
        const field = document.getElementById(fieldId);
        if (!field || !text) return;
        const current = (field.value || '').trimEnd();
        const next = text.trim();
        if (!next) return;
        if (current.includes(next.split('\n')[0])) return;
        field.value = `${current}${current ? '\n\n' : ''}${next}`;
        field.dispatchEvent(new Event('input', { bubbles: true }));
        field.dispatchEvent(new Event('change', { bubbles: true }));
    };

    const formatKnowledgeBlock = (title, items) => {
        if (!items || items.length === 0) return "";
        return `${title}\n${items.map(item => `- ${item}`).join('\n')}`;
    };

    const parseMaterialRows = (value) => {
        const rows = [];
        String(value || '').split(/\r?\n/).forEach((line) => {
            const trimmed = line.trim();
            if (!trimmed) return;
            if (/^---.*---$/.test(trimmed)) {
                rows.push({
                    type: 'heading',
                    text: trimmed.replace(/^-+\s*/, '').replace(/\s*-+$/, '').trim()
                });
                return;
            }
            const text = cleanMaterialItem(trimmed);
            if (text) rows.push({ type: 'item', text });
        });
        return rows;
    };

    const formatMaterialRows = (rows) => rows
        .map((row) => {
            const text = String(row.text || '').trim();
            if (!text) return '';
            return row.type === 'heading' ? `--- ${text.toUpperCase()} ---` : `- ${text}`;
        })
        .filter(Boolean)
        .join('\n');

    const initMaterialBuilder = () => {
        const field = document.getElementById('materiales_sugeridos');
        const builder = document.querySelector('[data-material-builder]');
        const list = builder?.querySelector('[data-material-list]');
        const empty = builder?.querySelector('[data-material-empty]');
        const addBtn = builder?.querySelector('[data-material-add]');
        if (!field || !builder || !list) return;

        let rows = parseMaterialRows(field.value);
        let syncingFromBuilder = false;
        let modal = null;
        let modalList = null;
        const compactLimit = 4;

        const ensureModal = () => {
            if (modal) return;
            modal = document.createElement('div');
            modal.className = 'material-modal';
            modal.hidden = true;
            modal.innerHTML = `
                <div class="material-modal-backdrop" data-material-close></div>
                <div class="material-modal-dialog" role="dialog" aria-modal="true" aria-label="Lista completa de materiales">
                    <div class="material-modal-head">
                        <div>
                            <span class="material-modal-kicker">Materiales sugeridos</span>
                            <h3>Lista tecnica completa</h3>
                            <p>Edita cada insumo por separado. El documento se actualiza automaticamente.</p>
                        </div>
                        <button type="button" class="material-modal-close" data-material-close aria-label="Cerrar lista">
                            <i data-lucide="x" style="width:18px;height:18px;"></i>
                        </button>
                    </div>
                    <div class="material-modal-list" data-material-modal-list></div>
                    <div class="material-modal-footer">
                        <button type="button" class="material-modal-secondary" data-material-close>Cerrar</button>
                        <button type="button" class="material-modal-primary" data-material-modal-add>
                            <i data-lucide="plus" style="width:15px;height:15px;"></i>
                            Agregar material
                        </button>
                    </div>
                </div>
            `;
            document.body.appendChild(modal);
            modalList = modal.querySelector('[data-material-modal-list]');
            modal.querySelectorAll('[data-material-close]').forEach(btn => {
                btn.addEventListener('click', closeModal);
            });
            modal.querySelector('[data-material-modal-add]')?.addEventListener('click', () => {
                rows.push({ type: 'item', text: '' });
                syncField();
                render();
                openModal(true);
            });
        };

        const openModal = (focusLast = false) => {
            ensureModal();
            modal.hidden = false;
            document.body.classList.add('material-modal-open');
            render();
            const focusTarget = focusLast
                ? modalList?.querySelector('.material-row:last-child .material-row-input')
                : modal?.querySelector('.material-modal-close');
            window.setTimeout(() => focusTarget?.focus(), 20);
        };

        function closeModal() {
            if (!modal) return;
            modal.hidden = true;
            document.body.classList.remove('material-modal-open');
        }

        const syncField = () => {
            syncingFromBuilder = true;
            field.value = formatMaterialRows(rows);
            field.dispatchEvent(new Event('input', { bubbles: true }));
            field.dispatchEvent(new Event('change', { bubbles: true }));
            syncingFromBuilder = false;
            if (typeof updateWordPreview === 'function') updateWordPreview();
            if (typeof updateProgress === 'function') updateProgress();
        };

        const renderList = (target, options = {}) => {
            const compact = Boolean(options.compact);
            target.innerHTML = '';

            const visibleRows = compact ? rows.slice(0, compactLimit) : rows;
            let itemIndex = 0;
            let renderedItems = 0;

            visibleRows.forEach((row, index) => {
                const realIndex = compact ? index : index;
                if (row.type === 'heading') {
                    if (compact && renderedItems >= compactLimit - 1) return;
                    const heading = document.createElement('div');
                    heading.className = 'material-section-label';

                    const icon = document.createElement('i');
                    icon.setAttribute('data-lucide', 'layers-3');
                    icon.style.width = '14px';
                    icon.style.height = '14px';

                    const text = document.createElement('span');
                    text.textContent = row.text || 'Seccion tecnica';

                    heading.append(icon, text);
                    target.appendChild(heading);
                    return;
                }

                itemIndex += 1;
                renderedItems += 1;
                const rowEl = document.createElement('div');
                rowEl.className = compact ? 'material-row material-row-compact' : 'material-row';

                const badge = document.createElement('span');
                badge.className = 'material-row-index';
                badge.textContent = String(itemIndex).padStart(2, '0');

                const input = document.createElement('input');
                input.type = 'text';
                input.className = 'material-row-input';
                input.value = row.text || '';
                input.placeholder = 'Nombre del material, equipo o accesorio';
                if (compact) {
                    input.readOnly = true;
                    input.tabIndex = -1;
                } else {
                    input.addEventListener('input', () => {
                        rows[realIndex].text = input.value;
                        syncField();
                        renderList(list, { compact: true });
                    });
                }

                const remove = document.createElement('button');
                remove.type = 'button';
                remove.className = 'material-row-remove';
                remove.setAttribute('aria-label', 'Quitar material');
                remove.innerHTML = '<i data-lucide="x" style="width:14px;height:14px;"></i>';
                if (compact) {
                    remove.hidden = true;
                } else {
                    remove.addEventListener('click', () => {
                        rows.splice(realIndex, 1);
                        syncField();
                        render();
                    });
                }

                rowEl.append(badge, input, remove);
                target.appendChild(rowEl);
            });

            if (compact && rows.length > compactLimit) {
                const more = document.createElement('button');
                more.type = 'button';
                more.className = 'material-more-btn';
                more.innerHTML = `<i data-lucide="maximize-2" style="width:14px;height:14px;"></i> Ver ${rows.length} registros completos`;
                more.addEventListener('click', (event) => {
                    event.stopPropagation();
                    openModal();
                });
                target.appendChild(more);
            }
        };

        const render = () => {
            if (empty) empty.hidden = rows.length > 0;

            renderList(list, { compact: true });
            if (modalList) renderList(modalList);

            if (window.lucide) window.lucide.createIcons();
        };

        addBtn?.addEventListener('click', () => {
            rows.push({ type: 'item', text: '' });
            syncField();
            render();
            openModal(true);
        });

        builder.addEventListener('click', (event) => {
            if (event.target.closest('[data-material-add]')) return;
            if (!rows.length) return;
            openModal();
        });

        field.addEventListener('input', () => {
            if (syncingFromBuilder) return;
            rows = parseMaterialRows(field.value);
            render();
        });

        render();
        window.refreshMaterialBuilder = () => {
            rows = parseMaterialRows(field.value);
            render();
        };
    };

    const renderKnowledgeList = (el, items, emptyText) => {
        if (!el) return;
        el.innerHTML = '';
        const list = (items || []).slice(0, 8);
        if (list.length === 0) {
            const li = document.createElement('li');
            li.textContent = emptyText;
            el.appendChild(li);
            return;
        }
        list.forEach(item => {
            const li = document.createElement('li');
            li.textContent = item;
            el.appendChild(li);
        });
    };

    const renderKnowledgePanel = (category, data, loading = false) => {
        const panel = document.getElementById('knowledgePanel');
        const subtitle = document.getElementById('knowledgeSubtitle');
        const count = document.getElementById('knowledgeCount');
        const materialsEl = document.getElementById('knowledgeMaterials');
        const servicesEl = document.getElementById('knowledgeServices');
        const matchesEl = document.getElementById('knowledgeMatches');
        if (!panel) return;

        panel.hidden = false;
        if (loading) {
            if (subtitle) subtitle.textContent = `Buscando historial validado para ${category}...`;
            if (count) count.textContent = '...';
            renderKnowledgeList(materialsEl, [], 'Consultando materiales anteriores...');
            renderKnowledgeList(servicesEl, [], 'Consultando servicios anteriores...');
            if (matchesEl) matchesEl.innerHTML = '';
            return;
        }

        activeKnowledge = data || null;
        const matches = data?.matches || [];
        if (subtitle) {
            subtitle.textContent = matches.length
                ? `Se encontraron ${matches.length} levantamiento(s) validado(s) similares.`
                : 'Aun no hay levantamientos validados similares. Se usaran las guias base.';
        }
        if (count) count.textContent = `${matches.length} refs`;

        renderKnowledgeList(materialsEl, data?.materials, 'Sin materiales historicos todavia.');
        renderKnowledgeList(servicesEl, data?.services, 'Sin servicios historicos todavia.');

        if (matchesEl) {
            matchesEl.innerHTML = '';
            matches.slice(0, 6).forEach(match => {
                const chip = document.createElement('span');
                chip.className = 'knowledge-match-chip';
                chip.innerHTML = `<i data-lucide="check-circle-2" style="width:13px;height:13px;"></i><span>#${match.id} ${match.client || match.title || 'Sin cliente'}</span>`;
                matchesEl.appendChild(chip);
            });
        }
        if (window.lucide) window.lucide.createIcons();
    };

    const hideKnowledgePanel = () => {
        const panel = document.getElementById('knowledgePanel');
        if (panel) panel.hidden = true;
        activeKnowledge = null;
    };

    const showKnowledgeChoice = (category) => {
        const choice = document.getElementById('knowledgeChoice');
        const text = document.getElementById('knowledgeChoiceText');
        pendingKnowledgeCategory = category;
        hideKnowledgePanel();

        if (!choice) {
            return;
        }

        if (text) {
            text.textContent = `Puedes consultar levantamientos validados de ${category} para apoyar materiales y servicios.`;
        }
        choice.hidden = false;
        if (window.lucide) window.lucide.createIcons();
    };

    const hideKnowledgeChoice = () => {
        const choice = document.getElementById('knowledgeChoice');
        if (choice) choice.hidden = true;
    };

    const loadKnowledgeSuggestions = async (category) => {
        if (!category) return;
        if (knowledgeCache[category]) {
            renderKnowledgePanel(category, knowledgeCache[category]);
            return;
        }

        renderKnowledgePanel(category, null, true);
        try {
            const response = await fetch(`/api/site-survey/knowledge/?category=${encodeURIComponent(category)}`, {
                credentials: 'same-origin',
                headers: {
                    'X-CSRF-TOKEN': document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || ""
                }
            });
            const payload = await response.json();
            if (!response.ok || !payload.success) {
                throw new Error(payload.message || 'No se pudo consultar el historial.');
            }
            knowledgeCache[category] = payload.data;
            renderKnowledgePanel(category, payload.data);
        } catch (err) {
            renderKnowledgePanel(category, { matches: [], materials: [], services: [] });
            console.warn('GDS: historial no disponible', err);
        }
    };

    window.addGuide = (category) => {
        const guide = guideFieldSuggestions[category];
        const meta = technicalGuideMeta[category] || {};
        const label = meta.nombre || category;
        const notes = guideNotesSuggestions[category] || genericGuideNotes(label);

        appendToFieldValue('aiBrainDump', notes);
        appendToFieldValue('materiales_sugeridos', expandMaterialSuggestions(guide?.materiales || genericGuideMaterials(label)));
        appendToFieldValue('servicios_propuestos', guide?.servicios || genericGuideServices(label));
        document.getElementById('aiBrainDump')?.focus();
        if (typeof updateProgress === 'function') updateProgress();
        showKnowledgeChoice(category);
    };

    const initMaterialSheetPreview = () => {
        const input = document.getElementById('materialSheetInput');
        const preview = document.getElementById('materialSheetPreview');
        const wrap = document.getElementById('materialSheetImageWrap');
        const empty = document.getElementById('materialSheetEmpty');
        const nameNode = document.getElementById('materialSheetName');
        const panel = document.getElementById('materialSheetPanel');
        let objectUrl = null;

        const showPreview = (src, label) => {
            if (!preview || !wrap || !empty || !src) return;
            preview.src = src;
            wrap.style.display = 'grid';
            empty.style.display = 'none';
            if (nameNode && label) nameNode.textContent = label;
            if (panel) panel.dataset.hasSheet = 'true';
        };

        if (preview?.getAttribute('src')) {
            wrap.style.display = 'grid';
            if (empty) empty.style.display = 'none';
            if (panel) panel.dataset.hasSheet = 'true';
        }

        document.querySelectorAll('[data-material-sheet-upload]').forEach(btn => {
            btn.addEventListener('click', () => input?.click());
        });

        document.querySelectorAll('[data-open-material-sheet]').forEach(btn => {
            btn.addEventListener('click', () => {
                panel?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                panel?.animate?.([
                    { boxShadow: '0 0 0 rgba(47, 140, 255, 0)' },
                    { boxShadow: '0 0 0 4px rgba(47, 140, 255, .22)' },
                    { boxShadow: '0 0 0 rgba(47, 140, 255, 0)' }
                ], { duration: 900, iterations: 1 });
            });
        });

        input?.addEventListener('change', () => {
            const file = input.files?.[0];
            if (!file) return;
            if (!file.type.startsWith('image/')) {
                alert('Selecciona una imagen de la hoja de materiales.');
                input.value = '';
                return;
            }
            if (objectUrl) URL.revokeObjectURL(objectUrl);
            objectUrl = URL.createObjectURL(file);
            showPreview(objectUrl, file.name);
        });
    };

    const initDiagramUploads = () => {
        const setups = [
            { inputId: 'diagramGdsInput', previewId: 'diagramGdsPreview', empty: 'Sin planos GDS seleccionados' },
            { inputId: 'diagramClienteInput', previewId: 'diagramClientePreview', empty: 'Sin planos del cliente seleccionados' },
        ];

        document.querySelectorAll('[data-diagram-trigger]').forEach(btn => {
            btn.addEventListener('click', () => {
                const input = document.getElementById(btn.dataset.diagramTrigger);
                input?.click();
            });
        });

        setups.forEach(({ inputId, previewId, empty }) => {
            const input = document.getElementById(inputId);
            const preview = document.getElementById(previewId);
            if (!input || !preview) return;

            input.addEventListener('change', () => {
                preview.innerHTML = '';
                const selectedFiles = Array.from(input.files || []);
                const files = selectedFiles.filter(file => (
                    file.type.startsWith('image/')
                    || file.type === 'application/pdf'
                    || file.name.toLowerCase().endsWith('.pdf')
                ));
                if (files.length !== selectedFiles.length) {
                    alert('Solo se permiten imágenes y documentos PDF en planos y diagramas.');
                }
                if (!files.length) {
                    preview.innerHTML = `<div class="diagram-empty">${escapeHTML(empty)}</div>`;
                    updateWordPreview();
                    return;
                }

                files.forEach(file => {
                    const card = document.createElement('div');
                    card.className = 'diagram-preview-card';
                    const isPdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');
                    card.dataset.diagramKind = isPdf ? 'pdf' : 'image';
                    if (isPdf) {
                        card.innerHTML = `
                            <div class="diagram-pdf-preview">
                                <strong>PDF</strong>
                                <small>Documento seleccionado</small>
                            </div>
                            <span>${escapeHTML(file.name)}</span>
                        `;
                    } else {
                        const url = URL.createObjectURL(file);
                        card.innerHTML = `
                            <img src="${url}" alt="${escapeHTML(file.name)}">
                            <span>${escapeHTML(file.name)}</span>
                        `;
                    }
                    preview.appendChild(card);
                });
                updateWordPreview();
            });
        });
    };

    window.markDiagramForDelete = (id) => {
        const form = document.getElementById('formSiteSurvey');
        const card = document.getElementById(`diagram-${id}`);
        if (!form || !id) return;
        if (!form.querySelector(`input[name="deleted_diagrams"][value="${id}"]`)) {
            const input = document.createElement('input');
            input.type = 'hidden';
            input.name = 'deleted_diagrams';
            input.value = id;
            form.appendChild(input);
        }
        if (card) {
            card.classList.add('is-deleted');
            card.style.display = 'none';
        }
        updateWordPreview();
    };

    const init = () => {
        bindAnnotationEvents();
        initMaterialSheetPreview();
        initMaterialBuilder();
        initDiagramUploads();
        fetchPersonnel();
        setupClientHistory();
        setupAddressMapPicker();
        setupTimeMarkers();
        setupTechnicalGuides();

        // Restore old values if any
        const restoreSelections = () => {
            const t = document.getElementById('tecnicosInput')?.value;
            const p = document.getElementById('proyectistaInput')?.value;
            const c = document.getElementById('cotizadoresInput')?.value;
            const a = document.getElementById('asistentesInput')?.value;
            const e = document.getElementById('ejecucionInput')?.value;

            if (t) t.split(',').map(v => v.trim()).filter(Boolean).forEach(v => selections.tecnicos.add(v));
            if (p) p.split(',').map(v => v.trim()).filter(Boolean).forEach(v => selections.proyectista.add(v));
            if (c) c.split(',').map(v => v.trim()).filter(Boolean).forEach(v => selections.cotizadores.add(v));
            if (a) a.split(',').map(v => v.trim()).filter(Boolean).forEach(v => selections.asistentes.add(v));
            if (e) e.split(',').map(v => v.trim()).filter(Boolean).forEach(v => selections.ejecucion.add(v));

            renderChips();
        };
        restoreSelections();

        document.addEventListener('click', (e) => {
            const target = e.target;
            if (target.closest('#btnApplyKnowledgeMaterials')) {
                appendToFieldValue('materiales_sugeridos', formatKnowledgeBlock('--- HISTORIAL VALIDADO / MATERIALES FRECUENTES ---', activeKnowledge?.materials));
                updateProgress();
            }

            if (target.closest('#btnApplyKnowledgeServices')) {
                appendToFieldValue('servicios_propuestos', formatKnowledgeBlock('--- HISTORIAL VALIDADO / SERVICIOS FRECUENTES ---', activeKnowledge?.services));
                updateProgress();
            }

            if (target.closest('#btnApplyKnowledgeAll')) {
                appendToFieldValue('materiales_sugeridos', formatKnowledgeBlock('--- HISTORIAL VALIDADO / MATERIALES FRECUENTES ---', activeKnowledge?.materials));
                appendToFieldValue('servicios_propuestos', formatKnowledgeBlock('--- HISTORIAL VALIDADO / SERVICIOS FRECUENTES ---', activeKnowledge?.services));
                updateProgress();
            }

            if (target.closest('#btnShowKnowledge')) {
                hideKnowledgeChoice();
                loadKnowledgeSuggestions(pendingKnowledgeCategory);
            }

            if (target.closest('#btnSkipKnowledge')) {
                pendingKnowledgeCategory = null;
                hideKnowledgeChoice();
                hideKnowledgePanel();
            }

            const picker = target.closest('.picker[data-role]');
            if (picker) {
                currentRole = picker.dataset.role;
                const modalTitle = document.getElementById('modalTitle');
                if (modalTitle) modalTitle.textContent = `Seleccionar ${roleTitle(currentRole)}`;
                const search = document.getElementById('peopleSearch');
                if (search) search.value = '';
                const selectAll = document.getElementById('btnSelectAllPeople');
                if (selectAll) selectAll.style.display = currentRole === 'cotizadores' ? 'none' : '';
                renderPeople(currentRole);
                openModal('modalPeople');
            }

            if (target.id === 'btnPeopleApply') {
                closeModal();
                renderChips();
                updateHiddenInputs();
            }

            if (target.classList.contains('chip-remove')) {
                const { role, name } = target.dataset;
                selections[role].delete(name);
                if (role === 'asistentes') {
                    const attendeesInput = document.getElementById('asistentesInput');
                    if (attendeesInput) attendeesInput.value = Array.from(selections.asistentes).join(', ');
                }
                if (role === 'ejecucion') {
                    const executionInput = document.getElementById('ejecucionInput');
                    if (executionInput) executionInput.value = Array.from(selections.ejecucion).join(', ');
                }
                renderChips();
                updateHiddenInputs();
            }

            if (target.id === 'btnSelectAllPeople') {
                if (currentRole === 'cotizadores') return;
                const boxes = $$('#peopleList .person-check');
                const anyUnchecked = boxes.some(b => !b.checked);
                boxes.forEach(b => {
                    b.checked = anyUnchecked;
                    const parent = b.closest('.person-card');
                    if (parent) parent.classList.toggle('active', anyUnchecked);
                    
                    const { role, name } = b.dataset;
                    if (anyUnchecked) selections[role].add(name);
                    else selections[role].delete(name);
                });
            }

            if (target.closest('[data-close]')) closeModal();
        });

        document.addEventListener('change', (e) => {
            if (e.target.classList.contains('person-check')) {
                const { role, name } = e.target.dataset;
                if (e.target.checked) {
                    if (role === 'cotizadores') selections.cotizadores.clear();
                    selections[role].add(name);
                }
                else selections[role].delete(name);
            }
        });

        const peopleSearch = document.getElementById('peopleSearch');
        if (peopleSearch) {
            peopleSearch.addEventListener('input', (e) => {
                if (currentRole) renderPeople(currentRole, e.target.value);
            });
        }

        document.querySelectorAll('#formSiteSurvey input, #formSiteSurvey textarea, #formSiteSurvey select').forEach((field) => {
            field.addEventListener('input', updateWordPreview);
            field.addEventListener('change', updateWordPreview);
        });

        document.addEventListener('input', (e) => {
            if (e.target.classList?.contains('photo-desc')) updateWordPreview();
        });

        // --- GPS LOCATION ---
        const btnGPS = document.getElementById('btnGetLocation');
        btnGPS?.addEventListener('click', () => {
            const status = document.getElementById('ssLocationStatus');
            if (!navigator.geolocation) {
                status.textContent = 'Geolocalización no soportada en este dispositivo.';
                return;
            }
            status.textContent = 'Obteniendo ubicación...';
            btnGPS.disabled = true;
            navigator.geolocation.getCurrentPosition(
                (pos) => {
                    const lat = pos.coords.latitude.toFixed(7);
                    const lng = pos.coords.longitude.toFixed(7);
                    document.getElementById('ssLat').value = lat;
                    document.getElementById('ssLng').value = lng;
                    status.textContent = `✓ Ubicación capturada (±${Math.round(pos.coords.accuracy)}m)`;
                    status.style.color = 'var(--ok)';
                    btnGPS.disabled = false;

                    // Geocodificación inversa: auto-completar dirección si está vacía
                    const direccionField = document.querySelector('[name="cliente_direccion"]');
                    if (direccionField && !direccionField.value.trim()) {
                        status.textContent = '🔍 Buscando dirección...';
                        fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=json&addressdetails=1`, {
                            headers: { 'User-Agent': 'GDS-Technical-Reporting-App' }
                        })
                        .then(r => r.json())
                        .then(data => {
                            if (data && data.address) {
                                const a = data.address;
                                const parts = [];
                                // Calle y número
                                if (a.road) parts.push(a.road + (a.house_number ? ' ' + a.house_number : ''));
                                // Colonia
                                const colonia = a.neighbourhood || a.suburb || a.residential || a.quarter;
                                if (colonia) parts.push('Col. ' + colonia);
                                // Ciudad
                                const ciudad = a.city || a.town || a.village || a.municipality;
                                if (ciudad) parts.push(ciudad);
                                // Estado + CP
                                const estado = a.state || '';
                                const cp = a.postcode || '';
                                if (estado || cp) parts.push([estado, cp].filter(Boolean).join(' '));

                                direccionField.value = parts.join(', ') || data.display_name || '';
                                direccionField.dispatchEvent(new Event('input', { bubbles: true }));
                                direccionField.dispatchEvent(new Event('change', { bubbles: true }));
                                updateProgress();
                            }
                            status.textContent = `✅ Dirección capturada (±${Math.round(pos.coords.accuracy)}m)`;
                        })
                        .catch(() => {
                            status.textContent = `✓ Ubicación capturada (±${Math.round(pos.coords.accuracy)}m)`;
                        });
                    }
                },
                (err) => {
                    status.textContent = 'Error: ' + err.message;
                    status.style.color = 'var(--danger)';
                    btnGPS.disabled = false;
                },
                { enableHighAccuracy: true, timeout: 15000 }
            );
        });

        // --- PRECISE GPS LOCATION ---
        const btnPreciseGPS = document.getElementById('btnGetPreciseLocation');
        const GPS_TARGET_ACCURACY_M = 10;
        const GPS_ACCEPTABLE_ACCURACY_M = 25;
        const GPS_CAPTURE_WINDOW_MS = 14000;

        const setLocationStatus = (message, color = 'var(--muted)') => {
            const status = document.getElementById('ssLocationStatus');
            if (!status) return;
            status.textContent = message;
            status.style.color = color;
        };

        const isValidPosition = (pos) => {
            const coords = pos?.coords || {};
            const { latitude, longitude, accuracy } = coords;
            return Number.isFinite(latitude)
                && Number.isFinite(longitude)
                && latitude >= -90
                && latitude <= 90
                && longitude >= -180
                && longitude <= 180
                && Number.isFinite(accuracy)
                && accuracy > 0;
        };

        const reverseGeocodeIfEmpty = async (lat, lng, accuracy) => {
            const direccionField = document.querySelector('[name="cliente_direccion"]');
            if (!direccionField || direccionField.value.trim()) return;

            try {
                setLocationStatus(`Buscando direccion aproximada (GPS +/-${Math.round(accuracy)}m)...`, 'var(--muted)');
                const response = await fetch(`https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lng}&format=json&addressdetails=1`, {
                    headers: { 'User-Agent': 'GDS-Technical-Reporting-App' }
                });
                const data = await response.json();
                if (data && data.address) {
                    const a = data.address;
                    const parts = [];
                    if (a.road) parts.push(a.road + (a.house_number ? ' ' + a.house_number : ''));
                    const colonia = a.neighbourhood || a.suburb || a.residential || a.quarter;
                    if (colonia) parts.push('Col. ' + colonia);
                    const ciudad = a.city || a.town || a.village || a.municipality;
                    if (ciudad) parts.push(ciudad);
                    const estado = a.state || '';
                    const cp = a.postcode || '';
                    if (estado || cp) parts.push([estado, cp].filter(Boolean).join(' '));
                    direccionField.value = parts.join(', ') || data.display_name || '';
                    direccionField.dispatchEvent(new Event('input', { bubbles: true }));
                    direccionField.dispatchEvent(new Event('change', { bubbles: true }));
                    updateProgress();
                }
            } catch (err) {
                console.warn('GDS: Reverse geocode failed', err);
            }
        };

        const showFinalGpsStatus = (accuracy) => {
            if (accuracy <= GPS_TARGET_ACCURACY_M) {
                setLocationStatus(`Ubicacion precisa capturada (+/-${Math.round(accuracy)}m).`, 'var(--ok)');
            } else if (accuracy <= GPS_ACCEPTABLE_ACCURACY_M) {
                setLocationStatus(`Ubicacion capturada con precision aceptable (+/-${Math.round(accuracy)}m).`, '#f59e0b');
            } else {
                setLocationStatus(`Ubicacion capturada, pero la precision es baja (+/-${Math.round(accuracy)}m). Recomendado: repetir en exterior.`, 'var(--danger)');
            }
        };

        const commitBestPosition = async (bestPosition) => {
            if (!bestPosition || !isValidPosition(bestPosition)) {
                setLocationStatus('No se obtuvo una lectura GPS valida. Intenta de nuevo en exterior o activa ubicacion precisa.', 'var(--danger)');
                return;
            }

            const lat = bestPosition.coords.latitude.toFixed(7);
            const lng = bestPosition.coords.longitude.toFixed(7);
            const accuracy = bestPosition.coords.accuracy;
            const latInput = document.getElementById('ssLat');
            const lngInput = document.getElementById('ssLng');

            if (latInput) latInput.value = lat;
            if (lngInput) lngInput.value = lng;
            updateProgress();
            showFinalGpsStatus(accuracy);
            await reverseGeocodeIfEmpty(lat, lng, accuracy);
            showFinalGpsStatus(accuracy);
        };

        btnPreciseGPS?.addEventListener('click', () => {
            if (!navigator.geolocation) {
                setLocationStatus('Geolocalizacion no soportada en este dispositivo.', 'var(--danger)');
                return;
            }

            let bestPosition = null;
            let sampleCount = 0;
            let watchId = null;
            let finished = false;

            const finish = async () => {
                if (finished) return;
                finished = true;
                if (watchId !== null) navigator.geolocation.clearWatch(watchId);
                btnPreciseGPS.disabled = false;
                await commitBestPosition(bestPosition);
            };

            btnPreciseGPS.disabled = true;
            setLocationStatus('Calibrando GPS de alta precision... mantente quieto unos segundos.', 'var(--muted)');

            const timeoutId = setTimeout(finish, GPS_CAPTURE_WINDOW_MS);

            watchId = navigator.geolocation.watchPosition(
                (pos) => {
                    if (!isValidPosition(pos)) return;
                    sampleCount += 1;

                    if (!bestPosition || pos.coords.accuracy < bestPosition.coords.accuracy) {
                        bestPosition = pos;
                    }

                    const bestAccuracy = Math.round(bestPosition.coords.accuracy);
                    setLocationStatus(`Afinando ubicacion... ${sampleCount} lectura(s), mejor precision +/-${bestAccuracy}m`, 'var(--muted)');

                    if (bestPosition.coords.accuracy <= GPS_TARGET_ACCURACY_M && sampleCount >= 2) {
                        clearTimeout(timeoutId);
                        finish();
                    }
                },
                (err) => {
                    clearTimeout(timeoutId);
                    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
                    btnPreciseGPS.disabled = false;
                    const message = err.code === err.PERMISSION_DENIED
                        ? 'Permiso de ubicacion denegado. Activa permisos y ubicacion precisa.'
                        : 'Error GPS: ' + err.message;
                    setLocationStatus(message, 'var(--danger)');
                },
                {
                    enableHighAccuracy: true,
                    timeout: GPS_CAPTURE_WINDOW_MS,
                    maximumAge: 0
                }
            );
        });

        // --- AI ANALYZE ---
        const btnAnalyzeAI = document.getElementById('btnAnalyzeAI');
        btnAnalyzeAI?.addEventListener('click', async () => {
            const dump = document.getElementById('aiBrainDump');
            const text = dump?.value.trim();
            if (!text) return alert("Escribe algunas notas primero.");

            const originalHtml = btnAnalyzeAI.innerHTML;
            const loader = document.getElementById('aiLoadingIndicator');
            
            btnAnalyzeAI.disabled = true;
            btnAnalyzeAI.innerHTML = '<i data-lucide="loader-2" class="animate-spin"></i> Procesando...';
            if (loader) loader.classList.add('visible');
            if (window.lucide) lucide.createIcons();

            try {
                const response = await fetch(window.AI_ANALYZE_URL || '/ai/analyze-survey/', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRF-TOKEN': document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || window.CSRF_TOKEN || "",
                        'X-CSRFToken': document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || window.CSRF_TOKEN || ""
                    },
                    body: JSON.stringify({ text })
                });

                if (!response.ok) {
                    const errorText = await response.text();
                    // Si la respuesta es HTML, es probable que sea la página de login
                    if (errorText.includes('<html')) {
                        throw new Error("Sesión expirada o error de servidor. Por favor, recarga la página.");
                    }
                    try {
                        const errorData = JSON.parse(errorText);
                        throw new Error(errorData.message || `Error HTTP ${response.status}`);
                    } catch (e) {
                        throw new Error(errorText || `Error HTTP ${response.status}`);
                    }
                }

                const res = await response.json();
                if (res.success) {
                    const data = res.data || {};
                    const formatVal = (v) => Array.isArray(v) ? v.join('\n') : (v || "");
                    const descEl = document.getElementById('descripcion');
                    const matEl  = document.getElementById('materiales_sugeridos');
                    const servEl = document.getElementById('servicios_propuestos');

                    if (descEl) {
                        descEl.value = formatVal(data.descripcion);
                        descEl.dispatchEvent(new Event('input', { bubbles: true }));
                        descEl.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                    if (matEl) {
                        matEl.value = formatVal(data.materiales);
                        matEl.dispatchEvent(new Event('input', { bubbles: true }));
                        matEl.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                    if (servEl) {
                        servEl.value = formatVal(data.servicios);
                        servEl.dispatchEvent(new Event('input', { bubbles: true }));
                        servEl.dispatchEvent(new Event('change', { bubbles: true }));
                    }

                    if (typeof updateProgress === 'function') updateProgress();
                    
                    btnAnalyzeAI.innerHTML = '<i data-lucide="check"></i> ¡Listo!';
                    if (window.lucide) lucide.createIcons();
                    const targetSec = document.getElementById('sec-ss-desc');
                    if (targetSec) targetSec.scrollIntoView({ behavior: 'smooth' });
                } else {
                    throw new Error(res.message || "Error desconocido.");
                }
            } catch (err) {
                alert("Error: " + err.message);
            } finally {
                if (loader) loader.classList.remove('visible');
                setTimeout(() => {
                    btnAnalyzeAI.disabled = false;
                    btnAnalyzeAI.innerHTML = originalHtml;
                    if (window.lucide) lucide.createIcons();
                }, 2000);
            }
        });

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

        const handlePhotoInputChange = async function() {
            const files = Array.from(this.files || []);
            
            // Feedback visual del proceso
            const countEl = document.getElementById('ssCount');
            const originalCountText = countEl ? countEl.textContent : '';
            if (countEl && files.length > 0) {
                countEl.innerHTML = '<span style="font-size:11px;color:#4d7fff;">Comprimiendo...</span>';
            }

            try {
                const compressedPromises = files.map(file => compressImage(file));
                const compressedFiles = await Promise.all(compressedPromises);
                compressedFiles.forEach(ensurePhotoState);

                selectedPhotos = [...selectedPhotos, ...compressedFiles];
                syncFileInput();
                renderPhotos();
                updateProgress();
            } finally {
                if (countEl) {
                    countEl.textContent = selectedPhotos.length;
                }
                if (this.id === 'ssCameraInput') {
                    this.value = '';
                }
            }
        };

        document.getElementById('ssFotoInput')?.addEventListener('change', handlePhotoInputChange);
        document.getElementById('ssCameraInput')?.addEventListener('change', handlePhotoInputChange);

        document.getElementById('ssClear')?.addEventListener('click', () => {
            selectedPhotos = [];
            syncFileInput();
            renderPhotos();
            updateProgress();
        });

        document.addEventListener('click', (event) => {
            const documentBtn = event.target.closest('[data-photo-document]');
            if (documentBtn) {
                window.setSSPhotoState(Number(documentBtn.dataset.photoDocument), 'document');
                return;
            }
            const backupBtn = event.target.closest('[data-photo-backup]');
            if (backupBtn) {
                window.setSSPhotoState(Number(backupBtn.dataset.photoBackup), 'backup');
                return;
            }
            const discardBtn = event.target.closest('[data-photo-discard]');
            if (discardBtn) {
                window.setSSPhotoState(Number(discardBtn.dataset.photoDiscard), 'discard');
            }
        });

        (document.getElementById('formSiteSurvey') || document.querySelector('form'))?.addEventListener('submit', () => {
            syncPhotoDescriptionsForSubmit();
            syncFileInput();
        });

        document.addEventListener('input', (e) => {
            if (e.target.matches('input, textarea, select')) updateProgress();
        });

        // Offline mode support
        document.getElementById('formSiteSurvey')?.addEventListener('submit', async function (e) {
            if (!navigator.onLine) {
                e.preventDefault();
                const formData = new FormData(this);
                const data = {};
                formData.forEach((value, key) => {
                    if (data[key]) {
                        if (!Array.isArray(data[key])) data[key] = [data[key]];
                        data[key].push(value);
                    } else {
                        data[key] = value;
                    }
                });
                try {
                    await window.GDSStore.saveDraft('surveys', data);
                    alert("Survey guardado localmente (Sin conexión).");
                    window.location.href = '/dashboard';
                } catch (err) {
                    alert("Error offline.");
                }
            }
        });

        setTimeout(() => {
            updateProgress();
            updateWordPreview();
        }, 300);
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    // Refine field
    window.refineField = async (id) => {
        const textarea = document.getElementById(id);
        const btn = document.querySelector(`[onclick="refineField('${id}')"]`);
        if (!textarea || !btn) return;
        const originalText = textarea.value.trim();
        if (!originalText) return alert("Escribe algo primero.");
        const originalHtml = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = '<i data-lucide="loader-2" class="animate-spin" style="width:12px;"></i> Procesando...';
        if (window.lucide) lucide.createIcons();
        try {
            const response = await fetch(window.AI_REFINE_URL || '/ai/refine/', {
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
                btn.innerHTML = '<i data-lucide="check" style="width:12px;color:var(--ok);"></i> ¡Listo!';
                if (window.lucide) lucide.createIcons();
                if (typeof updateProgress === 'function') updateProgress();
            } else {
                throw new Error(data.message || 'Error al refinar con IA.');
            }
        } catch (err) {
            alert("Error de IA: " + err.message);
        } finally {
            setTimeout(() => {
                btn.disabled = false;
                btn.innerHTML = originalHtml;
                if (window.lucide) lucide.createIcons();
            }, 2000);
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
        btn.innerHTML = '<i data-lucide="loader-2" class="animate-spin" style="width:12px;"></i> Transcribiendo...';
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
                btn.innerHTML = '<i data-lucide="check" style="width:12px; color: var(--ok);"></i> ¡Listo!';
                if (window.lucide) lucide.createIcons();
                if (typeof updateProgress === 'function') updateProgress();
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
})();
