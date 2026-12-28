from ai_assistant.views import refine_draft_text, transcribe_audio_file
from .views import body, endpoint, error, reply


@endpoint('POST', authenticated=True)
def transcribe_audio(request):
    if 'audio' not in request.FILES:
        return error('missing_audio', 400)

    transcription, err_msg, status_code = transcribe_audio_file(request.FILES['audio'])
    if err_msg:
        return error(err_msg, status_code)
    return reply({'transcription': transcription})


@endpoint('POST', authenticated=True)
def refine_text(request):
    data = body(request) or {}
    text = (data.get('text') or '').strip() if isinstance(data.get('text'), str) else ''
    if not text or len(text) > 15000:
        return error('invalid_text', 400)

    refined, warning = refine_draft_text(text)
    payload = {'refined_text': refined}
    if warning:
        payload['warning'] = warning
    return reply(payload)
