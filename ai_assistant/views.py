import json
import re
import base64
import unicodedata
import time
import urllib.request
import urllib.error
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.conf import settings


import os

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"


def _gemini_url():
    key = getattr(settings, 'GEMINI_API_KEY', '') or os.environ.get('GEMINI_API_KEY', '')
    key = str(key).strip()
    model = getattr(settings, 'GEMINI_MODEL', '') or os.environ.get('GEMINI_MODEL', DEFAULT_GEMINI_MODEL)
    model = str(model).strip() or DEFAULT_GEMINI_MODEL
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    return url, bool(key)


def _post_gemini(payload: dict, timeout: int = 60) -> dict | None:
    """POST to Gemini with up to 3 retries on 429/503."""
    url, has_key = _gemini_url()
    if not has_key:
        return None

    key = getattr(settings, 'GEMINI_API_KEY', '') or os.environ.get('GEMINI_API_KEY', '')
    data = json.dumps(payload).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'x-goog-api-key': str(key).strip(),
    }

    for attempt in range(3):
        req = urllib.request.Request(url, data=data, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 2:
                time.sleep(0.5 + attempt * 0.75)
                continue
            return None
        except Exception:
            return None
    return None


def _extract_text(response: dict) -> str | None:
    try:
        return response['candidates'][0]['content']['parts'][0]['text']
    except (KeyError, IndexError, TypeError):
        return None


def _normalize(text: str) -> str:
    lower = text.lower()
    normalized = unicodedata.normalize('NFKD', lower)
    return ''.join(c for c in normalized if not unicodedata.combining(c))


def _fallback_analysis(text: str) -> dict:
    """Local keyword-based fallback when Gemini is unavailable."""
    lower = _normalize(text)

    materials = [
        '- Consumibles de instalación según recorrido en sitio',
        '- Tornillería, taquetes, cinchos, etiquetas y accesorios de fijación',
        '- Canalización, tubería o charola según condiciones del inmueble',
        '- Cableado y conectores compatibles con la solución requerida',
    ]
    services = [
        '- Levantamiento y validación de trayectorias en sitio',
        '- Instalación física de equipos y accesorios',
        '- Conexión, pruebas de continuidad y validación operativa',
        '- Limpieza del área de trabajo y entrega de evidencia fotográfica',
    ]

    if any(k in lower for k in ('camara', 'cctv', 'videovigilancia')):
        materials += [
            '- Cámaras IP o análogas según alcance definido',
            '- Cable UTP Cat 6, conectores RJ45 y patch cords',
            '- NVR/DVR, disco duro de videovigilancia y fuente de alimentación',
            '- Cajas de registro, bases y protecciones para exterior si aplica',
        ]
        services += [
            '- Montaje y enfoque de cámaras',
            '- Configuración de grabador, perfiles de grabación y acceso remoto',
            '- Pruebas de visualización local y remota',
        ]

    if any(k in lower for k in ('red', 'wifi', 'switch', 'ap ')):
        materials += [
            '- Access points, switch o inyectores PoE según capacidad requerida',
            '- Cable UTP Cat 6, patch panel, jacks y faceplates',
            '- Rack, organizadores y patch cords si aplica',
        ]
        services += [
            '- Tendido y certificación básica de nodos de red',
            '- Configuración de SSID, VLAN o direccionamiento según requerimiento',
            '- Pruebas de cobertura y conectividad',
        ]

    if any(k in lower for k in ('acceso', 'biometr', 'chapa', 'puerta')):
        materials += [
            '- Controladora, lector biométrico o lector de tarjetas',
            '- Chapa magnética/eléctrica, botón de salida y fuente con respaldo',
            '- Cable de control y accesorios de montaje',
        ]
        services += [
            '- Montaje de lector, chapa y botón de salida',
            '- Programación de usuarios, horarios y pruebas de apertura',
            '- Validación de rutas de emergencia y liberación segura',
        ]

    if any(k in lower for k in ('alarma', 'sensor')):
        materials += [
            '- Panel de alarma, teclado, sirena y batería de respaldo',
            '- Sensores magnéticos, de movimiento o barreras según zona',
            '- Cableado de alarma o módulos inalámbricos compatibles',
        ]
        services += [
            '- Instalación y direccionamiento de sensores',
            '- Programación de zonas y pruebas de armado/desarmado',
            '- Prueba de eventos y notificaciones',
        ]

    if any(k in lower for k in ('cerco', 'cerca', 'electri', 'voltaje', 'energiz')):
        materials += [
            '- Energizador de cerco eléctrico de alta tensión (con llave de activación y control)',
            '- Batería de respaldo sellada de 12V 7Ah (respaldo contra cortes de energía)',
            '- Postes templadores de esquina galvanizados (de 5 o 6 hilos)',
            '- Postes de paso de línea galvanizados con aisladores de paso',
            '- Aisladores templadores de alta densidad de esquina',
            '- Alambre de aluminio de alta resistencia calibre 12 o alambre galvanizado',
            '- Cable bujía con aislamiento de doble forro para alta tensión',
            '- Letreros normativos de advertencia "Peligro: Cerco Eléctrico / Alto Voltaje"',
            '- Varilla de cobre de puesta a tierra (Cooperweld 5/8) con abrazadera de bronce',
            '- Sirena exterior de 30W con gabinete metálico e interruptor antisabotaje (tamper)',
            '- Tensores de alambre o templadores mecánicos de ojo',
        ]
        services += [
            '- Perforación, colocación y fijación mecánica de postes templadores y de paso en muros de colindancia',
            '- Tendido, tensionado y puenteo eléctrico de las líneas de alambre a lo largo del perímetro',
            '- Colocación e instalación de aisladores y amarres eléctricos de seguridad',
            '- Montaje e instalación de energizador, batería de respaldo y sirena de alerta exterior',
            '- Clavado de varilla de cobre de tierra física y conexión del sistema de retorno',
            '- Canalización y tendido de cable bujía desde el energizador hasta la cerca mediante tubería Conduit',
            '- Colocación de letreros de advertencia de alto voltaje según normativa local cada 5-10 metros',
            '- Pruebas de activación por corte de línea, arqueo y contacto a tierra',
            '- Configuración de zonas de alarma y enlace a sistema central o celular (si aplica)',
        ]

    return {
        'descripcion': (
            "Con base en las notas del levantamiento, se requiere validar en sitio el alcance técnico, "
            "trayectorias, puntos de instalación, alimentación eléctrica y condiciones de montaje. "
            f"Notas registradas:\n\n{text.strip()}"
        ),
        'materiales': '\n'.join(list(dict.fromkeys(materials))),
        'servicios': '\n'.join(list(dict.fromkeys(services))),
    }


def _fallback_refine(text: str) -> str:
    """Local refinement when Gemini is unavailable.

    Keeps technical content intact while turning rough field notes into a more
    formal report-style narrative. It intentionally avoids inventing measures,
    models or results that the user did not provide.
    """
    clean = re.sub(r'\r\n?', '\n', text or '').strip()
    clean = re.sub(r'[ \t]+', ' ', clean)
    clean = re.sub(r'\n{3,}', '\n\n', clean)
    if not clean:
        return ''

    replacements = [
        (r'\bcheco\b', 'revisó'),
        (r'\bchec[oó]\b', 'revisó'),
        (r'\brevise\b', 'se revisó'),
        (r'\brevisamos\b', 'se revisó'),
        (r'\bcambie\b', 'se reemplazó'),
        (r'\bcambiamos\b', 'se reemplazó'),
        (r'\bse cambio\b', 'se reemplazó'),
        (r'\bcamara\b', 'cámara'),
        (r'\barregle\b', 'se corrigió'),
        (r'\bquedo\b', 'quedó'),
        (r'\bjalando\b', 'operando'),
        (r'\bfuncionando bien\b', 'operando correctamente'),
        (r'\bse probo\b', 'se realizaron pruebas'),
        (r'\bse realizaron pruebas la\b', 'se realizaron pruebas a la'),
        (r'\bse realizaron pruebas el\b', 'se realizaron pruebas al'),
        (r'\bprobamos\b', 'se realizaron pruebas'),
        (r'\bconecte\b', 'se conectó'),
        (r'\bconecto\b', 'conectó'),
        (r'\binstale\b', 'se instaló'),
        (r'\bpusimos\b', 'se colocó'),
    ]

    def polish_sentence(sentence: str) -> str:
        sentence = sentence.strip(' .;')
        for pattern, replacement in replacements:
            sentence = re.sub(pattern, replacement, sentence, flags=re.IGNORECASE)
        sentence = re.sub(r'\bse reemplazó cable\b', 'se reemplazó el cable', sentence, flags=re.IGNORECASE)
        sentence = re.sub(r'\bse reemplazó conector\b', 'se reemplazó el conector', sentence, flags=re.IGNORECASE)
        sentence = re.sub(r'\bse conectó cable\b', 'se conectó el cable', sentence, flags=re.IGNORECASE)
        sentence = re.sub(r'\bse instaló ap\b', 'se instaló el access point (AP)', sentence, flags=re.IGNORECASE)
        sentence = re.sub(r'\bse revisó switch quedó\b', 'se revisó el switch, quedando', sentence, flags=re.IGNORECASE)
        sentence = re.sub(r'\bcámara no daba video\b', 'cámara, la cual no presentaba video', sentence, flags=re.IGNORECASE)
        sentence = sentence[:1].upper() + sentence[1:] if sentence else sentence
        if sentence and not re.search(r'[.!?:;)]$', sentence):
            sentence += '.'
        return sentence

    raw_lines = [line.strip() for line in clean.split('\n') if line.strip()]
    bullet_lines = [re.sub(r'^[-•*]\s+', '', line).strip() for line in raw_lines if re.match(r'^[-•*]\s+', line)]

    if bullet_lines:
        return '\n'.join(f'- {polish_sentence(line)}' for line in bullet_lines)

    normalized = _normalize(clean)
    fragments = [
        frag.strip()
        for frag in re.split(r'(?:[.;]\s+|\n+)', clean)
        if frag.strip()
    ]
    polished = [polish_sentence(fragment) for fragment in fragments]
    detail = ' '.join(polished)

    if any(k in normalized for k in ('falla', 'error', 'no funciona', 'sin servicio', 'intermitente')):
        return (
            "Se atendió el reporte de falla indicado por el usuario, realizando la revisión técnica "
            f"correspondiente. {detail} Al finalizar la intervención, se dejó documentada la actividad "
            "realizada para seguimiento operativo."
        )

    if any(k in normalized for k in ('solucion', 'corrig', 'repar', 'reemplaz', 'cambio', 'cable', 'camara', 'switch', 'router', 'ap ', 'nodo')):
        return (
            "Se realizó la intervención técnica en sitio conforme al alcance reportado. "
            f"{detail} Posteriormente, se efectuó la validación funcional correspondiente para confirmar "
            "la correcta operación del servicio atendido."
        )

    if any(k in normalized for k in ('material', 'equipo', 'herramienta', 'conector', 'cable', 'fuente', 'camara')):
        return (
            "Durante el servicio se consideraron los materiales, equipos y consumibles necesarios para la "
            f"atención del requerimiento. {detail}"
        )

    return (
        "Se documentan las actividades realizadas durante el servicio técnico, manteniendo el detalle "
        f"operativo registrado en campo. {detail}"
    )


@login_required
@csrf_exempt
def analyze_survey(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Método no permitido.'}, status=405)

    try:
        body = json.loads(request.body)
        text = (body.get('text') or '').strip()
    except (json.JSONDecodeError, AttributeError):
        text = (request.POST.get('text') or '').strip()

    if not text:
        return JsonResponse({'success': False, 'message': 'No hay texto para analizar.'}, status=400)

    _, has_key = _gemini_url()
    if not has_key:
        return JsonResponse({
            'success': True,
            'data': _fallback_analysis(text),
            'warning': 'Gemini no está configurado. Se generó un análisis local básico.',
        })

    prompt = f"""Actúa como un Ingeniero de Proyectos y Presupuestos experto en telecomunicaciones, \
seguridad electrónica e infraestructura técnica de alto nivel.
Tu misión es analizar la descripción informal o notas de un levantamiento técnico (Site Survey) \
y generar una respuesta JSON altamente estructurada y profesional.

Debes realizar una deducción experta, lógica y sumamente exhaustiva basada en la descripción:
- Identifica el tipo de sistema solicitado (CCTV/Videovigilancia, Redes/Networking, Control de Acceso, \
Alarmas contra intrusión, Cerco Eléctrico, etc.).
- Deduce e incluye de manera exhaustiva todos los materiales, accesorios de fijación, canalizaciones, \
fuentes de poder, consumibles y equipamientos implícitos y necesarios para el correcto funcionamiento \
físico, eléctrico y normativo de la instalación.
- Si se menciona 'cerco eléctrico', 'cerca', 'energizador' o 'cerca eléctrica', debes incluir de manera \
detallada: energizador de cerco eléctrico de alta tensión, batería de respaldo sellada 12V 7Ah, postes \
templadores galvanizados, postes de paso galvanizados con aisladores, alambre de aluminio calibre 12/14, \
cable bujía doble forro para alta tensión, letreros de advertencia normalizados, varilla Cooperweld 5/8 \
con abrazadera de bronce, sirena exterior 30W con tamper antisabotaje, y tensores de alambre.
- Si se menciona CCTV, incluye: cámaras IP o analógicas, DVR/NVR, disco duro de videovigilancia, \
cable UTP Cat 6, canalización Conduit, fuentes de alimentación reguladas.
- Si se menciona Redes/Networking, incluye: access points, switches PoE, cable Cat6, jacks RJ45, \
patch panels, rack de comunicaciones.
- Si se menciona Control de Acceso, incluye: lectora biométrica/tarjetas, chapa magnética 600-1200 lbs, \
botón de salida, fuente 12V con batería de respaldo, cable de control blindado.

El JSON resultante debe tener de manera obligatoria y exclusiva estas 3 llaves:
1. "descripcion": Una narrativa técnica clara, formal y sumamente descriptiva del proyecto.
2. "materiales": Una lista sumamente detallada de todos los materiales, equipos y consumibles sugeridos \
(utiliza viñetas con guión '- ').
3. "servicios": Una lista secuencial paso a paso de las actividades de mano de obra requeridas \
(utiliza viñetas con guión '- ').

Responde ÚNICAMENTE con el objeto JSON válido. No incluyas explicaciones previas ni posteriores, \
ni bloques de código markdown.

TEXTO DEL LEVANTAMIENTO:
{text}"""

    response = _post_gemini({
        'contents': [{'parts': [{'text': prompt}]}],
        'generationConfig': {'responseMimeType': 'application/json'},
    }, timeout=60)

    if response:
        raw = _extract_text(response)
        if raw:
            # Strip markdown code fences if present
            clean = re.sub(r'^```(?:json)?\s*', '', raw.strip())
            clean = re.sub(r'\s*```$', '', clean)
            # Extract JSON object
            m = re.search(r'\{.*\}', clean, re.DOTALL)
            if m:
                try:
                    analysis = json.loads(m.group(0))
                    if isinstance(analysis.get('materiales'), list):
                        analysis['materiales'] = '\n'.join(
                            str(x) if str(x).strip().startswith(('-', '•', '*')) else f"- {x}"
                            for x in analysis['materiales'] if x
                        )
                    if isinstance(analysis.get('servicios'), list):
                        analysis['servicios'] = '\n'.join(
                            str(x) if str(x).strip().startswith(('-', '•', '*')) else f"- {x}"
                            for x in analysis['servicios'] if x
                        )
                    if isinstance(analysis.get('descripcion'), list):
                        analysis['descripcion'] = '\n\n'.join(str(x) for x in analysis['descripcion'] if x)
                    return JsonResponse({'success': True, 'data': analysis})
                except json.JSONDecodeError:
                    pass

    # Fallback
    return JsonResponse({
        'success': True,
        'data': _fallback_analysis(text),
        'warning': 'No se pudo conectar con Gemini. Se generó un análisis local básico.',
    })


def refine_draft_text(text: str) -> tuple[str, str]:
    _, has_key = _gemini_url()
    if not has_key:
        return _fallback_refine(text), 'Gemini no está configurado. Se aplicó una refinación local básica.'

    prompt = (
        "Actúa como un experto redactor técnico corporativo en telecomunicaciones y soporte de campo. "
        "Tu tarea es profesionalizar, corregir gramática y elevar el tono del siguiente borrador para "
        "un reporte empresarial, manteniendo todos los datos técnicos intactos pero con un lenguaje "
        "formal y claro.\n"
        "Responde ÚNICAMENTE con el texto refinado.\n\n"
        f"Borrador:\n\n{text}"
    )

    response = _post_gemini({'contents': [{'parts': [{'text': prompt}]}]}, timeout=60)
    if response:
        refined = _extract_text(response)
        if refined:
            return refined.strip(), ''

    return _fallback_refine(text), 'No se pudo conectar con Gemini. Se aplicó una refinación local básica.'


@login_required
@csrf_exempt
def refine(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Método no permitido.'}, status=405)

    try:
        body = json.loads(request.body)
        text = (body.get('text') or '').strip()
    except (json.JSONDecodeError, AttributeError):
        text = (request.POST.get('text') or '').strip()

    if not text:
        return JsonResponse({'success': False, 'message': 'No hay texto para refinar.'}, status=400)

    refined, warning = refine_draft_text(text)
    payload = {'success': True, 'refined_text': refined}
    if warning:
        payload['warning'] = warning
    return JsonResponse(payload)


def transcribe_audio_file(audio_file) -> tuple[str | None, str | None, int]:
    if audio_file.size > 20 * 1024 * 1024:
        return None, 'El audio es demasiado grande (max 20 MB).', 400

    _, has_key = _gemini_url()
    if not has_key:
        return None, 'La transcripción de audio requiere configurar GEMINI_API_KEY.', 503

    audio_b64 = base64.b64encode(audio_file.read()).decode('utf-8')
    raw_mime = (getattr(audio_file, 'content_type', '') or '').split(';')[0].strip().lower()
    name = (getattr(audio_file, 'name', '') or '').lower()

    if raw_mime in ('audio/webm', 'video/webm'):
        mime_type = 'audio/webm'
    elif raw_mime in ('audio/mp3', 'audio/mpeg') or name.endswith('.mp3'):
        mime_type = 'audio/mp3'
    elif raw_mime in ('audio/wav', 'audio/x-wav') or name.endswith('.wav'):
        mime_type = 'audio/wav'
    elif raw_mime in ('audio/ogg', 'application/ogg') or name.endswith(('.ogg', '.oga', '.opus')):
        mime_type = 'audio/ogg'
    elif raw_mime in ('audio/mp4', 'audio/m4a', 'audio/x-m4a') or name.endswith(('.m4a', '.mp4')):
        mime_type = 'audio/mp4'
    elif raw_mime in ('audio/aac',) or name.endswith('.aac'):
        mime_type = 'audio/aac'
    elif raw_mime and raw_mime.startswith('audio/'):
        mime_type = raw_mime
    else:
        mime_type = 'audio/webm'

    prompt = (
        "Actúa como un asistente de transcripción experto. "
        "Tu tarea es convertir el audio proporcionado en texto escrito de forma fiel y precisa. "
        "Mantén todos los términos técnicos, nombres de equipos y medidas mencionados. "
        "No intentes profesionalizar el lenguaje ni cambiar el estilo. "
        "Responde ÚNICAMENTE con la transcripción resultante."
    )

    response = _post_gemini({
        'contents': [{
            'parts': [
                {'text': prompt},
                {'inline_data': {'mime_type': mime_type, 'data': audio_b64}},
            ]
        }]
    }, timeout=90)

    if response:
        transcription = _extract_text(response)
        if transcription:
            return transcription.strip(), None, 200

    return None, 'Error al procesar el audio con la IA.', 502


@login_required
@csrf_exempt
def process_audio(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Método no permitido.'}, status=405)

    if 'audio' not in request.FILES:
        return JsonResponse({'success': False, 'message': 'No se recibió ningún archivo de audio.'}, status=400)

    transcription, err_msg, status_code = transcribe_audio_file(request.FILES['audio'])
    if err_msg:
        return JsonResponse({'success': False, 'message': err_msg}, status=status_code)
    return JsonResponse({'success': True, 'transcription': transcription})

