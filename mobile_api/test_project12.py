import uuid
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings
from django.urls import reverse
from dashboard.models import SiteSurvey,ReportTechnicalMemory

@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False,ALLOWED_HOSTS=['testserver'])
class Project12Tests(TestCase):
    def setUp(self):
        cache.clear();U=get_user_model();self.tokens={}
        self.u=U.objects.create_user(email='p12@test.invalid',username='p12',name='Project Twelve',role='proyectistas',password='test-password-123')
        self.other=U.objects.create_user(email='other12@test.invalid',username='other12',name='Other Project',role='proyectistas',password='test-password-123')
        self.tech=U.objects.create_user(email='t12@test.invalid',username='t12',name='Tech Twelve',role='tecnicos',password='test-password-123')
        self.s=SiteSurvey.objects.create(titulo_proyecto='Prueba',cliente_nombre='Cliente',proyectista=self.u.name,fecha='2026-12-17')
    def headers(self,u):
        if u.pk not in self.tokens:
            r=self.client.post(reverse('mobile_api:login'),{'username':u.username,'password':'test-password-123'},content_type='application/json',secure=True);self.assertEqual(r.status_code,200,r.content);self.tokens[u.pk]=r.json()['access_token']
        return {'HTTP_AUTHORIZATION':'Bearer '+self.tokens[u.pk]}
    def menu(self,u,module,pk):return self.client.get(reverse('mobile_api:operations09_menu',args=[module,pk]),secure=True,**self.headers(u))
    def post(self,u,module,pk,key,fields,version='',event=None):return self.client.post(reverse('mobile_api:operations09_execute',args=[module,pk]),{'action':key,'fields':fields,'version':version,'event_id':event or str(uuid.uuid4())},content_type='application/json',secure=True,**self.headers(u))
    def test_scope(self):
        self.assertEqual(self.menu(self.other,'levantamientos',self.s.pk).status_code,404)
        self.assertEqual(self.post(self.tech,'levantamientos',0,'p12_create',{}).status_code,403)
    def test_variant_replay(self):
        v=self.menu(self.u,'levantamientos',self.s.pk).json()['version'];event=str(uuid.uuid4())
        a=self.post(self.u,'levantamientos',self.s.pk,'p12_variant',{},v,event);self.assertEqual(a.status_code,200,a.content)
        b=self.post(self.u,'levantamientos',self.s.pk,'p12_variant',{},v,event);self.assertEqual(a.json(),b.json());self.assertEqual(self.s.opciones_hijas.count(),1)
    def test_version(self):
        self.assertEqual(self.post(self.u,'levantamientos',self.s.pk,'p12_variant',{},'stale').status_code,409)
    def test_memory_scope(self):
        m=ReportTechnicalMemory.objects.create(created_by=self.u,project_name='Test')
        self.assertEqual(self.menu(self.other,'memorias',m.pk).status_code,404)
        self.assertEqual(self.menu(self.u,'memorias',m.pk).status_code,200)
    def test_locked_survey(self):
        self.s.status='revision';self.s.save();r=self.menu(self.u,'levantamientos',self.s.pk);self.assertEqual(r.status_code,200)
        self.assertNotIn('p12_edit',[a['key'] for a in r.json()['actions']])
    def test_attachment_scope(self):
        url=reverse('mobile_api:project12_attachments',args=[self.s.pk]);self.assertEqual(self.client.get(url,secure=True,**self.headers(self.other)).status_code,404);self.assertEqual(self.client.get(url,secure=True,**self.headers(self.tech)).status_code,403)
    def test_create_and_edit_survey(self):
        menu=self.menu(self.u,'levantamientos',0).json();action=next(a for a in menu['actions'] if a['key']=='p12_create')
        fields={f['key']:f['value'] for f in action['fields']};fields.update(titulo_proyecto='Nuevo proyecto',cliente_nombre='Cliente nuevo',fecha='2026-12-17')
        r=self.post(self.u,'levantamientos',0,'p12_create',fields);self.assertEqual(r.status_code,200,r.content)
        s=SiteSurvey.objects.get(pk=r.json()['id']);self.assertEqual(s.proyectista,self.u.name)
        m=self.menu(self.u,'levantamientos',s.pk).json();a=next(x for x in m['actions'] if x['key']=='p12_edit');fields={f['key']:f['value'] for f in a['fields']};fields['descripcion']='Prueba de edición'
        r=self.post(self.u,'levantamientos',s.pk,'p12_edit',fields,m['version']);self.assertEqual(r.status_code,200,r.content);s.refresh_from_db();self.assertEqual(s.descripcion,'Prueba de edición')
    def test_create_memory(self):
        m=self.menu(self.u,'memorias',0).json();a=m['actions'][0];fields={f['key']:f['value'] for f in a['fields']};fields['project_name']='Memoria de prueba'
        r=self.post(self.u,'memorias',0,'p12_memory_create',fields);self.assertEqual(r.status_code,200,r.content);self.assertTrue(ReportTechnicalMemory.objects.filter(pk=r.json()['id'],created_by=self.u).exists())
        memory_id=r.json()['id']
        menu=self.menu(self.u,'memorias',memory_id).json()
        edit=next(action for action in menu['actions'] if action['key']=='p12_memory_edit')
        updated={field['key']:field['value'] for field in edit['fields']}
        updated['project_name']='Memoria modificada'
        response=self.post(self.u,'memorias',memory_id,'p12_memory_edit',updated,menu['version'])
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['id'],memory_id)
        self.assertEqual(ReportTechnicalMemory.objects.get(pk=memory_id).project_name,'Memoria modificada')
    def test_no_photo_report_creation(self):
        self.assertEqual(self.menu(self.u,'fotograficos',0).json()['actions'],[])
    def test_image_upload_replay(self):
        import io,tempfile
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        stream=io.BytesIO();Image.new('RGB',(20,20),'red').save(stream,format='PNG');raw=stream.getvalue()
        version=self.menu(self.u,'levantamientos',self.s.pk).json()['version'];event=str(uuid.uuid4());url=reverse('mobile_api:project12_upload',args=[self.s.pk])
        with tempfile.TemporaryDirectory() as tmp,override_settings(MEDIA_ROOT=tmp):
            for _ in range(2):
                r=self.client.post(url,{'kind':'photo','description':'Foto','event_id':event,'version':version,'archivo':SimpleUploadedFile('photo.png',raw,content_type='image/png')},secure=True,**self.headers(self.u));self.assertEqual(r.status_code,200,r.content)
            self.assertEqual(self.s.photos.count(),1)
