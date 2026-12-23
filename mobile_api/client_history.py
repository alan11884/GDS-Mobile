from dashboard.models import Cliente
from .modules import surveys_for
from .views import body, endpoint, error, reply, report_scope


def client_coordinates(data, *, decimal_places=7):
    from decimal import Decimal, InvalidOperation
    result = {}
    for key, limit in (('lat', 90), ('lng', 180)):
        raw = data.get(key, '')
        if not isinstance(raw, str) or len(raw) > 30:
            raise ValueError(key)
        result[key] = None
        if raw.strip():
            try:
                number = Decimal(raw)
                if not number.is_finite() or abs(number) > limit:
                    raise ValueError(key)
                result[key] = number.quantize(Decimal(1).scaleb(-decimal_places))
            except InvalidOperation:
                raise ValueError(key)
    if (result['lat'] is None) != (result['lng'] is None):
        raise ValueError('coordinates')
    return result


def register_report_client(report):
    # Follow the site catalog's name-based identity. Keep branch data on each report.
    name = report.cliente.strip()
    if name and not Cliente.objects.filter(nombre__iexact=name).exists():
        Cliente.objects.create(
            nombre=name, direccion=report.direccion, ciudad=report.ciudad,
            telefono=report.cliente_telefono, contacto=report.cliente_contacto,
        )


def history(user, field, query):
    sources = [
        (report_scope(user), 'cliente', 'direccion', 'cliente_contacto', 'cliente_telefono'),
        (surveys_for(user), 'cliente_nombre', 'cliente_direccion', 'cliente_contacto', 'cliente_telefono'),
    ]
    if user.role in ('admin', 'admin_ventas'):
        sources.append((Cliente.objects.all(), 'nombre', 'direccion', 'contacto', 'telefono'))

    matches = {}
    keys = ('cliente', 'direccion', 'cliente_contacto', 'cliente_telefono', 'ciudad', 'lat', 'lng')
    for rows, name, address, contact, phone in sources:
        lookup = name if field == 'cliente' else address
        for word in query.split()[:10]:
            rows = rows.filter(**{lookup + '__icontains': word})
        columns = [name, address, contact, phone, 'ciudad']
        if rows.model is not Cliente:
            columns.extend(['lat', 'lng'])
        rows = rows.exclude(**{name: ''}).exclude(**{name: None})
        # Distinct locations first so a recurring service cannot occupy the entire list.
        locations = set()
        for values in rows.order_by('-updated_at', '-pk').values_list('updated_at', *columns).iterator(chunk_size=50):
            stamp = values[0].timestamp() if values[0] else 0
            record = {k: '' if v is None else str(v).strip() for k, v in zip(keys, values[1:])}
            identity = tuple(' '.join(record[k].casefold().split()) for k in ('cliente', 'direccion', 'ciudad'))
            if not identity[0]:
                continue
            previous, old = matches.get(identity, (0, {}))
            primary, fallback = (record, old) if stamp > previous else (old, record)
            merged = {k: primary.get(k) or fallback.get(k, '') for k in keys}
            if not primary.get('lat') or not primary.get('lng'):
                for coordinate in ('lat', 'lng'):
                    merged[coordinate] = fallback.get(coordinate, '')
            matches[identity] = (max(stamp, previous), merged)
            locations.add(identity)
            if len(locations) >= 12:
                break
    ranked = sorted(matches.values(), key=lambda pair: (
        not pair[1][field].casefold().startswith(query.casefold()), -pair[0]))
    return [row for _, row in ranked[:5]]


@endpoint('POST', authenticated=True)
def suggestions(request):
    user = request.mobile_user
    if user.role not in ('admin', 'admin_ventas', 'cotizadores', 'tecnicos', 'tecnico', 'proyectistas', 'proyectista'):
        return error('forbidden', 403)
    data = body(request) or {}
    field, query = data.get('field'), data.get('query')
    if field not in ('cliente', 'direccion') or not isinstance(query, str) or not 2 <= len(query.strip()) <= 1500:
        return error('invalid_search', 400)
    return reply({'items': history(user, field, query.strip())})
