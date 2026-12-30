from django.db import models
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

class Vehicle(models.Model):
    nombre = models.CharField(max_length=255)
    placas = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'vehicles'

    def __str__(self):
        return self.nombre


class Cliente(models.Model):
    nombre = models.CharField(max_length=255, db_index=True)
    direccion = models.TextField(null=True, blank=True)
    telefono = models.CharField(max_length=255, null=True, blank=True)
    contacto = models.CharField(max_length=255, null=True, blank=True)
    ciudad = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'clientes'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class GuiaTecnica(models.Model):
    key = models.SlugField(max_length=90, unique=True)
    nombre = models.CharField(max_length=255, unique=True)
    icon = models.CharField(max_length=50, default='wrench')
    keywords = models.TextField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='guias_tecnicas_creadas',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'guias_tecnicas'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    def keyword_list(self):
        raw = self.keywords or self.nombre
        keywords = []
        for chunk in raw.replace('\r', '\n').replace(',', '\n').split('\n'):
            value = chunk.strip()
            if value and value.lower() not in [item.lower() for item in keywords]:
                keywords.append(value)
        if self.nombre and self.nombre.lower() not in [item.lower() for item in keywords]:
            keywords.append(self.nombre)
        return keywords


class SiteSurvey(models.Model):
    OPCION_A = 'A'
    OPCION_B = 'B'
    OPCION_C = 'C'

    OPCION_CHOICES = [
        (OPCION_A, 'Opción A'),
        (OPCION_B, 'Opción B'),
        (OPCION_C, 'Opción C'),
    ]

    STATUS_BORRADOR = 'borrador'
    STATUS_REVISION = 'revision'
    STATUS_RECHAZADO = 'rechazado'
    STATUS_VALIDADO = 'validado'
    STATUS_APTO = 'apto'

    SUPPORT_STATUS_PENDIENTE = 'pendiente'
    SUPPORT_STATUS_REVISION = 'revision'
    SUPPORT_STATUS_CAMBIOS = 'cambios'
    SUPPORT_STATUS_VALIDADO = 'validado'

    NAS_SYNC_DISABLED = 'disabled'
    NAS_SYNC_PENDING = 'pending'
    NAS_SYNC_SYNCED = 'synced'
    NAS_SYNC_ERROR = 'error'

    STATUS_CHOICES = [
        (STATUS_BORRADOR, 'Borrador'),
        (STATUS_REVISION, 'En Revisión'),
        (STATUS_RECHAZADO, 'Cambios Solicitados'),
        (STATUS_VALIDADO, 'Validado'),
        (STATUS_APTO, 'Apto para Cotizar'),
    ]

    SUPPORT_STATUS_CHOICES = [
        (SUPPORT_STATUS_PENDIENTE, 'Sin revision tecnica'),
        (SUPPORT_STATUS_REVISION, 'En revision tecnica'),
        (SUPPORT_STATUS_CAMBIOS, 'Cambios tecnicos solicitados'),
        (SUPPORT_STATUS_VALIDADO, 'Materiales validados'),
    ]

    NAS_SYNC_STATUS_CHOICES = [
        (NAS_SYNC_DISABLED, 'Respaldo NAS desactivado'),
        (NAS_SYNC_PENDING, 'Pendiente de respaldo NAS'),
        (NAS_SYNC_SYNCED, 'Respaldado en NAS'),
        (NAS_SYNC_ERROR, 'Error de respaldo NAS'),
    ]

    parent_survey = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='opciones_hijas')
    opcion = models.CharField(max_length=5, choices=OPCION_CHOICES, default=OPCION_A)
    titulo_proyecto = models.CharField(max_length=255, null=True, blank=True)
    fecha = models.DateField(null=True, blank=True)
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fin = models.TimeField(null=True, blank=True)
    cliente_nombre = models.CharField(max_length=255, null=True, blank=True)
    cliente_direccion = models.TextField(null=True, blank=True)
    cliente_telefono = models.CharField(max_length=255, null=True, blank=True)
    cliente_contacto = models.CharField(max_length=255, null=True, blank=True)
    cliente_ref = models.ForeignKey(Cliente, on_delete=models.SET_NULL, null=True, blank=True, related_name='site_surveys')
    proyectista = models.CharField(max_length=255, null=True, blank=True)
    tecnico_nombre = models.CharField(max_length=255, null=True, blank=True)
    cotizador_nombre = models.CharField(max_length=255, null=True, blank=True)
    cotizador_asignado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='site_surveys_as_cotizador',
    )
    asistentes_levantamiento = models.TextField(null=True, blank=True)
    personal_ejecucion = models.TextField(null=True, blank=True)
    soporte_nombre = models.CharField(max_length=255, null=True, blank=True)
    area = models.CharField(max_length=255, null=True, blank=True)
    descripcion = models.TextField(null=True, blank=True)
    materiales_sugeridos = models.TextField(null=True, blank=True)
    materiales_hoja_path = models.CharField(max_length=255, null=True, blank=True)
    materiales_hoja_original_name = models.CharField(max_length=255, null=True, blank=True)
    servicios_propuestos = models.TextField(null=True, blank=True)
    soporte_materiales_status = models.CharField(max_length=50, choices=SUPPORT_STATUS_CHOICES, default=SUPPORT_STATUS_PENDIENTE)
    soporte_materiales_notas = models.TextField(null=True, blank=True)
    soporte_materiales_updated_at = models.DateTimeField(null=True, blank=True)
    soporte_materiales_changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='support_reviewed_surveys')
    elaboro_proyectista = models.CharField(max_length=255, null=True, blank=True)
    elaboro_nombre = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default=STATUS_BORRADOR)
    admin_notas_texto = models.TextField(null=True, blank=True)
    admin_notas_audio = models.CharField(max_length=255, null=True, blank=True)
    status_changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='status_changed_surveys')
    status_updated_at = models.DateTimeField(null=True, blank=True)
    lat = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    lng = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    ciudad = models.CharField(max_length=255, null=True, blank=True)
    nas_sync_status = models.CharField(max_length=50, choices=NAS_SYNC_STATUS_CHOICES, default=NAS_SYNC_DISABLED)
    nas_path = models.TextField(null=True, blank=True)
    nas_last_sync_at = models.DateTimeField(null=True, blank=True)
    nas_error = models.TextField(null=True, blank=True)
    en_campo = models.BooleanField(default=False)
    inicio_campo = models.DateTimeField(null=True, blank=True)
    fin_campo = models.DateTimeField(null=True, blank=True)
    ultima_actividad = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_surveys'

    def __str__(self):
        base = self.titulo_proyecto or self.cliente_nombre or f"Site Survey #{self.id}"
        if self.opcion:
            return f"{base} ({self.opcion_label()})"
        return base

    def get_root_survey(self):
        """Devuelve el levantamiento principal (Opción A / padre)."""
        return self.parent_survey if self.parent_survey_id else self

    def get_sibling_options(self):
        """Devuelve todas las opciones (A, B, C) de este mismo levantamiento."""
        root = self.get_root_survey()
        return SiteSurvey.objects.filter(
            Q(pk=root.pk) | Q(parent_survey=root)
        ).order_by('opcion', 'id')

    def next_available_option(self):
        """Devuelve 'B', 'C' o None según las opciones que ya existan."""
        root = self.get_root_survey()
        existing = set(
            SiteSurvey.objects.filter(
                Q(pk=root.pk) | Q(parent_survey=root)
            ).values_list('opcion', flat=True)
        )
        for opt in [self.OPCION_B, self.OPCION_C]:
            if opt not in existing:
                return opt
        return None

    def opcion_label(self):
        return dict(self.OPCION_CHOICES).get(self.opcion, f"Opción {self.opcion}")

    def total_options_count(self):
        root = self.get_root_survey()
        return SiteSurvey.objects.filter(Q(pk=root.pk) | Q(parent_survey=root)).count()

    def is_editable(self):
        return self.status in [self.STATUS_BORRADOR, self.STATUS_RECHAZADO]

    def can_be_marked_apto(self):
        return self.status == self.STATUS_VALIDADO

    def is_ready_to_cotizar(self):
        return self.status == self.STATUS_APTO

    def has_cotizacion(self):
        prefetched = getattr(self, '_prefetched_objects_cache', {})
        if 'cotizaciones' in prefetched:
            return bool(prefetched['cotizaciones'])
        return self.cotizaciones.exists()

    def quote_pending_since(self):
        if self.status != self.STATUS_APTO or self.has_cotizacion():
            return None
        return self.status_updated_at or self.updated_at or self.created_at

    def quote_pending_days(self):
        since = self.quote_pending_since()
        if not since:
            return None
        return max((timezone.localdate() - timezone.localtime(since).date()).days, 0)

    def quote_alert_level(self):
        days = self.quote_pending_days()
        if days is None:
            return ''
        if days <= 2:
            return 'green'
        if days <= 6:
            return 'yellow'
        return 'red'

    def quote_alert_label(self):
        level = self.quote_alert_level()
        labels = {
            'green': 'En tiempo',
            'yellow': 'Por atender',
            'red': 'Atrasada',
        }
        return labels.get(level, '')

    def quote_alert_message(self):
        days = self.quote_pending_days()
        if days is None:
            return ''
        if days == 0:
            return 'Apto para cotizar desde hoy, sin cotizacion subida.'
        if days == 1:
            return '1 dia sin cotizacion subida.'
        return f'{days} dias sin cotizacion subida.'

    def age_days(self):
        if not self.created_at:
            return 0
        return max((timezone.localdate() - timezone.localtime(self.created_at).date()).days, 0)

    def age_alert_level(self):
        days = self.age_days()
        if days <= 2:
            return 'green'
        if days <= 4:
            return 'blue'
        if days <= 6:
            return 'yellow'
        return 'red'

    def age_alert_label(self):
        labels = {
            'green': 'Reciente',
            'blue': 'En seguimiento',
            'yellow': 'Atencion',
            'red': 'Atrasado',
        }
        return labels.get(self.age_alert_level(), 'En seguimiento')

    def age_alert_message(self):
        days = self.age_days()
        if days == 0:
            return 'Creado hoy'
        if days == 1:
            return '1 dia activo'
        return f'{days} dias activo'

    def status_label(self):
        labels = dict(self.STATUS_CHOICES)
        return labels.get(self.status, self.status)

    def status_color(self):
        colors = {
            self.STATUS_BORRADOR: '#888',
            self.STATUS_REVISION: '#f59e0b',
            self.STATUS_RECHAZADO: '#ef4444',
            self.STATUS_VALIDADO: '#22c55e',
            self.STATUS_APTO: '#3b82f6',
        }
        return colors.get(self.status, '#888')

    def support_status_label(self):
        labels = dict(self.SUPPORT_STATUS_CHOICES)
        return labels.get(self.soporte_materiales_status, self.soporte_materiales_status)

    def support_review_required(self):
        return bool((self.materiales_sugeridos or '').strip() or (self.materiales_hoja_path or '').strip())

    def support_review_pending(self):
        if not self.support_review_required():
            return False
        return self.soporte_materiales_status in [
            self.SUPPORT_STATUS_PENDIENTE,
            self.SUPPORT_STATUS_REVISION,
            self.SUPPORT_STATUS_CAMBIOS,
        ]

    def nas_sync_status_label(self):
        labels = dict(self.NAS_SYNC_STATUS_CHOICES)
        return labels.get(self.nas_sync_status, self.nas_sync_status)

    @classmethod
    def for_user(cls, user):
        if not user or not user.is_authenticated:
            return cls.objects.none()
        if user.role in ['admin', 'admin_ventas']:
            return cls.objects.all()
        name = user.name
        if user.role == 'cotizadores':
            return cls.objects.filter(
                Q(cotizador_asignado=user) |
                Q(cotizador_nombre__iexact=name) |
                Q(cotizador_nombre=name) |
                Q(status=cls.STATUS_APTO)
            )
        if user.role == 'soporte_tecnico':
            return cls.objects.filter(
                Q(soporte_materiales_status=cls.SUPPORT_STATUS_REVISION)
                | (
                    (Q(materiales_sugeridos__isnull=False) & ~Q(materiales_sugeridos=''))
                    | (Q(materiales_hoja_path__isnull=False) & ~Q(materiales_hoja_path=''))
                )
            ).exclude(
                status=cls.STATUS_BORRADOR,
                soporte_materiales_status=cls.SUPPORT_STATUS_PENDIENTE,
            )
        if user.role in ['tecnicos', 'tecnico']:
            return cls.objects.filter(
                Q(tecnico_nombre__icontains=name) |
                Q(personal_ejecucion__icontains=name)
            )
        return cls.objects.filter(
            Q(proyectista=name) |
            Q(elaboro_proyectista=name) |
            Q(elaboro_nombre=name)
        )


