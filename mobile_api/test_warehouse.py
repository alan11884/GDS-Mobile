from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from dashboard.models import Report
from .authentication import credential_digest, digest
from .models import MaterialList, MobileSession
from .warehouse import panel


@override_settings(ALLOWED_HOSTS=['testserver'])
class WarehouseTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        field = MaterialList._meta.get_field('attachment')
        self.addCleanup(setattr, field, 'storage', field.storage)
        field.storage = FileSystemStorage(location=tmp.name)
        self.stock = self.account('stock', 'almacen')
        self.tech = self.account('ana', 'tecnicos')
        self.other = self.account('pablo', 'tecnicos')
        self.admin = self.account('boss', 'admin')
        self.report = Report.objects.create(cliente='Norte', status='asignado', tecnicos='ana')
        self.upload = reverse('mobile_api:warehouse_upload', args=[self.report.pk])
        self.download = reverse('mobile_api:warehouse_file', args=[self.report.pk])
        self.queue = reverse('mobile_api:warehouse_list')

    def account(self, name, role):
        user = get_user_model().objects.create(username=name, name=name, email=name+'@example.test', role=role)
        expiry = timezone.now() + timedelta(hours=1)
        MobileSession.objects.create(user=user, credential_hash=credential_digest(user),
            access_hash=digest(name), refresh_hash=digest(name+'-refresh'),
            access_expires_at=expiry, refresh_expires_at=expiry)
        return user

    def auth(self, user):
        return dict(secure=True, HTTP_AUTHORIZATION='Bearer '+user.username)

    def image(self):
        output = BytesIO()
        Image.new('RGB', (2, 2)).save(output, format='PNG')
        return SimpleUploadedFile('lista.png', output.getvalue(), 'image/png')

    def test_scope(self):
        Report.objects.create(status='completado')
        Report.objects.create(status='cancelado')
        for i in range(5):
            Report.objects.create(status='en_progreso')
        data = self.client.get(self.queue, **self.auth(self.stock)).json()
        self.assertEqual((data['count'], len(data['items']), data['pages']), (6, 5, 2))
        self.assertEqual(self.client.get(self.queue, {'q':'Norte'}, **self.auth(self.stock)).json()['count'], 1)
        self.assertEqual(self.client.get(self.queue, **self.auth(self.tech)).status_code, 403)
        self.assertEqual(self.client.get(reverse('mobile_api:reports'), **self.auth(self.stock)).status_code, 403)
        self.assertEqual(self.client.get(self.queue, secure=True).status_code, 401)

    def test_upload_and_access(self):
        response = self.client.post(self.upload, {'file':self.image()}, **self.auth(self.stock))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(self.queue, {'state':'ready'}, **self.auth(self.stock)).json()['count'], 1)
        self.assertEqual(self.client.get(self.download, **self.auth(self.other)).status_code, 404)
        for user in (self.stock, self.tech, self.admin):
            response = self.client.get(self.download, **self.auth(user))
            self.assertEqual(response['Content-Type'], 'image/png')
            self.assertEqual(b''.join(response.streaming_content), self.image().read())
            response.close()
        self.client.force_login(self.stock)
        pdf = SimpleUploadedFile('lista.pdf', b'%PDF-1.4\n%%EOF')
        url = reverse('warehouse_upload', args=[self.report.pk])
        self.assertEqual(self.client.post(url, {'file':pdf}).status_code, 302)
        self.assertEqual(MaterialList.objects.count(), 2)
        response = self.client.get(self.download, **self.auth(self.tech))
        self.assertEqual(response['Content-Type'], 'application/pdf')
        response.close()

    def test_denied(self):
        self.assertEqual(self.client.post(self.upload, {'file':self.image()}, **self.auth(self.tech)).status_code, 403)
        for name in ['bad.pdf', 'bad.jpg', 'bad.exe']:
            bad = SimpleUploadedFile(name, b'not a list')
            self.assertEqual(self.client.post(self.upload, {'file':bad}, **self.auth(self.stock)).status_code, 400)
        for status in ['completado', 'cancelado']:
            Report.objects.update(status=status)
            self.assertEqual(self.client.post(self.upload, {'file':self.image()}, **self.auth(self.stock)).status_code, 404)
        self.assertFalse(MaterialList.objects.exists())

    def test_web(self):
        self.client.force_login(self.stock)
        self.assertEqual(self.client.get('/').url, reverse('warehouse'))
        self.assertEqual(self.client.get(reverse('usuarios.index')).status_code, 403)
        req = RequestFactory().get(reverse('warehouse'))
        req.user = self.stock
        req.session = self.client.session
        self.assertContains(panel(req), 'Subir lista')
        req.user = self.tech
        self.assertNotContains(panel(req), 'Subir lista')

    def prepare_flow(self):
        self.client.post(self.upload, {'file':self.image()}, **self.auth(self.stock))
        self.doc = MaterialList.objects.first()
        self.url = reverse('material_history', args=[self.report.pk])
        self.changes = reverse('mobile_api:material_record', args=[self.report.pk])
        self.history = reverse('mobile_api:material_history', args=[self.report.pk])
        self.confirm = {'document':self.doc.pk, 'action':'receive'}
        self.giveback = dict(self.confirm, action='return', material='Cable UTP', quantity='3.25',
                             unit='m', event='12345678-1234-4123-8123-123456789abc')

    def send(self, data, actor=None):
        return self.client.post(self.changes, data=data, content_type='application/json',
                                **self.auth(actor or self.tech)).status_code

    def test_flow(self):
        self.prepare_flow()
        self.assertEqual(self.send(self.giveback), 409)
        for user in (self.other,self.stock,self.admin):
            self.assertEqual(self.send(self.confirm, user), 403)
        self.assertEqual(self.send(self.confirm), 200)
        self.assertEqual(self.send(self.confirm), 200)
        self.assertEqual(self.doc.receipts.count(), 1)
        for bad in (dict(quantity='0'),dict(quantity='-2'),dict(quantity='0.0001'),dict(material=' '),dict(unit='')):
            self.assertEqual(self.send(dict(self.giveback, **bad)), 400)
        self.assertEqual(self.send(self.giveback), 200)
        self.assertEqual(self.send(self.giveback), 200)
        self.assertEqual(self.send(dict(self.giveback, quantity='4')), 409)
        for user in (self.admin, self.tech, self.stock):
            result = self.client.get(self.history, **self.auth(user)).json()['versions'][0]
            self.assertEqual(len(result['receipts'][0]['entries']), 1)
            self.assertEqual(result['receipts'][0]['entries'][0]['quantity'], '3.25')
        self.assertEqual(self.client.get(self.history, **self.auth(self.other)).status_code, 404)

    def test_replacement_closed(self):
        self.prepare_flow()
        self.assertEqual(self.send(self.confirm), 200)
        self.client.post(self.upload, {'file':self.image()}, **self.auth(self.stock))
        self.assertEqual(self.send(self.confirm), 409)
        current, previous = self.client.get(self.history, **self.auth(self.tech)).json()['versions']
        self.assertTrue(current['receive'])
        self.assertFalse(current['giveback'])
        self.assertTrue(previous['giveback'])
        Report.objects.update(status='completado')
        self.assertEqual(self.send(self.giveback), 200)
        self.assertEqual(self.client.get(self.queue, {'state':'closed'}, **self.auth(self.stock)).json()['count'], 1)
        self.assertEqual(self.client.post(self.upload, {'file':self.image()}, **self.auth(self.stock)).status_code, 404)
        Report.objects.update(status='cancelado')
        self.assertEqual(self.send(self.giveback), 403)

    def test_web_flow(self):
        from .material_flow import history
        self.prepare_flow()
        self.client.force_login(self.tech)
        self.assertEqual(self.client.post(self.url, self.confirm).status_code, 302)
        self.assertEqual(self.client.post(self.url, self.giveback).status_code, 302)
        self.assertEqual(self.doc.receipts.get().returns.count(), 1)
        self.client.force_login(self.stock)
        self.assertEqual(self.client.post(self.url, self.confirm).status_code, 403)
        for user in (self.stock,self.tech,self.admin):
            req = RequestFactory().get(self.url)
            req.user = user
            req.session = self.client.session
            response = history(req, self.report.pk)
            self.assertContains(response, 'Cable UTP')
            self.assertContains(response, 'Registrar devolución', count=int(user == self.tech))

    def test_physical_confirmation(self):
        from .models import WarehouseConfirmation
        self.prepare_flow()
        self.assertEqual(self.send(self.confirm), 200)
        self.assertEqual(self.send(self.giveback), 200)
        first = self.doc.receipts.get().returns.get()
        data = {'action':'confirm_return', 'entry':first.pk}
        for user in [self.tech, self.other, self.admin]:
            self.assertEqual(self.send(data, user), 403)
        other = Report.objects.create(status='asignado')
        wrong = reverse('mobile_api:material_record', args=[other.pk])
        self.assertEqual(self.client.post(wrong, data, content_type='application/json',
                                         **self.auth(self.stock)).status_code, 404)
        self.assertFalse(WarehouseConfirmation.objects.exists())
        self.assertEqual(self.send(dict(self.giveback, event='22345678-1234-4123-8123-123456789abc')), 200)
        Report.objects.update(status='completado')
        self.assertEqual(self.send(data, self.stock), 200)
        original = WarehouseConfirmation.objects.get()
        second = self.account('otherstock', 'almacen')
        self.assertEqual(self.send(data, second), 200)
        confirmation = WarehouseConfirmation.objects.get()
        self.assertEqual(confirmation.receiver, self.stock)
        self.assertEqual(confirmation.confirmed_at, original.confirmed_at)
        for user in (self.tech, self.stock, self.admin):
            entries = self.client.get(self.history, **self.auth(user)).json()['versions'][0]['receipts'][0]['entries']
            by_id = {item['id']:item for item in entries}
            self.assertEqual(by_id[first.pk]['confirmed_by'], 'stock')
            self.assertFalse(by_id[first.pk]['can_confirm'])
            self.assertEqual(sum(bool(e['confirmed_at']) for e in entries), 1)
            self.assertEqual(sum(e['can_confirm'] for e in entries), int(user == self.stock))

    def test_web_warehouse_confirmation(self):
        from .material_flow import history
        self.prepare_flow()
        self.send(self.confirm)
        self.send(self.giveback)
        entry = self.doc.receipts.get().returns.get()
        data = {'action':'confirm_return','entry':entry.pk}
        self.client.force_login(self.tech)
        self.assertEqual(self.client.post(self.url, data).status_code, 403)
        self.client.force_login(self.stock)
        req = RequestFactory().get(self.url)
        req.user = self.stock
        req.session = self.client.session
        self.assertContains(history(req, self.report.pk), 'Confirmar recepción física')
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        response = history(req, self.report.pk)
        self.assertNotContains(response, 'Confirmar recepción física')
        self.assertContains(response, 'Recibido en Almacén por')
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, 'asignado')
