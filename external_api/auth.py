import hmac

from django.conf import settings
from django.http import JsonResponse


def _extract_token(request):
    auth_header = request.headers.get('Authorization', '').strip()
    if auth_header.lower().startswith('bearer '):
        return auth_header[7:].strip()
    return request.headers.get('X-API-Key', '').strip()


def require_api_token(view_func):
    def wrapper(request, *args, **kwargs):
        expected_token = getattr(settings, 'GDS_EXTERNAL_API_TOKEN', '')
        received_token = _extract_token(request)

        if not expected_token:
            return JsonResponse({
                'success': False,
                'error': 'api_token_not_configured',
                'message': 'La API externa no tiene token configurado.',
            }, status=503)

        if not received_token or not hmac.compare_digest(received_token, expected_token):
            return JsonResponse({
                'success': False,
                'error': 'unauthorized',
                'message': 'Token de API invalido o ausente.',
            }, status=401)

        return view_func(request, *args, **kwargs)

    return wrapper
