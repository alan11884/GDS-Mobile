"""Run only in the test database: python manage.py test mobile_api.test_technician10."""
import uuid
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings
from django.urls import reverse
from django.utils import timezone
from dashboard.models import Report,ReporteVisita,ReportOfflineEvent,SiteSurvey,SiteSurveyActivity

@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False,ALLOWED_HOSTS=['testserver'])
class Technician10Tests(TestCase):
    def setUp(self):
        cache.clear(); U=get_user_model()
        self.tech=U.objects.create_user(email='tech10@example.test',username='tech10',name='Ana10',password='test-password-123',role='tecnicos')
        self.other=U.objects.create_user(email='other10@example.test',username='other10',name='Otro10',password='test-password-123',role='tecnicos')
        self.admin=U.objects.create_user(email='admin10@example.test',username='admin10',name='Admin10',password='test-password-123',role='admin')
        self.r=Report.objects.create(created_by=self.admin,tecnicos=self.tech.name,status=Report.STATUS_ASIGNADO,cliente='Prueba',fecha_limite_entrega=timezone.now()+timedelta(days=1))
        self.v=ReporteVisita.objects.create(reporte=self.r,personal=self.tech.name,fecha=timezone.localdate())
        self.at=timezone.now()-timedelta(minutes=1)
        self.data={'event_id':str(uuid.uuid4()),'visit_id':self.v.pk,'base_version':self.r.updated_at.isoformat(),'visit_version':self.v.updated_at.isoformat(),'captured_at':self.at.isoformat()}
        self.tokens={}
    def headers(self,u):
        if u.pk not in self.tokens:
            response=self.client.post(reverse('mobile_api:login'),{'username':u.username,'password':'test-password-123'},content_type='application/json',secure=True)
            self.assertEqual(response.status_code,200,response.content);self.tokens[u.pk]=response.json()['access_token']
        return {'HTTP_AUTHORIZATION':'Bearer '+self.tokens[u.pk]}
    def send(self,name,args,data,u=None):
        return self.client.post(reverse('mobile_api:'+name,args=args),data,content_type='application/json',secure=True,**self.headers(u or self.tech))
    def get(self,name,args,u=None):
        return self.client.get(reverse('mobile_api:'+name,args=args),secure=True,**self.headers(u or self.tech))
    def test_offer_only_assigned(self):
        a=self.get('service_form',[self.r.pk]);self.assertEqual(a.status_code,200);self.assertEqual(a.json()['offline_start_visit_id'],self.v.pk)
        self.v.personal=self.other.name;self.v.save()
        b=self.get('service_form',[self.r.pk]);self.assertIsNone(b.json()['offline_start_visit_id'])
    def test_start_idempotent_and_original_time(self):
        a=self.send('service_start_offline',[self.r.pk],self.data);self.assertEqual(a.status_code,200,a.content)
        b=self.send('service_start_offline',[self.r.pk],self.data);self.assertEqual(a.json(),b.json())
        self.r.refresh_from_db();self.v.refresh_from_db();local=timezone.localtime(self.at)
        self.assertEqual(self.r.status,Report.STATUS_EN_PROGRESO);self.assertEqual(self.v.fecha_salida_oficina,local.date());self.assertEqual(self.v.hora_salida_oficina,local.time().replace(tzinfo=None,microsecond=0))
        self.assertEqual(self.r.visitas.count(),1);self.assertEqual(ReportOfflineEvent.objects.filter(event_id=self.data['event_id']).count(),1)
        self.assertEqual(a.json()['form']['base_version'],self.r.updated_at.isoformat())
    def test_wrong_user_version_visit_and_time(self):
        self.assertIn(self.send('service_start_offline',[self.r.pk],self.data,self.other).status_code,(403,404))
        self.assertEqual(self.send('service_start_offline',[self.r.pk],self.data,self.admin).status_code,403)
        for bad in (dict(self.data,base_version='stale'),dict(self.data,visit_id=self.v.pk+1),dict(self.data,visit_version='stale')):
            self.assertEqual(self.send('service_start_offline',[self.r.pk],bad).status_code,409)
        self.assertEqual(self.send('service_start_offline',[self.r.pk],dict(self.data,captured_at=(timezone.now()+timedelta(days=1)).isoformat())).status_code,400)
        self.v.refresh_from_db();self.assertIsNone(self.v.hora_salida_oficina)
    def test_start_then_form_gps_close(self):
        a=self.send('service_start_offline',[self.r.pk],self.data);self.assertEqual(a.status_code,200,a.content);f=a.json()['form']
        now=timezone.localtime();earlier=timezone.localtime(self.at);date=earlier.date().isoformat();st=earlier.time().replace(tzinfo=None,microsecond=0).isoformat()
        fields=dict(f['fields'],notas='Captura desde campo')
        capture={'event_id':str(uuid.uuid4()),'visit_id':self.v.pk,'base_version':f['base_version'],'fields':fields,'materials':[],'fecha_real':date,'hora_inicio_real':st,'hora_fin_real':st}
        saved=self.send('service_save',[self.r.pk],capture);self.assertEqual(saved.status_code,200,saved.content)
        tracked=self.send('tracking',[self.r.pk],{'visit_id':self.v.pk,'points':[{'event_id':str(uuid.uuid4()),'captured_at':self.at.isoformat(),'lat':19.5,'lng':-96.9,'accuracy':5}]});self.assertEqual(tracked.status_code,200,tracked.content)
        close=self.send('service_close',[self.r.pk],{'event_id':str(uuid.uuid4()),'visit_id':self.v.pk,'base_version':saved.json()['updated_at'],'captured_at':now.isoformat()});self.assertEqual(close.status_code,200,close.content)
        self.r.refresh_from_db();self.assertEqual(self.r.status,Report.STATUS_COMPLETADO);self.assertEqual(self.r.notas,'Captura desde campo')
    def test_survey_creation_and_replay(self):
        d={'event_id':str(uuid.uuid4()),'titulo_proyecto':'Red','cliente_nombre':'Cliente10','fecha':str(timezone.localdate()),'descripcion':'Levantamiento de prueba'}
        a=self.send('tech_create_survey10',[],d);self.assertEqual(a.status_code,201,a.content)
        b=self.send('tech_create_survey10',[],d);self.assertEqual(a.json(),b.json());s=SiteSurvey.objects.get(pk=a.json()['id']);self.assertEqual(s.status,SiteSurvey.STATUS_BORRADOR)
        self.assertEqual(s.personal_ejecucion,self.tech.name);self.assertEqual(SiteSurveyActivity.objects.filter(site_survey=s,event='mobile_create').count(),1)
        self.assertEqual(self.get('tech_survey10',[s.pk]).status_code,200);self.assertEqual(self.get('tech_survey10',[s.pk],self.other).status_code,404)
        self.assertEqual(self.send('tech_create_survey10',[],d,self.admin).status_code,403)
    def test_closed_word_rejects_active_and_other(self):
        self.assertIn(self.get('tech_visit_word10',[self.r.pk,self.v.pk]).status_code,(404,409));self.assertEqual(self.get('tech_visit_word10',[self.r.pk,self.v.pk],self.other).status_code,404)

    def test_next_visit_offer_uses_live_not_historical_fields(self):
        old=ReporteVisita.objects.create(reporte=self.r,personal=self.tech.name,fecha_salida_oficina=timezone.localdate(),hora_salida_oficina='08:00',hora_regreso_oficina='09:00',estado_documentacion=ReporteVisita.ESTADO_FINALIZADA,resumen_diario={'mobile_fields':{'notas':'Visita previa'}})
        self.r.notas='Nueva visita';self.r.save()
        a=self.get('service_form',[self.r.pk]);self.assertEqual(a.status_code,200,a.content);form=a.json()
        self.assertEqual(form['visit_id'],old.pk);self.assertEqual(form['offline_start_offer']['visit_id'],self.v.pk)
        self.assertEqual(form['offline_start_offer']['fields']['notas'],'Nueva visita')
        self.assertEqual(form['fields']['notas'],'Visita previa')
        d=dict(self.data,base_version=form['offline_start_offer']['report_version'],visit_version=form['offline_start_offer']['visit_version'])
        response=self.send('service_start_offline',[self.r.pk],d);self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['form']['visit_id'],self.v.pk)

    def test_material_sheet_only_assigned_and_replay(self):
        from tempfile import TemporaryDirectory
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        s=SiteSurvey.objects.create(tecnico_nombre=self.tech.name,personal_ejecucion=self.other.name)
        event=str(uuid.uuid4());version=s.updated_at.isoformat()
        def send(u,ver=version,ev=event):
            b=BytesIO();Image.new('RGB',(32,32),'white').save(b,'PNG')
            return self.client.post(reverse('mobile_api:tech_material10',args=[s.pk]),{'archivo':SimpleUploadedFile('test.png',b.getvalue(),content_type='image/png'),'event_id':ev,'base_version':ver},secure=True,**self.headers(u))
        with TemporaryDirectory() as root, self.settings(MEDIA_ROOT=root):
            self.assertEqual(send(self.other).status_code,404)
            self.assertEqual(send(self.tech,'stale').status_code,409)
            a=send(self.tech);self.assertEqual(a.status_code,200,a.content)
            b=send(self.tech);self.assertEqual(a.json(),b.json())
            s.refresh_from_db();self.assertTrue(s.materiales_hoja_path)
            self.assertEqual(SiteSurveyActivity.objects.filter(site_survey=s,event='mobile_sheet').count(),1)
