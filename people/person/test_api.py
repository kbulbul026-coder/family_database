import io
import tempfile
import zipfile
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Education, Identy, Jharsewa, Person, Special


class FamilyDigilockerApiTests(APITestCase):
    def setUp(self):
        self.temp_media = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media.name)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)
        self.addCleanup(self.temp_media.cleanup)

        self.user1 = User.objects.create_user(username='api_alice', email='alice@example.com', password='Password123!')
        self.user2 = User.objects.create_user(username='api_bob', email='bob@example.com', password='Password123!')

        self.person1 = self.user1.person
        self.person1.name = 'Alice Kumar'
        self.person1.phone = '9876543210'
        self.person1.save()

        self.person2 = self.user2.person
        self.person2.name = 'Bob Kumar'
        self.person2.save()

    def _auth_as(self, username, password='Password123!'):
        res = self.client.post(
            reverse('api_login'),
            {'username': username, 'password': password},
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access']}")
        return res.data

    def test_requires_authentication(self):
        res = self.client.get(reverse('api_my_dashboard'))
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_register_login_refresh_and_me(self):
        reg = self.client.post(
            reverse('api_register'),
            {
                'username': 'new_family_user',
                'email': 'new@example.com',
                'password': 'StrongPassword123!',
                'name': 'Riya Devi',
                'father_name': 'Mohan Lal',
                'mother_name': 'Sita Devi',
            },
            format='json',
        )
        self.assertEqual(reg.status_code, status.HTTP_201_CREATED)
        self.assertIn('access', reg.data)
        self.assertIn('refresh', reg.data)
        self.assertEqual(reg.data['user']['person_name'], 'Riya Devi')

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {reg.data['access']}")
        me = self.client.get(reverse('api_me'))
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.data['person']['father_display'], 'Mohan Lal')

        patch_me = self.client.patch(
            reverse('api_me'),
            {'phone': '9988776655', 'vaccine': 'CS2nd'},
            format='json',
        )
        self.assertEqual(patch_me.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_me.data['person']['phone'], '9988776655')

        ref = self.client.post(reverse('api_token_refresh'), {'refresh': reg.data['refresh']}, format='json')
        self.assertEqual(ref.status_code, status.HTTP_200_OK)
        self.assertIn('access', ref.data)

    def test_choices_endpoint(self):
        self._auth_as('api_alice')
        res = self.client.get(reverse('api_choices'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('id_types', res.data)
        self.assertIn('jharsewa_types', res.data)
        self.assertIn('vaccine_choices', res.data)

    def test_managed_family_member_crud_and_tree(self):
        self._auth_as('api_alice')
        create_res = self.client.post(
            reverse('api-people-list'),
            {
                'name': 'Child One',
                'father_name': 'Ramesh Kumar',
                'mother_name': 'Alice Kumar',
                'phone': '9123456789',
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        child_id = create_res.data['id']

        tree_res = self.client.get(reverse('api_family_tree'))
        self.assertEqual(tree_res.status_code, status.HTTP_200_OK)
        self.assertTrue(any(c['id'] == child_id for c in tree_res.data['children']))

        # Own account person cannot be deleted by regular user
        own_del = self.client.delete(reverse('api-people-detail', args=[self.person1.pk]))
        self.assertEqual(own_del.status_code, status.HTTP_403_FORBIDDEN)

        # Managed member can be updated and deleted
        upd = self.client.patch(reverse('api-people-detail', args=[child_id]), {'phone': '9000000001'}, format='json')
        self.assertEqual(upd.status_code, status.HTTP_200_OK)
        self.assertEqual(upd.data['phone'], '9000000001')

        dele = self.client.delete(reverse('api-people-detail', args=[child_id]))
        self.assertEqual(dele.status_code, status.HTTP_204_NO_CONTENT)

    def test_identy_validation_upload_and_idor_protection(self):
        self._auth_as('api_alice')

        # Invalid Aadhaar fails
        bad = self.client.post(
            reverse('api-identies-list'),
            {'id_type': 'uida', 'cert_no': '12345'},
            format='json',
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid Aadhaar + PDF upload succeeds
        exp_soon = (timezone.localdate() + timedelta(days=10)).isoformat()
        good = self.client.post(
            reverse('api-identies-list'),
            {
                'id_type': 'uida',
                'cert_no': '1234 5678 9012',
                'expiry_date': exp_soon,
                'idcard': SimpleUploadedFile('aadhaar.pdf', b'%PDF-1.4 aadhaar', content_type='application/pdf'),
            },
            format='multipart',
        )
        self.assertEqual(good.status_code, status.HTTP_201_CREATED)
        self.assertEqual(good.data['cert_no'], '123456789012')
        self.assertEqual(good.data['masked_cert_no'], 'XXXX XXXX 9012')
        self.assertEqual(good.data['document_name'], 'aadhaar.pdf')
        identy_id = good.data['id']

        # Photo ID upload returns real image content-type and filename
        pan_photo = self.client.post(
            reverse('api-identies-list'),
            {
                'id_type': 'pan',
                'cert_no': 'ABCDE1234F',
                'idcard': SimpleUploadedFile('pan_photo.jpg', b'\xff\xd8\xff\xe0jpeg', content_type='image/jpeg'),
            },
            format='multipart',
        )
        self.assertEqual(pan_photo.status_code, status.HTTP_201_CREATED)
        self.assertEqual(pan_photo.data['document_name'], 'pan_photo.jpg')
        pan_dl = self.client.get(
            reverse('api_protected_document', args=['identy', pan_photo.data['id'], 'idcard']) + '?download=1'
        )
        self.assertEqual(pan_dl.status_code, status.HTTP_200_OK)
        self.assertEqual(pan_dl['Content-Type'], 'image/jpeg')
        self.assertIn('pan_photo.jpg', pan_dl['Content-Disposition'])

        # Duplicate Aadhaar blocked
        dup = self.client.post(
            reverse('api-identies-list'),
            {'id_type': 'uida', 'cert_no': '123456789012'},
            format='json',
        )
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)

        # Expiring alerts includes the new ID
        alerts = self.client.get(reverse('api_expiring_alerts'))
        self.assertEqual(alerts.status_code, status.HTTP_200_OK)
        self.assertEqual(len(alerts.data['alerts']), 1)

        # Protected document download works for owner
        doc_res = self.client.get(
            reverse('api_protected_document', args=['identy', identy_id, 'idcard']) + '?download=1'
        )
        self.assertEqual(doc_res.status_code, status.HTTP_200_OK)
        self.assertEqual(doc_res.content, b'%PDF-1.4 aadhaar')

        # ZIP export works for owner
        zip_res = self.client.get(reverse('api_person_export_zip', args=[self.person1.pk]))
        self.assertEqual(zip_res.status_code, status.HTTP_200_OK)
        with zipfile.ZipFile(io.BytesIO(zip_res.content), 'r') as zf:
            self.assertIn('summary.txt', zf.namelist())
            self.assertIn('identity/aadhaar.pdf', zf.namelist())

        # Activity log has entries
        act = self.client.get(reverse('api_activity_log'))
        self.assertEqual(act.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(act.data['logs']), 2)

        # IDOR: Bob cannot access Alice's person, identy, or document
        self._auth_as('api_bob')
        self.assertEqual(self.client.get(reverse('api-people-detail', args=[self.person1.pk])).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(reverse('api-identies-detail', args=[identy_id])).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post(
                reverse('api-identies-list'),
                {'person': self.person1.pk, 'id_type': 'pan', 'cert_no': 'ABCDE1234F'},
                format='json',
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(reverse('api_protected_document', args=['identy', identy_id, 'idcard'])).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_jharsewa_education_special_and_dashboard(self):
        self._auth_as('api_alice')

        jhar = self.client.post(
            reverse('api-jharsewa-list'),
            {
                'date_of_issue': '2024-01-10',
                'type': 'income',
                'cert_no': 'JHINC/2024/1',
                'token_no': 'TK99',
            },
            format='json',
        )
        self.assertEqual(jhar.status_code, status.HTTP_201_CREATED)

        edu = self.client.post(
            reverse('api-educations-list'),
            {
                'year_of_pass': '2021-06-01',
                'board': 'cbse',
                'exam_passed': '12',
                'roll_no': '554433',
                'cgpa_perc': 'percentage',
                'scored': '88.5',
            },
            format='json',
        )
        self.assertEqual(edu.status_code, status.HTTP_201_CREATED)

        sp = self.client.post(
            reverse('api-specials-list'),
            {
                'year_of_pass': '2025-05-15',
                'exam_passed': 'sem8',
                'specialisation': 'CSE',
                'cgpa_perc': 'CGPA',
                'scored': '8.9',
            },
            format='json',
        )
        self.assertEqual(sp.status_code, status.HTTP_201_CREATED)

        dash = self.client.get(reverse('api_my_dashboard'))
        self.assertEqual(dash.status_code, status.HTTP_200_OK)
        self.assertEqual(len(dash.data['jharsewa']), 1)
        self.assertEqual(len(dash.data['educations']), 1)
        self.assertEqual(len(dash.data['specials']), 1)
        self.assertEqual(dash.data['checklist_total'], 5)
