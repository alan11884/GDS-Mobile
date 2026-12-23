from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from dashboard.models import Report, ReporteVisita
from .models import MobileSession


@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False, ALLOWED_HOSTS=['testserver'])
class MobileApiTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.user = User.objects.create_user(email='tech@example.test', username='tech', name='Ana', password='test-password-123', role='tecnicos')
        self.other = User.objects.create_user(email='other@example.test', username='other', name='Anabel', password='test-password-123', role='tecnicos')

    def post(self, name, data, **kwargs):
        return self.client.post(reverse('mobile_api:' + name), data, content_type='application/json', secure=True, **kwargs)

    def get(self, name, token=None, args=None):
        headers = {'HTTP_AUTHORIZATION': 'Bearer ' + token} if token else {}
        return self.client.get(reverse('mobile_api:' + name, args=args), secure=True, **headers)

    def login(self):
        response = self.post('login', {'username': 'tech', 'password': 'test-password-123'})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_health_and_https(self):
        self.assertEqual(self.get('health').status_code, 200)
        self.assertEqual(self.client.get(reverse('mobile_api:health')).status_code, 403)

    def test_login_invalid_and_token_storage(self):
        self.assertEqual(self.post('login', {'username': 'tech', 'password': 'wrong'}).status_code, 401)
        self.assertEqual(self.post('login', []).status_code, 400)
        tokens = self.login()
        session = MobileSession.objects.get(user=self.user)
        self.assertNotEqual(session.access_hash, tokens['access_token'])
        self.assertNotEqual(session.refresh_hash, tokens['refresh_token'])
        self.assertEqual(self.get('profile', tokens['access_token']).json()['user']['id'], self.user.pk)

    def test_refresh_rotates_and_logout_revokes(self):
        tokens = self.login()
        renewed = self.post('refresh', {'refresh_token': tokens['refresh_token']})
        self.assertEqual(renewed.status_code, 200)
        access = renewed.json()['access_token']
        self.assertEqual(self.get('profile', tokens['access_token']).status_code, 401)
        self.assertEqual(self.post('refresh', {'refresh_token': tokens['refresh_token']}).status_code, 401)
        self.assertEqual(self.post('logout', {}, HTTP_AUTHORIZATION='Bearer ' + access).status_code, 200)
        self.assertEqual(self.get('profile', access).status_code, 401)
        self.assertEqual(self.post('refresh', {'refresh_token': renewed.json()['refresh_token']}).status_code, 401)

    def test_expiry_and_password_change(self):
        tokens = self.login()
        MobileSession.objects.update(access_expires_at=timezone.now())
        self.assertEqual(self.get('profile', tokens['access_token']).status_code, 401)
        self.user.set_password('new-test-password-123')
        self.user.save()
        self.assertEqual(self.post('refresh', {'refresh_token': tokens['refresh_token']}).status_code, 401)

    def test_inactive_user_and_cookie_only(self):
        tokens = self.login()
        self.client.force_login(self.user)
        self.assertEqual(self.get('profile').status_code, 401)
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.get('profile', tokens['access_token']).status_code, 401)
        self.assertEqual(self.post('refresh', {'refresh_token': tokens['refresh_token']}).status_code, 401)

    def test_reports_isolation(self):
        mine = Report.objects.create(created_by=self.user, cliente='Mine')
        other = Report.objects.create(created_by=self.other, cliente='Other', tecnicos='Anabel')
        token = self.login()['access_token']
        self.assertEqual([row['id'] for row in self.get('reports', token).json()['results']], [mine.pk])
        self.assertEqual(self.get('report_detail', token, [other.pk]).status_code, 404)
        self.assertEqual(self.get('report_detail', token, [mine.pk]).status_code, 200)
        self.assertEqual(self.get('reports').status_code, 401)

    def test_assigned_reports_and_visits(self):
        assigned = Report.objects.create(created_by=self.other, tecnicos='Anabel, Ana')
        json_assigned = Report.objects.create(created_by=self.other, tecnicos='["Ana"]')
        visit = Report.objects.create(created_by=self.other)
        ReporteVisita.objects.create(reporte=visit, personal='Ana')
        unrelated = Report.objects.create(created_by=self.other, tecnicos='Anabel')
        token = self.login()['access_token']
        ids = {row['id'] for row in self.get('reports', token).json()['results']}
        self.assertEqual(ids, {assigned.pk, json_assigned.pk, visit.pk})
        self.assertEqual(self.get('report_detail', token, [assigned.pk]).status_code, 200)
        self.assertEqual(self.get('report_detail', token, [unrelated.pk]).status_code, 404)

    def test_ambiguous_name_not_granted(self):
        self.other.name = self.user.name
        self.other.save(update_fields=['name'])
        report = Report.objects.create(created_by=self.other, tecnicos='Ana')
        token = self.login()['access_token']
        self.assertEqual(self.get('report_detail', token, [report.pk]).status_code, 404)

    def test_mobile_modules_isolation(self):
        from dashboard.models import SiteSurvey, Notification
        assigned=SiteSurvey.objects.create(tecnico_nombre='Ana')
        SiteSurvey.objects.create(tecnico_nombre='Anabel')
        mine=Notification.objects.create(recipient=self.user,title='Mía')
        Notification.objects.create(recipient=self.other,title='Ajena')
        token=self.login()['access_token']
        self.assertNotIn('usuarios',self.get('modules',token).json()['modules'])
        self.assertEqual(self.get('module_rows',token,['usuarios']).status_code,404)
        self.assertEqual([r['id'] for r in self.get('module_rows',token,['levantamientos']).json()['results']],[assigned.pk])
        self.assertEqual([r['id'] for r in self.get('module_rows',token,['notificaciones']).json()['results']],[mine.pk])

    def test_note_idempotence_and_version_conflict(self):
        import uuid
        from dashboard.models import ReportOfflineEvent
        report=Report.objects.create(created_by=self.other,tecnicos='Ana',status=Report.STATUS_ASIGNADO)
        token=self.login()['access_token']
        report.refresh_from_db()
        url=reverse('mobile_api:save_note',args=[report.pk])
        payload={'event_id':str(uuid.uuid4()),'notas':'Captura offline','base_version':report.updated_at.isoformat()}
        def send(data):
            return self.client.post(url,data,content_type='application/json',secure=True,HTTP_AUTHORIZATION='Bearer '+token)
        first=send(payload)
        self.assertEqual(first.status_code,200)
        self.assertEqual(send(payload).json(),first.json())
        self.assertEqual(ReportOfflineEvent.objects.filter(report=report).count(),1)
        self.assertEqual(send(dict(payload,event_id=str(uuid.uuid4()),notas='No sobrescribir')).status_code,409)
        report.refresh_from_db()
        self.assertEqual(report.notas,'Captura offline')

    def test_service_form_start_save_and_duplicate(self):
        import uuid
        from dashboard.models import ReportOfflineEvent
        r=Report.objects.create(created_by=self.other,tecnicos='Ana',status=Report.STATUS_ASIGNADO)
        ReporteVisita.objects.create(reporte=r,personal='Ana')
        unrelated=Report.objects.create(created_by=self.other,tecnicos='Anabel',status=Report.STATUS_ASIGNADO)
        token=self.login()['access_token']
        headers={'HTTP_AUTHORIZATION':'Bearer '+token}
        def send(name,pk,data):
            return self.client.post(reverse('mobile_api:'+name,args=[pk]),data,content_type='application/json',secure=True,**headers)
        self.assertEqual(send('service_start',unrelated.pk,{}).status_code,404)
        response=send('service_start',r.pk,{})
        self.assertEqual(response.status_code,200)
        form=response.json()
        self.assertTrue(form['editable'])
        self.assertEqual(send('service_start',r.pk,{}).json()['visit_id'],form['visit_id'])
        fields=dict(form['fields'],inst_descripcion='Prueba de campo',tipo_servicio='Programado')
        payload={'event_id':str(uuid.uuid4()),'base_version':form['base_version'],'visit_id':form['visit_id'],'fields':fields,'materials':[{'nombre':'Cable','cantidad':3}],'fecha_real':str(timezone.localdate()),'hora_inicio_real':'09:00','hora_fin_real':'10:00'}
        first=send('service_save',r.pk,payload)
        self.assertEqual(first.status_code,200)
        self.assertEqual(send('service_save',r.pk,payload).json(),first.json())
        self.assertEqual(send('service_save',r.pk,dict(payload,event_id=str(uuid.uuid4()))).status_code,409)
        self.assertEqual(ReportOfflineEvent.objects.filter(report=r,event_type='mobile_form').count(),1)
        r.refresh_from_db(); self.assertEqual(r.inst_descripcion,'Prueba de campo'); self.assertEqual(r.materials.count(),1)

    def test_tracking_heartbeat_and_idempotent_gps(self):
        import uuid
        from dashboard.models import ReportGPSPing
        r=Report.objects.create(created_by=self.other,tecnicos='Ana',status=Report.STATUS_EN_PROGRESO)
        v=ReporteVisita.objects.create(reporte=r,personal='Ana',fecha_salida_oficina=timezone.localdate(),hora_salida_oficina=timezone.localtime().time())
        token=self.login()['access_token']
        def send(data):
            return self.client.post(reverse('mobile_api:tracking',args=[r.pk]),data,content_type='application/json',secure=True,HTTP_AUTHORIZATION='Bearer '+token)
        version=r.updated_at
        self.assertEqual(send({'visit_id':v.pk,'points':[]}).status_code,200)
        p={'event_id':str(uuid.uuid4()),'captured_at':timezone.now().isoformat(),'lat':19.5,'lng':-96.9,'accuracy':10}
        self.assertEqual(send({'visit_id':v.pk,'points':[p]}).status_code,200)
        self.assertEqual(send({'visit_id':v.pk,'points':[p]}).status_code,200)
        self.assertEqual(ReportGPSPing.objects.filter(report=r).count(),1)
        r.refresh_from_db(); self.assertEqual(r.updated_at,version); self.assertIsNotNone(r.ultima_actividad)
        self.assertEqual(send({'visit_id':v.pk+999,'points':[]}).status_code,409)

    def test_evidence_signature_retry_and_scope(self):
        import uuid, io, base64
        from PIL import Image
        r=Report.objects.create(created_by=self.other,tecnicos='Ana',status=Report.STATUS_EN_PROGRESO)
        v=ReporteVisita.objects.create(reporte=r,personal='Ana',fecha_salida_oficina=timezone.localdate(),hora_salida_oficina=timezone.localtime().time())
        token=self.login()['access_token']
        image=io.BytesIO(); Image.new('RGB',(32,16),'white').save(image,format='PNG')
        payload={'event_id':str(uuid.uuid4()),'visit_id':v.pk,'kind':'signature','description':'','image':base64.b64encode(image.getvalue()).decode()}
        def send(data, pk=r.pk):
            return self.client.post(reverse('mobile_api:evidence_upload',args=[pk]),data,content_type='application/json',secure=True,HTTP_AUTHORIZATION='Bearer '+token)
        self.assertEqual(send(dict(payload,visit_id=v.pk+999)).status_code,409)
        self.assertEqual(send(dict(payload,image='invalid')).status_code,400)
        first=send(payload); self.assertEqual(first.status_code,200)
        self.assertEqual(send(payload).json(),first.json())
        self.assertEqual(send(dict(payload,event_id=str(uuid.uuid4()))).status_code,409)
        r.refresh_from_db(); self.assertTrue(r.firma_cliente.startswith('data:image/png;base64,'))
        unrelated=Report.objects.create(created_by=self.other,tecnicos='Anabel',status=Report.STATUS_EN_PROGRESO)
        self.assertEqual(send(payload,unrelated.pk).status_code,404)

    def test_mobile_close_preserves_summary_and_is_idempotent(self):
        import uuid
        from datetime import timedelta
        from dashboard.models import ReportOfflineEvent
        now = timezone.localtime()
        earlier = now - timedelta(minutes=20)
        # Keep actual date and times on the same day even around midnight.
        if earlier.date() != now.date():
            earlier = now.replace(hour=0,minute=0,second=0,microsecond=0)
        t = earlier.time().replace(tzinfo=None)
        r = Report.objects.create(created_by=self.other,tecnicos='Ana',cliente='Prueba',status=Report.STATUS_EN_PROGRESO,inst_descripcion='Actividad',validado_por='Cliente',firma_cliente='data:image/png;base64,test')
        v = ReporteVisita.objects.create(reporte=r,personal='Ana',fecha_real=earlier.date(),hora_inicio_real=t,hora_fin_real=t,fecha_salida_oficina=earlier.date(),hora_salida_oficina=t,estado_documentacion=ReporteVisita.ESTADO_EN_PROGRESO)
        future = ReporteVisita.objects.create(reporte=r,personal='Ana',fecha=now.date()+timedelta(days=1),hora_inicio=t,hora_fin=t)
        token=self.login()['access_token']
        payload={'event_id':str(uuid.uuid4()),'visit_id':v.pk,'base_version':r.updated_at.isoformat(),'captured_at':now.isoformat()}
        url=reverse('mobile_api:service_close',args=[r.pk])
        headers={'HTTP_AUTHORIZATION':'Bearer '+token}
        wrong=self.client.post(url,{**payload,'visit_id':future.pk},content_type='application/json',secure=True,**headers)
        self.assertEqual(wrong.status_code,409)
        response=self.client.post(url,payload,content_type='application/json',secure=True,**headers)
        self.assertEqual(response.status_code,200,response.content)
        self.assertTrue(response.json()['has_pending_visits'])
        v.refresh_from_db();r.refresh_from_db()
        self.assertEqual(v.resumen_diario['descripcion'],'Actividad')
        self.assertEqual(v.resumen_diario['firma_cliente'],'data:image/png;base64,test')
        self.assertEqual(r.status,Report.STATUS_ASIGNADO)
        retry=self.client.post(url,payload,content_type='application/json',secure=True,**headers)
        self.assertEqual(retry.status_code,200)
        self.assertEqual(ReportOfflineEvent.objects.filter(event_id=payload['event_id']).count(),1)

    def test_mobile_close_without_documentation_and_finishes_last_visit(self):
        import uuid
        now=timezone.localtime()
        t=now.time().replace(tzinfo=None,microsecond=0)
        r=Report.objects.create(created_by=self.other,tecnicos='Ana',status=Report.STATUS_EN_PROGRESO)
        v=ReporteVisita.objects.create(reporte=r,personal='Ana',fecha_real=now.date(),hora_inicio_real=t,hora_fin_real=t,fecha_salida_oficina=now.date(),hora_salida_oficina=t,estado_documentacion=ReporteVisita.ESTADO_EN_PROGRESO)
        token=self.login()['access_token']
        def send(version):
            return self.client.post(reverse('mobile_api:service_close',args=[r.pk]),{'event_id':str(uuid.uuid4()),'visit_id':v.pk,'base_version':version,'captured_at':now.isoformat()},content_type='application/json',secure=True,HTTP_AUTHORIZATION='Bearer '+token)
        self.assertEqual(send('stale').status_code,409)
        response=send(r.updated_at.isoformat())
        self.assertEqual(response.status_code,200,response.content)
        r.refresh_from_db();v.refresh_from_db()
        self.assertEqual(r.status,Report.STATUS_COMPLETADO)
        self.assertEqual(v.estado_documentacion,ReporteVisita.ESTADO_FINALIZADA)
        self.assertFalse(response.json()['has_pending_visits'])

        form=self.get('service_form',token,[r.pk]).json()
        self.assertTrue(form['editable'])
        self.assertEqual(form['visit_id'],v.pk)
        payload={'event_id':str(uuid.uuid4()),'visit_id':v.pk,'base_version':form['base_version'],'fields':{**form['fields'],'inst_descripcion':'Documentado en oficina'},'materials':[], 'fecha_real':form['fecha_real'],'hora_inicio_real':form['hora_inicio_real'],'hora_fin_real':form['hora_fin_real']}
        response=self.client.post(reverse('mobile_api:service_save',args=[r.pk]),payload,content_type='application/json',secure=True,HTTP_AUTHORIZATION='Bearer '+token)
        self.assertEqual(response.status_code,200,response.content)
        v.refresh_from_db();r.refresh_from_db()
        self.assertEqual(v.resumen_diario['descripcion'],'Documentado en oficina')
        self.assertEqual(r.inst_descripcion,'Documentado en oficina')
        self.assertEqual(r.status,Report.STATUS_COMPLETADO)

    def test_closed_visit_late_evidence_does_not_leak_into_next_visit(self):
        import uuid, io, base64, tempfile
        from datetime import timedelta
        from PIL import Image
        from dashboard.models import ReportPhoto
        from reportes.views import _build_visit_summary
        now=timezone.localtime(); earlier=now-timedelta(minutes=10)
        t=earlier.time().replace(tzinfo=None,microsecond=0)
        r=Report.objects.create(created_by=self.other,tecnicos='Ana',status=Report.STATUS_ASIGNADO,inst_descripcion='Datos del reporte actual')
        v=ReporteVisita.objects.create(reporte=r,personal='Ana',fecha_real=earlier.date(),hora_inicio_real=t,hora_fin_real=t,fecha_salida_oficina=earlier.date(),hora_salida_oficina=t,fecha_regreso_oficina=earlier.date(),hora_regreso_oficina=t,estado_documentacion=ReporteVisita.ESTADO_FINALIZADA,finalizada_at=earlier,resumen_diario={'descripcion':'Primera visita','fotos':[],'materiales':[]})
        next_visit=ReporteVisita.objects.create(reporte=r,personal='Ana',fecha=now.date())
        token=self.login()['access_token']; headers={'HTTP_AUTHORIZATION':'Bearer '+token}
        url=reverse('mobile_api:service_form',args=[r.pk]); save_url=reverse('mobile_api:service_save',args=[r.pk]); evidence_url=reverse('mobile_api:evidence_upload',args=[r.pk])
        form=self.get('service_form',token,[r.pk]).json()
        self.assertEqual(form['visit_id'],v.pk); self.assertTrue(form['can_start'])
        capture={'event_id':str(uuid.uuid4()),'visit_id':v.pk,'base_version':form['base_version'],'fields':{**form['fields'],'inst_descripcion':'Informe primera visita en oficina'},'materials':[], 'fecha_real':form['fecha_real'],'hora_inicio_real':form['hora_inicio_real'],'hora_fin_real':form['hora_fin_real']}
        response=self.client.post(save_url,capture,content_type='application/json',secure=True,**headers)
        self.assertEqual(response.status_code,200,response.content)
        r.refresh_from_db();v.refresh_from_db()
        self.assertEqual(r.inst_descripcion,'Datos del reporte actual')
        self.assertEqual(v.resumen_diario['descripcion'],'Informe primera visita en oficina')
        self.assertEqual(self.client.post(save_url,capture,content_type='application/json',secure=True,**headers).json(),response.json())
        self.assertEqual(self.client.post(save_url,dict(capture,event_id=str(uuid.uuid4())),content_type='application/json',secure=True,**headers).status_code,409)
        image=io.BytesIO();Image.new('RGB',(32,16),'white').save(image,format='PNG')
        evidence={'event_id':str(uuid.uuid4()),'visit_id':v.pk,'kind':'photo','description':'Foto primera visita','image':base64.b64encode(image.getvalue()).decode()}
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            first=self.client.post(evidence_url,evidence,content_type='application/json',secure=True,**headers)
            self.assertEqual(first.status_code,200,first.content)
            self.assertEqual(self.client.post(evidence_url,evidence,content_type='application/json',secure=True,**headers).json(),first.json())
            self.assertEqual(ReportPhoto.objects.filter(report=r).count(),1)
            v.refresh_from_db();self.assertEqual(v.resumen_diario['fotos'][0]['id'],first.json()['photo_id'])
            self.assertEqual(_build_visit_summary(r,next_visit,self.user,timezone.now())['fotos'],[])
        r.fecha_limite_entrega=timezone.now()-timedelta(minutes=1);r.save()
        expired=self.client.get(url,{'visit_id':v.pk},secure=True,**headers)
        self.assertEqual(expired.status_code,200)
        self.assertFalse(expired.json()['editable'])
        self.assertEqual(self.client.post(save_url,dict(capture,event_id=str(uuid.uuid4())),content_type='application/json',secure=True,**headers).status_code,403)
