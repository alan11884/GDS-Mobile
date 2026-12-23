const MAX_FOTOS = 150;

// ===== Helpers =====
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));

function openModal(m) {
  if (!m) return;
  m.classList.add('show');
  m.setAttribute('aria-hidden', 'false');
  document.body.style.overflow = 'hidden';
}

function closeModal(m) {
  if (!m) return;
  m.classList.remove('show');
  m.setAttribute('aria-hidden', 'true');
  document.body.style.overflow = '';
}

// ===== Datos de Personal & Fallas =====
let PEOPLE = {
  tecnicos: [],
  proyectista: [],
  cotizado: [],
  photos: {}
};

async function fetchPersonnel() {
  try {
    const resp = await fetch('/api/personnel');
    const data = await resp.json();
    PEOPLE = data;
    console.log("GDS: Personal cargado dinámicamente (Public Asset)", PEOPLE);
  } catch (err) {
    console.error("GDS: Error al cargar personal", err);
  }
}

const FALLAS = [
  { title: 'Sistema CCTV general', desc: 'Falla general en el sistema de videovigilancia' },
  { title: 'Cámara CCTV', desc: 'No se ve, líneas en imagen o desenfoque' },
  { title: 'Grabación CCTV', desc: 'No graba o presenta ruido en el disco duro (DD)' },
  { title: 'Visualización por HDMI', desc: 'No se muestran cámaras por salida HDMI' },
  { title: 'Nodo de datos', desc: 'Falla en punto de red o cableado estructurado' },
  { title: 'Red Wi-Fi', desc: 'No emite red o el equipo no enciende' },
  { title: 'Conmutador telefónico', desc: 'Falla general en PBX o conmutador' },
  { title: 'Línea telefónica', desc: 'Falla en línea principal (requiere número)' },
  { title: 'Extensión telefónica', desc: 'Falla en extensión interna (requiere número)' },
  { title: 'Cerco eléctrico', desc: 'Falla en sistema de cerco perimetral eléctrico' },
  { title: 'Conexión eléctrica', desc: 'Problemas de alimentación o suministro eléctrico' },
  { title: 'Alarma alámbrica', desc: 'Falla en sistema de alarma cableado' },
  { title: 'Alarma inalámbrica', desc: 'Falla en sistema de alarma inalámbrico' },
  { title: 'Fibra óptica', desc: 'Falla en cableado o enlace de fibra óptica' },
  { title: 'Aire acondicionado', desc: 'Falla en equipo de climatización' },
  { title: 'Impresoras / escáner', desc: 'Falla en impresoras, multifuncionales o escáner' },
  { title: 'PC o Laptop', desc: 'Falla en equipo de cómputo' },
  { title: 'TV de monitoreo', desc: 'Falla en pantalla de monitoreo' },
  { title: 'UPS / No break / Regulador', desc: 'Falla en respaldo de energía o regulación' },
  { title: 'Videoportero', desc: 'Falla en sistema de videoportero' },
  { title: 'Interfon', desc: 'Falla en sistema de intercomunicación' },
  { title: 'Chapa eléctrica', desc: 'Falla en cerradura o control eléctrico de acceso' },
  { title: 'Biométrico', desc: 'Falla en lector biométrico' },
  { title: 'Control de acceso', desc: 'Falla en sistema de control de accesos' },
  { title: 'Luminaria', desc: 'Falla en lámparas o sistema de iluminación' },
  { title: 'Otros', desc: 'Escribir falla manual no considerada' },
];

// ===== Estado Global =====
const selections = {
  tecnicos: new Set(),
  proyectista: new Set(),
  cotizado: new Set()
};
let currentRole = null;
let selectedPhotos = []; // Para manejar la eliminación de fotos reales

// ===== Funciones de Personal =====
function updateHiddenInputs() {
  const t = document.getElementById('tecnicosInput');
  const p = document.getElementById('proyectistaInput');
  const c = document.getElementById('cotizadoInput');

  if (t) t.value = Array.from(selections.tecnicos).join(',');
  if (p) p.value = Array.from(selections.proyectista).join(',');
  if (c) c.value = Array.from(selections.cotizado).join(',');

  updateProgress();
}

function renderChips() {
  const map = {
    tecnicos: { chips: document.getElementById('chipsTecnicos'), count: document.getElementById('countTecnicos') },
    proyectista: { chips: document.getElementById('chipsProyectista'), count: document.getElementById('countProyectista') },
    cotizado: { chips: document.getElementById('chipsCotizado'), count: document.getElementById('countCotizado') }
  };

  Object.keys(map).forEach(role => {
    const { chips, count } = map[role];
    if (!chips || !count) return;

    const arr = Array.from(selections[role]);
    count.textContent = arr.length;
    chips.innerHTML = '';

    arr.forEach(name => {
      const chip = document.createElement('span');
      chip.className = 'chip';
      chip.innerHTML = `<span>${name}</span><button type="button">×</button>`;
      chip.querySelector('button').addEventListener('click', () => {
        selections[role].delete(name);
        renderChips();
        updateHiddenInputs();
      });
      chips.appendChild(chip);
    });
  });
}

