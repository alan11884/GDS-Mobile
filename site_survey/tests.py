import tempfile
import os
from io import BytesIO
from zipfile import ZipFile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.test.utils import override_settings
from django.urls import reverse

from accounts.models import CustomUser
from PIL import Image

from dashboard.models import SiteSurvey, SiteSurveyDiagram, SiteSurveyPhoto


class SiteSurveyPermissionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_site@test.com',
            username='admin_site',
            password='password123',
            name='Admin Site',
            role='admin',
        )
        self.proyectista = CustomUser.objects.create_user(
            email='proy_site@test.com',
            username='proy_site',
            password='password123',
            name='Proyectista Site',
            role='proyectistas',
        )
        self.tecnico = CustomUser.objects.create_user(
            email='tech_site@test.com',
            username='tech_site',
            password='password123',
            name='Tecnico Site',
            role='tecnicos',
        )
        self.soporte = CustomUser.objects.create_user(
            email='support_site@test.com',
            username='support_site',
            password='password123',
            name='Soporte Site',
            role='soporte_tecnico',
        )
        self.survey = SiteSurvey.objects.create(
            titulo_proyecto='Proyecto seguro',
            cliente_nombre='Cliente seguro',
            proyectista=self.proyectista.name,
            tecnico_nombre=self.tecnico.name,
            materiales_sugeridos='Camara IP',
            status=SiteSurvey.STATUS_VALIDADO,
        )

    def test_api_requires_user_access_to_survey(self):
        other_user = CustomUser.objects.create_user(
            email='other_site@test.com',
            username='other_site',
            password='password123',
            name='Usuario Externo',
            role='tecnicos',
        )
        self.client.login(email=other_user.email, password='password123')
        response = self.client.get(reverse('api.site_survey.json', args=[self.survey.id]))
        self.assertEqual(response.status_code, 404)

    def test_tecnico_cannot_delete_visible_survey(self):
        self.client.login(email=self.tecnico.email, password='password123')
        response = self.client.post(reverse('site_survey.destroy', args=[self.survey.id]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(SiteSurvey.objects.filter(pk=self.survey.id).exists())

    def test_soporte_cannot_mark_survey_as_apto(self):
        self.client.login(email=self.soporte.email, password='password123')
        response = self.client.post(reverse('site_survey.marcarApto', args=[self.survey.id]))
        self.assertEqual(response.status_code, 302)
        self.survey.refresh_from_db()
        self.assertEqual(self.survey.status, SiteSurvey.STATUS_VALIDADO)

    def test_proyectista_owner_can_mark_survey_as_apto(self):
        self.survey.soporte_materiales_status = SiteSurvey.SUPPORT_STATUS_VALIDADO
        self.survey.save(update_fields=['soporte_materiales_status'])
        self.client.login(email=self.proyectista.email, password='password123')
        response = self.client.post(reverse('site_survey.marcarApto', args=[self.survey.id]))
        self.assertEqual(response.status_code, 302)
        self.survey.refresh_from_db()
        self.assertEqual(self.survey.status, SiteSurvey.STATUS_APTO)

    def test_changing_cotizador_notifies_chosen_cotizador(self):
        cotizador = CustomUser.objects.create_user(
            email='cotizador_assigned@test.com',
            username='cotizador_assigned',
            password='password123',
            name='Cotizador Asignado',
            role='cotizadores',
        )
        self.client.login(email=self.admin.email, password='password123')
        response = self.client.post(reverse('site_survey.update', args=[self.survey.id]), {
            'titulo_proyecto': self.survey.titulo_proyecto,
            'cliente_nombre': self.survey.cliente_nombre,
            'proyectista': self.proyectista.name,
            'tecnico_nombre': self.tecnico.name,
            'cotizador_nombre': cotizador.name,
        })
        self.assertEqual(response.status_code, 302)
        self.survey.refresh_from_db()
        self.assertEqual(self.survey.cotizador_nombre, cotizador.name)

        from dashboard.models import Notification
        notif = Notification.objects.filter(recipient=cotizador).first()
        self.assertIsNotNone(notif)
        self.assertIn('asignó', notif.title)
        self.assertEqual(notif.actor, self.admin)
        self.assertEqual(notif.target_id, self.survey.id)

    def test_pdf_diagram_can_be_uploaded_viewed_and_exported(self):
        self.client.login(email=self.admin.email, password='password123')
        pdf = SimpleUploadedFile(
            'plano-instalacion.pdf',
            b'%PDF-1.4\n% test diagram\n',
            content_type='application/pdf',
        )

        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(reverse('site_survey.update', args=[self.survey.id]), {
                'titulo_proyecto': self.survey.titulo_proyecto,
                'cliente_nombre': self.survey.cliente_nombre,
                'proyectista': self.proyectista.name,
                'tecnico_nombre': self.tecnico.name,
                'diagramas_gds': pdf,
            })
            self.assertEqual(response.status_code, 302)

            diagram = SiteSurveyDiagram.objects.get(site_survey=self.survey)
            self.assertTrue(diagram.is_pdf)
            self.assertEqual(diagram.original_name, 'plano-instalacion.pdf')

            word_response = self.client.get(reverse('site_survey.export.word', args=[self.survey.id]))
            self.assertEqual(word_response.status_code, 200)
            self.assertEqual(
                word_response['Content-Type'],
                'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            )

    def test_site_survey_word_normalizes_evidence_to_uniform_grid(self):
        self.client.login(email=self.proyectista.email, password='password123')
        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            evidence_dir = os.path.join(media_root, 'site-surveys', 'photos')
            os.makedirs(evidence_dir, exist_ok=True)
            Image.new('RGB', (1500, 500), '#2563eb').save(
                os.path.join(evidence_dir, 'horizontal.jpg'), format='JPEG'
            )
            Image.new('RGB', (450, 1300), '#16a34a').save(
                os.path.join(evidence_dir, 'vertical.webp'), format='WEBP'
            )
            SiteSurveyPhoto.objects.create(
                site_survey=self.survey,
                user=self.proyectista,
                path='site-surveys/photos/horizontal.jpg',
                descripcion='Primera evidencia',
            )
            SiteSurveyPhoto.objects.create(
                site_survey=self.survey,
                user=self.tecnico,
                path='/media/site-surveys/photos/vertical.webp',
                descripcion='Segunda evidencia',
            )

            response = self.client.get(reverse('site_survey.export.word', args=[self.survey.id]))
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
                self.assertIn(b'FOTO 1', document_xml)
                self.assertIn(b'FOTO 2', document_xml)



