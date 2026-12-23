from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser
from dashboard.models import Cotizacion, SiteSurvey, SiteSurveyCotizadorAssignment


class CotizacionWorkflowPermissionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = CustomUser.objects.create_user(
            email='admin_quote@test.com',
            username='admin_quote',
            password='password123',
            name='Admin Quote',
            role='admin',
        )
        self.sales_admin = CustomUser.objects.create_user(
            email='sales_admin_quote@test.com',
            username='sales_admin_quote',
            password='password123',
            name='Admin Ventas Quote',
            role='admin_ventas',
        )
        self.proyectista = CustomUser.objects.create_user(
            email='proy_quote@test.com',
            username='proy_quote',
            password='password123',
            name='Proyectista Quote',
            role='proyectistas',
        )
        self.cotizador = CustomUser.objects.create_user(
            email='cot_quote@test.com',
            username='cot_quote',
            password='password123',
            name='Cotizador Quote',
            role='cotizadores',
        )
        self.survey = SiteSurvey.objects.create(
            titulo_proyecto='Survey cotizacion',
            cliente_nombre='Cliente Quote',
            proyectista=self.proyectista.name,
            cotizador_nombre=self.cotizador.name,
            status=SiteSurvey.STATUS_APTO,
        )
        self.cotizacion = Cotizacion.objects.create(
            site_survey=self.survey,
            user=self.cotizador,
            archivo_path='cotizaciones/prueba.pdf',
            archivo_nombre='prueba.pdf',
        )

    def test_admin_cannot_approve_final_before_project_review(self):
        self.client.login(email=self.admin.email, password='password123')
        response = self.client.post(reverse('cotizaciones.validarAdmin', args=[self.cotizacion.id]))
        self.assertEqual(response.status_code, 302)
        self.cotizacion.refresh_from_db()
        self.assertEqual(self.cotizacion.status, Cotizacion.STATUS_PENDIENTE)

    def test_project_owner_can_accept_pending_quote(self):
        self.client.login(email=self.proyectista.email, password='password123')
        response = self.client.post(reverse('cotizaciones.validarProyectista', args=[self.cotizacion.id]))
        self.assertEqual(response.status_code, 302)
        self.cotizacion.refresh_from_db()
        self.assertEqual(self.cotizacion.status, Cotizacion.STATUS_VALIDADA_PROYECTISTA)
        self.assertEqual(self.cotizacion.proyectista_reviewed_by, self.proyectista)

    def test_cotizador_cannot_delete_quote_after_project_review(self):
        self.cotizacion.status = Cotizacion.STATUS_VALIDADA_PROYECTISTA
        self.cotizacion.save(update_fields=['status'])
        self.client.login(email=self.cotizador.email, password='password123')
        response = self.client.post(reverse('cotizaciones.destroy', args=[self.cotizacion.id]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Cotizacion.objects.filter(pk=self.cotizacion.id).exists())

    def test_sales_admin_can_assign_site_survey_to_cotizador(self):
        self.cotizacion.delete()
        self.client.login(email=self.sales_admin.email, password='password123')
        response = self.client.post(
            reverse('cotizaciones.assign', args=[self.survey.id]),
            {'cotizador_id': self.cotizador.id},
        )
        self.assertEqual(response.status_code, 302)
        self.survey.refresh_from_db()
        self.assertEqual(self.survey.cotizador_asignado, self.cotizador)
        self.assertEqual(self.survey.cotizador_nombre, self.cotizador.name)
        self.assertTrue(SiteSurveyCotizadorAssignment.objects.filter(
            site_survey=self.survey,
            cotizador=self.cotizador,
            assigned_by=self.sales_admin,
        ).exists())

    def test_projectista_cannot_assign_site_survey_to_cotizador(self):
        self.client.login(email=self.proyectista.email, password='password123')
        response = self.client.post(
            reverse('cotizaciones.assign', args=[self.survey.id]),
            {'cotizador_id': self.cotizador.id},
        )
        self.assertEqual(response.status_code, 302)
        self.survey.refresh_from_db()
        self.assertNotEqual(self.survey.cotizador_asignado, self.cotizador)
