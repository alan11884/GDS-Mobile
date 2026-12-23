from django.contrib import admin
from .models import Cliente, GuiaTecnica, Vehicle, SiteSurvey, SiteSurveyDiagram, SiteSurveyPhoto, SiteSurveyCotizadorAssignment, Report, ReportPhoto, ReportMaterial, ReportExpense, ReporteVisita, ReportTechnicalMemory, ReporteFotografico, ReporteFotograficoFoto, Cotizacion, Notification

@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'ciudad', 'telefono', 'contacto', 'updated_at')
    search_fields = ('nombre', 'direccion', 'telefono', 'contacto', 'ciudad')

@admin.register(GuiaTecnica)
class GuiaTecnicaAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'key', 'icon', 'is_active', 'created_by', 'updated_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('nombre', 'key', 'keywords')
    prepopulated_fields = {'key': ('nombre',)}

@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ('id', 'nombre', 'placas', 'created_at')
    search_fields = ('nombre', 'placas')

@admin.register(SiteSurvey)
class SiteSurveyAdmin(admin.ModelAdmin):
    list_display = ('id', 'titulo_proyecto', 'cliente_nombre', 'proyectista', 'status', 'created_at')
    list_filter = ('status', 'fecha')
    search_fields = ('titulo_proyecto', 'cliente_nombre', 'proyectista')

@admin.register(SiteSurveyPhoto)
class SiteSurveyPhotoAdmin(admin.ModelAdmin):
    list_display = ('id', 'site_survey', 'categoria', 'path')

@admin.register(SiteSurveyDiagram)
class SiteSurveyDiagramAdmin(admin.ModelAdmin):
    list_display = ('id', 'site_survey', 'origen', 'original_name', 'path', 'created_at')
    list_filter = ('origen', 'created_at')
    search_fields = ('site_survey__titulo_proyecto', 'site_survey__cliente_nombre', 'original_name', 'path')

@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'cliente', 'tipo_servicio', 'fecha', 'created_at')
    list_filter = ('tipo_servicio', 'fecha')
    search_fields = ('cliente', 'tipo_servicio', 'tecnicos')

@admin.register(ReportPhoto)
class ReportPhotoAdmin(admin.ModelAdmin):
    list_display = ('id', 'report', 'path')

@admin.register(ReportMaterial)
class ReportMaterialAdmin(admin.ModelAdmin):
    list_display = ('id', 'report', 'nombre', 'cantidad')

@admin.register(ReportExpense)
class ReportExpenseAdmin(admin.ModelAdmin):
    list_display = ('id', 'report', 'category', 'concept', 'amount', 'expense_date', 'created_by')
    list_filter = ('category', 'expense_date')
    search_fields = ('report__cliente', 'concept', 'recipient', 'notes')

@admin.register(ReporteVisita)
class ReporteVisitaAdmin(admin.ModelAdmin):
    list_display = ('id', 'reporte', 'fecha', 'hora_inicio', 'hora_fin', 'personal')

@admin.register(ReportTechnicalMemory)
class ReportTechnicalMemoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'report', 'project_name', 'prepared_by', 'updated_at')
    search_fields = ('report__cliente', 'project_name', 'prepared_by', 'reviewed_by')

@admin.register(ReporteFotografico)
class ReporteFotograficoAdmin(admin.ModelAdmin):
    list_display = ('id', 'cliente', 'fecha', 'report', 'site_survey', 'created_by', 'updated_at')
    search_fields = ('cliente', 'servicio', 'direccion')
    list_filter = ('fecha', 'created_at')

@admin.register(ReporteFotograficoFoto)
class ReporteFotograficoFotoAdmin(admin.ModelAdmin):
    list_display = ('id', 'reporte', 'section_index', 'orden', 'caption', 'created_at')
    search_fields = ('reporte__cliente', 'caption')

@admin.register(Cotizacion)
class CotizacionAdmin(admin.ModelAdmin):
    list_display = ('id', 'site_survey', 'user', 'archivo_nombre', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('site_survey__titulo_proyecto', 'user__username', 'user__name')

@admin.register(SiteSurveyCotizadorAssignment)
class SiteSurveyCotizadorAssignmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'site_survey', 'cotizador', 'assigned_by', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('site_survey__titulo_proyecto', 'cotizador__name', 'assigned_by__name')

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'recipient', 'title', 'level', 'category', 'read_at', 'created_at')
    list_filter = ('level', 'category', 'read_at', 'created_at')
    search_fields = ('recipient__name', 'recipient__email', 'title', 'body')
