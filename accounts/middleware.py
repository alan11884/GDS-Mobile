class DisableClientCacheMiddleware:
    """
    Middleware que desactiva el almacenamiento en caché del navegador (BFCache / disk cache)
    en páginas dinámicas y sesiones autenticadas.
    
    Garantiza que al pulsar el botón 'Atrás' del navegador tras cerrar sesión,
    el navegador no muestre la pantalla anterior desde memoria caché, sino que
    fuerce una petición al servidor, el cual redirige a /login/ al no haber sesión activa.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path_info
        if not path.startswith(('/static/', '/media/')):
            response['Cache-Control'] = 'no-cache, no-store, must-revalidate, private, max-age=0'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'
        return response


class WarehouseAccess:
    """Warehouse accounts only need their work queue and authentication."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, args, kwargs):
        from django.http import HttpResponseForbidden
        match = request.resolver_match
        if match.namespace == 'mobile_api':
            return None  # Bearer authentication has its own role check.
        if request.user.is_authenticated and request.user.role == 'almacen':
            if match.view_name not in {'dashboard', 'login', 'logout', 'warehouse',
                                        'warehouse_upload', 'warehouse_file', 'material_history'}:
                return HttpResponseForbidden('Acceso restringido a Almacén.')