class SiteSurveyCotizadorAssignment(models.Model):
    site_survey = models.ForeignKey(
        SiteSurvey,
        on_delete=models.CASCADE,
        related_name='cotizador_assignments',
    )
    cotizador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='cotizador_assignments',
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_cotizador_assignments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'site_survey_cotizador_assignments'
        ordering = ['-created_at', '-id']


class SiteSurveyPhoto(models.Model):
    site_survey = models.ForeignKey(SiteSurvey, on_delete=models.CASCADE, related_name='photos')
    path = models.CharField(max_length=255)
    categoria = models.CharField(max_length=255, null=True, blank=True)
    descripcion = models.TextField(null=True, blank=True)
    incluir_documento = models.BooleanField(default=True)
    descartada = models.BooleanField(default=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_survey_photos'


class SiteSurveyDiagram(models.Model):
    ORIGEN_GDS = 'gds'
    ORIGEN_CLIENTE = 'cliente'

    ORIGEN_CHOICES = [
        (ORIGEN_GDS, 'GDS'),
        (ORIGEN_CLIENTE, 'Cliente'),
    ]

    site_survey = models.ForeignKey(SiteSurvey, on_delete=models.CASCADE, related_name='diagrams')
    origen = models.CharField(max_length=20, choices=ORIGEN_CHOICES)
    path = models.CharField(max_length=255)
    original_name = models.CharField(max_length=255, null=True, blank=True)
    descripcion = models.TextField(null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'site_survey_diagrams'
        ordering = ['origen', 'id']

    def __str__(self):
        return self.original_name or self.path

    @property
    def is_pdf(self):
        name = self.original_name or self.path or ''
        return name.lower().endswith('.pdf')


class Report(models.Model):

    STATUS_EN_PROGRESO = 'en_progreso'
    STATUS_ASIGNADO = 'asignado'
    STATUS_COMPLETADO = 'completado'
    STATUS_CANCELADO = 'cancelado'

    STATUS_CHOICES = [
        (STATUS_ASIGNADO, 'Asignado (Pendiente de iniciar)'),
        (STATUS_EN_PROGRESO, 'En Progreso (En Sitio)'),
        (STATUS_COMPLETADO, 'Completado'),
        (STATUS_CANCELADO, 'Cancelado'),
    ]

    status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default=STATUS_COMPLETADO,
        db_index=True,
    )
    ultima_actividad = models.DateTimeField(null=True, blank=True)
    fecha = models.DateField(null=True, blank=True)
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fin = models.TimeField(null=True, blank=True)
    cliente = models.CharField(max_length=255, null=True, blank=True)
    direccion = models.TextField(null=True, blank=True)
    cliente_telefono = models.CharField(max_length=255, null=True, blank=True)
    cliente_contacto = models.CharField(max_length=255, null=True, blank=True)
    ciudad = models.CharField(max_length=255, null=True, blank=True)
    tecnicos = models.TextField(null=True, blank=True)  # Store as comma separated or JSON string
    proyectista = models.TextField(null=True, blank=True)
    cotizado_por = models.TextField(null=True, blank=True)
    tipo_servicio = models.CharField(max_length=255, null=True, blank=True)
    cotizacion_numero = models.CharField(max_length=255, null=True, blank=True)
    inst_especificacion = models.TextField(null=True, blank=True)
    inst_descripcion = models.TextField(null=True, blank=True)
    falla_comun = models.CharField(max_length=255, null=True, blank=True)
    falla_otro = models.CharField(max_length=255, null=True, blank=True)
    solucion = models.TextField(null=True, blank=True)
    materiales_extras = models.TextField(null=True, blank=True)
    validado_por = models.CharField(max_length=255, null=True, blank=True)
    validado_ref = models.CharField(max_length=255, null=True, blank=True)
    firma_cliente = models.TextField(null=True, blank=True)
    lat = models.DecimalField(max_digits=10, decimal_places=8, null=True, blank=True)
    lng = models.DecimalField(max_digits=11, decimal_places=8, null=True, blank=True)
    forma_pago = models.CharField(max_length=255, null=True, blank=True)
    site_survey = models.ForeignKey(SiteSurvey, on_delete=models.SET_NULL, null=True, blank=True, related_name='reportes')
    vehicle = models.ForeignKey(Vehicle, on_delete=models.SET_NULL, null=True, blank=True, related_name='reports')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_reports')
    notas = models.TextField(null=True, blank=True)

    # Límite de tiempo y bloqueo de entrega para técnicos
    fecha_limite_entrega = models.DateTimeField(null=True, blank=True)
    bloqueado_por_retraso = models.BooleanField(default=False)
    fue_retrasado = models.BooleanField(default=False)
    desbloqueado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reportes_desbloqueados')
    desbloqueado_at = models.DateTimeField(null=True, blank=True)
    motivo_desbloqueo = models.TextField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reports'

    def __str__(self):
        return self.cliente or f"Reporte #{self.id}"

    @property
    def is_en_progreso(self):
        return self.status == self.STATUS_EN_PROGRESO

    @property
    def esta_vencido(self):
        """Indica si el reporte sobrepasó su fecha límite de entrega y aún no está completado."""
        if not self.fecha_limite_entrega:
            return False
        if self.status == self.STATUS_COMPLETADO:
            return False
        return timezone.now() > self.fecha_limite_entrega

    def esta_bloqueado_para_usuario(self, user):
        """
        Los administradores nunca están bloqueados.
        Los técnicos se bloquean si:
        - bloqueado_por_retraso es True, O
        - esta_vencido es True (y no han sido completados ni desbloqueados).
        """
        if not user or not user.is_authenticated:
            return True
        if getattr(user, 'role', None) in ('admin', 'admin_ventas'):
            return False
        if self.status == self.STATUS_COMPLETADO:
            return False
        return bool(self.bloqueado_por_retraso or self.esta_vencido)

    @property
    def tiempo_restante_info(self):
        """
        Devuelve un diccionario con el estado del plazo:
        - estado: 'sin_limite', 'en_tiempo', 'por_vencer' (<= 3 horas), 'vencido', 'completado_tardio', 'completado_a_tiempo'
        - texto: string legible para el usuario
        - minutos_restantes: int o None
        """
        if not self.fecha_limite_entrega:
            return {'estado': 'sin_limite', 'texto': 'Sin fecha límite', 'minutos_restantes': None}
        if self.status == self.STATUS_COMPLETADO:
            if self.fue_retrasado:
                return {'estado': 'completado_tardio', 'texto': 'Entregado con retraso', 'minutos_restantes': 0}
            return {'estado': 'completado_a_tiempo', 'texto': 'Completado a tiempo', 'minutos_restantes': None}

        ahora = timezone.now()
        diff = self.fecha_limite_entrega - ahora
        minutos = int(diff.total_seconds() / 60)

        if minutos < 0:
            minutos_vencido = abs(minutos)
            horas = minutos_vencido // 60
            mins = minutos_vencido % 60
            if horas >= 24:
                dias = horas // 24
                horas_resto = horas % 24
                texto = f"Vencido hace {dias}d {horas_resto}h"
            elif horas > 0:
                texto = f"Vencido hace {horas}h {mins}m"
            else:
                texto = f"Vencido hace {mins} min"
            return {'estado': 'vencido', 'texto': texto, 'minutos_restantes': minutos}
        elif minutos <= 180:
            horas = minutos // 60
            mins = minutos % 60
            texto = f"Vence en {horas}h {mins}m" if horas > 0 else f"Vence en {mins} min"
            return {'estado': 'por_vencer', 'texto': texto, 'minutos_restantes': minutos}
        else:
            horas = minutos // 60
            dias = horas // 24
            if dias > 0:
                horas_resto = horas % 24
                texto = f"Quedan {dias}d {horas_resto}h"
            else:
                texto = f"Quedan {horas} horas"
            return {'estado': 'en_tiempo', 'texto': texto, 'minutos_restantes': minutos}

    def touch_actividad(self):
        self.ultima_actividad = timezone.now()
        self.save(update_fields=['ultima_actividad', 'updated_at'])


    @classmethod
    def for_user(cls, user):
        if not user or not user.is_authenticated:
            return cls.objects.none()
        if user.role in ('admin', 'admin_ventas'):
            return cls.objects.all()
        name = user.name
        if user.role in ('proyectista', 'proyectistas'):
            owned_surveys = SiteSurvey.for_user(user).values('pk')
            return cls.objects.filter(
                Q(site_survey_id__in=owned_surveys) |
                Q(proyectista=name) |
                Q(visitas__personal__icontains=name)
            ).distinct()
        if user.role == 'cotizadores':
            assigned_surveys = SiteSurvey.for_user(user).values('pk')
            return cls.objects.filter(
                Q(site_survey_id__in=assigned_surveys) |
                Q(cotizado_por=name)
            )
        return cls.objects.filter(
            Q(created_by=user) |
            Q(tecnicos__icontains=name) |
            Q(proyectista=name) |
            Q(cotizado_por=name) |
            Q(visitas__personal__icontains=name)
        ).distinct()

    @classmethod
    def pending_for_user(cls, user):
        queryset = cls.for_user(user).exclude(status=cls.STATUS_COMPLETADO)
        if not user or not user.is_authenticated or user.role in ('admin', 'admin_ventas'):
            return queryset

        name = user.name
        pending_visit = (
            Q(visitas__personal__icontains=name) &
            Q(visitas__hora_regreso_oficina__isnull=True) &
            (
                Q(visitas__hora_salida_oficina__isnull=False) |
                Q(visitas__hora_fin_real__isnull=True)
            )
        )
        if user.role in ('tecnico', 'tecnicos'):
            pending_visit |= Q(tecnicos__icontains=name)
        elif user.role in ('proyectista', 'proyectistas'):
            pending_visit |= Q(proyectista=name)

        return queryset.filter(pending_visit).distinct()


class ReportExpense(models.Model):
    CATEGORY_FOOD = 'alimentos'
    CATEGORY_LODGING = 'hospedaje'
    CATEGORY_FUEL = 'combustible'
    CATEGORY_TOLLS = 'casetas'
    CATEGORY_TRANSPORT = 'transporte'
    CATEGORY_PARKING = 'estacionamiento'
    CATEGORY_OTHER = 'otro'

    CATEGORY_CHOICES = [
        (CATEGORY_FOOD, 'Alimentos'),
        (CATEGORY_LODGING, 'Hospedaje'),
        (CATEGORY_FUEL, 'Combustible'),
        (CATEGORY_TOLLS, 'Casetas'),
        (CATEGORY_TRANSPORT, 'Transporte'),
        (CATEGORY_PARKING, 'Estacionamiento'),
        (CATEGORY_OTHER, 'Otro'),
    ]

    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name='admin_expenses',
    )
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    concept = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField(default=timezone.localdate)
    recipient = models.CharField(max_length=255, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    receipt = models.FileField(upload_to='reportes/gastos/%Y/%m/', null=True, blank=True)
    external_source = models.CharField(max_length=50, null=True, blank=True)
    external_id = models.CharField(max_length=120, null=True, blank=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_report_expenses',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'report_admin_expenses'
        ordering = ['-expense_date', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['external_source', 'external_id'],
                name='uniq_report_expense_external_ref',
            ),
        ]

    @property
    def is_external(self):
        return bool(self.external_source and self.external_id)

    def __str__(self):
        return f'{self.get_category_display()} - ${self.amount} (Reporte #{self.report_id})'


class ReportPhoto(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='photos', null=True, blank=True)
    technical_memory = models.ForeignKey('ReportTechnicalMemory', on_delete=models.CASCADE, related_name='photos', null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    path = models.CharField(max_length=255)
    descripcion = models.TextField(null=True, blank=True)
    incluir_documento = models.BooleanField(default=True)
    descartada = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'report_photos'


class ReportMaterial(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='materials')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    nombre = models.CharField(max_length=255)
    cantidad = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'report_materials'


class ReporteVisita(models.Model):
    ESTADO_PENDIENTE = 'pendiente'
    ESTADO_EN_PROGRESO = 'en_progreso'
    ESTADO_FINALIZADA = 'finalizada'
    ESTADO_CHOICES = [
        (ESTADO_PENDIENTE, 'Pendiente'),
        (ESTADO_EN_PROGRESO, 'En progreso'),
        (ESTADO_FINALIZADA, 'Finalizada'),
    ]

    reporte = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='visitas')
    conductor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='visitas_como_conductor',
    )
    fecha = models.DateField(null=True, blank=True)
    hora_inicio = models.TimeField(null=True, blank=True)
    hora_fin = models.TimeField(null=True, blank=True)
    personal = models.TextField(null=True, blank=True)
    colaboradores_externos = models.TextField(null=True, blank=True)
    fecha_real = models.DateField(null=True, blank=True)
    hora_inicio_real = models.TimeField(null=True, blank=True)
    hora_fin_real = models.TimeField(null=True, blank=True)
    fecha_salida_oficina = models.DateField(null=True, blank=True)
    hora_salida_oficina = models.TimeField(null=True, blank=True)
    fecha_regreso_oficina = models.DateField(null=True, blank=True)
    hora_regreso_oficina = models.TimeField(null=True, blank=True)
    estado_documentacion = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default=ESTADO_PENDIENTE,
        db_index=True,
    )
    resumen_diario = models.JSONField(default=dict, blank=True)
    finalizada_at = models.DateTimeField(null=True, blank=True)
    finalizada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='visitas_documentadas_finalizadas',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reporte_visitas'


