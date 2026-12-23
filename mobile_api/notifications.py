from django.utils import timezone

from dashboard.models import Notification
from dashboard.notifications import serialize_notification
from .views import endpoint, error, reply


@endpoint('GET', authenticated=True)
def notifications_list(request):
    user = request.mobile_user
    qs = (
        Notification.objects
        .select_related('actor')
        .filter(recipient=user)
        .order_by('-created_at', '-id')
    )

    if request.GET.get('unread_only') in ('1', 'true', 'yes'):
        qs = qs.filter(read_at__isnull=True)

    category = (request.GET.get('category') or '').strip()
    if category:
        qs = qs.filter(category=category)

    after = request.GET.get('after')
    if after:
        try:
            qs = qs.filter(id__gt=int(after))
        except (TypeError, ValueError):
            return error('invalid_after', 400)

    try:
        limit = int(request.GET.get('limit', 50))
    except (TypeError, ValueError):
        return error('invalid_limit', 400)
    limit = max(1, min(limit, 100))

    items = [serialize_notification(item) for item in qs[:limit]]
    unread_count = Notification.objects.filter(
        recipient=user,
        read_at__isnull=True,
    ).count()

    return reply({
        'unread_count': unread_count,
        'notifications': items,
    })


@endpoint('GET', authenticated=True)
def unread_count(request):
    count = Notification.objects.filter(
        recipient=request.mobile_user,
        read_at__isnull=True,
    ).count()
    return reply({'unread_count': count})


@endpoint('POST', authenticated=True)
def mark_read(request, pk):
    item = (
        Notification.objects
        .select_related('actor')
        .filter(pk=pk, recipient=request.mobile_user)
        .first()
    )
    if not item:
        return error('not_found', 404)
    if not item.read_at:
        item.read_at = timezone.now()
    payload = serialize_notification(item)
    item.delete()
    count = Notification.objects.filter(
        recipient=request.mobile_user,
        read_at__isnull=True,
    ).count()
    return reply({
        'status': 'ok',
        'deleted': True,
        'unread_count': count,
        'notification': payload,
    })


@endpoint('POST', authenticated=True)
def mark_all_read(request):
    deleted, _ = Notification.objects.filter(recipient=request.mobile_user).delete()
    return reply({
        'status': 'ok',
        'deleted_count': deleted,
        'marked_count': deleted,
        'unread_count': 0,
    })
