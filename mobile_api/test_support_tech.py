from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from dashboard.models import SiteSurvey


class SupportAndTechnicianSurveyTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.proj = User.objects.create_user(
            email='proj_s@test.invalid',
            username='proj_s',
            name='Proyectista S',
            role='proyectistas',
            password='test-password-123',
        )
        self.support = User.objects.create_user(
            email='soporte_s@test.invalid',
            username='soporte_s',
            name='Soporte S',
            role='soporte_tecnico',
            password='test-password-123',
        )
        self.tech = User.objects.create_user(
            email='tech_s@test.invalid',
            username='tech_s',
            name='Tecnico S',
            role='tecnicos',
            password='test-password-123',
        )
        self.survey_sheet_only = SiteSurvey.objects.create(
            titulo_proyecto='Site Hoja Materiales',
            cliente_nombre='Cliente Hoja',
            fecha=date(2026, 12, 28),
            proyectista=self.proj.name,
            tecnico_nombre=self.tech.name,
            materiales_sugeridos='',
            materiales_hoja_path='site-surveys/material-sheets/hoja.jpg',
            soporte_materiales_status=SiteSurvey.SUPPORT_STATUS_REVISION,
            status=SiteSurvey.STATUS_BORRADOR,
        )

    def _auth(self, username):
        res = self.client.post(
            reverse('mobile_api:login'),
            {'username': username, 'password': 'test-password-123'},
            content_type='application/json',
            secure=True,
        )
        self.assertEqual(res.status_code, 200)
        return {'HTTP_AUTHORIZATION': 'Bearer ' + res.json()['access_token']}

    def test_support_sees_sheet_only_survey_and_can_preview_and_validate(self):
        auth = self._auth('soporte_s')
        rows = self.client.get(
            reverse('mobile_api:module_rows', args=['levantamientos']),
            secure=True,
            **auth,
        ).json()['results']
        self.assertEqual([r['id'] for r in rows], [self.survey_sheet_only.id])

        detail = self.client.get(
            reverse('mobile_api:tech_survey10', args=[self.survey_sheet_only.id]),
            secure=True,
            **auth,
        )
        self.assertEqual(detail.status_code, 200)
        self.assertTrue(detail.json()['has_sheet'])

        ops = self.client.get(
            reverse('mobile_api:operations09_menu', args=['levantamientos', self.survey_sheet_only.id]),
            secure=True,
            **auth,
        ).json()['actions']
        self.assertIn('soporte_validar', [a['key'] for a in ops])

    def test_technician_cannot_create_survey_only_preview(self):
        auth = self._auth('tech_s')
        create = self.client.post(
            reverse('mobile_api:tech_create_survey10'),
            {'titulo_proyecto': 'Intento'},
            content_type='application/json',
            secure=True,
            **auth,
        )
        self.assertEqual(create.status_code, 403)

        detail = self.client.get(
            reverse('mobile_api:tech_survey10', args=[self.survey_sheet_only.id]),
            secure=True,
            **auth,
        )
        self.assertEqual(detail.status_code, 200)
        self.assertFalse(detail.json()['can_upload_sheet'])