class ReportGPSPing(models.Model):
    """Puntos de geolocalización en tiempo real (miga de pan) para monitoreo de ruta del técnico."""
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='gps_pings')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    lat = models.DecimalField(max_digits=10, decimal_places=7)
    lng = models.DecimalField(max_digits=11, decimal_places=7)
    accuracy = models.FloatField(null=True, blank=True)
    speed = models.FloatField(null=True, blank=True)
    heading = models.FloatField(null=True, blank=True)
    captured_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'report_gps_pings'
        ordering = ['created_at']

    def __str__(self):
        return f"Report #{self.report_id} GPS ({self.lat}, {self.lng}) @ {self.created_at}"


class SiteSurveyGPSPing(models.Model):
    """Puntos de geolocalización en tiempo real para monitoreo de levantamientos en campo."""
    site_survey = models.ForeignKey(SiteSurvey, on_delete=models.CASCADE, related_name='gps_pings')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    event_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    lat = models.DecimalField(max_digits=10, decimal_places=7)
    lng = models.DecimalField(max_digits=11, decimal_places=7)
    accuracy = models.FloatField(null=True, blank=True)
    captured_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'site_survey_gps_pings'
        ordering = ['created_at']

    def __str__(self):
        return f"SiteSurvey #{self.site_survey_id} GPS ({self.lat}, {self.lng}) @ {self.created_at}"