function renderPeople(role, filter = '') {
  const peopleList = document.getElementById('peopleList');
  if (!peopleList || !PEOPLE[role]) return;

  peopleList.innerHTML = '';
  const list = PEOPLE[role].filter(name => name.toLowerCase().includes(filter.toLowerCase()));

  if (list.length === 0) {
    peopleList.innerHTML = `<div class="photo-empty">Sin resultados</div>`;
    return;
  }

  list.forEach(name => {
    const slug = name.toLowerCase().replace(/\s+/g, '-').replace(/\./g, '');
    const card = document.createElement('label');
    card.className = 'person-card';
    const photoUrl = (PEOPLE.photos && PEOPLE.photos[name]) ? PEOPLE.photos[name] : `/assets/img/personal/default.jpg`;
    card.innerHTML = `
      <input type="checkbox" value="${name}">
      <div class="avatar">
        <img src="${photoUrl}" onerror="this.src='/assets/img/personal/default.jpg'">
      </div>
      <span>${name}</span>
    `;

    const cb = card.querySelector('input');
    cb.checked = selections[role].has(name);
    cb.addEventListener('change', () => {
      if (cb.checked) selections[role].add(name);
      else selections[role].delete(name);
    });

    peopleList.appendChild(card);
  });
}

// ===== Inicialización =====
document.addEventListener('DOMContentLoaded', async () => {
  await fetchPersonnel();
  // Helpers globales
  window.scrollToTop = () => window.scrollTo({ top: 0, behavior: 'smooth' });
  window.goTo = (id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const y = el.getBoundingClientRect().top + window.scrollY - 96;
    window.scrollTo({ top: y, behavior: 'smooth' });
  };

  // Elementos principales
  const modalPeople = document.getElementById('modalPeople');
  const modalFallas = document.getElementById('modalFallas');
  const tipoHidden = document.getElementById('tipoHidden');
  const fotoInput = document.getElementById('fotoInput');
  const photosPreview = document.getElementById('photosPreview');
  const countFotos = document.getElementById('countFotos');
  const lat = document.getElementById('lat');
  const lng = document.getElementById('lng');

  // Modales (Cerrar)
  $$('[data-close]').forEach(btn => {
    btn.addEventListener('click', () => {
      closeModal(modalPeople);
      closeModal(modalFallas);
    });
  });

  // People Picker (Abrir)
  $$('.picker[data-role]').forEach(btn => {
    btn.addEventListener('click', () => {
      currentRole = btn.dataset.role;
      const modalTitle = document.getElementById('modalTitle');
      if (modalTitle) modalTitle.textContent = `Seleccionar ${currentRole}`;
      
      const peopleSearch = document.getElementById('peopleSearch');
      if (peopleSearch) peopleSearch.value = '';
      
      renderPeople(currentRole);
      openModal(modalPeople);
    });
  });

  // Buscar en modal
  const peopleSearch = document.getElementById('peopleSearch');
  peopleSearch?.addEventListener('input', () => {
    if (currentRole) renderPeople(currentRole, peopleSearch.value);
  });

  // Seleccionar todos
  document.getElementById("btnSelectAllPeople")?.addEventListener("click", () => {
    const boxes = $$("#peopleList input");
    const allChecked = boxes.every(cb => cb.checked);
    boxes.forEach(cb => {
      cb.checked = !allChecked;
      cb.dispatchEvent(new Event('change'));
    });
  });

  // Aplicar selección
  document.getElementById('btnPeopleApply')?.addEventListener('click', () => {
    closeModal(modalPeople);
    renderChips();
    updateHiddenInputs();
  });

  // Tipo de Servicio
  window.setTipo = (value) => {
    tipoHidden.value = value;
    $$('#tipoSegment .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.value === value));
    
    document.getElementById('boxProgramado').style.display = (value === 'Programado') ? 'block' : 'none';
    document.getElementById('boxFalla').style.display = (value === 'Falla') ? 'block' : 'none';

    if (value !== 'Falla') {
      document.getElementById('fallaLabel').textContent = 'Seleccionar falla';
      document.getElementById('countFalla').textContent = '0';
      document.getElementById('boxOtraFalla').style.display = 'none';
    }
    updateProgress();
  };

  // Fallas Modal
  const fallaGrid = document.getElementById('fallaGrid');
  if (fallaGrid) {
    FALLAS.forEach(f => {
      const el = document.createElement('div');
      el.className = 'falla-pill';
      el.innerHTML = `<b>${f.title}</b><small>${f.desc}</small>`;
      el.addEventListener('click', () => {
        document.getElementById('fallaLabel').textContent = f.title;
        document.getElementById('countFalla').textContent = '1';
        document.getElementById('boxOtraFalla').style.display = (f.title === 'Otros') ? 'block' : 'none';
        closeModal(modalFallas);
        updateProgress();
      });
      fallaGrid.appendChild(el);
    });
  }

  document.getElementById('btnFalla')?.addEventListener('click', () => openModal(modalFallas));

  // GPS
  document.getElementById('btnGPS')?.addEventListener('click', function() {
    if (!navigator.geolocation) return alert('GPS no soportado');
    this.disabled = true; this.textContent = 'Obteniendo...';
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        lat.value = pos.coords.latitude.toFixed(6);
        lng.value = pos.coords.longitude.toFixed(6);
        this.disabled = false; this.textContent = '📍 Obtener ubicación';
        updateProgress();
      },
      () => {
        this.disabled = false; this.textContent = '📍 Obtener ubicación';
        alert('Error GPS');
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });

  document.getElementById('btnGPSClear')?.addEventListener('click', () => {
    lat.value = ''; lng.value = ''; updateProgress();
  });

  // Fotos
  window.abrirCamara = () => { fotoInput.setAttribute("capture", "environment"); fotoInput.click(); };
  window.abrirGaleria = () => { fotoInput.removeAttribute("capture"); fotoInput.click(); };
  window.limpiarFotos = () => { selectedPhotos = []; updatePhotoUI(); };

  fotoInput?.addEventListener('change', () => {
    const newFiles = Array.from(fotoInput.files);
    if (selectedPhotos.length + newFiles.length > MAX_FOTOS) {
      alert(`Máximo ${MAX_FOTOS} fotos`);
      return;
    }
    selectedPhotos = selectedPhotos.concat(newFiles);
    updatePhotoUI();
  });

  function updatePhotoUI() {
    countFotos.textContent = selectedPhotos.length;
    photosPreview.innerHTML = '';
    
    if (selectedPhotos.length === 0) {
      photosPreview.innerHTML = `<div class="photo-empty">Sin fotos todavía</div>`;
      return;
    }

    selectedPhotos.forEach((file, idx) => {
      const url = URL.createObjectURL(file);
      const card = document.createElement('div');
      card.className = 'photo';
      card.innerHTML = `
        <div class="imgwrap"><img src="${url}"></div>
        <div class="cap">
          <textarea class="input" placeholder="Pie de foto..." name="foto_desc[]"></textarea>
          <div class="meta">
            <span>#${idx + 1}</span>
            <button type="button" class="remove">Quitar</button>
          </div>
        </div>
      `;
      card.querySelector('.remove').addEventListener('click', () => {
        selectedPhotos.splice(idx, 1);
        updatePhotoUI();
      });
      photosPreview.appendChild(card);
    });

    // Sincronizar con el input real (DataTransfer)
    const dt = new DataTransfer();
    selectedPhotos.forEach(f => dt.items.add(f));
    fotoInput.files = dt.files;
    updateProgress();
  }

  // Materiales (UI demo)
  const materials = [];
  const matList = document.getElementById('matList');
  const matSearch = document.getElementById('matSearch');

  function renderMaterials() {
    matList.innerHTML = '';
    if (!materials.length) {
      matList.innerHTML = `<div class="material-empty">Sin materiales aún</div>`;
      return;
    }
    materials.forEach((m, i) => {
      const row = document.createElement('div');
      row.className = 'material-item';
      row.innerHTML = `
        <div><b>${m.name}</b></div>
        <input class="input" value="${m.qty}" inputmode="numeric" name="mat_qty[]">
        <input type="hidden" name="mat_name[]" value="${m.name}">
        <button type="button" class="rm">×</button>
      `;
      row.querySelector('.rm').addEventListener('click', () => { materials.splice(i, 1); renderMaterials(); });
      matList.appendChild(row);
    });
  }

  document.getElementById('matAdd')?.addEventListener('click', () => {
    const v = matSearch.value.trim();
    if (v) { materials.push({ name: v, qty: 1 }); matSearch.value = ''; renderMaterials(); }
  });

  // Progreso
  function updateProgress() {
    const reqs = $$('.req');
    const filled = reqs.filter(el => (el.value || '').trim() !== '').length;
    const pct = Math.round((filled / Math.max(reqs.length, 1)) * 100);

    const progressFill = document.getElementById('progressFill');
    const progressText = document.getElementById('progressText');
    const progressHints = document.getElementById('progressHints');

    if (progressFill) progressFill.style.width = `${pct}%`;
    if (progressText) progressText.textContent = `${pct}% completo`;

    const missing = reqs.filter(el => (el.value || '').trim() === '');
    if (progressHints) {
      progressHints.textContent = missing.length === 0 ? '✅ Listo para guardar' : `Faltan ${missing.length} campos clave.`;
    }
  }

  // Listeners para progreso
  document.addEventListener('input', (e) => {
    if (e.target.matches('input, textarea, select')) updateProgress();
  });

  // Inicialización final
  renderChips();
  updateProgress();

  document.getElementById('formReporte')?.addEventListener('submit', (e) => {
    // Validaciones extra antes de enviar si es necesario
  });
});



