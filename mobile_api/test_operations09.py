"""Run against a TEST database only: python manage.py test mobile_api.test_operations09."""
import uuid
from datetime import timedelta
from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from dashboard.models import Report, ReporteVisita, SiteSurvey, Cotizacion, Notification, SiteSurveyCotizadorAssignment
from .models import MobileSession

@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False, ALLOWED_HOSTS=['testserver'])
class Operations09Tests(TestCase):
    def setUp(self):
        cache.clear(); self.users={}; self.tokens={}
        for role in ['admin','admin_ventas','proyectistas','cotizadores','soporte_tecnico','tecnicos','cliente']:
            self.users[role]=get_user_model().objects.create_user(email=f'{role}@test.invalid',username=role,name=f'Nombre {role}',role=role,password='test-password-123')
        self.tech2=get_user_model().objects.create_user(email='otro@test.invalid',username='otro',name='Otro tecnico',role='tecnicos',password='test-password-123')
        self.report=Report.objects.create(cliente='Cliente de prueba',status='asignado',tecnicos=self.users['tecnicos'].name,created_by=self.users['admin'])
        self.survey=SiteSurvey.objects.create(cliente_nombre='Cliente prueba',proyectista=self.users['proyectistas'].name,materiales_sugeridos='Cable',status='borrador')

    def headers(self,role):
        if role not in self.tokens:
            login=self.client.post(reverse('mobile_api:login'),{'username':role,'password':'test-password-123'},content_type='application/json',secure=True)
            self.assertEqual(login.status_code,200,login.content); self.tokens[role]=login.json()['access_token']
        return {'HTTP_AUTHORIZATION':'Bearer '+self.tokens[role]}

    def get(self,role,name,args): return self.client.get(reverse('mobile_api:'+name,args=args),secure=True,**self.headers(role))
    def menu(self,role,module,pk): return self.get(role,'operations09_menu',[module,pk])
    def execute(self,role,module,pk,key,fields=None,expected=None,event=None):
        if expected is None:
            m=self.menu(role,module,pk); self.assertEqual(m.status_code,200,m.content); expected=m.json()['version']
        return self.client.post(reverse('mobile_api:operations09_execute',args=[module,pk]),{'action':key,'fields':fields or {},'version':expected,'event_id':event or str(uuid.uuid4())},content_type='application/json',secure=True,**self.headers(role))
    def visit_fields(self): return {'tecnico':f"{self.users['tecnicos'].pk},{self.tech2.pk}",'fecha':str(timezone.localdate()),'inicio':'09:00','fin':'12:00','colaboradores':''}
    def create_fields(self): return dict(self.visit_fields(),cliente='Nuevo cliente',direccion='Dirección',ciudad='Xalapa',tipo='Programado',descripcion='Instalación',plazo='')

    def test_client_history_sales(self):
        from dashboard.models import Cliente
        url = reverse('mobile_api:client_suggestions')

        def search(field, value, role='admin_ventas'):
            return self.client.post(url, {'field': field, 'query': value}, content_type='application/json',
                                    secure=True, **self.headers(role))

        self.assertEqual(search('cliente', 'Sucursal', 'soporte_tecnico').status_code, 403)
        self.assertEqual(search('cliente', 'S').status_code, 400)
        self.survey.cliente_nombre = 'Sucursal Central'
        self.survey.cliente_direccion = 'Calle Norte'
        self.survey.ciudad = 'Puebla'
        self.survey.save()
        fields = dict(cliente='Sucursal Central', direccion='Calle Sur', ciudad='Puebla',
                      cliente_contacto='Ana', cliente_telefono='555', lat='19.1', lng='-97.2')
        for _ in range(2):
            result = self.execute('admin_ventas', 'reportes', self.report.pk, 'datos_cliente', fields)
            self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(Cliente.objects.filter(nombre='Sucursal Central').count(), 1)
        for role, address in [('tecnicos', 'Calle Sur'), ('proyectistas', 'Calle Norte')]:
            visible = search('cliente', 'sucur', role).json()['items']
            self.assertEqual([item['direccion'] for item in visible], [address])
        items = search('cliente', 'sucur').json()['items']
        self.assertCountEqual([item['direccion'] for item in items], ['Calle Norte', 'Calle Sur'])
        row, = search('direccion', 'calle sur').json()['items']
        self.assertEqual(row['cliente_contacto'], 'Ana')
        self.assertEqual(row['cliente_telefono'], '555')
        self.assertEqual(float(row['lat']), 19.1)
        self.assertEqual(float(row['lng']), -97.2)
        self.assertEqual(search('direccion', 'Norte').json()['items'][0]['ciudad'], 'Puebla')
        for n in range(7):
            Cliente.objects.create(nombre=f'Sucursal {n}')
        self.assertEqual(len(search('cliente', 'Sucursal').json()['items']), 5)

    def test_create_admin_only_and_idempotent(self):
        event=str(uuid.uuid4()); fields=self.create_fields()
        a=self.execute('admin','reportes',0,'crear',fields,event=event); self.assertEqual(a.status_code,201,a.content)
        b=self.execute('admin','reportes',0,'crear',fields,event=event); self.assertEqual(a.json(),b.json())
        r=Report.objects.get(pk=a.json()['id']); self.assertEqual(r.status,'asignado'); self.assertEqual(r.visitas.count(),1)
        self.assertIn(self.tech2.name,r.tecnicos); self.assertEqual(r.tecnicos,r.visitas.get().personal)
        for role in ('tecnicos','proyectistas'):
            self.assertEqual(self.execute(role,'reportes',0,'crear',fields).status_code,201)
        for role in ('admin_ventas','soporte_tecnico','cotizadores','cliente'):
            self.assertEqual(self.execute(role,'reportes',0,'crear',fields).status_code,404)
    def test_add_visit_and_replay(self):
        event=str(uuid.uuid4()); fields=self.visit_fields()
        a=self.execute('admin','reportes',self.report.pk,'visita',fields,event=event); self.assertEqual(a.status_code,200,a.content)
        b=self.execute('admin','reportes',self.report.pk,'visita',fields,event=event); self.assertEqual(a.json(),b.json()); self.assertEqual(self.report.visitas.count(),1)
    def test_admin_rejects_invalid_visit(self):
        f=self.visit_fields(); f['fin']='08:00'
        self.assertEqual(self.execute('admin','reportes',self.report.pk,'visita',f).status_code,400); self.assertEqual(self.report.visitas.count(),0)
    def test_active_visit_not_changed(self):
        self.report.status='en_progreso';self.report.save(); ReporteVisita.objects.create(reporte=self.report,hora_salida_oficina='08:00')
        self.assertEqual(self.execute('admin','reportes',self.report.pk,'visita',self.visit_fields()).status_code,403)
    def test_deadline_and_version(self):
        old=self.menu('admin','reportes',self.report.pk).json()['version']; self.report.fecha_limite_entrega=timezone.now()-timedelta(hours=1);self.report.bloqueado_por_retraso=True;self.report.save()
        self.assertEqual(self.execute('admin','reportes',self.report.pk,'plazo',{'horas':'24','motivo':'Prueba'},expected=old).status_code,409)
        self.assertEqual(self.execute('admin','reportes',self.report.pk,'plazo',{'horas':'24','motivo':'Prueba'}).status_code,200)
        self.report.refresh_from_db(); self.assertFalse(self.report.bloqueado_por_retraso);self.assertTrue(self.report.fue_retrasado);self.assertGreater(self.report.fecha_limite_entrega,timezone.now())
    def test_project_edit_review_and_support(self):
        p=self.survey.pk
        a=self.execute('proyectistas','levantamientos',p,'editar_survey',{'descripcion':'Instalación','materiales':'Cable UTP','servicios':'Red'}); self.assertEqual(a.status_code,200,a.content)
        self.assertEqual(self.execute('proyectistas','levantamientos',p,'revision_soporte').status_code,200)
        self.assertEqual(self.execute('soporte_tecnico','levantamientos',p,'soporte_validar',{'nota':'Correcto'}).status_code,200)
        self.assertEqual(self.execute('proyectistas','levantamientos',p,'revision').status_code,200)
        self.assertEqual(self.execute('admin','levantamientos',p,'survey_validar').status_code,200)
        self.assertEqual(self.execute('proyectistas','levantamientos',p,'apto').status_code,200)
        self.survey.refresh_from_db();self.assertEqual(self.survey.status,'apto');self.assertEqual(self.survey.soporte_materiales_status,'validado')
    def test_project_scope(self):
        foreign=SiteSurvey.objects.create(proyectista='Otro nombre',status='borrador')
        self.assertEqual(self.menu('proyectistas','levantamientos',foreign.pk).status_code,404)
    def test_sales_assign_no_final_approval(self):
        self.survey.status='apto';self.survey.save(); p=self.survey.pk
        a=self.execute('admin_ventas','levantamientos',p,'asignar_cotizador',{'cotizador':str(self.users['cotizadores'].pk)});self.assertEqual(a.status_code,200,a.content)
        self.survey.refresh_from_db();self.assertEqual(self.survey.cotizador_asignado,self.users['cotizadores']);self.assertEqual(SiteSurveyCotizadorAssignment.objects.filter(site_survey=self.survey).count(),1)
        q=Cotizacion.objects.create(site_survey=self.survey,user=self.users['cotizadores'],archivo_path='test.pdf',archivo_nombre='test.pdf',status='validada_proyectista')
        self.assertEqual(self.execute('admin_ventas','cotizaciones',q.pk,'quote_final').status_code,403)
    def test_quote_review_workflow(self):
        q=Cotizacion.objects.create(site_survey=self.survey,user=self.users['cotizadores'],archivo_path='test.pdf',archivo_nombre='test.pdf')
        self.assertEqual(self.execute('admin','cotizaciones',q.pk,'quote_final').status_code,403)
        self.assertEqual(self.execute('proyectistas','cotizaciones',q.pk,'quote_aceptar').status_code,200)
        self.assertEqual(self.execute('admin','cotizaciones',q.pk,'quote_final').status_code,200)
        q.refresh_from_db();self.assertTrue(q.is_authorized);self.assertEqual(q.status,'validada_admin')
    def test_notification_recipient_only(self):
        n=Notification.objects.create(recipient=self.users['tecnicos'],title='Aviso')
        self.assertEqual(self.menu('admin','notificaciones',n.pk).status_code,404)
        self.assertEqual(self.execute('tecnicos','notificaciones',n.pk,'leer').status_code,200)
        self.assertFalse(Notification.objects.filter(pk=n.pk).exists())
    def test_deactivate_revokes_token(self):
        self.headers('tecnicos'); u=self.users['tecnicos']; self.assertEqual(self.execute('admin','usuarios',u.pk,'desactivar').status_code,200)
        u.refresh_from_db();self.assertFalse(u.is_active);self.assertFalse(MobileSession.objects.filter(user=u,revoked_at__isnull=True).exists())
        self.assertEqual(self.execute('admin','usuarios',self.users['admin'].pk,'desactivar').status_code,403)
    def test_monitor_role_scope(self):
        self.assertEqual(self.get('admin','operations09_monitor',[self.report.pk]).status_code,200)
        self.assertEqual(self.get('tecnicos','operations09_monitor',[self.report.pk]).status_code,403)
        sales = self.get('admin_ventas','operations09_monitor',[self.report.pk])
        self.assertEqual(sales.status_code, 200)
        self.assertIn('visits', sales.json())
        self.assertIn('points', sales.json())
        self.assertEqual(self.get('admin_ventas','operations09_monitor',[self.report.pk + 1000]).status_code,404)
    def test_quote_pdf_assignment_and_replay(self):
        self.survey.status='apto';self.survey.save(); p=self.survey.pk; event=str(uuid.uuid4())
        def upload(): return self.client.post(reverse('mobile_api:quote_upload09',args=[p]),{'event_id':event,'comentarios':'prueba','archivo':SimpleUploadedFile('prueba.pdf',b'%PDF-1.4\n%%EOF',content_type='application/pdf')},secure=True,**self.headers('cotizadores'))
        with TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            self.assertEqual(upload().status_code,403)
            self.survey.cotizador_asignado=self.users['cotizadores'];self.survey.save()
            a=upload();self.assertEqual(a.status_code,201,a.content);b=upload();self.assertEqual(b.status_code,200);self.assertEqual(a.json(),b.json())
            q=a.json()['id']; response=self.get('cotizadores','quote_download09',[q]);self.assertEqual(response.status_code,200);response.close()
            # A technician outside the survey scope cannot discover the document.
            denied = self.get('tecnicos','quote_download09',[q])
            self.assertEqual(denied.status_code,404)
            self.assertEqual(denied.json()['error'],'not_found')
            self.assertEqual(self.get('cliente','quote_download09',[q]).status_code,403)
            self.survey.tecnico_nombre = self.users['tecnicos'].name
            self.survey.save()
            from unittest.mock import patch
            def render_technical(source, target):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'%PDF-technical')
            with patch('cotizaciones.pdf_vista_tecnica.build_technical_pdf', side_effect=render_technical):
                technical = self.get('tecnicos','quote_download09',[q])
                self.assertEqual(technical.status_code,200)
                self.assertIn('sin_precios.pdf', technical['Content-Disposition'])
                self.assertEqual(b''.join(technical.streaming_content), b'%PDF-technical')
                technical.close()
    def test_visit_document_scope(self):
        self.report.status='en_progreso';self.report.save()
        v=ReporteVisita.objects.create(reporte=self.report,personal=self.users['tecnicos'].name,fecha_salida_oficina=timezone.localdate(),hora_salida_oficina='08:00',estado_documentacion='en_progreso')
        self.assertEqual(self.get('tecnicos','visit_document09',[self.report.pk,v.pk]).status_code,200)
        self.assertEqual(self.get('admin','visit_document09',[self.report.pk,v.pk]).status_code,200)
        self.assertEqual(self.get('cliente','visit_document09',[self.report.pk,v.pk]).status_code,404)
        self.assertEqual(self.get('tecnicos','visit_image09',[self.report.pk,v.pk,0]).status_code,404)