class ReportOfflineEvent(models.Model):
    """Receipt for idempotent synchronization of events captured without connectivity."""
    event_id = models.CharField(max_length=64, unique=True)
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name='offline_events')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    event_type = models.CharField(max_length=30)
    captured_at = models.DateTimeField(null=True, blank=True)
    result = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'report_offline_events'
        ordering = ['created_at']



class ReportTechnicalMemory(models.Model):
    report = models.OneToOneField(Report, on_delete=models.SET_NULL, related_name='technical_memory', null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='technical_memories')
    client_name = models.CharField(max_length=255, null=True, blank=True)
    client_address = models.TextField(null=True, blank=True)
    client_phone = models.CharField(max_length=255, null=True, blank=True)
    client_contact = models.CharField(max_length=255, null=True, blank=True)
    client_city = models.CharField(max_length=255, null=True, blank=True)
    service_date = models.DateField(null=True, blank=True)
    service_type = models.CharField(max_length=255, null=True, blank=True)
    service_categories = models.JSONField(default=list, blank=True)
    project_name = models.CharField(max_length=255, null=True, blank=True)
    client_context = models.TextField(null=True, blank=True)
    objective = models.TextField(null=True, blank=True)
    audience = models.TextField(null=True, blank=True)
    limitations = models.TextField(null=True, blank=True)
    solution_overview = models.TextField(null=True, blank=True)
    architecture = models.TextField(null=True, blank=True)
    physical_connectivity = models.TextField(null=True, blank=True)
    technologies = models.TextField(null=True, blank=True)
    network_services = models.TextField(null=True, blank=True)
    security_notes = models.TextField(null=True, blank=True)
    equipment_inventory = models.TextField(null=True, blank=True)
    credentials_notes = models.TextField(null=True, blank=True)
    annexes = models.TextField(null=True, blank=True)
    technical_tables = models.JSONField(default=dict, blank=True)
    image_placements = models.JSONField(default=dict, blank=True)
    content_blocks = models.JSONField(default=list, blank=True)
    active_sections = models.JSONField(default=list, blank=True)
    prepared_by = models.CharField(max_length=255, null=True, blank=True)
    reviewed_by = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'report_technical_memories'

    def __str__(self):
        if self.report_id:
            return f"Memoria tecnica - Reporte #{self.report_id}"
        return f"Memoria tecnica independiente #{self.id}"


