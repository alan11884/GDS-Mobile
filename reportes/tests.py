import json
import os
import shutil
import tempfile
from io import BytesIO
from zipfile import ZipFile
from PIL import Image
from datetime import datetime, timedelta, timezone as datetime_timezone
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from decimal import Decimal
from accounts.models import CustomUser
from dashboard.models import Notification, Report, ReportExpense, ReportMaterial, ReportPhoto, ReporteVisita, ReportGPSPing, ReportOfflineEvent, SiteSurvey, ReportTechnicalMemory
from django.template.context import Context, RequestContext

# Fix Python 3.14 copy(context) compatibility in test client
def _safe_context_copy(self):
    dup = Context.__new__(self.__class__)
    dup.dicts = self.dicts[:]
    dup.autoescape = getattr(self, 'autoescape', True)
    dup.use_l10n = getattr(self, 'use_l10n', None)
    dup.use_tz = getattr(self, 'use_tz', None)
    dup.template_name = getattr(self, 'template_name', 'UNKNOWN')
    dup.render_context = getattr(self, 'render_context', None)
    if hasattr(self, 'request'):
        dup.request = self.request
    return dup

Context.__copy__ = _safe_context_copy
RequestContext.__copy__ = _safe_context_copy


class ReportVisitSchedulingTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_visitas@test.com',
            username='admin_visitas',
            password='password123',
            name='Admin Visitas',
            role='admin',
        )
        self.tecnico = CustomUser.objects.create_user(
            email='tecnico_visitas@test.com',
            username='tecnico_visitas',
            password='password123',
            name='Tecnico Visitas',
            role='tecnicos',
        )
        self.report = Report.objects.create(
            cliente='Cliente con visitas',
            direccion='Direccion de servicio',
            tecnicos=self.tecnico.name,
            created_by=self.tecnico,
        )
        self.visit = ReporteVisita.objects.create(
            reporte=self.report,
            fecha='2026-11-03',
            hora_inicio='08:00',
            hora_fin='17:00',
            personal='Tecnico Visitas',
            fecha_real='2026-11-03',
            hora_inicio_real='08:22',
        )

    def test_admin_partial_edit_and_explicit_visit_removal(self):
        self.client.force_login(self.admin)
        extra = ReporteVisita.objects.create(reporte=self.report, fecha='2026-11-10', personal=self.tecnico.name)
        url = reverse('reportes.update', args=[self.report.pk])
        fields = {'cliente': self.report.cliente, 'direccion': self.report.direccion}
        self.client.post(url, fields)
        self.report.refresh_from_db()
        self.assertEqual(self.report.tecnicos, self.tecnico.name)
        self.assertEqual(self.report.visitas.count(), 2)
        self.client.post(url, dict(fields, visita_eliminar=[str(extra.pk)]))
        self.assertEqual(self.report.visitas.get().pk, self.visit.pk)

    def test_live_technician_can_only_change_execution(self):
        self.client.force_login(self.tecnico)
        row = dict(id=self.visit.pk, fecha='2030-01-01', hora_inicio='09:00', hora_fin='10:00',
                   personal='Otro', conductor_id=self.admin.pk, hora_fin_real='17:45', hora_inicio_real='08:22',
                   fecha_real='2026-11-03')
        response = self.client.post(reverse('reportes.live_sync_visita',args=[self.report.pk]),
                                    {'visitas':[row]}, content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.visit.refresh_from_db()
        self.assertEqual(str(self.visit.fecha),'2026-11-03')
        self.assertEqual(self.visit.personal,self.tecnico.name)
        self.assertIsNone(self.visit.conductor_id)
        self.assertEqual(self.visit.hora_fin_real.strftime('%H:%M'),'17:45')

    def test_admin_can_reschedule_without_losing_actual_execution(self):
        self.client.login(email=self.admin.email, password='password123')
        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': self.report.cliente,
            'direccion': self.report.direccion,
            'tecnicos': self.tecnico.name,
            'visita_id': [str(self.visit.id)],
            'visita_fecha': ['2026-11-04'],
            'visita_inicio': ['09:00'],
            'visita_fin': ['18:00'],
            'visita_personal': ['Tecnico Visitas, Apoyo Uno'],
        })

        self.assertEqual(response.status_code, 302)
        self.visit.refresh_from_db()
        self.assertEqual(str(self.visit.fecha), '2026-11-04')
        self.assertEqual(self.visit.hora_inicio.strftime('%H:%M'), '09:00')
        self.assertEqual(self.visit.hora_fin.strftime('%H:%M'), '18:00')
        self.assertEqual(self.visit.personal, 'Tecnico Visitas, Apoyo Uno')
        self.assertEqual(str(self.visit.fecha_real), '2026-11-03')
        self.assertEqual(self.visit.hora_inicio_real.strftime('%H:%M'), '08:22')
        self.assertEqual(ReporteVisita.objects.filter(reporte=self.report).count(), 1)

    def test_technician_updates_actual_times_but_cannot_change_schedule(self):
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': self.report.cliente,
            'direccion': self.report.direccion,
            'visita_id': [str(self.visit.id)],
            'visita_fecha': ['2030-01-01'],
            'visita_inicio': ['01:00'],
            'visita_fin': ['02:00'],
            'visita_personal': ['Persona no autorizada'],
            'visita_fecha_real': ['2026-11-03'],
            'visita_inicio_real': ['08:22'],
            'visita_fin_real': ['17:41'],
        })

        self.assertEqual(response.status_code, 302)
        self.visit.refresh_from_db()
        self.assertEqual(str(self.visit.fecha), '2026-11-03')
        self.assertEqual(self.visit.hora_inicio.strftime('%H:%M'), '08:00')
        self.assertEqual(self.visit.hora_fin.strftime('%H:%M'), '17:00')
        self.assertEqual(self.visit.personal, 'Tecnico Visitas')
        self.assertEqual(self.visit.hora_fin_real.strftime('%H:%M'), '17:41')

    def test_live_autosave_keeps_schedule_admin_only(self):
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(
            reverse('reportes.live_autosave', args=[self.report.id]),
            data=json.dumps({
                'fecha': '2030-01-01',
                'hora_inicio': '01:00',
                'hora_fin': '02:00',
                'tecnicos': 'Persona no autorizada',
                'visita_id': [str(self.visit.id)],
                'visita_fecha_real': ['2026-11-03'],
                'visita_inicio_real': ['08:22'],
                'visita_fin_real': ['17:55'],
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.visit.refresh_from_db()
        self.assertIsNone(self.report.fecha)
        self.assertIsNone(self.report.hora_inicio)
        self.assertIsNone(self.report.hora_fin)
        self.assertEqual(self.report.tecnicos, self.tecnico.name)
        self.assertEqual(str(self.visit.fecha), '2026-11-03')
        self.assertEqual(self.visit.hora_fin_real.strftime('%H:%M'), '17:55')

    def test_visit_controls_are_rendered_for_the_correct_role(self):
        self.client.login(email=self.admin.email, password='password123')
        admin_response = self.client.get(reverse('reportes.edit', args=[self.report.id]))
        self.assertEqual(admin_response.status_code, 200)
        self.assertContains(admin_response, 'name="visita_fecha"')
        self.assertContains(admin_response, 'name="visita_colaboradores_externos"')
        self.assertNotContains(admin_response, 'name="cotizado_por"')
        self.assertContains(admin_response, 'id="btnAddVisita"')

        self.client.login(email=self.tecnico.email, password='password123')
        technician_response = self.client.get(reverse('reportes.edit', args=[self.report.id]))
        self.assertEqual(technician_response.status_code, 200)
        self.assertContains(technician_response, 'name="visita_fecha_real"')
        self.assertContains(technician_response, 'name="visita_inicio_real"')
        self.assertContains(technician_response, 'reportes-offline.js')
        self.assertContains(technician_response, 'GDS_OFFLINE_CONFIG')
        self.assertNotContains(technician_response, 'name="visita_colaboradores_externos"')
        self.assertNotContains(technician_response, 'id="btnAddVisita"')

    def test_external_collaborators_are_admin_only(self):
        self.client.login(email=self.admin.email, password='password123')
        admin_response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': self.report.cliente,
            'direccion': self.report.direccion,
            'tecnicos': self.tecnico.name,
            'visita_id': [str(self.visit.id)],
            'visita_fecha': ['2026-11-03'],
            'visita_inicio': ['08:00'],
            'visita_fin': ['17:00'],
            'visita_personal': [self.visit.personal],
            'visita_colaboradores_externos': ['Ana Lopez - Proveedor ACME - apoyo en fibra'],
        })
        self.assertEqual(admin_response.status_code, 302)
        self.visit.refresh_from_db()
        self.assertEqual(
            self.visit.colaboradores_externos,
            'Ana Lopez - Proveedor ACME - apoyo en fibra',
        )

        self.client.login(email=self.tecnico.email, password='password123')
        technician_response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': self.report.cliente,
            'direccion': self.report.direccion,
            'visita_id': [str(self.visit.id)],
            'visita_fecha_real': ['2026-11-03'],
            'visita_inicio_real': ['08:22'],
            'visita_fin_real': [''],
            'visita_colaboradores_externos': ['No debe reemplazarse'],
        })
        self.assertEqual(technician_response.status_code, 302)
        self.visit.refresh_from_db()
        self.assertEqual(
            self.visit.colaboradores_externos,
            'Ana Lopez - Proveedor ACME - apoyo en fibra',
        )

    def test_admin_can_add_external_collaborators_when_creating_report(self):
        survey = SiteSurvey.objects.create(
            titulo_proyecto='Site con cotizador',
            cliente_nombre='Cliente con proveedor externo',
            cliente_direccion='Sitio remoto',
            cotizador_nombre='Cotizador del Site',
            status=SiteSurvey.STATUS_APTO,
        )
        self.client.login(email=self.admin.email, password='password123')
        response = self.client.post(reverse('reportes.store'), {
            'site_survey_id': survey.id,
            'tecnicos': self.tecnico.name,
            'cotizado_por': 'No debe usarse desde el reporte',
            'visita_fecha': ['2026-11-12'],
            'visita_inicio': ['08:00'],
            'visita_fin': ['15:00'],
            'visita_personal': [self.tecnico.name],
            'visita_colaboradores_externos': ['Carlos Ruiz - Integrador externo'],
        })
        self.assertEqual(response.status_code, 302)
        created = Report.objects.get(cliente='Cliente con proveedor externo')
        self.assertEqual(created.cotizado_por, 'Cotizador del Site')
        self.assertEqual(
            created.visitas.get().colaboradores_externos,
            'Carlos Ruiz - Integrador externo',
        )

    def test_technician_can_record_site_times_without_a_scheduled_visit(self):
        self.visit.delete()
        self.client.login(email=self.tecnico.email, password='password123')

        page = self.client.get(reverse('reportes.edit', args=[self.report.id]))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'value="unscheduled"')
        self.assertContains(page, 'Marcar llegada al sitio')
        self.assertContains(page, 'Marcar salida del sitio')

        autosave_url = reverse('reportes.live_autosave', args=[self.report.id])
        arrival = self.client.post(
            autosave_url,
            data=json.dumps({
                'visita_id': 'unscheduled',
                'visita_fecha_real': '2026-11-05',
                'visita_inicio_real': '09:14',
                'visita_fin_real': '',
            }),
            content_type='application/json',
        )
        self.assertEqual(arrival.status_code, 200)
        self.assertEqual(ReporteVisita.objects.filter(reporte=self.report).count(), 1)

        visit = ReporteVisita.objects.get(reporte=self.report)
        self.assertIsNone(visit.fecha)
        self.assertIsNone(visit.hora_inicio)
        self.assertIsNone(visit.hora_fin)
        self.assertEqual(visit.hora_inicio_real.strftime('%H:%M'), '09:14')

        departure = self.client.post(
            autosave_url,
            data=json.dumps({
                'visita_id': 'unscheduled',
                'visita_fecha_real': '2026-11-05',
                'visita_inicio_real': '09:14',
                'visita_fin_real': '12:38',
            }),
            content_type='application/json',
        )
        self.assertEqual(departure.status_code, 200)
        self.assertEqual(ReporteVisita.objects.filter(reporte=self.report).count(), 1)
        visit.refresh_from_db()
        self.assertEqual(visit.hora_fin_real.strftime('%H:%M'), '12:38')

        self.client.login(email=self.admin.email, password='password123')
        admin_save = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': self.report.cliente,
            'direccion': self.report.direccion,
            'visita_id': [str(visit.id)],
            'visita_fecha': [''],
            'visita_inicio': [''],
            'visita_fin': [''],
            'visita_personal': [visit.personal or ''],
        })
        self.assertEqual(admin_save.status_code, 302)
        self.assertTrue(ReporteVisita.objects.filter(pk=visit.id).exists())

    def test_service_travel_times_do_not_mark_site_arrival_or_departure(self):
        self.visit.fecha_real = None
        self.visit.hora_inicio_real = None
        self.visit.hora_fin_real = None
        self.visit.save(update_fields=['fecha_real', 'hora_inicio_real', 'hora_fin_real', 'updated_at'])
        self.report.status = Report.STATUS_ASIGNADO
        self.report.save(update_fields=['status', 'updated_at'])

        self.client.login(email=self.tecnico.email, password='password123')
        departure_utc = datetime(2026, 10, 30, 15, 36, tzinfo=datetime_timezone.utc)
        with patch('reportes.views.timezone.now', return_value=departure_utc):
            start_response = self.client.post(
                reverse('reportes.live_start'),
                data=json.dumps({'report_id': self.report.id}),
                content_type='application/json',
            )
        self.assertEqual(start_response.status_code, 200)

        self.report.refresh_from_db()
        self.visit.refresh_from_db()
        self.assertEqual(self.report.status, Report.STATUS_EN_PROGRESO)
        self.assertEqual(self.report.hora_inicio.strftime('%H:%M'), '09:36')
        self.assertEqual(self.visit.hora_salida_oficina.strftime('%H:%M'), '09:36')
        self.assertEqual(str(self.visit.fecha_salida_oficina), '2026-10-30')
        self.assertIsNone(self.visit.hora_inicio_real)

        complete_response = self.client.post(
            reverse('reportes.live_complete', args=[self.report.id]),
            data=json.dumps({
                '_offline_event_id': 'offline-complete-test-1',
                '_offline_captured_at': '2026-10-30T09:57:00-06:00',
            }),
            content_type='application/json',
        )
        self.assertEqual(complete_response.status_code, 200)

        self.report.refresh_from_db()
        self.visit.refresh_from_db()
        self.assertEqual(self.report.status, Report.STATUS_COMPLETADO)
        self.assertEqual(self.report.hora_fin.strftime('%H:%M'), '09:57')
        self.assertEqual(self.visit.hora_regreso_oficina.strftime('%H:%M'), '09:57')
        self.assertEqual(str(self.visit.fecha_regreso_oficina), '2026-10-30')
        self.assertIsNone(self.visit.hora_fin_real)
        self.assertTrue(ReportOfflineEvent.objects.filter(event_id='offline-complete-test-1').exists())

    def test_new_admin_visit_reopens_completed_report_and_gets_its_own_cycle(self):
        self.visit.fecha_real = '2026-11-03'
        self.visit.hora_inicio_real = '08:22'
        self.visit.hora_fin_real = '16:40'
        self.visit.fecha_salida_oficina = '2026-11-03'
        self.visit.hora_salida_oficina = '07:45'
        self.visit.fecha_regreso_oficina = '2026-11-03'
        self.visit.hora_regreso_oficina = '17:20'
        self.visit.save()
        self.report.status = Report.STATUS_COMPLETADO
        self.report.fecha = '2026-11-03'
        self.report.hora_inicio = '07:45'
        self.report.hora_fin = '17:20'
        self.report.save()

        self.client.login(email=self.admin.email, password='password123')
        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': self.report.cliente,
            'direccion': self.report.direccion,
            'tecnicos': self.tecnico.name,
            'visita_id': [str(self.visit.id), ''],
            'visita_fecha': ['2026-11-03', '2026-11-10'],
            'visita_inicio': ['08:00', '09:00'],
            'visita_fin': ['17:00', '14:00'],
            'visita_personal': [self.tecnico.name, self.tecnico.name],
        })

        self.assertEqual(response.status_code, 302)
        self.report.refresh_from_db()
        self.visit.refresh_from_db()
        self.assertEqual(self.report.status, Report.STATUS_ASIGNADO)
        self.assertIsNone(self.report.hora_inicio)
        self.assertIsNone(self.report.hora_fin)
        self.assertEqual(self.visit.hora_regreso_oficina.strftime('%H:%M'), '17:20')
        self.assertEqual(self.visit.estado_documentacion, ReporteVisita.ESTADO_FINALIZADA)
        self.assertTrue(self.visit.resumen_diario)
        self.assertEqual(ReporteVisita.objects.filter(reporte=self.report).count(), 2)
        next_visit = ReporteVisita.objects.get(reporte=self.report, fecha='2026-11-10')
        self.assertIsNone(next_visit.hora_salida_oficina)

        self.client.login(email=self.tecnico.email, password='password123')
        departure_utc = datetime(2026, 11, 10, 15, 5, tzinfo=datetime_timezone.utc)
        with patch('reportes.views.timezone.now', return_value=departure_utc):
            start = self.client.post(
                reverse('reportes.live_start'),
                data=json.dumps({'report_id': self.report.id}),
                content_type='application/json',
            )
        self.assertEqual(start.status_code, 200)
        self.assertEqual(start.json()['visit_id'], next_visit.id)
        next_visit.refresh_from_db()
        self.visit.refresh_from_db()
        self.assertEqual(next_visit.hora_salida_oficina.strftime('%H:%M'), '09:05')
        self.assertEqual(self.visit.hora_salida_oficina.strftime('%H:%M'), '07:45')

        complete = self.client.post(
            reverse('reportes.live_complete', args=[self.report.id]),
            data=json.dumps({
                '_offline_event_id': 'second-visit-complete',
                '_offline_captured_at': '2026-11-10T16:10:00-06:00',
            }),
            content_type='application/json',
        )
        self.assertEqual(complete.status_code, 200)
        self.assertFalse(complete.json()['has_pending_visits'])
        self.report.refresh_from_db()
        next_visit.refresh_from_db()
        self.assertEqual(self.report.status, Report.STATUS_COMPLETADO)
        self.assertEqual(next_visit.hora_regreso_oficina.strftime('%H:%M'), '16:10')

    def test_each_visit_keeps_daily_document_and_final_export_is_consolidated(self):
        second_visit = ReporteVisita.objects.create(
            reporte=self.report,
            fecha='2026-11-04',
            hora_inicio='08:00',
            hora_fin='17:00',
            personal=self.tecnico.name,
        )
        self.visit.fecha_salida_oficina = '2026-11-03'
        self.visit.hora_salida_oficina = '07:40'
        self.visit.hora_fin_real = '16:30'
        self.visit.save()
        self.report.status = Report.STATUS_EN_PROGRESO
        self.report.falla_comun = 'Enlace sin servicio'
        self.report.solucion = 'Se reemplazó el conector del primer día'
        self.report.notas = 'Continuar pruebas al día siguiente'
        self.report.save()
        ReportMaterial.objects.create(
            report=self.report, user=self.tecnico, nombre='Conector RJ45', cantidad=2
        )
        ReportPhoto.objects.create(
            report=self.report,
            user=self.tecnico,
            path='reportes/dia-uno.jpg',
            descripcion='Trabajo del primer día',
        )

        self.client.login(email=self.tecnico.email, password='password123')
        first_close = self.client.post(
            reverse('reportes.live_complete', args=[self.report.id]),
            data=json.dumps({'_offline_captured_at': '2026-11-03T17:10:00-06:00'}),
            content_type='application/json',
        )
        self.assertEqual(first_close.status_code, 200)
        self.assertTrue(first_close.json()['has_pending_visits'])
        self.report.refresh_from_db()
        self.visit.refresh_from_db()
        self.assertEqual(self.report.status, Report.STATUS_ASIGNADO)
        self.assertEqual(self.visit.estado_documentacion, ReporteVisita.ESTADO_FINALIZADA)
        self.assertEqual(
            self.visit.resumen_diario['solucion'],
            'Se reemplazó el conector del primer día',
        )
        self.assertEqual(self.visit.resumen_diario['materiales'][0]['nombre'], 'Conector RJ45')
        self.assertIsNone(self.report.solucion)
        self.assertFalse(self.report.materials.exists())

        self.report.status = Report.STATUS_EN_PROGRESO
        self.report.solucion = 'Se certificó y entregó el enlace el segundo día'
        self.report.notas = 'Servicio concluido'
        self.report.save()
        second_visit.fecha_salida_oficina = '2026-11-04'
        second_visit.hora_salida_oficina = '07:50'
        second_visit.hora_fin_real = '16:20'
        second_visit.estado_documentacion = ReporteVisita.ESTADO_EN_PROGRESO
        second_visit.save()
        ReportMaterial.objects.create(
            report=self.report, user=self.tecnico, nombre='Patch cord', cantidad=1
        )

        second_close = self.client.post(
            reverse('reportes.live_complete', args=[self.report.id]),
            data=json.dumps({'_offline_captured_at': '2026-11-04T16:45:00-06:00'}),
            content_type='application/json',
        )
        self.assertEqual(second_close.status_code, 200)
        self.assertFalse(second_close.json()['has_pending_visits'])
        self.report.refresh_from_db()
        second_visit.refresh_from_db()
        self.assertEqual(self.report.status, Report.STATUS_COMPLETADO)
        self.assertEqual(
            second_visit.resumen_diario['solucion'],
            'Se certificó y entregó el enlace el segundo día',
        )

        daily_pdf = self.client.get(
            reverse('reportes.visit.export_pdf', args=[self.report.id, self.visit.id])
        )
        self.assertEqual(daily_pdf.status_code, 200)
        self.assertContains(daily_pdf, 'REPORTE DIARIO DE SERVICIO')
        self.assertContains(daily_pdf, 'Se reemplazó el conector del primer día')
        self.assertNotContains(daily_pdf, 'Se certificó y entregó el enlace el segundo día')

        daily_word = self.client.get(
            reverse('reportes.visit.export_word', args=[self.report.id, self.visit.id])
        )
        self.assertEqual(daily_word.status_code, 200)
        self.assertTrue(daily_word.content.startswith(b'PK'))

        consolidated_pdf = self.client.get(
            reverse('reportes.export_pdf', args=[self.report.id])
        )
        self.assertContains(consolidated_pdf, 'Se reemplazó el conector del primer día')
        self.assertContains(consolidated_pdf, 'Se certificó y entregó el enlace el segundo día')

        consolidated_word = self.client.get(
            reverse('reportes.export_word', args=[self.report.id])
        )
        with ZipFile(BytesIO(consolidated_word.content)) as word_file:
            document_xml = word_file.read('word/document.xml')
            self.assertIn('primer día'.encode('utf-8'), document_xml)
            self.assertIn('segundo día'.encode('utf-8'), document_xml)

    def test_extra_visit_appears_only_for_its_selected_internal_users(self):
        previous_support = CustomUser.objects.create_user(
            email='previous_support@test.com',
            username='previous_support',
            password='password123',
            name='Soporte Anterior',
            role='soporte_tecnico',
        )
        selected_support = CustomUser.objects.create_user(
            email='selected_support@test.com',
            username='selected_support',
            password='password123',
            name='Soporte Nueva Visita',
            role='soporte_tecnico',
        )
        selected_technician = CustomUser.objects.create_user(
            email='selected_technician@test.com',
            username='selected_technician',
            password='password123',
            name='Tecnico Nueva Visita',
            role='tecnicos',
        )
        selected_project = CustomUser.objects.create_user(
            email='selected_project@test.com',
            username='selected_project',
            password='password123',
            name='Proyectista Nueva Visita',
            role='proyectistas',
        )
        self.visit.personal = previous_support.name
        self.visit.hora_fin_real = '16:40'
        self.visit.fecha_salida_oficina = '2026-11-03'
        self.visit.hora_salida_oficina = '07:45'
        self.visit.fecha_regreso_oficina = '2026-11-03'
        self.visit.hora_regreso_oficina = '17:20'
        self.visit.save()
        self.report.status = Report.STATUS_COMPLETADO
        self.report.save(update_fields=['status', 'updated_at'])

        self.client.login(email=self.admin.email, password='password123')
        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': self.report.cliente,
            'direccion': self.report.direccion,
            'tecnicos': self.tecnico.name,
            'visita_id': [str(self.visit.id), ''],
            'visita_fecha': ['2026-11-03', '2026-11-14'],
            'visita_inicio': ['08:00', '09:00'],
            'visita_fin': ['17:00', '15:00'],
            'visita_personal': [
                previous_support.name,
                f'{selected_technician.name}, {selected_support.name}, {selected_project.name}',
            ],
            'visita_colaboradores_externos': ['', 'Proveedor de apoyo'],
        })
        self.assertEqual(response.status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, Report.STATUS_ASIGNADO)

        self.assertTrue(Report.pending_for_user(selected_support).filter(pk=self.report.id).exists())
        self.assertTrue(Report.pending_for_user(selected_technician).filter(pk=self.report.id).exists())
        self.assertTrue(Report.pending_for_user(selected_project).filter(pk=self.report.id).exists())
        self.assertFalse(Report.pending_for_user(previous_support).filter(pk=self.report.id).exists())
        self.assertTrue(Notification.objects.filter(
            recipient=selected_support,
            target_type='reporte',
            target_id=self.report.id,
        ).exists())
        self.assertTrue(Notification.objects.filter(
            recipient=selected_project,
            target_type='reporte',
            target_id=self.report.id,
        ).exists())

        technician_notification = Notification.objects.get(
            recipient=selected_technician,
            target_type='reporte',
            target_id=self.report.id,
        )
        self.client.login(email=selected_technician.email, password='password123')
        notification_feed = self.client.get(reverse('notifications.feed'))
        self.assertEqual(notification_feed.status_code, 200)
        technician_feed_item = next(
            item for item in notification_feed.json()['notifications']
            if item['id'] == technician_notification.id
        )
        self.assertEqual(
            technician_feed_item['link_url'],
            reverse('notifications.open', args=[technician_notification.id]),
        )
        notification_response = self.client.get(
            reverse('notifications.open', args=[technician_notification.id]),
            follow=True,
        )
        self.assertEqual(notification_response.status_code, 200)
        self.assertEqual(notification_response.resolver_match.url_name, 'reportes.edit')
        self.assertContains(notification_response, self.report.cliente)

        self.client.login(email=selected_support.email, password='password123')
        support_dashboard = self.client.get(reverse('dashboard'))
        self.assertEqual(support_dashboard.status_code, 200)
        self.assertContains(support_dashboard, 'Reportes pendientes de completar')
        self.assertContains(support_dashboard, self.report.cliente)

        self.client.login(email=selected_project.email, password='password123')
        project_dashboard = self.client.get(reverse('dashboard'))
        self.assertEqual(project_dashboard.status_code, 200)
        self.assertContains(project_dashboard, 'Visitas técnicas pendientes')
        self.assertContains(project_dashboard, self.report.cliente)

    def test_offline_autosave_event_is_idempotent(self):
        self.client.login(email=self.tecnico.email, password='password123')
        url = reverse('reportes.live_autosave', args=[self.report.id])
        event_id = 'offline-autosave-test-1'
        first = self.client.post(
            url,
            data=json.dumps({
                'solucion': 'Capturado sin conexión',
                '_offline_event_id': event_id,
                '_offline_captured_at': '2026-10-30T09:40:00-06:00',
            }),
            content_type='application/json',
        )
        second = self.client.post(
            url,
            data=json.dumps({
                'solucion': 'No debe duplicar ni sobrescribir',
                '_offline_event_id': event_id,
                '_offline_captured_at': '2026-10-30T09:40:00-06:00',
            }),
            content_type='application/json',
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()['duplicate'])
        self.report.refresh_from_db()
        self.assertEqual(self.report.solucion, 'Capturado sin conexión')
        self.assertEqual(ReportOfflineEvent.objects.filter(event_id=event_id).count(), 1)

    def test_offline_gps_preserves_capture_time_without_duplicates(self):
        self.client.login(email=self.tecnico.email, password='password123')
        url = reverse('reportes.live_gps_ping', args=[self.report.id])
        payload = {
            'lat': 28.6353,
            'lng': -106.0889,
            'accuracy': 12,
            '_offline_event_id': 'offline-gps-test-1',
            '_offline_captured_at': '2026-10-30T09:45:12-06:00',
        }
        first = self.client.post(url, data=json.dumps(payload), content_type='application/json')
        second = self.client.post(url, data=json.dumps(payload), content_type='application/json')

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()['duplicate'])
        self.assertEqual(ReportGPSPing.objects.filter(report=self.report).count(), 1)
        ping = ReportGPSPing.objects.get(report=self.report)
        self.assertEqual(timezone.localtime(ping.captured_at).strftime('%H:%M:%S'), '09:45:12')

    def test_offline_photo_retry_does_not_create_duplicates(self):
        from dashboard.models import ReportPhoto

        self.client.login(email=self.tecnico.email, password='password123')
        url = reverse('reportes.live_upload_photo', args=[self.report.id])
        headers = {
            'HTTP_X_GDS_EVENT_ID': 'offline-photo-test-1',
            'HTTP_X_GDS_CAPTURED_AT': '2026-10-30T10:12:00-06:00',
        }
        first = self.client.post(
            url,
            {'fotos': SimpleUploadedFile('offline.jpg', b'fake-jpeg-data', content_type='image/jpeg')},
            **headers,
        )
        second = self.client.post(
            url,
            {'fotos': SimpleUploadedFile('offline.jpg', b'fake-jpeg-data', content_type='image/jpeg')},
            **headers,
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()['duplicate'])
        self.assertEqual(ReportPhoto.objects.filter(report=self.report).count(), 1)

    def test_service_worker_contains_report_offline_cache(self):
        response = self.client.get(reverse('notifications.serviceWorker'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Service-Worker-Allowed'], '/')
        self.assertContains(response, 'GDS_REPORT_CACHE')
        self.assertContains(response, 'GDS_CACHE_REPORT')

    def test_admin_live_monitor_receives_client_signature(self):
        signature = 'data:image/png;base64,ZmFrZQ=='
        self.client.login(email=self.tecnico.email, password='password123')
        autosave_response = self.client.post(
            reverse('reportes.live_autosave', args=[self.report.id]),
            data=json.dumps({'firma_cliente': signature}),
            content_type='application/json',
        )
        self.assertEqual(autosave_response.status_code, 200)
        self.report.refresh_from_db()
        self.assertEqual(self.report.firma_cliente, signature)

        self.client.login(email=self.admin.email, password='password123')

        feed_response = self.client.get(reverse('reportes.live_feed', args=[self.report.id]))
        self.assertEqual(feed_response.status_code, 200)
        feed_data = feed_response.json()
        self.assertTrue(feed_data['firma_cliente_presente'])
        self.assertTrue(feed_data['firma_cliente_version'])
        self.assertNotIn('firma_cliente', feed_data)

        signature_response = self.client.get(reverse('reportes.live_signature', args=[self.report.id]))
        self.assertEqual(signature_response.status_code, 200)
        self.assertEqual(signature_response['Content-Type'], 'image/png')
        self.assertEqual(signature_response.content, b'fake')

        monitor_response = self.client.get(reverse('reportes.live_monitor', args=[self.report.id]))
        self.assertEqual(monitor_response.status_code, 200)
        self.assertContains(monitor_response, 'id="clientSignatureCard"')
        self.assertContains(monitor_response, 'Firmado')


class ReportPermissionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.proyectista = CustomUser.objects.create_user(
            email='proy_report@test.com',
            username='proy_report',
            password='password123',
            name='Proyectista Report',
            role='proyectistas',
        )
        self.cotizador = CustomUser.objects.create_user(
            email='quote_report@test.com',
            username='quote_report',
            password='password123',
            name='Cotizador Report',
            role='cotizadores',
        )
        self.tecnico = CustomUser.objects.create_user(
            email='tech_report@test.com',
            username='tech_report',
            password='password123',
            name='Tecnico Report',
            role='tecnicos',
        )
        self.survey = SiteSurvey.objects.create(
            titulo_proyecto='Survey vinculado',
            cliente_nombre='Cliente Report',
            proyectista=self.proyectista.name,
            cotizador_nombre=self.cotizador.name,
            tecnico_nombre=self.tecnico.name,
            status=SiteSurvey.STATUS_APTO,
        )
        self.report = Report.objects.create(
            cliente='Cliente Report',
            direccion='Direccion original',
            site_survey=self.survey,
            proyectista=self.proyectista.name,
            cotizado_por=self.cotizador.name,
            tecnicos=self.tecnico.name,
            created_by=self.tecnico,
        )

    def test_cotizador_cannot_create_report_by_direct_post(self):
        self.client.login(email=self.cotizador.email, password='password123')
        response = self.client.post(reverse('reportes.store'), {
            'cliente': 'No permitido',
            'direccion': 'Sin permiso',
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Report.objects.filter(cliente='No permitido').exists())

    def test_proyectista_cannot_update_linked_report(self):
        self.client.login(email=self.proyectista.email, password='password123')
        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': 'Cliente alterado',
            'direccion': 'Direccion alterada',
        })
        self.assertEqual(response.status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.cliente, 'Cliente Report')
        self.assertEqual(self.report.direccion, 'Direccion original')

    def test_tecnico_creator_can_update_report(self):
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': 'Cliente editado',
            'direccion': 'Direccion editada',
        })
        self.assertEqual(response.status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.cliente, 'Cliente editado')

    def test_update_preserves_signature_when_field_is_omitted(self):
        signature = 'data:image/png;base64,ZmFrZQ=='
        self.report.firma_cliente = signature
        self.report.save(update_fields=['firma_cliente'])
        self.client.login(email=self.tecnico.email, password='password123')

        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'cliente': 'Cliente editado',
        })

        self.assertEqual(response.status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.firma_cliente, signature)

    def test_update_can_clear_signature_explicitly(self):
        self.report.firma_cliente = 'data:image/png;base64,ZmFrZQ=='
        self.report.save(update_fields=['firma_cliente'])
        self.client.login(email=self.tecnico.email, password='password123')

        response = self.client.post(reverse('reportes.update', args=[self.report.id]), {
            'firma_cliente': '',
        })

        self.assertEqual(response.status_code, 302)
        self.report.refresh_from_db()
        self.assertIsNone(self.report.firma_cliente)

    def test_non_admin_cannot_delete_report(self):
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(reverse('reportes.destroy', args=[self.report.id]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Report.objects.filter(pk=self.report.id).exists())

    def test_report_index_filters_by_client_date_status_and_overdue(self):
        self.report.fecha = '2026-12-08'
        self.report.status = Report.STATUS_COMPLETADO
        self.report.save(update_fields=['fecha', 'status', 'updated_at'])
        pending_report = Report.objects.create(
            cliente='Cliente Distinto',
            fecha='2026-12-10',
            status=Report.STATUS_ASIGNADO,
            tecnicos=self.tecnico.name,
            created_by=self.tecnico,
            fecha_limite_entrega=timezone.now() - timedelta(hours=2),
        )
        self.client.login(email=self.tecnico.email, password='password123')

        by_client = self.client.get(reverse('reportes.index'), {'q': 'Cliente Report'})
        self.assertContains(by_client, self.report.cliente)
        self.assertNotContains(by_client, pending_report.cliente)

        by_date = self.client.get(reverse('reportes.index'), {'fecha': '2026-12-10'})
        self.assertContains(by_date, pending_report.cliente)
        self.assertNotContains(by_date, self.report.cliente)

        by_status = self.client.get(reverse('reportes.index'), {'estado': Report.STATUS_ASIGNADO})
        self.assertContains(by_status, pending_report.cliente)
        self.assertNotContains(by_status, self.report.cliente)

        overdue = self.client.get(reverse('reportes.index'), {'estado': 'vencido'})
        self.assertContains(overdue, pending_report.cliente)
        self.assertNotContains(overdue, self.report.cliente)
        self.assertContains(overdue, '1 de 2 registro(s)')

    def test_report_dashboard_exposes_pdf_and_word_exports(self):
        self.client.login(email=self.tecnico.email, password='password123')
        ReportPhoto.objects.create(
            report=self.report,
            user=self.tecnico,
            path='reportes/evidencia-prueba-inexistente.jpg',
            descripcion='Evidencia de prueba',
        )
        ReporteVisita.objects.create(
            reporte=self.report,
            fecha='2026-12-08',
            hora_inicio='10:30',
            hora_fin='13:30',
            personal='Alejandro',
        )

        dashboard_response = self.client.get(reverse('reportes.index'))
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertContains(
            dashboard_response,
            reverse('reportes.export_pdf', args=[self.report.id]),
        )
        self.assertContains(
            dashboard_response,
            reverse('reportes.export_word', args=[self.report.id]),
        )

        pdf_response = self.client.get(reverse('reportes.export_pdf', args=[self.report.id]))
        self.assertEqual(pdf_response.status_code, 200)
        self.assertContains(pdf_response, 'gds-logo-styled.png')
        self.assertContains(pdf_response, 'Imprimir / Guardar como PDF')
        self.assertContains(pdf_response, f'Subida por: {self.tecnico.name}')

        word_response = self.client.get(reverse('reportes.export_word', args=[self.report.id]))
        self.assertEqual(word_response.status_code, 200)
        self.assertEqual(
            word_response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        )
        self.assertIn('Reporte_Tecnico_', word_response['Content-Disposition'])
        self.assertTrue(word_response.content.startswith(b'PK'))
        with ZipFile(BytesIO(word_response.content)) as word_file:
            package_files = word_file.namelist()
            self.assertTrue(any(name.startswith('word/media/') for name in package_files))
            header_xml = b''.join(
                word_file.read(name)
                for name in package_files
                if name.startswith('word/header') and name.endswith('.xml')
            )
            self.assertIn(b'REPORTE T', header_xml)
            document_xml = word_file.read('word/document.xml')
            self.assertIn(b'Subida por:', document_xml)
            self.assertIn(self.tecnico.name.encode('utf-8'), document_xml)
            self.assertIn(b'Visita / Fecha', document_xml)
            self.assertIn(b'Traslado oficina', document_xml)
            self.assertIn(b'Personal / externos', document_xml)

    def test_report_word_normalizes_evidence_to_uniform_grid(self):
        self.client.login(email=self.tecnico.email, password='password123')
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            evidence_dir = os.path.join(media_root, 'reportes')
            os.makedirs(evidence_dir, exist_ok=True)
            Image.new('RGB', (1600, 600), '#2563eb').save(
                os.path.join(evidence_dir, 'horizontal.jpg'), format='JPEG'
            )
            Image.new('RGB', (500, 1400), '#16a34a').save(
                os.path.join(evidence_dir, 'vertical.webp'), format='WEBP'
            )
            ReportPhoto.objects.create(
                report=self.report,
                user=self.tecnico,
                path='reportes/horizontal.jpg',
                descripcion='Primera evidencia',
            )
            ReportPhoto.objects.create(
                report=self.report,
                user=self.proyectista,
                path='/media/reportes/vertical.webp',
                descripcion='Segunda evidencia',
            )

            response = self.client.get(reverse('reportes.export_word', args=[self.report.id]))
            self.assertEqual(response.status_code, 200)
            with ZipFile(BytesIO(response.content)) as word_file:
                normalized_sizes = []
                for name in word_file.namelist():
                    if not name.startswith('word/media/'):
                        continue
                    try:
                        with Image.open(BytesIO(word_file.read(name))) as image:
                            if image.size == (1200, 800):
                                normalized_sizes.append(image.size)
                    except Exception:
                        continue
                self.assertGreaterEqual(len(normalized_sizes), 2)
                document_xml = word_file.read('word/document.xml')
                self.assertIn(b'Foto 1.', document_xml)
                self.assertIn(b'Foto 2.', document_xml)


class ReportExpenseAdminTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_expenses@test.com',
            username='admin_expenses',
            password='password123',
            name='Admin Gastos',
            role='admin',
        )
        self.tecnico = CustomUser.objects.create_user(
            email='tech_expenses@test.com',
            username='tech_expenses',
            password='password123',
            name='Tecnico Gastos',
            role='tecnicos',
        )
        self.report = Report.objects.create(
            cliente='Cliente con viaticos',
            created_by=self.tecnico,
        )

    def test_admin_can_open_expenses_page(self):
        self.client.login(email=self.admin.email, password='password123')
        response = self.client.get(reverse('reportes.admin_expenses', args=[self.report.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Gastos administrativos')
        self.assertContains(response, 'Sin gastos registrados')

    def test_non_admin_cannot_open_or_create_expenses(self):
        self.client.login(email=self.tecnico.email, password='password123')
        url = reverse('reportes.admin_expenses', args=[self.report.id])
        self.assertEqual(self.client.get(url).status_code, 403)
        response = self.client.post(url, {
            'category': ReportExpense.CATEGORY_FOOD,
            'concept': 'Comida de campo',
            'amount': '250.00',
            'expense_date': '2026-10-29',
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(ReportExpense.objects.exists())

    def test_admin_can_register_optional_expense(self):
        self.client.login(email=self.admin.email, password='password123')
        response = self.client.post(reverse('reportes.admin_expenses', args=[self.report.id]), {
            'category': ReportExpense.CATEGORY_FOOD,
            'concept': 'Alimentos del equipo',
            'amount': '480.50',
            'expense_date': '2026-10-29',
            'recipient': self.tecnico.name,
            'notes': 'Servicio fuera de la ciudad',
        })
        self.assertRedirects(response, reverse('reportes.admin_expenses', args=[self.report.id]))
        expense = ReportExpense.objects.get()
        self.assertEqual(expense.report, self.report)
        self.assertEqual(expense.created_by, self.admin)
        self.assertEqual(expense.amount, Decimal('480.50'))

    def test_expense_does_not_change_report_fields(self):
        original_updated_at = self.report.updated_at
        ReportExpense.objects.create(
            report=self.report,
            category=ReportExpense.CATEGORY_TOLLS,
            concept='Casetas',
            amount=Decimal('180.00'),
            created_by=self.admin,
        )
        self.report.refresh_from_db()
        self.assertEqual(self.report.cliente, 'Cliente con viaticos')
        self.assertEqual(self.report.updated_at, original_updated_at)

    def test_non_admin_cannot_delete_expense(self):
        expense = ReportExpense.objects.create(
            report=self.report,
            category=ReportExpense.CATEGORY_FUEL,
            concept='Gasolina',
            amount=Decimal('600.00'),
            created_by=self.admin,
        )
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(reverse(
            'reportes.admin_expense_delete',
            args=[self.report.id, expense.id],
        ))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(ReportExpense.objects.filter(pk=expense.pk).exists())


class ReportTechnicalMemoryEntryTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.tecnico = CustomUser.objects.create_user(
            email='tech_mem@test.com',
            username='tech_mem',
            password='password123',
            name='Tecnico Memoria',
            role='tecnicos',
        )

    def test_entry_redirects_to_create_when_no_reports(self):
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.get(reverse('reportes.memoria_tecnica.entry'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/reportes/memorias-tecnicas/', response['Location'])

    def test_entry_redirects_to_latest_report_memoria_tecnica(self):
        self.client.login(email=self.tecnico.email, password='password123')
        report1 = Report.objects.create(cliente='Cliente 1', created_by=self.tecnico)
        report2 = Report.objects.create(cliente='Cliente 2', created_by=self.tecnico)

        response = self.client.get(reverse('reportes.memoria_tecnica.entry'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('reportes.memoria_tecnica', args=[report2.id]))

    def test_entry_with_specific_report_id(self):
        self.client.login(email=self.tecnico.email, password='password123')
        report1 = Report.objects.create(cliente='Cliente 1', created_by=self.tecnico)
        report2 = Report.objects.create(cliente='Cliente 2', created_by=self.tecnico)

        response = self.client.get(f"{reverse('reportes.memoria_tecnica.entry')}?report_id={report1.id}")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('reportes.memoria_tecnica', args=[report1.id]))

    def test_memoria_tecnica_page_renders_successfully(self):
        from django.test import RequestFactory
        from reportes.views import memoria_tecnica
        rf = RequestFactory()
        report = Report.objects.create(cliente='Cliente Test', created_by=self.tecnico)
        request = rf.get(reverse('reportes.memoria_tecnica', args=[report.id]))
        request.user = self.tecnico
        response = memoria_tecnica(request, report.id)
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('VLANs / Segmentos IP', content)
        self.assertIn('data-table="vlan_table"', content)
        self.assertIn('tbVlan', content)

    def test_standalone_memory_can_be_created_without_report(self):
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.get(f'{reverse("reportes.memoria_tecnica.entry")}?standalone=1')
        self.assertEqual(response.status_code, 302)
        memory = ReportTechnicalMemory.objects.get(report__isnull=True, created_by=self.tecnico)
        self.assertIn(str(memory.id), response['Location'])

    def test_standalone_memory_renders_successfully(self):
        from django.test import RequestFactory
        from reportes.views import memoria_tecnica
        rf = RequestFactory()
        memory = ReportTechnicalMemory.objects.create(
            report=None,
            created_by=self.tecnico,
            project_name='Memoria Standalone Test',
            prepared_by=self.tecnico.name,
        )
        request = rf.get(reverse('reportes.memoria_tecnica.standalone', args=[memory.id]))
        request.user = self.tecnico
        response = memoria_tecnica(request, memory.id)
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('Memoria Standalone Test', content)
        self.assertIn('id="modulos"', content)
        self.assertIn('id="contentBlockList"', content)
        self.assertIn('data-save-annotation-url', content)
        self.assertIn('Volver a memorias técnicas', content)

    def test_standalone_memory_download_word(self):
        from django.test import RequestFactory
        from reportes.views import memoria_tecnica_download
        rf = RequestFactory()
        memory = ReportTechnicalMemory.objects.create(
            report=None,
            created_by=self.tecnico,
            project_name='Memoria Standalone Docx Test',
            prepared_by=self.tecnico.name,
            client_name='Cliente Standalone',
        )
        request = rf.get(f'/reportes/memorias-tecnicas/{memory.id}/descargar/')
        request.user = self.tecnico
        response = memoria_tecnica_download(request, memory.id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )

    def test_report_memory_download_word(self):
        from django.test import RequestFactory
        from reportes.views import memoria_tecnica_download
        rf = RequestFactory()
        report = Report.objects.create(cliente='Cliente Report Test', created_by=self.tecnico)
        request = rf.get(f'/reportes/{report.id}/memoria-tecnica/descargar/')
        request.user = self.tecnico
        response = memoria_tecnica_download(request, report.id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )

    def test_standalone_memory_delete(self):
        self.client.login(email=self.tecnico.email, password='password123')
        memory = ReportTechnicalMemory.objects.create(
            report=None,
            created_by=self.tecnico,
            project_name='Memoria Para Borrar',
        )
        response = self.client.post(reverse('reportes.memoria_tecnica.standalone.delete', args=[memory.id]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ReportTechnicalMemory.objects.filter(pk=memory.id).exists())


class ReporteFotograficoTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.tecnico = CustomUser.objects.create_user(
            email='tech_foto@test.com',
            username='tech_foto',
            password='password123',
            name='Tecnico Foto',
            role='tecnicos',
        )
        self.admin = CustomUser.objects.create_user(
            email='admin_foto@test.com',
            username='admin_foto',
            password='password123',
            name='Admin Foto',
            role='admin',
        )
        self.report = Report.objects.create(
            cliente='Cliente Fotográfico Test',
            direccion='Calle Central 123',
            tipo_servicio='Mantenimiento CCTV',
            created_by=self.tecnico,
        )

    def test_fotografico_index_and_create_page(self):
        from django.test import RequestFactory
        from reportes.views import fotografico_index, fotografico_create
        rf = RequestFactory()

        request_idx = rf.get(reverse('reportes.fotografico.index'))
        request_idx.user = self.tecnico
        res_idx = fotografico_index(request_idx)
        self.assertEqual(res_idx.status_code, 200)
        self.assertIn('Reportes Fotográficos', res_idx.content.decode('utf-8'))

        request_create = rf.get(f"{reverse('reportes.fotografico.create')}?report_id={self.report.id}")
        request_create.user = self.admin
        res_create = fotografico_create(request_create)
        self.assertEqual(res_create.status_code, 200)
        self.assertIn('Cliente Fotográfico Test', res_create.content.decode('utf-8'))

    def test_fotografico_store_and_edit(self):
        from dashboard.models import ReporteFotografico, ReporteFotograficoFoto
        self.client.login(email=self.admin.email, password='password123')
        post_data = {
            'cliente': 'Empresa Soluciones SA',
            'direccion': 'Av Industrial 400',
            'fecha': '2026-10-25',
            'servicio': 'Cableado y cámaras',
            'preparado_por': self.tecnico.name,
            'report_id': str(self.report.id),
            'section_count': '2',
            'section_title_0': 'Antes de la instalación',
            'section_columns_0': '2',
            'section_description_0': 'Estado inicial del site',
            'section_title_1': 'Después de la instalación',
            'section_columns_1': '3',
            'section_description_1': 'Entrega final',
        }
        res_store = self.client.post(reverse('reportes.fotografico.store'), post_data)
        self.assertEqual(res_store.status_code, 302)
        rf = ReporteFotografico.objects.filter(cliente='Empresa Soluciones SA').first()
        self.assertIsNotNone(rf)
        self.assertEqual(len(rf.sections), 2)
        self.assertEqual(rf.sections[0]['title'], 'Antes de la instalación')

        # Create a test photo in section 0
        photo = ReporteFotograficoFoto.objects.create(
            reporte=rf,
            path='reportes-fotograficos/test.jpg',
            caption='Foto original',
            section_index=0,
            orden=0,
        )

        # Edit post: update caption and section
        res_edit_post = self.client.post(reverse('reportes.fotografico.update', args=[rf.id]), {
            'cliente': 'Empresa Soluciones SA Modificada',
            'section_count': '2',
            'section_title_0': 'Antes de la instalación',
            'section_columns_0': '2',
            'section_title_1': 'Después de la instalación',
            'section_columns_1': '3',
            f'existing_caption_{photo.id}': 'Foto con pie actualizado',
            f'existing_section_{photo.id}': '1',
        })
        self.assertEqual(res_edit_post.status_code, 302)
        photo.refresh_from_db()
        self.assertEqual(photo.caption, 'Foto con pie actualizado')
        self.assertEqual(photo.section_index, 1)

    def test_fotografico_delete_photo(self):
        from dashboard.models import ReporteFotografico, ReporteFotograficoFoto
        self.client.login(email=self.tecnico.email, password='password123')
        rf = ReporteFotografico.objects.create(cliente='Cliente Delete Photo', created_by=self.tecnico)
        photo = ReporteFotograficoFoto.objects.create(
            reporte=rf,
            path='reportes-fotograficos/del.jpg',
            caption='Para borrar',
        )
        res = self.client.post(reverse('reportes.fotografico.delete_photo', args=[rf.id, photo.id]))
        self.assertEqual(res.status_code, 302)
        self.assertFalse(ReporteFotograficoFoto.objects.filter(pk=photo.id).exists())

    def test_fotografico_delete_report(self):
        from dashboard.models import ReporteFotografico
        self.client.login(email=self.tecnico.email, password='password123')
        rf = ReporteFotografico.objects.create(cliente='Reporte a eliminar', created_by=self.tecnico)
        res = self.client.post(reverse('reportes.fotografico.delete', args=[rf.id]))
        self.assertEqual(res.status_code, 302)
        self.assertFalse(ReporteFotografico.objects.filter(pk=rf.id).exists())

    def test_fotografico_export_word(self):
        from dashboard.models import ReporteFotografico
        self.client.login(email=self.tecnico.email, password='password123')
        rf = ReporteFotografico.objects.create(
            cliente='Cliente Word Test',
            created_by=self.tecnico,
            servicio='Prueba de exportación Word',
            sections=[{'title': 'Etapa 1', 'description': 'Detalle', 'columns': 2}],
        )
        res = self.client.get(reverse('reportes.fotografico.export', args=[rf.id]))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res['Content-Type'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )

    def test_live_monitoring_workflow(self):
        # 1. Técnico inicia el servicio que administración le asignó.
        self.report.status = Report.STATUS_ASIGNADO
        self.report.tecnicos = self.tecnico.name
        self.report.save(update_fields=['status', 'tecnicos', 'updated_at'])
        self.client.login(email=self.tecnico.email, password='password123')
        res_start = self.client.post(reverse('reportes.live_start'), {
            'report_id': str(self.report.id),
        })
        self.assertEqual(res_start.status_code, 200)
        data_start = res_start.json()
        self.assertTrue(data_start['success'])
        report_id = data_start['report_id']

        rep = Report.objects.get(pk=report_id)
        self.assertEqual(rep.status, Report.STATUS_EN_PROGRESO)
        self.assertTrue(rep.is_en_progreso)

        # 2. Técnico guarda campos en tiempo real (autosave)
        res_save = self.client.post(
            reverse('reportes.live_autosave', args=[report_id]),
            data='{"solucion": "Se reemplazó conector RJ45", "falla_comun": "Fallo de nodo de datos"}',
            content_type='application/json'
        )
        self.assertEqual(res_save.status_code, 200)
        rep.refresh_from_db()
        self.assertEqual(rep.solucion, 'Se reemplazó conector RJ45')
        self.assertIn('Fallo de nodo', rep.falla_comun)

        # 2b. Técnico transmite pings GPS de su ruta
        res_gps = self.client.post(
            reverse('reportes.live_gps_ping', args=[report_id]),
            data='{"lat": 19.54215, "lng": -96.92410, "accuracy": 7.5, "speed": 12.3}',
            content_type='application/json'
        )
        self.assertEqual(res_gps.status_code, 200)
        self.assertTrue(res_gps.json()['success'])
        self.assertEqual(res_gps.json()['total_pings'], 1)

        # 2c. Tecnico sube foto de evidencia en vivo (desde camara o galeria)
        dummy_img = SimpleUploadedFile("camara_evidencia.jpg", b"fake-jpeg-data", content_type="image/jpeg")
        res_photo = self.client.post(
            reverse('reportes.live_upload_photo', args=[report_id]),
            {'fotos': dummy_img, 'descripcion': 'Foto de evidencia en vivo'}
        )
        self.assertEqual(res_photo.status_code, 200)
        photo_json = res_photo.json()
        self.assertTrue(photo_json['success'])
        self.assertEqual(photo_json['photos_count'], 1)
        uploaded_photo_id = photo_json['photos'][0]['id']

        # 2d. Tecnico actualiza descripcion de la foto via autosave
        res_autosave_desc = self.client.post(
            reverse('reportes.live_autosave', args=[report_id]),
            data=f'{{"photo_descriptions": {{"{uploaded_photo_id}": "Evidencia corregida y verificada"}}}}',
            content_type='application/json'
        )
        self.assertEqual(res_autosave_desc.status_code, 200)

        # 3. Administrador consulta live feed
        admin = CustomUser.objects.create_user(
            email='admin_monitor@test.com',
            username='admin_monitor',
            password='password123',
            name='Admin Monitor',
            role='admin',
        )
        self.client.login(email=admin.email, password='password123')
        res_feed = self.client.get(reverse('reportes.live_feed', args=[report_id]))
        self.assertEqual(res_feed.status_code, 200)
        feed_data = res_feed.json()
        self.assertEqual(feed_data['id'], report_id)
        self.assertEqual(feed_data['status'], Report.STATUS_EN_PROGRESO)
        self.assertEqual(feed_data['solucion'], 'Se reemplazó conector RJ45')
        self.assertEqual(feed_data['photos_count'], 1)
        self.assertEqual(feed_data['photos'][0]['descripcion'], 'Evidencia corregida y verificada')
        self.assertGreaterEqual(len(feed_data['gps_pings']), 1)
        self.assertEqual(feed_data['gps_pings'][0]['lat'], 19.54215)

        # 4. Verificar vista de monitor y dashboard en vivo
        res_mon = self.client.get(reverse('reportes.live_monitor', args=[report_id]))
        self.assertEqual(res_mon.status_code, 200)

        res_dash = self.client.get(reverse('reportes.live_dashboard'))
        self.assertEqual(res_dash.status_code, 200)

                # 4b. Tecnico elimina foto en vivo
        self.client.login(email=self.tecnico.email, password='password123')
        res_del_photo = self.client.post(reverse('reportes.live_delete_photo', args=[report_id, uploaded_photo_id]))
        self.assertEqual(res_del_photo.status_code, 200)
        self.assertEqual(res_del_photo.json()['photos_count'], 0)

        # 5. Técnico finaliza servicio
        self.client.login(email=self.tecnico.email, password='password123')
        res_comp = self.client.post(reverse('reportes.live_complete', args=[report_id]))
        self.assertEqual(res_comp.status_code, 200)
        rep.refresh_from_db()
        self.assertEqual(rep.status, Report.STATUS_COMPLETADO)
        self.assertFalse(rep.is_en_progreso)


class ReportDeliveryDeadlineTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_deadline@test.com',
            username='admin_deadline',
            password='password123',
            name='Admin Deadline',
            role='admin',
        )
        self.tecnico = CustomUser.objects.create_user(
            email='tecnico_deadline@test.com',
            username='tecnico_deadline',
            password='password123',
            name='Tecnico Deadline',
            role='tecnicos',
        )
        self.report = Report.objects.create(
            cliente='Cliente SLA Test',
            tecnicos=self.tecnico.name,
            created_by=self.admin,
            status=Report.STATUS_ASIGNADO,
        )

    def test_deadline_model_properties(self):
        # 1. Sin fecha límite
        self.assertFalse(self.report.esta_vencido)
        self.assertFalse(self.report.esta_bloqueado_para_usuario(self.tecnico))

        # 2. Con fecha límite futura
        self.report.fecha_limite_entrega = timezone.now() + timezone.timedelta(hours=5)
        self.report.save()
        self.assertFalse(self.report.esta_vencido)
        self.assertFalse(self.report.esta_bloqueado_para_usuario(self.tecnico))
        self.assertEqual(self.report.tiempo_restante_info['estado'], 'en_tiempo')

        # 3. Con fecha límite pasada (vencida)
        self.report.fecha_limite_entrega = timezone.now() - timezone.timedelta(hours=2)
        self.report.save()
        self.assertTrue(self.report.esta_vencido)
        self.assertTrue(self.report.esta_bloqueado_para_usuario(self.tecnico))
        self.assertFalse(self.report.esta_bloqueado_para_usuario(self.admin))  # Admin nunca se bloquea
        self.assertEqual(self.report.tiempo_restante_info['estado'], 'vencido')

        # 4. Una vez completado, ya no se considera vencido ni bloqueado
        self.report.status = Report.STATUS_COMPLETADO
        self.report.fue_retrasado = True
        self.report.save()
        self.assertFalse(self.report.esta_vencido)
        self.assertFalse(self.report.esta_bloqueado_para_usuario(self.tecnico))
        self.assertEqual(self.report.tiempo_restante_info['estado'], 'completado_tardio')

    def test_technician_blocked_from_updating_overdue_report(self):
        self.report.fecha_limite_entrega = timezone.now() - timezone.timedelta(hours=3)
        self.report.status = Report.STATUS_ASIGNADO
        self.report.save()

        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(
            reverse('reportes.update', args=[self.report.id]),
            {'cliente': 'Nombre Modificado Ilegalmente', 'status': Report.STATUS_EN_PROGRESO},
        )
        self.assertEqual(response.status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.cliente, 'Cliente SLA Test')  # No cambió

    def test_technician_blocked_from_live_autosave_overdue_report(self):
        self.report.fecha_limite_entrega = timezone.now() - timezone.timedelta(hours=1)
        self.report.status = Report.STATUS_ASIGNADO
        self.report.save()

        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(
            reverse('reportes.live_autosave', args=[self.report.id]),
            json.dumps({'solucion': 'Intento de solución'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 403)
        data = response.json()
        self.assertFalse(data['success'])
        self.assertTrue(data.get('locked'))

    def test_admin_unlocks_report_with_extension(self):
        self.report.fecha_limite_entrega = timezone.now() - timezone.timedelta(hours=4)
        self.report.status = Report.STATUS_ASIGNADO
        self.report.save()

        # Admin realiza el desbloqueo otorgando 24 horas adicionales
        self.client.login(email=self.admin.email, password='password123')
        res_unlock = self.client.post(
            reverse('reportes.desbloquear', args=[self.report.id]),
            {'horas_adicionales': '24', 'motivo_desbloqueo': 'El cliente no abrió a tiempo la puerta.'},
        )
        self.assertEqual(res_unlock.status_code, 302)

        self.report.refresh_from_db()
        self.assertTrue(self.report.fue_retrasado)  # Marcado permanentemente con retraso
        self.assertFalse(self.report.bloqueado_por_retraso)
        self.assertEqual(self.report.desbloqueado_por, self.admin)
        self.assertIsNotNone(self.report.desbloqueado_at)
        self.assertEqual(self.report.motivo_desbloqueo, 'El cliente no abrió a tiempo la puerta.')
        self.assertGreater(self.report.fecha_limite_entrega, timezone.now())

        # Ahora el técnico ya NO está bloqueado y puede actualizar el reporte
        self.client.login(email=self.tecnico.email, password='password123')
        self.assertFalse(self.report.esta_bloqueado_para_usuario(self.tecnico))
        res_upd = self.client.post(
            reverse('reportes.update', args=[self.report.id]),
            {'cliente': 'Cliente SLA Test Actualizado', 'status': Report.STATUS_EN_PROGRESO},
        )
        self.assertEqual(res_upd.status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.cliente, 'Cliente SLA Test Actualizado')


class ReportPaymentMethodTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_pago@test.com',
            username='admin_pago',
            password='password123',
            name='Admin Pago',
            role='admin',
        )
        self.report = Report.objects.create(
            cliente='Cliente Pago Test',
            tecnicos='Tecnico Pago',
            created_by=self.admin,
            forma_pago='Credito',
        )

    def test_transferencia_option_renders_and_saves(self):
        self.client.login(email=self.admin.email, password='password123')

        create_res = self.client.get(reverse('reportes.create'))
        self.assertEqual(create_res.status_code, 200)
        self.assertContains(create_res, '<option value="Transferencia">Transferencia</option>')
        self.assertContains(create_res, 'window.CURRENT_USER_NAME = "Admin Pago";')

        update_res = self.client.post(
            reverse('reportes.update', args=[self.report.id]),
            {'cliente': self.report.cliente, 'forma_pago': 'Transferencia'},
        )
        self.assertEqual(update_res.status_code, 302)

        self.report.refresh_from_db()
        self.assertEqual(self.report.forma_pago, 'Transferencia')

        edit_res = self.client.get(reverse('reportes.edit', args=[self.report.id]))
        self.assertEqual(edit_res.status_code, 200)
        self.assertContains(edit_res, '<option value="Transferencia" selected>Transferencia</option>')

    def test_technician_cannot_see_or_change_payment_method(self):
        technician = CustomUser.objects.create_user(
            email='tecnico_pago@test.com',
            username='tecnico_pago',
            password='password123',
            name='Tecnico Pago',
            role='tecnicos',
        )
        self.client.login(email=technician.email, password='password123')

        edit_res = self.client.get(reverse('reportes.edit', args=[self.report.id]))
        self.assertEqual(edit_res.status_code, 200)
        self.assertNotContains(edit_res, 'name="forma_pago"')

        update_res = self.client.post(
            reverse('reportes.update', args=[self.report.id]),
            {'cliente': self.report.cliente, 'forma_pago': 'Cheque'},
        )
        self.assertEqual(update_res.status_code, 302)
        self.report.refresh_from_db()
        self.assertEqual(self.report.forma_pago, 'Credito')

        autosave_res = self.client.post(
            reverse('reportes.live_autosave', args=[self.report.id]),
            data=json.dumps({'forma_pago': 'Contado'}),
            content_type='application/json',
        )
        self.assertEqual(autosave_res.status_code, 200)
        self.report.refresh_from_db()
        self.assertEqual(self.report.forma_pago, 'Credito')


class MultiTechnicianPhotoTests(TestCase):
    def setUp(self):
        self._media_dir = tempfile.mkdtemp()
        self._media_override = override_settings(MEDIA_ROOT=self._media_dir)
        self._media_override.enable()
        self.addCleanup(self._media_override.disable)
        self.addCleanup(shutil.rmtree, self._media_dir, True)
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_multi_photo@test.com',
            username='admin_multi_photo',
            password='password123',
            name='Admin Fotos',
            role='admin',
        )
        self.tech_a = CustomUser.objects.create_user(
            email='tech_a_photo@test.com',
            username='tech_a_photo',
            password='password123',
            name='Tecnico Alfa',
            role='tecnicos',
        )
        self.tech_b = CustomUser.objects.create_user(
            email='tech_b_photo@test.com',
            username='tech_b_photo',
            password='password123',
            name='Tecnico Beta',
            role='tecnicos',
        )
        self.report = Report.objects.create(
            cliente='Cliente Multi Tecnico',
            tecnicos=f'{self.tech_a.name}, {self.tech_b.name}',
            status=Report.STATUS_EN_PROGRESO,
            created_by=self.admin,
        )

    def test_multi_tech_photos_show_author_and_restrict_delete(self):
        # Técnico A sube su foto
        self.client.login(email=self.tech_a.email, password='password123')
        img_a = SimpleUploadedFile('foto_alfa.jpg', b'alfa-bytes', content_type='image/jpeg')
        res_a = self.client.post(
            reverse('reportes.live_upload_photo', args=[self.report.id]),
            {'fotos': img_a, 'descripcion': 'Tablero principal'},
        )
        self.assertEqual(res_a.status_code, 200)
        data_a = res_a.json()
        self.assertEqual(data_a['photos'][0]['uploaded_by'], 'Tecnico Alfa')
        self.assertTrue(data_a['photos'][0]['can_delete'])
        photo_a_id = data_a['photos'][0]['id']

        # Técnico B sube su foto
        self.client.login(email=self.tech_b.email, password='password123')
        img_b = SimpleUploadedFile('foto_beta.jpg', b'beta-bytes', content_type='image/jpeg')
        res_b = self.client.post(
            reverse('reportes.live_upload_photo', args=[self.report.id]),
            {'fotos': img_b, 'descripcion': 'Rack secundario'},
        )
        self.assertEqual(res_b.status_code, 200)
        data_b = res_b.json()
        self.assertEqual(data_b['photos'][0]['uploaded_by'], 'Tecnico Beta')
        photo_b_id = data_b['photos'][0]['id']

        # En edit.html de Técnico B: ve ambos autores, pero solo tiene botón borrar en su propia foto
        edit_b = self.client.get(reverse('reportes.edit', args=[self.report.id]))
        self.assertEqual(edit_b.status_code, 200)
        self.assertContains(edit_b, 'Tecnico Alfa')
        self.assertContains(edit_b, 'Tecnico Beta')
        self.assertNotContains(edit_b, f'eliminarFotoEnVivo({photo_a_id})')
        self.assertContains(edit_b, f'eliminarFotoEnVivo({photo_b_id})')

        # Técnico B no puede eliminar la foto de Técnico A ni en vivo ni en update()
        del_forbidden = self.client.post(
            reverse('reportes.live_delete_photo', args=[self.report.id, photo_a_id])
        )
        self.assertEqual(del_forbidden.status_code, 403)
        self.assertTrue(ReportPhoto.objects.filter(pk=photo_a_id).exists())

        self.client.post(
            reverse('reportes.update', args=[self.report.id]),
            {'cliente': self.report.cliente, 'deleted_photos': [str(photo_a_id)]},
        )
        self.assertTrue(ReportPhoto.objects.filter(pk=photo_a_id).exists())

        # Admin consulta live_feed y monitor.html: ve ambos autores y puede borrar cualquier foto
        self.client.login(email=self.admin.email, password='password123')
        feed_res = self.client.get(reverse('reportes.live_feed', args=[self.report.id]))
        self.assertEqual(feed_res.status_code, 200)
        feed_photos = feed_res.json()['photos']
        self.assertEqual({p['uploaded_by'] for p in feed_photos}, {'Tecnico Alfa', 'Tecnico Beta'})
        self.assertTrue(all(p['can_delete'] for p in feed_photos))

        mon_res = self.client.get(reverse('reportes.live_monitor', args=[self.report.id]))
        self.assertEqual(mon_res.status_code, 200)
        self.assertContains(mon_res, 'Tecnico Alfa')
        self.assertContains(mon_res, 'Tecnico Beta')

        del_admin = self.client.post(
            reverse('reportes.live_delete_photo', args=[self.report.id, photo_a_id])
        )
        self.assertEqual(del_admin.status_code, 200)
        self.assertFalse(ReportPhoto.objects.filter(pk=photo_a_id).exists())


class ExternalExpensesImportTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_ext_exp@test.com',
            username='admin_ext_exp',
            password='password123',
            name='Admin Externo',
            role='admin',
        )
        self.tecnico = CustomUser.objects.create_user(
            email='tech_ext_exp@test.com',
            username='tech_ext_exp',
            password='password123',
            name='Tecnico Externo',
            role='tecnicos',
        )
        self.report = Report.objects.create(
            cliente='Cliente TAGs Test',
            created_by=self.admin,
        )

    def _preview_page(self, records, cursor=None, **params):
        self.client.force_login(self.admin)
        with override_settings(
            EXTERNAL_EXPENSES_API_BASE_URL='https://parque-api-interna',
            EXTERNAL_EXPENSES_API_PATH='/api/v1/comprobaciones-viaje/',
            EXTERNAL_EXPENSES_API_TOKEN='simulado',
        ), patch('reportes.external_expenses.ssl.create_default_context'), patch(
            'reportes.external_expenses.http.client.HTTPSConnection'
        ) as https:
            conn = https.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = json.dumps({
                'moneda': 'MXN', 'siguiente_despues_de': cursor, 'comprobaciones': records,
            }).encode()
            result = self.client.get(reverse('reportes.admin_expenses_external_preview',
                                             args=[self.report.id]), params)
            if params == {'despues_de': 5, 'limite': 5}:
                self.assertEqual(conn.request.call_args.args[1],
                                 '/api/v1/comprobaciones-viaje/?despues_de=5&limite=5')
            self.assertFalse(ReportExpense.objects.exists())
            return result

    def _trip(self):
        return {
            'id': 6, 'viaje_id': 154, 'placas': 'ABC-123', 'estado_viaje': 'FINALIZADO',
            'fecha_salida': '2026-12-24T12:00:00-06:00',
            'fondos_entregados': {'efectivo': '500.00', 'transferencia': '69.00'},
            'gasto_total': '268.99', 'saldo': '300.01', 'gasolina_del_formato_anterior': '0',
            'gastos': [
                {'id': 1, 'origen': origin, 'categoria': category, 'concepto': category,
                 'forma_pago': payment, 'fecha': '2026-12-24', 'monto': amount}
                for origin, category, payment, amount in [
                    ('recarga', 'GASOLINA', 'EFECTIVO', '199.99'),
                    ('gasto', 'CASETA', 'TAG', '50.00'),
                    ('caseta_anterior', 'CASETA', None, '10.00'),
                    ('viatico_anterior', 'ALIMENTOS', 'EFECTIVO', '9.00'),
                ]
            ],
        }

    def test_trip_preview_with_four_sources(self):
        response = self._preview_page([self._trip()], 6, despues_de=5, limite=5)
        self.assertIn('no-store', response['Cache-Control'])
        data = response.json()
        self.assertEqual(data['next_cursor'], '6')
        self.assertEqual(data['count'], 4)
        self.assertEqual(len({row['external_id'] for row in data['items']}), 4)
        self.assertEqual(data['items'][1]['payment'], 'TAG')
        trip = data['trips'][0]
        self.assertEqual((trip['funds'], trip['detail'], trip['difference']), ('569.00', '268.99', '0.00'))

    def test_trip_preview_legacy_fuel_is_not_an_extra_row(self):
        trip = self._trip()
        trip.update(gasto_total='288.99', gasolina_del_formato_anterior='20.00')
        data = self._preview_page([trip]).json()
        self.assertEqual(data['trips'][0]['difference'], '20.00')
        self.assertEqual(data['count'], 4)

    def test_trip_preview_empty_and_invalid_pages(self):
        self.assertEqual(self._preview_page([]).json()['trips'], [])
        self.assertEqual(self._preview_page([], limite=51).status_code, 400)
        self.assertEqual(self._preview_page([self._trip()], 6, despues_de=6).status_code, 400)
        trip = self._trip()
        trip['gastos'].append(trip['gastos'][0])
        self.assertEqual(self._preview_page([trip]).status_code, 400)
        for field, value in [('fecha', '2026-02-30'), ('monto', 'abc1')]:
            trip = self._trip()
            trip['gastos'][0][field] = value
            self.assertEqual(self._preview_page([trip]).status_code, 400)

    def test_trip_panel_requires_selection(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('reportes.admin_expenses', args=[self.report.id]))
        self.assertContains(response, 'Consultar viajes')
        self.assertContains(response, 'Importar al reporte')

    def _selected(self):
        rows = self._preview_page([self._trip()]).json()['items']
        return {'receipt': 6, 'selection': {r['external_id']: r['signature'] for r in rows[:2]}}

    def _submit(self, payload, trip, report=None):
        with override_settings(
            EXTERNAL_EXPENSES_API_BASE_URL='https://parque-api-interna',
            EXTERNAL_EXPENSES_API_PATH='/api/v1/comprobaciones-viaje/',
            EXTERNAL_EXPENSES_API_TOKEN='simulado',
        ), patch('reportes.external_expenses.ssl.create_default_context'), patch(
            'reportes.external_expenses.http.client.HTTPSConnection'
        ) as https:
            conn = https.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = json.dumps({
                'moneda': 'MXN', 'comprobaciones': [trip] if trip else [],
            }).encode()
            url = reverse('reportes.admin_expenses_external_import', args=[(report or self.report).id])
            result = self.client.post(url, payload, content_type='application/json')
            self.assertEqual(conn.request.call_args.args[1],
                             '/api/v1/comprobaciones-viaje/?despues_de=5&limite=1')
            return result

    def test_import_selected_rows_only_once(self):
        payload = self._selected()
        result = self._submit(payload, self._trip())
        self.assertEqual(result.json()['created_count'], 2)
        rows = ReportExpense.objects.filter(report=self.report, created_by=self.admin)
        self.assertEqual(set(rows.values_list('external_id', flat=True)), {'recarga:1', 'gasto:1'})
        self.assertEqual(str(sum(r.amount for r in rows)), '249.99')
        self.assertIn('Viaje #154', rows.first().notes)
        self.assertEqual(self._submit(payload, self._trip()).json()['skipped_count'], 2)
        self.assertEqual(ReportExpense.objects.count(), 2)

    def test_import_rejects_modified_or_missing_rows_atomically(self):
        payload = self._selected()
        trip = self._trip()
        trip['gastos'][1]['monto'] = '45.00'
        self.assertEqual(self._submit(payload, trip).status_code, 400)
        self.assertEqual(self._submit(payload, None).status_code, 400)
        other = Report.objects.create(cliente='Otro', created_by=self.admin)
        self.assertEqual(self._submit(payload, self._trip(), other).status_code, 400)
        payload['selection']['gasto:1'] = 'falsificada'
        self.assertEqual(self._submit(payload, self._trip()).status_code, 400)
        self.assertFalse(ReportExpense.objects.exists())

    def test_import_expired_selection(self):
        payload = self._selected()
        with patch('django.core.signing.time.time', return_value=4102444800):
            self.assertEqual(self._submit(payload, self._trip()).status_code, 400)
        self.assertFalse(ReportExpense.objects.exists())

    def test_non_admin_cannot_preview_or_import_external_expenses(self):
        self.client.login(email=self.tecnico.email, password='password123')
        prev_res = self.client.get(reverse('reportes.admin_expenses_external_preview', args=[self.report.id]))
        self.assertEqual(prev_res.status_code, 403)
        imp_res = self.client.post(
            reverse('reportes.admin_expenses_external_import', args=[self.report.id]),
            data=json.dumps({'items': []}),
            content_type='application/json',
        )
        self.assertEqual(imp_res.status_code, 403)

    def test_preview_and_import_external_tags_prevents_duplicates(self):
        self.client.login(email=self.admin.email, password='password123')

        mock_payload = {
            'results': [
                {
                    'id': 901,
                    'tipo': 'TAG / Caseta',
                    'caseta': 'Caseta Plan del Río',
                    'tag': 'IMDM-4421',
                    'monto': '186.50',
                    'fecha': '2026-12-08',
                    'conductor': {'nombre': 'Alejandro'},
                    'placas': 'XAL-123-A',
                },
                {
                    'id': 902,
                    'categoria': 'Gasolina',
                    'concepto': 'Carga combustible viaje Veracruz',
                    'total': 750,
                    'fecha': '2026-12-08T10:15:00-06:00',
                    'usuario': 'Alejandro',
                },
            ]
        }

        from .external_expenses import import_external_items

        preview = reverse('reportes.admin_expenses_external_preview', args=[self.report.id])
        endpoint = reverse('reportes.admin_expenses_external_import', args=[self.report.id])
        with override_settings(
            EXTERNAL_EXPENSES_API_BASE_URL='https://parque-api-interna',
            EXTERNAL_EXPENSES_API_PATH='/api/v1/comprobaciones-viaje/',
            EXTERNAL_EXPENSES_API_TOKEN='token-demo-123',
            EXTERNAL_EXPENSES_API_TIMEOUT=15,
        ), patch('reportes.external_expenses.ssl.create_default_context') as tls, patch(
            'reportes.external_expenses.http.client.HTTPSConnection'
        ) as https:
            conn = https.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = json.dumps(mock_payload).encode()
            result = self.client.get(preview, {'fecha_inicio': '2026-12-01'})
            self.assertEqual(result.status_code, 200)
            tls.assert_called_once_with(cafile='/etc/gds-tls/parque-api.crt')
            https.assert_called_once_with('parque-api-interna', 443, timeout=15, context=tls.return_value)
            conn.request.assert_called_once_with(
                'GET', '/api/v1/comprobaciones-viaje/',
                headers={'Authorization': 'Bearer token-demo-123', 'Accept': 'application/json'})
            data = result.json()
            self.assertTrue(data['success'])
            self.assertEqual(data['count'], 2)
            items = data['items']
            self.assertEqual(items[0]['category'], ReportExpense.CATEGORY_TOLLS)
            self.assertEqual(items[1]['category'], ReportExpense.CATEGORY_FUEL)
            self.assertFalse(items[0]['already_imported'])

            # El servidor rechaza montos enviados directamente por el navegador.
            blocked = self.client.post(endpoint, {'items': items}, content_type='application/json')
            self.assertEqual(blocked.status_code, 400)
            self.assertFalse(ReportExpense.objects.filter(report=self.report).exists())

            # Probar por separado la deduplicación interna en la BD temporal.
            for created, skipped in [(2, 0), (0, 2)]:
                summary = import_external_items(self.report, items, self.admin)
                self.assertEqual(summary['created_count'], created)
                self.assertEqual(summary['skipped_count'], skipped)
            self.assertEqual(ReportExpense.objects.filter(report=self.report).count(), 2)
            again = self.client.get(preview).json()['items'][0]
            self.assertTrue(again['already_imported'])
            self.assertEqual(again['imported_report_id'], self.report.id)

    def test_preview_rejects_connection_overrides(self):
        self.client.force_login(self.admin)
        preview = reverse('reportes.admin_expenses_external_preview', args=[self.report.id])
        with patch('reportes.external_expenses.fetch_external_expenses') as fetch:
            for fields in ({'token': 'test'}, {'base_url': 'https://example.org'}):
                self.assertEqual(self.client.get(preview, fields).status_code, 400)
                self.assertEqual(self.client.post(preview, fields, content_type='application/json').status_code, 400)
            fetch.assert_not_called()


class ReportCreateLocationTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_loc@test.com',
            username='admin_loc',
            password='password123',
            name='Admin Loc',
            role='admin',
        )
        Report.objects.create(
            cliente='Empresa Ubicada SA',
            direccion='Av. Xalapa 120',
            ciudad='Xalapa',
            cliente_telefono='2281112233',
            cliente_contacto='Laura Perez',
            lat=Decimal('19.5408600'),
            lng=Decimal('-96.9136540'),
            created_by=self.admin,
        )

    def test_create_page_renders_map_and_client_autocomplete(self):
        self.client.force_login(self.admin)
        res = self.client.get(reverse('reportes.create'))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode('utf-8')
        self.assertIn('id="reportLocationMap"', html)
        self.assertIn('id="clienteSuggestions"', html)
        self.assertIn('id="direccionSuggestions"', html)
        self.assertIn('CLIENT_SUGGESTIONS_URL', html)

    def test_web_client_suggestions_returns_matching_locations(self):
        self.client.force_login(self.admin)
        url = reverse('reportes.client_suggestions')
        res = self.client.get(url, {'field': 'cliente', 'q': 'Ubicada'})
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertTrue(payload['success'])
        self.assertEqual(len(payload['items']), 1)
        item = payload['items'][0]
        self.assertEqual(item['cliente'], 'Empresa Ubicada SA')
        self.assertEqual(item['direccion'], 'Av. Xalapa 120')
        self.assertEqual(item['ciudad'], 'Xalapa')
        self.assertTrue(item['lat'].startswith('19.54086'))
        self.assertTrue(item['lng'].startswith('-96.913654'))

        bad = self.client.get(url, {'field': 'cliente', 'q': 'a'})
        self.assertEqual(bad.status_code, 400)
