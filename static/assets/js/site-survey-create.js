document.addEventListener('DOMContentLoaded', () => {
  const input = document.getElementById('ssFotoInput');
  const preview = document.getElementById('ssPreview');
  const count = document.getElementById('ssCount');

  const btnCam = document.getElementById('ssCam');
  const btnGal = document.getElementById('ssGal');
  const btnClear = document.getElementById('ssClear');
  const btnSave = document.getElementById('ssSave');

  btnCam?.addEventListener('click', () => {
    input.setAttribute('capture','environment');
    input.click();
  });
  btnGal?.addEventListener('click', () => {
    input.removeAttribute('capture');
    input.click();
  });

  btnClear?.addEventListener('click', () => {
    input.value = '';
    render();
  });

  input?.addEventListener('change', render);

  function render(){
    const files = Array.from(input.files || []);
    count.textContent = String(files.length);

    preview.innerHTML = '';
    if (!files.length){
      preview.innerHTML = `<div class="photo-empty">Sin fotos todavía</div>`;
      return;
    }

    files.forEach((file, idx) => {
      const url = URL.createObjectURL(file);
      const card = document.createElement('div');
      card.className = 'photo';
      card.innerHTML = `
        <div class="imgwrap"><img src="${url}" alt="foto"></div>
        <div class="cap">
          <label class="kbd" style="display:block;margin-bottom:6px;">Pie de foto</label>
          <textarea class="input" placeholder="Ej. Vista del sitio / canalización..."></textarea>
          <div class="meta">
            <span>#${idx+1}</span>
            <button type="button" class="remove">Quitar</button>
          </div>
        </div>
      `;
      card.querySelector('.remove').addEventListener('click', () => {
        alert('Demo: remover foto individual se implementa luego con DataTransfer.');
      });
      preview.appendChild(card);
    });
  }

  // Sidebar smooth scroll
  document.querySelectorAll('.side-item[data-goto]').forEach(li => {
    li.addEventListener('click', () => {
      const id = li.getAttribute('data-goto');
      const el = document.getElementById(id);
      if (!el) return;
      const y = el.getBoundingClientRect().top + window.scrollY - 96;
      window.scrollTo({ top: y, behavior: 'smooth' });
    });
  });

  btnSave?.addEventListener('click', () => {
    alert('Demo UI: aquí iría el guardado real del Site Survey.');
  });

  render();
});