import tempfile
from datetime import date

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Education, Identy, Jharsewa, Parent, Person


class FamilyDigilockerSecurityAndViewsTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media.name)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)
        self.addCleanup(self.temp_media.cleanup)

        self.user1 = User.objects.create_user(username='alice', password='Password123!')
        self.user2 = User.objects.create_user(username='bob', password='Password123!')
        self.admin = User.objects.create_superuser(username='admin', email='admin@example.com', password='Password123!')

        self.person1 = self.user1.person
        self.person1.name = 'Alice'
        self.person1.save()

        self.person2 = self.user2.person
        self.person2.name = 'Bob'
        self.person2.save()

        self.identy1 = Identy.objects.create(
            person=self.person1,
            id_type='pan',
            cert_no='ABCDE1234F',
            remark='Alice PAN',
            idcard=SimpleUploadedFile('pan.pdf', b'%PDF-1.4 test content', content_type='application/pdf'),
        )
        self.jhar1 = Jharsewa.objects.create(
            person=self.person1,
            date_of_issue=date(2023, 1, 15),
            type='resident',
            cert_no='JHRC/2023/1',
            token_no='TOK123',
            document=SimpleUploadedFile('jhar.pdf', b'%PDF-1.4 jhar content', content_type='application/pdf'),
        )
        self.edu1 = Education.objects.create(
            person=self.person1,
            year_of_pass=date(2020, 5, 20),
            board='cbse',
            exam_passed='10',
            roll_no='1001',
            cgpa_perc='percentage',
            scored='92',
        )

    def test_anonymous_redirects_to_valid_login_url(self):
        protected_urls = [
            reverse('home'),
            reverse('profile'),
            reverse('identy'),
            reverse('jharsewa'),
            reverse('education'),
            reverse('persons'),
            reverse('person-detail', args=[self.person1.pk]),
            reverse('idupdate', args=[self.identy1.pk]),
            reverse('jharupdate', args=[self.jhar1.pk]),
            reverse('eduupdate', args=[self.edu1.pk]),
            reverse('id_del', args=[self.identy1.pk]),
            reverse('jhar_del', args=[self.jhar1.pk]),
            reverse('edu_del', args=[self.edu1.pk]),
            reverse('pdf', args=[self.identy1.pk]),
        ]
        login_url = reverse('login')
        for url in protected_urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, f'Expected redirect for {url}')
            self.assertTrue(
                response.url.startswith(login_url),
                f'Expected redirect to {login_url}, got {response.url} for {url}',
            )

    def test_login_and_logout_flow(self):
        response = self.client.post(reverse('login'), {'username': 'alice', 'password': 'Password123!'})
        self.assertRedirects(response, reverse('home'))

        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, 'Alice')

        logout_resp = self.client.post(reverse('logout'))
        self.assertRedirects(logout_resp, reverse('index'))

    def test_signal_recovers_if_person_missing(self):
        Person.objects.filter(django_username=self.user1).delete()
        self.user1.refresh_from_db()
        self.user1.first_name = 'AliceUpdated'
        self.user1.save()
        self.assertTrue(Person.objects.filter(django_username=self.user1).exists())

    def test_create_education_jharsewa_and_identy(self):
        self.client.force_login(self.user1)

        edu_resp = self.client.post(
            reverse('education'),
            {
                'year_of_pass': '2022-06-01',
                'board': 'JAC',
                'exam_passed': '12',
                'roll_no': '2002',
                'cgpa_perc': 'percentage',
                'scored': '88',
            },
        )
        self.assertRedirects(edu_resp, reverse('home'))
        self.assertTrue(Education.objects.filter(person=self.person1, roll_no='2002').exists())

        jhar_resp = self.client.post(
            reverse('jharsewa'),
            {
                'date_of_issue': '2024-02-01',
                'type': 'cast',
                'cert_no': 'JHCC/2024/9',
                'token_no': 'TOK999',
                'document': SimpleUploadedFile('caste.pdf', b'%PDF-1.4 caste', content_type='application/pdf'),
            },
        )
        self.assertRedirects(jhar_resp, reverse('home'))
        self.assertTrue(Jharsewa.objects.filter(person=self.person1, cert_no='JHCC/2024/9').exists())

        id_resp = self.client.post(
            reverse('identy'),
            {
                'id_type': 'voter_id',
                'cert_no': 'VOTER987',
                'remark': 'Voter card',
                'idcard': SimpleUploadedFile('voter.pdf', b'%PDF-1.4 voter', content_type='application/pdf'),
            },
        )
        self.assertRedirects(id_resp, reverse('home'))
        self.assertTrue(Identy.objects.filter(person=self.person1, cert_no='VOTER987').exists())

    def test_update_views_render_correct_forms_and_save(self):
        self.client.force_login(self.user1)

        jhar_get = self.client.get(reverse('jharupdate', args=[self.jhar1.pk]))
        self.assertEqual(jhar_get.status_code, 200)
        self.assertContains(jhar_get, 'JHRC/2023/1')

        edu_get = self.client.get(reverse('eduupdate', args=[self.edu1.pk]))
        self.assertEqual(edu_get.status_code, 200)
        self.assertContains(edu_get, '1001')

        edu_post = self.client.post(
            reverse('eduupdate', args=[self.edu1.pk]),
            {
                'year_of_pass': '2020-05-20',
                'board': 'cbse',
                'exam_passed': '10',
                'roll_no': '1001-REV',
                'cgpa_perc': 'percentage',
                'scored': '95',
            },
        )
        self.assertRedirects(edu_post, reverse('home'))
        self.edu1.refresh_from_db()
        self.assertEqual(self.edu1.roll_no, '1001-REV')
        self.assertEqual(self.edu1.person, self.person1)

    def test_idor_blocked_for_other_users(self):
        self.client.force_login(self.user2)

        blocked_get_urls = [
            reverse('person-detail', args=[self.person1.pk]),
            reverse('idupdate', args=[self.identy1.pk]),
            reverse('jharupdate', args=[self.jhar1.pk]),
            reverse('eduupdate', args=[self.edu1.pk]),
            reverse('id_del', args=[self.identy1.pk]),
            reverse('jhar_del', args=[self.jhar1.pk]),
            reverse('edu_del', args=[self.edu1.pk]),
            reverse('pdf', args=[self.identy1.pk]),
        ]
        for url in blocked_get_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 404, f'Expected 404 for {url}')

        # Verify POST delete/update by another user does not modify or delete Alice's records
        self.assertEqual(self.client.post(reverse('id_del', args=[self.identy1.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('jhar_del', args=[self.jhar1.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('edu_del', args=[self.edu1.pk])).status_code, 404)
        self.assertEqual(
            self.client.post(
                reverse('idupdate', args=[self.identy1.pk]),
                {'id_type': 'pan', 'cert_no': 'HIJACKED', 'remark': 'hacked'},
            ).status_code,
            404,
        )

        self.identy1.refresh_from_db()
        self.assertEqual(self.identy1.cert_no, 'ABCDE1234F')
        self.assertEqual(self.identy1.person, self.person1)
        self.assertTrue(Jharsewa.objects.filter(pk=self.jhar1.pk).exists())
        self.assertTrue(Education.objects.filter(pk=self.edu1.pk).exists())

    def test_person_list_requires_superuser(self):
        self.client.force_login(self.user1)
        self.assertEqual(self.client.get(reverse('persons')).status_code, 403)

        self.client.force_login(self.admin)
        resp = self.client.get(reverse('persons'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Alice')

        detail_resp = self.client.get(reverse('person-detail', args=[self.person1.pk]))
        self.assertEqual(detail_resp.status_code, 200)

    def test_pdf_view_serves_owner_and_404s_when_empty(self):
        self.client.force_login(self.user1)
        resp = self.client.get(reverse('pdf', args=[self.identy1.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        self.assertEqual(resp.content, b'%PDF-1.4 test content')

        empty_identy = Identy.objects.create(
            person=self.person1,
            id_type='uida',
            cert_no='123456789012',
            remark='No file',
        )
        missing_resp = self.client.get(reverse('pdf', args=[empty_identy.pk]))
        self.assertEqual(missing_resp.status_code, 404)

    def test_templates_render_balanced_tags_and_expected_links(self):
        # Anonymous pages
        for name in ('index', 'login', 'register'):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200)

        self.client.force_login(self.user1)

        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        html = home_resp.content.decode()
        self.assertIn('<title>Alice - Family Digilocker</title>', html)
        self.assertEqual(html.count('<td>'), html.count('</td>'))
        self.assertEqual(html.count('<th>'), html.count('</th>'))
        self.assertNotIn('<stong>', html)
        self.assertIn('PAN Card', html)
        self.assertIn('Residential / Domicile Certificate', html)
        self.assertIn('10th (Matric)', html)
        self.assertIn('CBSE', html)
        self.assertIn('Percentage (%)', html)

        detail_resp = self.client.get(reverse('person-detail', args=[self.person1.pk]))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, reverse('pdf', args=[self.identy1.pk]))
        self.assertContains(detail_resp, reverse('jharupdate', args=[self.jhar1.pk]))
        self.assertContains(detail_resp, reverse('eduupdate', args=[self.edu1.pk]))

        for url in (
            reverse('profile'),
            reverse('identy'),
            reverse('jharsewa'),
            reverse('education'),
            reverse('id_del', args=[self.identy1.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_register_and_profile_allow_typing_or_selecting_parents(self):
        existing_mother = Parent.objects.create(name='Sita Devi')

        reg_get = self.client.get(reverse('register'))
        self.assertEqual(reg_get.status_code, 200)
        self.assertContains(reg_get, 'father_name')
        self.assertContains(reg_get, 'mother_name')
        self.assertContains(reg_get, 'Sita Devi')

        # Register by typing new father_name and matching existing mother case-insensitively
        reg_post = self.client.post(
            reverse('register'),
            {
                'username': 'charlie',
                'email': 'charlie@example.com',
                'father': '',
                'father_name': 'Mohan Lal',
                'mother': '',
                'mother_name': 'sita devi',
                'password1': 'StrongPass987!',
                'password2': 'StrongPass987!',
            },
        )
        self.assertRedirects(reg_post, reverse('login'))

        charlie = User.objects.get(username='charlie')
        self.assertEqual(charlie.person.father.name, 'Mohan Lal')
        self.assertEqual(charlie.person.mother, existing_mother)
        self.assertEqual(Parent.objects.filter(name__iexact='sita devi').count(), 1)

        # Profile update can also type a new mother_name while keeping selected father
        self.client.force_login(charlie)
        prof_post = self.client.post(
            reverse('profile'),
            {
                'username': 'charlie',
                'email': 'charlie@example.com',
                'name': 'Charlie Kumar',
                'father': charlie.person.father.pk,
                'father_name': '',
                'mother': '',
                'mother_name': 'Radha Devi',
                'phone': '9999999999',
                'dob': '2000-01-01',
                'vaccine': 'CS1st',
            },
        )
        self.assertRedirects(prof_post, reverse('home'))
        charlie.person.refresh_from_db()
        self.assertEqual(charlie.person.father.name, 'Mohan Lal')
        self.assertEqual(charlie.person.mother.name, 'Radha Devi')

    def test_identity_number_validation_and_normalization(self):
        self.client.force_login(self.user1)

        # Invalid Aadhaar (not 12 digits)
        bad_aadhaar = self.client.post(
            reverse('identy'),
            {'id_type': 'uida', 'cert_no': '12345', 'remark': 'bad'},
        )
        self.assertEqual(bad_aadhaar.status_code, 200)
        self.assertContains(bad_aadhaar, 'Aadhaar number must be exactly 12 digits')
        self.assertFalse(Identy.objects.filter(person=self.person1, id_type='uida').exists())

        # Valid Aadhaar with spaces -> stored as 12 digits
        good_aadhaar = self.client.post(
            reverse('identy'),
            {'id_type': 'uida', 'cert_no': '2345 6789 0123', 'remark': 'Aadhaar'},
        )
        self.assertRedirects(good_aadhaar, reverse('home'))
        self.assertTrue(Identy.objects.filter(person=self.person1, id_type='uida', cert_no='234567890123').exists())

        # Invalid PAN format
        bad_pan = self.client.post(
            reverse('identy'),
            {'id_type': 'pan', 'cert_no': '12345ABCDE', 'remark': 'bad'},
        )
        self.assertEqual(bad_pan.status_code, 200)
        self.assertContains(bad_pan, 'PAN number must be 10 characters in the format AAAAA9999A')

        # Lowercase PAN -> normalized to uppercase
        good_pan = self.client.post(
            reverse('identy'),
            {'id_type': 'pan', 'cert_no': 'bcdef2345g', 'remark': 'PAN'},
        )
        self.assertRedirects(good_pan, reverse('home'))
        self.assertTrue(Identy.objects.filter(person=self.person1, id_type='pan', cert_no='BCDEF2345G').exists())

        # Invalid Voter ID
        bad_voter = self.client.post(
            reverse('identy'),
            {'id_type': 'voter_id', 'cert_no': 'AB!', 'remark': 'bad'},
        )
        self.assertEqual(bad_voter.status_code, 200)
        self.assertContains(bad_voter, 'Voter ID must be 6 to 20 letters/digits')