class ReporteFotografico(models.Model):
    report = models.ForeignKey(Report, on_delete=models.SET_NULL, null=True, blank=True, related_name='reportes_fotograficos')
    site_survey = models.ForeignKey(SiteSurvey, on_delete=models.SET_NULL, null=True, blank=True, related_name='reportes_fotograficos')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reportes_fotograficos_creados')
    fecha = models.DateField(null=True, blank=True)
    cliente = models.CharField(max_length=255, null=True, blank=True)
    direccion = models.TextField(null=True, blank=True)
    servicio = models.TextField(null=True, blank=True)
    introduccion = models.TextField(null=True, blank=True)
    preparado_por = models.CharField(max_length=255, null=True, blank=True)
    revisado_por = models.CharField(max_length=255, null=True, blank=True)
    firma_nombre = models.CharField(max_length=255, null=True, blank=True)
    firma_cargo = models.CharField(max_length=255, null=True, blank=True)
    firma_path = models.CharField(max_length=255, null=True, blank=True)
    sections = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reportes_fotograficos'
        ordering = ['-updated_at', '-id']

    def __str__(self):
        return f"Reporte fotográfico #{self.id} - {self.cliente or 'Sin cliente'}"


class ReporteFotograficoFoto(models.Model):
    reporte = models.ForeignKey(ReporteFotografico, on_delete=models.CASCADE, related_name='fotos')
    path = models.CharField(max_length=255)
    caption = models.TextField(null=True, blank=True)
    section_index = models.PositiveIntegerField(default=0)
    orden = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'reporte_fotografico_fotos'
        ordering = ['section_index', 'orden', 'id']


