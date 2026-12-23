"""Mobile access to the existing Site Survey AI, with bearer scope and rate limit."""
import json
from .views import endpoint, reply, error, limited
from . import project12
from ai_assistant import views as ai

@endpoint('POST', authenticated=True)
def assistance(request, pk):
    user = request.mobile_user
    if not project12.project(user):
        return error('forbidden', 403)
    if pk:
        survey = project12.target(user, 'levantamientos', pk)
        if survey is None:
            return error('not_found', 404)
        if not survey.is_editable():
            return error('action_not_allowed', 403)
    try:
        if request.content_type != 'application/json' or len(request.body) > 48000:
            raise ValueError
        data = json.loads(request.body)
        mode, text = data['mode'], data['text']
        if mode not in ('analyze', 'refine') or not isinstance(text, str) or not 0 < len(text.strip()) <= 8000:
            raise ValueError
    except (ValueError, TypeError, KeyError):
        return error('invalid_ai_input', 400)
    if limited(f'survey121:{user.pk}', 5, 300):
        return error('rate_limited', 429)
    # Reuse the web service, never expose the provider key to Android.
    request.user = user
    response = (ai.analyze_survey if mode == 'analyze' else ai.refine)(request)
    if response.status_code != 200:
        return error('ai_unavailable', 502)
    try:
        result = json.loads(response.content)
        if result.get('success') is not True:
            raise ValueError
        output = result['data'] if mode == 'analyze' else {'refined_text': result['refined_text']}
        keys = ('descripcion', 'materiales', 'servicios') if mode == 'analyze' else ('refined_text',)
        if any(not isinstance(output.get(k), str) or len(output[k]) > 30000 for k in keys):
            raise ValueError
        return reply({'success': True, 'data': {k: output[k] for k in keys}, 'warning': str(result.get('warning') or '')[:1000]})
    except (ValueError, TypeError, KeyError, AttributeError):
        return error('invalid_ai_response', 502)
