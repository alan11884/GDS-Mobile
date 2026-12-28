from decimal import Decimal


def iso_date(value):
    return value.isoformat() if value else None


def iso_time(value):
    return value.strftime('%H:%M:%S') if value else None


def iso_datetime(value):
    return value.isoformat() if value else None


def decimal_float(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return value


def split_names(value):
    if not value:
        return []
    return [item.strip() for item in str(value).split(',') if item.strip()]


def _media_url(request, path):
    if not path:
        return None
    path = str(path)
    if path.startswith(('http://', 'https://')):
        return path
    if not path.startswith('/'):
        path = f'/media/{path}'
    return request.build_absolute_uri(path) if request else path


def site_survey_summary(survey):
    return {
        'id': survey.id,
        'type': 'site_survey',
        'project': {
            'title': survey.titulo_proyecto,
            'area': survey.area,
            'description': survey.descripcion,
        },
        'client': {
            'name': survey.cliente_nombre,
            'address': survey.cliente_direccion,
            'contact': survey.cliente_contacto,
            'phone': survey.cliente_telefono,
        },
        'location': {
            'city': survey.ciudad,
            'lat': decimal_float(survey.lat),
            'lng': decimal_float(survey.lng),
        },
        'schedule': {
            'date': iso_date(survey.fecha),
            'start_time': iso_time(survey.hora_inicio),
            'end_time': iso_time(survey.hora_fin),
        },
        'status': {
            'code': survey.status,
            'label': survey.status_label(),
            'updated_at': iso_datetime(survey.status_updated_at),
        },
        'people': {
            'project_manager': survey.proyectista,
            'technician': survey.tecnico_nombre,
            'prepared_by': survey.elaboro_nombre or survey.elaboro_proyectista,
        },
        'timestamps': {
            'created_at': iso_datetime(survey.created_at),
            'updated_at': iso_datetime(survey.updated_at),
        },
    }


def quote_site_survey_summary(survey):
    prefetched = getattr(survey, '_prefetched_objects_cache', {}).get('cotizaciones')
    if prefetched is not None:
        cotizaciones = list(prefetched)
    else:
        cotizaciones = list(survey.cotizaciones.order_by('-created_at', '-id'))
    latest_quote = cotizaciones[0] if cotizaciones else None

    return {
        'id': survey.id,
        'folio': f'SS-{survey.id:05d}',
        'type': 'quote_site_survey',
        'ready_for_quote': survey.is_ready_to_cotizar(),
        'has_quote': bool(cotizaciones),
        'quote_alert': {
            'level': survey.quote_alert_level(),
            'label': survey.quote_alert_label(),
            'message': survey.quote_alert_message(),
            'pending_days': survey.quote_pending_days(),
            'pending_since': iso_datetime(survey.quote_pending_since()),
        },
        'latest_quote': {
            'id': latest_quote.id,
            'status': latest_quote.status,
            'status_label': latest_quote.status_label(),
            'uploaded_at': iso_datetime(latest_quote.created_at),
            'updated_at': iso_datetime(latest_quote.updated_at),
        } if latest_quote else None,
        'project': {
            'title': survey.titulo_proyecto,
            'area': survey.area,
            'description': survey.descripcion,
        },
        'client': {
            'name': survey.cliente_nombre,
            'address': survey.cliente_direccion,
            'contact': survey.cliente_contacto,
            'phone': survey.cliente_telefono,
        },
        'location': {
            'city': survey.ciudad,
            'lat': decimal_float(survey.lat),
            'lng': decimal_float(survey.lng),
        },
        'schedule': {
            'date': iso_date(survey.fecha),
            'start_time': iso_time(survey.hora_inicio),
            'end_time': iso_time(survey.hora_fin),
        },
        'scope': {
            'technical_area': survey.area,
            'services': survey.servicios_propuestos,
            'suggested_materials': survey.materiales_sugeridos,
            'field_observations': survey.descripcion,
        },
        'people': {
            'project_manager': survey.proyectista,
            'technicians': split_names(survey.tecnico_nombre),
            'quote_owner': survey.cotizador_nombre,
            'prepared_by': survey.elaboro_nombre or survey.elaboro_proyectista,
        },
        'status': {
            'code': survey.status,
            'label': survey.status_label(),
            'updated_at': iso_datetime(survey.status_updated_at),
        },
        'timestamps': {
            'created_at': iso_datetime(survey.created_at),
            'updated_at': iso_datetime(survey.updated_at),
        },
    }


def site_survey_entrada_payload(survey, request=None):
    prefetched_photos = getattr(survey, '_prefetched_objects_cache', {}).get('photos')
    photos = list(prefetched_photos) if prefetched_photos is not None else list(survey.photos.order_by('id'))

    base_quote_payload = quote_site_survey_summary(survey)
    fotos_json = [
        {
            'id': photo.id,
            'descripcion': photo.descripcion,
            'categoria': photo.categoria,
            'url': _media_url(request, photo.path),
            'created_at': iso_datetime(photo.created_at),
        }
        for photo in photos
    ]

    return {
        'origen': 'API',
        'sistema_origen': 'gds_site_surveys',
        'folio_externo': f'SS-{survey.id:05d}',
        'titulo_proyecto': survey.titulo_proyecto or survey.cliente_nombre or f'Site Survey #{survey.id}',
        'cliente_nombre': survey.cliente_nombre or '',
        'cliente_direccion': survey.cliente_direccion or '',
        'cliente_telefono': survey.cliente_telefono,
        'cliente_contacto': survey.cliente_contacto,
        'ciudad': survey.ciudad,
        'fecha': iso_date(survey.fecha),
        'hora_inicio': iso_time(survey.hora_inicio),
        'hora_fin': iso_time(survey.hora_fin),
        'lat': decimal_float(survey.lat),
        'lng': decimal_float(survey.lng),
        'proyectista': survey.proyectista,
        'tecnico_nombre': survey.tecnico_nombre,
        'cotizador_nombre': survey.cotizador_nombre,
        'lluvia_ideas': survey.descripcion,
        'descripcion': survey.descripcion,
        'materiales_sugeridos': survey.materiales_sugeridos,
        'servicios_propuestos': survey.servicios_propuestos,
        'elaboro_proyectista': survey.elaboro_proyectista,
        'elaboro_nombre': survey.elaboro_nombre,
        'fotos_json': fotos_json,
        'propuestas_json': [],
        'datos_originales_json': {
            'gds_id': survey.id,
            'estado_gds': survey.status,
            'estado_gds_label': survey.status_label(),
            'apto_para_cotizar': survey.is_ready_to_cotizar(),
            'tiene_cotizacion': base_quote_payload['has_quote'],
            'alerta_cotizacion': base_quote_payload['quote_alert'],
            'ultima_cotizacion': base_quote_payload['latest_quote'],
            'created_at': iso_datetime(survey.created_at),
            'updated_at': iso_datetime(survey.updated_at),
            'status_updated_at': iso_datetime(survey.status_updated_at),
        },
        'estado': 'RECIBIDO',
        'activo': True,
    }


def report_summary(report):
    return {
        'id': report.id,
        'type': 'report',
        'client': {
            'name': report.cliente,
            'address': report.direccion,
            'phone': report.cliente_telefono,
            'contact': report.cliente_contacto,
            'city': report.ciudad,
        },
        'location': {
            'city': report.ciudad,
            'lat': decimal_float(report.lat),
            'lng': decimal_float(report.lng),
        },
        'schedule': {
            'date': iso_date(report.fecha),
            'start_time': iso_time(report.hora_inicio),
            'end_time': iso_time(report.hora_fin),
        },
        'service': {
            'type': report.tipo_servicio,
            'quote_number': report.cotizacion_numero,
            'specification': report.inst_especificacion,
            'description': report.inst_descripcion,
            'solution': report.solucion,
        },
        'people': {
            'technicians': report.tecnicos,
            'project_manager': report.proyectista,
            'quoted_by': report.cotizado_por,
            'validated_by': report.validado_por,
        },
        'vehicle': {
            'id': report.vehicle_id,
            'name': report.vehicle.nombre if report.vehicle else None,
            'plates': report.vehicle.placas if report.vehicle else None,
        },
        'timestamps': {
            'created_at': iso_datetime(report.created_at),
            'updated_at': iso_datetime(report.updated_at),
        },
    }


def pending_service_visit_summary(visit):
    report = visit.reporte
    driver = visit.conductor
    vehicle = report.vehicle

    return {
        'service_id': report.id,
        'service_folio': f'GDS-RT-{report.id:05d}',
        'visit_id': visit.id,
        'status': visit.estado_documentacion,
        'service_status': report.status,
        'service_type': report.tipo_servicio,
        'driver': {
            'id': driver.id,
        } if driver else None,
        'schedule': {
            'date': iso_date(visit.fecha),
            'start_time': iso_time(visit.hora_inicio),
            'end_time': iso_time(visit.hora_fin),
        },
        'destination': {
            'name': report.cliente,
            'address': report.direccion,
            'city': report.ciudad,
            'lat': decimal_float(report.lat),
            'lng': decimal_float(report.lng),
        },
        'vehicle': {
            'id': vehicle.id,
            'name': vehicle.nombre,
            'plates': vehicle.placas,
        } if vehicle else None,
        'updated_at': iso_datetime(max(visit.updated_at, report.updated_at)),
    }


def site_survey_location(survey):
    return {
        'id': survey.id,
        'type': 'site_survey',
        'title': survey.titulo_proyecto or survey.cliente_nombre or f'Site Survey #{survey.id}',
        'client': survey.cliente_nombre,
        'address': survey.cliente_direccion,
        'city': survey.ciudad,
        'lat': decimal_float(survey.lat),
        'lng': decimal_float(survey.lng),
        'date': iso_date(survey.fecha),
        'status': survey.status,
        'status_label': survey.status_label(),
        'updated_at': iso_datetime(survey.updated_at),
        'detail_url': f'/site-survey/{survey.id}/edit/',
    }


def report_location(report):
    return {
        'id': report.id,
        'type': 'report',
        'title': report.tipo_servicio or report.cliente or f'Reporte #{report.id}',
        'client': report.cliente,
        'address': report.direccion,
        'city': report.ciudad,
        'lat': decimal_float(report.lat),
        'lng': decimal_float(report.lng),
        'date': iso_date(report.fecha),
        'status': None,
        'status_label': None,
        'updated_at': iso_datetime(report.updated_at),
        'detail_url': f'/reportes/{report.id}/edit/',
    }


def parque_pending_report_summary(report, visit=None):
    driver = visit.conductor if visit else None
    vehicle = report.vehicle
    fecha = visit.fecha if visit else report.fecha
    hora_inicio = visit.hora_inicio if visit else report.hora_inicio
    hora_fin = visit.hora_fin if visit else report.hora_fin
    personal_raw = (visit.personal if visit and visit.personal else report.tecnicos)
    updated_at = max(visit.updated_at, report.updated_at) if visit else report.updated_at

    return {
        'id': report.id,
        'type': 'report',
        'folio': f'GDS-RT-{report.id:05d}',
        'visit_id': visit.id if visit else None,
        'title': report.tipo_servicio or report.cliente or f'Reporte #{report.id}',
        'client': report.cliente,
        'address': report.direccion,
        'lat': decimal_float(report.lat),
        'lng': decimal_float(report.lng),
        'location': {
            'city': report.ciudad,
            'address': report.direccion,
            'lat': decimal_float(report.lat),
            'lng': decimal_float(report.lng),
        },
        'schedule': {
            'date': iso_date(fecha),
            'start_time': iso_time(hora_inicio),
            'end_time': iso_time(hora_fin),
        },
        'assigned_personnel': {
            'technicians': split_names(personal_raw),
            'external_collaborators': split_names(visit.colaboradores_externos) if visit and visit.colaboradores_externos else [],
            'project_manager': report.proyectista,
        },
        'vehicle': {
            'id': vehicle.id,
            'name': vehicle.nombre,
            'plates': vehicle.placas,
        } if vehicle else None,
        'driver': {
            'id': driver.id,
            'name': getattr(driver, 'name', '') or driver.username,
        } if driver else None,
        'status': {
            'code': report.status,
            'label': report.get_status_display(),
            'visit_status': visit.estado_documentacion if visit else None,
            'visit_status_label': visit.get_estado_documentacion_display() if visit else None,
        },
        'updated_at': iso_datetime(updated_at),
    }


def parque_pending_site_survey_summary(survey):
    return {
        'id': survey.id,
        'type': 'site_survey',
        'folio': f'SS-{survey.id:05d}',
        'visit_id': None,
        'title': survey.titulo_proyecto or survey.cliente_nombre or f'Site Survey #{survey.id}',
        'client': survey.cliente_nombre,
        'address': survey.cliente_direccion,
        'lat': decimal_float(survey.lat),
        'lng': decimal_float(survey.lng),
        'location': {
            'city': survey.ciudad,
            'address': survey.cliente_direccion,
            'lat': decimal_float(survey.lat),
            'lng': decimal_float(survey.lng),
        },
        'schedule': {
            'date': iso_date(survey.fecha),
            'start_time': iso_time(survey.hora_inicio),
            'end_time': iso_time(survey.hora_fin),
        },
        'assigned_personnel': {
            'technicians': split_names(survey.tecnico_nombre),
            'attendees': split_names(survey.asistentes_levantamiento),
            'project_manager': survey.proyectista,
        },
        'vehicle': None,
        'driver': None,
        'status': {
            'code': survey.status,
            'label': survey.status_label(),
            'visit_status': None,
            'visit_status_label': None,
        },
        'updated_at': iso_datetime(survey.updated_at),
    }
