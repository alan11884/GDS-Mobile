(function () {
  'use strict';

  function initSignaturePad() {
    const dialog = document.getElementById('firmaClienteDialog');
    const canvas = document.getElementById('firmaClienteCanvas');
    const input = document.getElementById('firmaClienteInput');
    const openButton = document.getElementById('btnAbrirFirma');
    const cancelButton = document.getElementById('btnCancelarFirma');
    const cancelSecondaryButton = document.getElementById('btnCancelarFirmaSecundario');
    const saveButton = document.getElementById('btnGuardarFirma');
    const clearButton = document.getElementById('btnLimpiarFirma');
    const undoButton = document.getElementById('btnDeshacerFirma');
    const preview = document.getElementById('firmaClientePreview');
    const previewBox = document.getElementById('firmaClientePreviewBox');
    const state = document.getElementById('firmaClienteEstado');
    if (!dialog || !canvas || !input || !openButton) return;

    const context = canvas.getContext('2d');
    let drawing = false;
    let activePointerId = null;
    let activeInputKind = null;
    let lastPoint = null;
    let lastMidPoint = null;
    let workingHasInk = false;
    let pixelRatio = 1;
    const undoStack = [];

    function updateUndoButton() {
      if (undoButton) undoButton.disabled = undoStack.length === 0;
    }

    function updatePreview() {
      const signature = input.value;
      if (previewBox) previewBox.hidden = !signature;
      if (preview) {
        if (signature) preview.src = signature;
        else preview.removeAttribute('src');
      }
      if (state) state.textContent = signature ? 'Firma registrada' : 'Sin firma registrada';
      openButton.textContent = signature ? 'Cambiar firma' : 'Firmar cliente';
    }

    function drawSavedSignature(signature) {
      context.clearRect(0, 0, canvas.width, canvas.height);
      if (!signature) {
        workingHasInk = false;
        return;
      }
      const image = new Image();
      image.onload = function () {
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        workingHasInk = true;
      };
      image.src = signature;
    }

    function resizeCanvas(signatureToRestore) {
      if (!dialog.open || drawing) return;
      const signature = typeof signatureToRestore === 'string'
        ? signatureToRestore
        : (workingHasInk ? canvas.toDataURL('image/png') : '');
      const rect = canvas.getBoundingClientRect();
      pixelRatio = Math.max(window.devicePixelRatio || 1, 1);
      canvas.width = Math.max(Math.round(rect.width * pixelRatio), 1);
      canvas.height = Math.max(Math.round(rect.height * pixelRatio), 1);
      context.setTransform(1, 0, 0, 1, 0, 0);
      context.lineWidth = 3.5 * pixelRatio;
      context.lineCap = 'round';
      context.lineJoin = 'round';
      context.strokeStyle = '#17233b';
      undoStack.length = 0;
      updateUndoButton();
      drawSavedSignature(workingHasInk ? signature : '');
    }

    function point(clientX, clientY) {
      const rect = canvas.getBoundingClientRect();
      return {
        x: (clientX - rect.left) * canvas.width / rect.width,
        y: (clientY - rect.top) * canvas.height / rect.height,
      };
    }

    function persistSignature() {
      input.value = workingHasInk ? canvas.toDataURL('image/png') : '';
      updatePreview();
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }

    function startStroke(pointerId, startPoint, inputKind) {
      undoStack.push({
        image: context.getImageData(0, 0, canvas.width, canvas.height),
        hasInk: workingHasInk,
      });
      updateUndoButton();
      drawing = true;
      activePointerId = pointerId;
      activeInputKind = inputKind;
      lastPoint = startPoint;
      lastMidPoint = startPoint;
      context.beginPath();
      context.arc(lastPoint.x, lastPoint.y, context.lineWidth / 2, 0, Math.PI * 2);
      context.fillStyle = '#17233b';
      context.fill();
      workingHasInk = true;
    }

    function moveStroke(nextPoint) {
      if (!drawing || (nextPoint.x === lastPoint.x && nextPoint.y === lastPoint.y)) return;
      const midpoint = {
        x: (lastPoint.x + nextPoint.x) / 2,
        y: (lastPoint.y + nextPoint.y) / 2,
      };
      context.beginPath();
      context.moveTo(lastMidPoint.x, lastMidPoint.y);
      context.quadraticCurveTo(lastPoint.x, lastPoint.y, midpoint.x, midpoint.y);
      context.stroke();
      lastPoint = nextPoint;
      lastMidPoint = midpoint;
    }

    function finishStroke() {
      if (!drawing) return;
      context.beginPath();
      context.moveTo(lastMidPoint.x, lastMidPoint.y);
      context.quadraticCurveTo(lastPoint.x, lastPoint.y, lastPoint.x, lastPoint.y);
      context.stroke();
      drawing = false;
      activePointerId = null;
      activeInputKind = null;
      lastPoint = null;
      lastMidPoint = null;
    }

    openButton.addEventListener('click', function () {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else       dialog.setAttribute('open', '');
      workingHasInk = Boolean(input.value);
      requestAnimationFrame(function () {
        resizeCanvas(input.value);
      });
    });

    if (cancelButton) {
      cancelButton.addEventListener('click', function () {
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      });
    }
    if (cancelSecondaryButton) {
      cancelSecondaryButton.addEventListener('click', function () {
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      });
    }

    if (saveButton) {
      saveButton.addEventListener('click', function () {
        persistSignature();
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      });
    }

    canvas.addEventListener('pointerdown', function (event) {
      if (!event.isPrimary || event.pointerType === 'touch' || (event.pointerType === 'mouse' && event.button !== 0)) return;
      event.preventDefault();
      startStroke(event.pointerId, point(event.clientX, event.clientY), 'pointer');
      canvas.setPointerCapture(event.pointerId);
    });

    canvas.addEventListener('pointermove', function (event) {
      if (!drawing || activeInputKind !== 'pointer' || event.pointerId !== activePointerId) return;
      event.preventDefault();
      const samples = typeof event.getCoalescedEvents === 'function'
        ? event.getCoalescedEvents()
        : [event];
      samples.forEach(sample => moveStroke(point(sample.clientX, sample.clientY)));
    });

    ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(function (name) {
      canvas.addEventListener(name, function (event) {
        if (!drawing || activeInputKind !== 'pointer' || event.pointerId !== activePointerId) return;
        if (name !== 'lostpointercapture') moveStroke(point(event.clientX, event.clientY));
        finishStroke();
      });
    });

    canvas.addEventListener('touchstart', function (event) {
      if (drawing || event.changedTouches.length !== 1) return;
      event.preventDefault();
      const touch = event.changedTouches[0];
      startStroke(touch.identifier, point(touch.clientX, touch.clientY), 'touch');
    }, { passive: false });

    canvas.addEventListener('touchmove', function (event) {
      if (!drawing || activeInputKind !== 'touch') return;
      event.preventDefault();
      const touch = Array.from(event.changedTouches).find(item => item.identifier === activePointerId);
      if (touch) moveStroke(point(touch.clientX, touch.clientY));
    }, { passive: false });

    ['touchend', 'touchcancel'].forEach(function (name) {
      canvas.addEventListener(name, function (event) {
        if (!drawing || activeInputKind !== 'touch') return;
        const touch = Array.from(event.changedTouches).find(item => item.identifier === activePointerId);
        if (!touch) return;
        event.preventDefault();
        moveStroke(point(touch.clientX, touch.clientY));
        finishStroke();
      }, { passive: false });
    });

    if (clearButton) {
      clearButton.addEventListener('click', function () {
        context.clearRect(0, 0, canvas.width, canvas.height);
        workingHasInk = false;
        undoStack.length = 0;
        updateUndoButton();
      });
    }

    if (undoButton) {
      undoButton.addEventListener('click', function () {
        const previous = undoStack.pop();
        if (!previous) return;
        context.putImageData(previous.image, 0, 0);
        workingHasInk = previous.hasInk;
        updateUndoButton();
      });
    }

    dialog.addEventListener('click', function (event) {
      if (event.target === dialog) {
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      }
    });

    dialog.addEventListener('close', updatePreview);
    window.addEventListener('resize', resizeCanvas);
    updatePreview();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initSignaturePad);
  else initSignaturePad();
})();