class Cotizacion(models.Model):
    STATUS_PENDIENTE = 'pendiente'
    STATUS_RECHAZADA_PROYECTISTA = 'rechazada_proyectista'
    STATUS_VALIDADA_PROYECTISTA = 'validada_proyectista'
    STATUS_RECHAZADA_ADMIN = 'rechazada_admin'
    STATUS_VALIDADA_ADMIN = 'validada_admin'

    STATUS_CHOICES = [
        (STATUS_PENDIENTE, 'Pendiente de Revisión'),
        (STATUS_RECHAZADA_PROYECTISTA, 'Rechazada por Proyectista'),
        (STATUS_VALIDADA_PROYECTISTA, 'Aceptada por Proyectista'),
        (STATUS_RECHAZADA_ADMIN, 'Rechazada por Admin'),
        (STATUS_VALIDADA_ADMIN, 'Aprobada Final'),
    ]

    site_survey = models.ForeignKey(SiteSurvey, on_delete=models.CASCADE, related_name='cotizaciones')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cotizaciones')
    monto = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    comentarios = models.TextField(null=True, blank=True)
    archivo_path = models.CharField(max_length=255)
    archivo_nombre = models.CharField(max_length=255)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default=STATUS_PENDIENTE)
    is_authorized = models.BooleanField(default=False)
    observaciones_proyectista = models.TextField(null=True, blank=True)
    observaciones_admin = models.TextField(null=True, blank=True)
    status_changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='status_changed_cotizaciones')
    status_updated_at = models.DateTimeField(null=True, blank=True)
    proyectista_reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='cotizaciones_revisadas_proyectista')
    proyectista_reviewed_at = models.DateTimeField(null=True, blank=True)
    admin_reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='cotizaciones_revisadas_admin')
    admin_reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'cotizaciones'

    def __str__(self):
        return f"Cotización #{self.id} - Site Survey #{self.site_survey_id}"

    def status_label(self):
        labels = dict(self.STATUS_CHOICES)
        return labels.get(self.status, self.status)

    def status_color(self):
        colors = {
            self.STATUS_PENDIENTE: '#f59e0b',
            self.STATUS_RECHAZADA_PROYECTISTA: '#ef4444',
            self.STATUS_VALIDADA_PROYECTISTA: '#3b82f6',
            self.STATUS_RECHAZADA_ADMIN: '#dc2626',
            self.STATUS_VALIDADA_ADMIN: '#22c55e',
        }
        return colors.get(self.status, '#888')

    def proyectista_validation_state(self):
        if self.status == self.STATUS_RECHAZADA_PROYECTISTA:
            return 'rejected'
        if self.status in [
            self.STATUS_VALIDADA_PROYECTISTA,
            self.STATUS_VALIDADA_ADMIN,
            self.STATUS_RECHAZADA_ADMIN,
        ]:
            return 'approved'
        return 'pending'

    def proyectista_validation_label(self):
        labels = {
            'approved': 'Validada',
            'rejected': 'Rechazada',
            'pending': 'Pendiente',
        }
        return labels.get(self.proyectista_validation_state(), 'Pendiente')

    def admin_validation_state(self):
        if self.status == self.STATUS_VALIDADA_ADMIN:
            return 'approved'
        if self.status == self.STATUS_RECHAZADA_ADMIN:
            return 'rejected'
        if self.status == self.STATUS_VALIDADA_PROYECTISTA:
            return 'pending'
        return 'waiting'

    def admin_validation_label(self):
        labels = {
            'approved': 'Aprobada',
            'rejected': 'Rechazada',
            'pending': 'Pendiente',
            'waiting': 'En espera',
        }
        return labels.get(self.admin_validation_state(), 'En espera')

    def quote_wait_since(self):
        if not self.site_survey_id or not self.site_survey:
            return None
        return (
            self.site_survey.status_updated_at
            or self.site_survey.updated_at
            or self.site_survey.created_at
        )

    def quote_wait_days(self):
        since = self.quote_wait_since()
        if not since or not self.created_at:
            return None
        start = timezone.localtime(since).date()
        end = timezone.localtime(self.created_at).date()
        return max((end - start).days, 0)

    def quote_wait_level(self):
        days = self.quote_wait_days()
        if days is None:
            return ''
        if days <= 2:
            return 'green'
        if days <= 6:
            return 'yellow'
        return 'red'

    def quote_wait_label(self):
        labels = {
            'green': 'En tiempo',
            'yellow': 'Por atender',
            'red': 'Tardia',
        }
        return labels.get(self.quote_wait_level(), '')

    def quote_wait_message(self):
        days = self.quote_wait_days()
        if days is None:
            return ''
        if days == 0:
            return 'Subida el mismo dia'
        if days == 1:
            return 'Subida en 1 dia'
        return f'Subida en {days} dias'


