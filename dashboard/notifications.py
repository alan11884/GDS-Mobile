from django.db.models import Q
import re
import unicodedata
import logging

from accounts.models import CustomUser
from dashboard.models import Notification


logger = logging.getLogger(__name__)


ROLE_LABELS = {
    'admin': 'Administrador',
    'admin_ventas': 'Admin. de ventas',
    'proyectistas': 'Proyectista',
    'proyectista': 'Proyectista',
    'cotizadores': 'Cotizador',
    'tecnicos': 'Técnico',
    'tecnico': 'Técnico',
    'soporte_tecnico': 'Soporte técnico',
    'cliente': 'Cliente',
}

CATEGORY_LABELS = {
    'site_survey': 'Site Survey',
    'reportes': 'Reportes',
    'cotizaciones': 'Cotizaciones',
    'usuarios': 'Usuarios',
    'fotograficos': 'Reporte fotográfico',
    'memoria_tecnica': 'Memoria técnica',
    'gastos': 'Gastos',
}


def role_label(user):
    if not user:
        return ''
    role = getattr(user, 'role', '') or ''
    return ROLE_LABELS.get(role, role.replace('_', ' ').strip().title())


def actor_label(actor):
    if not actor or not getattr(actor, 'is_authenticated', False):
        return ''
    name = (getattr(actor, 'name', '') or getattr(actor, 'username', '') or '').strip()
    role = role_label(actor)
    if name and role:
        return f'{name} ({role})'
    return name or role


def category_label(category):
    if not category:
        return 'Sistema'
    return CATEGORY_LABELS.get(category, category.replace('_', ' ').strip().title())


def serialize_notification(item, link_url=None):
    actor = getattr(item, 'actor', None)
    actor_data = None
    if actor:
        actor_data = {
            'id': actor.pk,
            'name': (getattr(actor, 'name', '') or getattr(actor, 'username', '') or '').strip(),
            'username': getattr(actor, 'username', '') or '',
            'role': getattr(actor, 'role', '') or '',
            'role_label': role_label(actor),
        }
    return {
        'id': item.id,
        'title': item.title,
        'body': item.body,
        'level': item.level,
        'category': item.category,
        'category_label': category_label(item.category),
        'target_type': item.target_type,
        'target_id': item.target_id,
        'link_url': link_url if link_url is not None else item.link_url,
        'actor': actor_data,
        'is_read': item.is_read,
        'read_at': item.read_at.isoformat() if item.read_at else None,
        'created_at': item.created_at.isoformat() if item.created_at else None,
    }


def _enrich_body_with_actor(body, actor):
    clean_body = (body or '').strip()
    if not actor or not getattr(actor, 'is_authenticated', False):
        return clean_body
    name = (getattr(actor, 'name', '') or getattr(actor, 'username', '') or '').strip()
    label = actor_label(actor)
    if not label:
        return clean_body
    if not clean_body:
        return f'Realizado por {label}.'
    if name and name.casefold() in clean_body.casefold():
        return clean_body
    return f'{label}: {clean_body}'


def _expand_name_values(values):
    expanded = []
    for value in values:
        if not value:
            continue
        if isinstance(value, (list, tuple, set)):
            expanded.extend(value)
            continue
        text = str(value).strip()
        if not text:
            continue
        if text.startswith('['):
            try:
                import json
                decoded = json.loads(text)
                if isinstance(decoded, list):
                    expanded.extend(decoded)
                    continue
            except (TypeError, ValueError):
                pass
        expanded.extend(part.strip() for part in text.split(',') if part.strip())
    return expanded


def _unique_users(users):
    seen = set()
    result = []
    for user in users:
        if not user or not getattr(user, 'pk', None) or user.pk in seen:
            continue
        seen.add(user.pk)
        result.append(user)
    return result


def users_by_role(*roles):
    return list(CustomUser.objects.filter(role__in=roles, is_active=True))


def users_by_names(*names):
    clean_names = _expand_name_values(names)
    if not clean_names:
        return []
    query = Q()
    for name in clean_names:
        query |= Q(name__iexact=name) | Q(username__iexact=name) | Q(email__iexact=name)
    matched = list(CustomUser.objects.filter(query, is_active=True))
    if len(matched) == len(clean_names):
        return matched

    # El selector visual trabaja con nombres, y algunos registros antiguos
    # pueden conservar espacios dobles o diferencias de acentuación. Completa
    # la búsqueda comparando una versión normalizada sin alterar lo guardado.
    def normalized(value):
        value = unicodedata.normalize('NFKD', str(value or ''))
        value = ''.join(char for char in value if not unicodedata.combining(char))
        return re.sub(r'\s+', ' ', value).strip().casefold()

    wanted = {normalized(value) for value in clean_names}
    found_ids = {user.pk for user in matched}
    for user in CustomUser.objects.filter(is_active=True):
        candidates = (user.name, user.username, user.email)
        if any(normalized(candidate) in wanted for candidate in candidates):
            found_ids.add(user.pk)

    return list(CustomUser.objects.filter(pk__in=found_ids, is_active=True))


def survey_people(survey):
    return users_by_names(
        survey.proyectista,
        survey.elaboro_proyectista,
        survey.elaboro_nombre,
        survey.tecnico_nombre,
        survey.cotizador_nombre,
        getattr(survey, 'soporte_nombre', None),
    )


def report_people(report):
    return users_by_names(
        report.tecnicos,
        report.proyectista,
        report.cotizado_por,
        report.validado_por,
    )


def admins_and(users):
    return _unique_users(list(users_by_role('admin', 'admin_ventas')) + list(users))


def all_active_users():
    return list(CustomUser.objects.filter(is_active=True))


def notify_users(users, *, title, body='', link_url='', level=Notification.LEVEL_INFO,
                 category='', target_type='', target_id=None, actor=None, exclude_actor=False):
    recipients = _unique_users(list(users))
    safe_actor = actor if getattr(actor, 'is_authenticated', False) else None
    if exclude_actor and safe_actor is not None:
        recipients = [user for user in recipients if user.pk != safe_actor.pk]
    final_title = str(title or '').strip()[:180]
    final_body = _enrich_body_with_actor(body, safe_actor)
    created = []
    for recipient in recipients:
        try:
            created.append(Notification.objects.create(
                recipient=recipient,
                actor=safe_actor,
                title=final_title,
                body=final_body,
                link_url=link_url,
                level=level,
                category=category,
                target_type=target_type,
                target_id=target_id,
            ))
        except Exception:
            logger.exception(
                'No se pudo crear la notificación para el usuario %s',
                getattr(recipient, 'pk', None),
            )
    return created


def notify_roles(roles, **kwargs):
    return notify_users(users_by_role(*roles), **kwargs)