class Notification(models.Model):
    LEVEL_INFO = 'info'
    LEVEL_SUCCESS = 'success'
    LEVEL_WARNING = 'warning'
    LEVEL_DANGER = 'danger'

    LEVEL_CHOICES = [
        (LEVEL_INFO, 'Informacion'),
        (LEVEL_SUCCESS, 'Exito'),
        (LEVEL_WARNING, 'Atencion'),
        (LEVEL_DANGER, 'Critico'),
    ]

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='sent_notifications')
    title = models.CharField(max_length=180)
    body = models.TextField(blank=True)
    link_url = models.CharField(max_length=255, blank=True)
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default=LEVEL_INFO)
    category = models.CharField(max_length=80, blank=True)
    target_type = models.CharField(max_length=80, blank=True)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'read_at', '-created_at']),
            models.Index(fields=['category', 'target_type', 'target_id']),
        ]

    def __str__(self):
        return f"{self.title} -> {self.recipient}"

    @property
    def is_read(self):
        return self.read_at is not None


class SiteSurveyActivity(models.Model):
    site_survey = models.ForeignKey(SiteSurvey, on_delete=models.CASCADE, related_name='activities')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    event = models.CharField(max_length=50) # 'created', 'updated'
    field = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'site_survey_activities'

    def __str__(self):
        return f"{self.user} {self.event} {self.field} on Survey #{self.site_survey_id}"
