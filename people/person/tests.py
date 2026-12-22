import io
import tempfile
import zipfile
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import ActivityLog, Education, Identy, Jharsewa, LandPlot, LandRecord, Parent, Person, Special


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
        self.assertIn('Switch Family Member', html)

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

        # Invalid e-Shram UAN and APY PRAN (must be 12 digits)
        bad_eshram = self.client.post(
            reverse('identy'),
            {'id_type': 'eshram', 'cert_no': '12345', 'remark': 'bad'},
        )
        self.assertEqual(bad_eshram.status_code, 200)
        self.assertContains(bad_eshram, 'e-Shram UAN must be exactly 12 digits')

        bad_apy = self.client.post(
            reverse('identy'),
            {'id_type': 'apy', 'cert_no': '12345', 'remark': 'bad'},
        )
        self.assertEqual(bad_apy.status_code, 200)
        self.assertContains(bad_apy, 'APY PRAN must be exactly 12 digits')

        # Valid e-Shram UAN, APY PRAN (spaces/hyphens stripped), and 5paisa Partner Card
        good_eshram = self.client.post(
            reverse('identy'),
            {'id_type': 'eshram', 'cert_no': '1234-5678-9012', 'remark': 'e-Shram'},
        )
        self.assertRedirects(good_eshram, reverse('home'))
        self.assertTrue(Identy.objects.filter(person=self.person1, id_type='eshram', cert_no='123456789012').exists())

        good_apy = self.client.post(
            reverse('identy'),
            {'id_type': 'apy', 'cert_no': '5008 9753 0601', 'remark': 'APY'},
        )
        self.assertRedirects(good_apy, reverse('home'))
        self.assertTrue(Identy.objects.filter(person=self.person1, id_type='apy', cert_no='500897530601').exists())

        good_partner = self.client.post(
            reverse('identy'),
            {'id_type': '5paisa_partner', 'cert_no': '52654560', 'remark': '5paisa Partner'},
        )
        self.assertRedirects(good_partner, reverse('home'))
        self.assertTrue(Identy.objects.filter(person=self.person1, id_type='5paisa_partner', cert_no='52654560').exists())

    def test_duplicate_id_blocked_and_aadhaar_masked(self):
        self.client.force_login(self.user1)
        self.client.post(
            reverse('identy'),
            {'id_type': 'uida', 'cert_no': '987654321098', 'remark': 'Aadhaar'},
        )
        dup_resp = self.client.post(
            reverse('identy'),
            {'id_type': 'uida', 'cert_no': '9876 5432 1098', 'remark': 'Duplicate'},
        )
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, 'This ID number is already added for this member.')
        self.assertEqual(Identy.objects.filter(person=self.person1, id_type='uida').count(), 1)

        home_resp = self.client.get(reverse('home'))
        self.assertContains(home_resp, 'XXXX XXXX 1098')

    def test_file_type_and_size_validation(self):
        self.client.force_login(self.user1)

        bad_ext = SimpleUploadedFile('script.exe', b'MZ', content_type='application/octet-stream')
        resp_ext = self.client.post(
            reverse('identy'),
            {'id_type': 'passport', 'cert_no': 'A1234567', 'idcard': bad_ext},
        )
        self.assertEqual(resp_ext.status_code, 200)
        self.assertContains(resp_ext, 'Unsupported document format')

        oversized = SimpleUploadedFile('big.pdf', b'0' * (5 * 1024 * 1024 + 10), content_type='application/pdf')
        resp_size = self.client.post(
            reverse('identy'),
            {'id_type': 'passport', 'cert_no': 'A1234567', 'idcard': oversized},
        )
        self.assertEqual(resp_size.status_code, 200)
        self.assertContains(resp_size, 'File size must be under 5 MB')

    def test_protected_document_serving_and_idor(self):
        self.client.force_login(self.user1)
        jhar_doc_url = reverse('protected-document', args=['jharsewa', self.jhar1.pk, 'document'])
        ok_resp = self.client.get(jhar_doc_url + '?download=1')
        self.assertEqual(ok_resp.status_code, 200)
        self.assertEqual(ok_resp.content, b'%PDF-1.4 jhar content')
        self.assertIn('attachment;', ok_resp['Content-Disposition'])
        self.assertTrue(ActivityLog.objects.filter(user=self.user1, action='download').exists())

        self.client.force_login(self.user2)
        self.assertEqual(self.client.get(jhar_doc_url).status_code, 404)

    def test_special_crud_and_idor(self):
        self.client.force_login(self.user1)
        create_resp = self.client.post(
            reverse('special'),
            {
                'year_of_pass': '2024-05-01',
                'exam_passed': 'sem6',
                'specialisation': 'Computer Science',
                'cgpa_perc': 'CGPA',
                'scored': '8.9',
            },
        )
        self.assertRedirects(create_resp, reverse('home'))
        sp = Special.objects.get(person=self.person1, exam_passed='sem6')

        self.client.force_login(self.user2)
        self.assertEqual(self.client.get(reverse('specialupdate', args=[sp.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('special_del', args=[sp.pk])).status_code, 404)

        self.client.force_login(self.user1)
        upd_resp = self.client.post(
            reverse('specialupdate', args=[sp.pk]),
            {
                'year_of_pass': '2024-05-01',
                'exam_passed': 'sem6',
                'specialisation': 'CSE AI',
                'cgpa_perc': 'CGPA',
                'scored': '9.1',
            },
        )
        self.assertRedirects(upd_resp, reverse('home'))
        sp.refresh_from_db()
        self.assertEqual(sp.scored, '9.1')

        del_resp = self.client.post(reverse('special_del', args=[sp.pk]))
        self.assertRedirects(del_resp, reverse('home'))
        self.assertFalse(Special.objects.filter(pk=sp.pk).exists())

    def test_managed_family_member_and_family_tree(self):
        father = Parent.objects.create(name='Ramesh Kumar')
        mother = Parent.objects.create(name='Sunita Devi')
        self.person1.father = father
        self.person1.mother = mother
        self.person1.save()

        self.client.force_login(self.user1)
        add_resp = self.client.post(
            reverse('family-member-add'),
            {
                'name': 'Riya',
                'father': father.pk,
                'father_name': '',
                'mother': mother.pk,
                'mother_name': '',
                'phone': '8888888888',
            },
        )
        riya = Person.objects.get(managed_by=self.user1, name='Riya')
        self.assertRedirects(add_resp, reverse('person-detail', args=[riya.pk]))

        # Add identity card directly for managed member
        id_resp = self.client.post(
            reverse('identy') + f'?person={riya.pk}',
            {
                'person_id': riya.pk,
                'id_type': 'birth',
                'cert_no': 'BIRTH-2020-1',
                'remark': 'Birth cert',
            },
        )
        self.assertRedirects(id_resp, reverse('person-detail', args=[riya.pk]))
        self.assertTrue(Identy.objects.filter(person=riya, cert_no='BIRTH-2020-1').exists())

        # Tree shows parents and sibling Riya
        tree_resp = self.client.get(reverse('family-tree'))
        self.assertEqual(tree_resp.status_code, 200)
        self.assertContains(tree_resp, 'Ramesh Kumar')
        self.assertContains(tree_resp, 'Riya')

        # Other user cannot access managed member
        self.client.force_login(self.user2)
        self.assertEqual(self.client.get(reverse('person-detail', args=[riya.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('family-member-delete', args=[riya.pk])).status_code, 404)

    def test_expiry_alerts_search_print_zip_and_activity_log(self):
        today = timezone.localdate()
        Identy.objects.create(
            person=self.person1,
            id_type='dl',
            cert_no='JH0120200001234',
            expiry_date=today + timedelta(days=10),
        )
        self.client.force_login(self.user1)

        home_resp = self.client.get(reverse('home'))
        self.assertContains(home_resp, 'Document Expiry Alerts')
        self.assertContains(home_resp, 'Expiring Soon')
        self.assertContains(home_resp, 'Document Checklist')

        print_resp = self.client.get(reverse('person-print', args=[self.person1.pk]))
        self.assertEqual(print_resp.status_code, 200)
        self.assertContains(print_resp, 'Alice')
        self.assertContains(print_resp, 'ABCDE1234F')

        zip_resp = self.client.get(reverse('person-export-zip', args=[self.person1.pk]))
        self.assertEqual(zip_resp.status_code, 200)
        self.assertEqual(zip_resp['Content-Type'], 'application/zip')
        with zipfile.ZipFile(io.BytesIO(zip_resp.content), 'r') as zf:
            names = zf.namelist()
            self.assertIn('summary.txt', names)
            self.assertTrue(any(n.startswith('identity/') for n in names))
            self.assertTrue(any(n.startswith('certificates/') for n in names))

        act_resp = self.client.get(reverse('activity-log'))
        self.assertEqual(act_resp.status_code, 200)
        self.assertContains(act_resp, 'EXPORT')

        # Superuser search & filter
        self.client.force_login(self.admin)
        search_resp = self.client.get(reverse('persons') + '?q=Alice&filter=missing_aadhaar')
        self.assertEqual(search_resp.status_code, 200)
        self.assertContains(search_resp, 'Alice')
        self.assertNotContains(search_resp, 'Bob')

    def test_flutter_apk_download_link_rendered_when_configured(self):
        with override_settings(
            FLUTTER_APK_URL='https://example.com/family-digilocker.apk',
            FLUTTER_APP_VERSION='1.0.5',
            FLUTTER_APP_UPDATED_DATE='15 Dec 2026',
            FLUTTER_APP_UPDATED_TIME='03:03 PM IST',
            TUTORIAL_VIDEO_URL='https://youtu.be/ws_rcdSIyjA',
        ):
            index_resp = self.client.get(reverse('index'))
            self.assertEqual(index_resp.status_code, 200)
            self.assertContains(index_resp, 'v1.0.5')
            self.assertContains(index_resp, '15 Dec 2026, 03:03 PM IST')
            self.assertContains(index_resp, 'Manual image crop')
            self.assertContains(index_resp, 'https://example.com/family-digilocker.apk')
            self.assertContains(index_resp, 'https://example.com/family-digilocker.zip')
            self.assertContains(index_resp, 'Download APK in ZIP')
            self.assertContains(index_resp, 'https://youtu.be/ws_rcdSIyjA')
            self.assertContains(index_resp, 'https://www.youtube.com/embed/ws_rcdSIyjA')

            login_resp = self.client.get(reverse('login'))
            self.assertContains(login_resp, 'https://example.com/family-digilocker.apk')
            self.assertContains(login_resp, 'https://example.com/family-digilocker.zip')
            self.assertContains(login_resp, 'Download APK')
            self.assertContains(login_resp, 'Download APK (ZIP)')
            self.assertContains(login_resp, 'v1.0.5')
            self.assertContains(login_resp, '15 Dec 2026, 03:03 PM IST')
            self.assertContains(login_resp, 'https://youtu.be/ws_rcdSIyjA')

            register_resp = self.client.get(reverse('register'))
            self.assertContains(register_resp, 'https://youtu.be/ws_rcdSIyjA')

            self.client.force_login(self.user1)
            home_resp = self.client.get(reverse('home'))
            self.assertContains(home_resp, 'https://example.com/family-digilocker.apk')
            self.assertContains(home_resp, 'https://example.com/family-digilocker.zip')
            self.assertContains(home_resp, 'Download App (APK)')
            self.assertContains(home_resp, 'APK (ZIP)')
            self.assertContains(home_resp, 'Updated: 15 Dec 2026, 03:03 PM IST')
            self.assertContains(home_resp, 'https://youtu.be/ws_rcdSIyjA')

        with override_settings(
            FLUTTER_APK_URL='https://example.com/family-digilocker.apk',
            FLUTTER_APK_ZIP_URL='https://example.com/custom-apk-bundle.zip',
        ):
            custom_zip_resp = self.client.get(reverse('index'))
            self.assertContains(custom_zip_resp, 'https://example.com/custom-apk-bundle.zip')

    def test_web_reassign_owner_and_move_document_category(self):
        child = Person.objects.create(name='Aarav', managed_by=self.user1)
        self.client.force_login(self.user1)

        # Edit form allows changing Family Member and ID Type
        update_resp = self.client.post(
            reverse('idupdate', args=[self.identy1.pk]),
            {
                'person': child.pk,
                'id_type': 'voter_id',
                'cert_no': 'VOT555123',
                'remark': 'Moved to Aarav',
            },
        )
        self.assertRedirects(update_resp, reverse('person-detail', args=[child.pk]))
        self.identy1.refresh_from_db()
        self.assertEqual(self.identy1.person, child)
        self.assertEqual(self.identy1.id_type, 'voter_id')

        # Move document page renders and moves file across member & category
        move_url = reverse('move-document', args=['identy', self.identy1.pk, 'idcard'])
        get_resp = self.client.get(move_url)
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, 'Move / Change File Category')

        post_resp = self.client.post(
            move_url,
            {
                'target_person': self.person1.pk,
                'target_kind': 'jharsewa',
                'target_field': 'document',
                'jhar_type': 'income',
                'cert_no_jhar': 'JHINC/2026/99',
                'token_no': 'TOK99',
                'date_of_issue': '2026-03-01',
                'delete_source': '1',
            },
        )
        self.assertRedirects(post_resp, reverse('home'))
        self.assertFalse(Identy.objects.filter(pk=self.identy1.pk).exists())
        moved_jhar = Jharsewa.objects.get(person=self.person1, cert_no='JHINC/2026/99')
        with moved_jhar.document.open('rb') as f:
            self.assertEqual(f.read(), b'%PDF-1.4 test content')

        # Other user cannot access move-document for Alice's file
        self.client.force_login(self.user2)
        self.assertEqual(
            self.client.get(reverse('move-document', args=['jharsewa', moved_jhar.pk, 'document'])).status_code,
            404,
        )

    def test_web_dashboard_preview_supports_all_sections_and_real_format_detection(self):
        edu = Education.objects.create(
            person=self.person1,
            year_of_pass=date(2021, 6, 1),
            board='cbse',
            exam_passed='10',
            roll_no='12345',
            cgpa_perc='percentage',
            scored='92',
            marksheet=SimpleUploadedFile('tenth_marksheet.png', b'\x89PNG\r\n\x1a\npngdata', content_type='image/png'),
        )
        sp = Special.objects.create(
            person=self.person1,
            year_of_pass=date(2024, 6, 1),
            exam_passed='sem4',
            specialisation='CSE',
            cgpa_perc='CGPA',
            scored='8.7',
            admit=SimpleUploadedFile('sem4_admit.pdf', b'%PDF-1.4 admit', content_type='application/pdf'),
        )
        misnamed = Identy.objects.create(
            person=self.person1,
            id_type='voter_id',
            cert_no='VOT112233',
            idcard=SimpleUploadedFile('voter_misnamed.pdf', b'\xff\xd8\xff\xe0jpegdata', content_type='application/pdf'),
        )

        self.client.force_login(self.user1)
        home_resp = self.client.get(reverse('home'))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, reverse('protected-document', args=['education', edu.pk, 'marksheet']))
        self.assertContains(home_resp, reverse('protected-document', args=['special', sp.pk, 'admit']))
        self.assertContains(home_resp, 'detectPreviewFormat')

        # Web protected document endpoint sniffs real JPEG bytes even when stored as .pdf
        doc_resp = self.client.get(reverse('protected-document', args=['identy', misnamed.pk, 'idcard']))
        self.assertEqual(doc_resp.status_code, 200)
        self.assertEqual(doc_resp['Content-Type'], 'image/jpeg')
        self.assertEqual(doc_resp['X-Detected-Format'], 'image')

        # move-document recognizes actual image format for Profile Photo option
        move_resp = self.client.get(reverse('move-document', args=['identy', misnamed.pk, 'idcard']))
        self.assertEqual(move_resp.status_code, 200)
        self.assertContains(move_resp, 'Profile Photo')

    def test_add_wife_and_parents_links_spouse_and_family_tree(self):
        self.client.force_login(self.user1)

        # Adding Wife auto-links spouse bidirectionally
        wife_resp = self.client.post(
            reverse('family-member-add'),
            {
                'name': 'Sunita Devi',
                'relation': 'wife',
                'phone': '9123456789',
                'vaccine': 'CS2nd',
            },
        )
        wife = Person.objects.get(managed_by=self.user1, name='Sunita Devi')
        self.assertRedirects(wife_resp, reverse('person-detail', args=[wife.pk]))
        self.person1.refresh_from_db()
        wife.refresh_from_db()
        self.assertEqual(self.person1.spouse_id, wife.pk)
        self.assertEqual(wife.spouse_id, self.person1.pk)

        # Adding Father and Mother links them in primary user's Family Tree
        self.client.post(
            reverse('family-member-add'),
            {'name': 'Mohan Lal', 'relation': 'father', 'vaccine': 'unknown'},
        )
        self.client.post(
            reverse('family-member-add'),
            {'name': 'Kamla Devi', 'relation': 'mother', 'vaccine': 'unknown'},
        )
        father = Person.objects.get(managed_by=self.user1, name='Mohan Lal')
        mother = Person.objects.get(managed_by=self.user1, name='Kamla Devi')

        self.person1.refresh_from_db()
        self.assertEqual(str(self.person1.father), 'Mohan Lal')
        self.assertEqual(str(self.person1.mother), 'Kamla Devi')

        tree_resp = self.client.get(reverse('family-tree'))
        self.assertEqual(tree_resp.status_code, 200)
        self.assertContains(tree_resp, 'Sunita Devi')
        self.assertContains(tree_resp, 'Wife')
        self.assertContains(tree_resp, reverse('person-detail', args=[father.pk]))
        self.assertContains(tree_resp, reverse('person-detail', args=[mother.pk]))

    def test_convert_parent_to_person_and_person_to_parent_family_tree(self):
        legacy_dad = Parent.objects.create(name='Harish Chandra')
        self.person1.father = legacy_dad
        self.person1.save()
        sibling = Person.objects.create(name='Vikram', managed_by=self.user1, father=legacy_dad)

        self.client.force_login(self.user1)

        # 1. Convert Parent -> Person profile; both children auto-link and show in tree
        conv_resp = self.client.post(
            reverse('convert-parent-to-person', args=[legacy_dad.pk]),
            {'relation': 'father'},
        )
        dad_person = Person.objects.get(managed_by=self.user1, name='Harish Chandra')
        self.assertRedirects(conv_resp, reverse('family-tree-person', args=[dad_person.pk]))
        self.person1.refresh_from_db()
        sibling.refresh_from_db()
        self.assertEqual(self.person1.father_person_id, dad_person.pk)
        self.assertEqual(sibling.father_person_id, dad_person.pk)

        dad_tree = self.client.get(reverse('family-tree-person', args=[dad_person.pk]))
        self.assertEqual(dad_tree.status_code, 200)
        self.assertContains(dad_tree, 'Alice')
        self.assertContains(dad_tree, 'Vikram')

        # 2. Convert any Person -> Parent and link child directly
        child = Person.objects.create(name='Ananya', managed_by=self.user1)
        p2p_resp = self.client.post(
            reverse('convert-person-to-parent', args=[self.person1.pk]),
            {'role': 'father', 'child_ids': [str(child.pk)]},
        )
        self.assertRedirects(p2p_resp, reverse('family-tree-person', args=[self.person1.pk]))
        child.refresh_from_db()
        self.assertEqual(child.father_person_id, self.person1.pk)

        alice_tree = self.client.get(reverse('family-tree'))
        self.assertContains(alice_tree, 'Ananya')
        self.assertContains(alice_tree, 'Parent Enabled')

        # 3. IDOR: user2 cannot convert user1's Parent or Person
        self.client.force_login(self.user2)
        self.assertEqual(
            self.client.post(reverse('convert-parent-to-person', args=[legacy_dad.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse('convert-person-to-parent', args=[self.person1.pk])).status_code,
            404,
        )

    def test_gender_visual_tree_handover_and_mutual_family_connection(self):
        from .models import FamilyConnection, ProfileHandover

        # Set Alice's gender to female
        self.person1.gender = 'female'
        self.person1.save()

        # Alice creates a managed profile for Bob with documents & gender='male'
        self.client.force_login(self.user1)
        add_resp = self.client.post(
            reverse('family-member-add'),
            {
                'name': 'Bob Managed',
                'gender': 'male',
                'relation': 'husband',
                'phone': '9112233445',
                'vaccine': 'CS2nd',
            },
        )
        managed_bob = Person.objects.get(managed_by=self.user1, name='Bob Managed')
        self.assertRedirects(add_resp, reverse('person-detail', args=[managed_bob.pk]))
        self.assertEqual(managed_bob.gender, 'male')

        bob_pan = Identy.objects.create(
            person=managed_bob,
            id_type='pan',
            cert_no='BOBPP1234K',
            idcard=SimpleUploadedFile('bob_pan.pdf', b'%PDF-1.4 bob pan', content_type='application/pdf'),
        )

        # Visual Family Tree renders Male/Female styling & nodes
        tree_resp = self.client.get(reverse('family-tree'))
        self.assertEqual(tree_resp.status_code, 200)
        self.assertContains(tree_resp, 'ft-canvas')
        self.assertContains(tree_resp, 'ft-male')
        self.assertContains(tree_resp, 'ft-female')
        self.assertContains(tree_resp, 'Bob Managed')

        # Alice initiates handover to Bob's login
        ho_resp = self.client.post(
            reverse('family-member-handover', args=[managed_bob.pk]),
            {'target_username': 'bob', 'keep_connected': '1'},
        )
        self.assertRedirects(ho_resp, reverse('family-network'))
        handover = ProfileHandover.objects.get(from_user=self.user1, target_user=self.user2)

        # Bob logs in, sees handover, and accepts while adding Alice as his Wife (keeping docs private)
        self.client.force_login(self.user2)
        net_resp = self.client.get(reverse('family-network'))
        self.assertContains(net_resp, handover.claim_code)

        acc_resp = self.client.post(
            reverse('handover-accept', args=[handover.pk]),
            {'add_sender_as_relation': 'wife'},
        )
        self.assertRedirects(acc_resp, reverse('family-network'))

        # Managed record merged into Bob's own Person, documents transferred
        self.assertFalse(Person.objects.filter(pk=managed_bob.pk).exists())
        bob_pan.refresh_from_db()
        self.assertEqual(bob_pan.person_id, self.person2.pk)
        self.person2.refresh_from_db()
        self.assertEqual(self.person2.gender, 'male')
        self.assertEqual(self.person2.spouse_id, self.person1.pk)

        # Both appear in each other's Family Tree
        bob_tree = self.client.get(reverse('family-tree'))
        self.assertContains(bob_tree, 'Alice')
        self.assertContains(bob_tree, 'Connected @alice')

        # Whole-tree sharing: Bob adds his father, Alice adds their daughter; both appear in each other's visual tree
        bobs_dad = Person.objects.create(name='Rameshwar', managed_by=self.user2, relation='father', gender='male')
        self.person2.father_person = bobs_dad
        self.person2.save()
        alices_daughter = Person.objects.create(
            name='Riya',
            managed_by=self.user1,
            relation='daughter',
            gender='female',
            mother_person=self.person1,
            father_person=self.person2,
        )

        bob_tree_full = self.client.get(reverse('family-tree'))
        self.assertContains(bob_tree_full, 'Rameshwar')
        self.assertContains(bob_tree_full, 'Riya')

        self.client.force_login(self.user1)
        alice_tree_full = self.client.get(reverse('family-tree'))
        self.assertContains(alice_tree_full, 'Rameshwar')
        self.assertContains(alice_tree_full, 'Riya')

        # Privacy: Alice cannot view Bob's transferred PAN when Bob didn't share docs
        self.client.force_login(self.user1)
        self.assertEqual(self.client.get(reverse('person-detail', args=[self.person2.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('person-detail', args=[bobs_dad.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('pdf', args=[bob_pan.pk])).status_code, 404)

        # When Bob enables doc sharing on the connection, Alice can view read-only but cannot edit/delete
        conn = FamilyConnection.objects.get(status='accepted')
        self.client.force_login(self.user2)
        self.client.post(
            reverse('connection-toggle-docs', args=[conn.pk]),
            {'share_docs': '1', 'relation': 'wife'},
        )
        self.client.force_login(self.user1)
        shared_detail = self.client.get(reverse('person-detail', args=[self.person2.pk]))
        self.assertEqual(shared_detail.status_code, 200)
        self.assertContains(shared_detail, 'Read-only shared view')
        self.assertEqual(self.client.post(reverse('id_del', args=[bob_pan.pk])).status_code, 404)

    def test_web_create_member_login_allow_edit_and_import_mutual_member(self):
        from .models import FamilyConnection, FamilyMemberLink

        # 1. Alice creates a managed member (brother Rohit) with an ID card, then creates a login for him directly
        self.client.force_login(self.user1)
        rohit = Person.objects.create(
            name='Rohit',
            managed_by=self.user1,
            relation='brother',
            gender='male',
            phone='9888777666',
        )
        rohit_pan = Identy.objects.create(person=rohit, id_type='pan', cert_no='ROHIT5678L')

        cl_resp = self.client.post(
            reverse('family-member-create-login', args=[rohit.pk]),
            {
                'username': 'rohit_login',
                'email': 'rohit@example.com',
                'password': 'StrongPassword123!',
                'keep_connected': '1',
                'share_docs_with_creator': '1',
                'allow_edit_by_creator': '1',
            },
        )
        self.assertRedirects(cl_resp, reverse('family-network'))

        rohit_user = User.objects.get(username='rohit_login')
        rohit.refresh_from_db()
        self.assertEqual(rohit.django_username_id, rohit_user.pk)
        self.assertIsNone(rohit.managed_by_id)

        # Rohit can log in and see his own PAN card immediately
        self.client.force_login(rohit_user)
        self.assertContains(self.client.get(reverse('home')), '5678L')

        # 2. Because allow_edit_by_creator=1, Alice can update Rohit's profile & ID card
        self.client.force_login(self.user1)
        edit_resp = self.client.post(
            reverse('family-member-edit', args=[rohit.pk]),
            {'name': 'Rohit Kumar', 'gender': 'male', 'phone': '9000111222', 'vaccine': 'CS2nd'},
        )
        self.assertRedirects(edit_resp, reverse('person-detail', args=[rohit.pk]))
        rohit.refresh_from_db()
        self.assertEqual(rohit.name, 'Rohit Kumar')

        id_upd = self.client.post(
            reverse('idupdate', args=[rohit_pan.pk]),
            {'person': rohit.pk, 'id_type': 'pan', 'cert_no': 'ROHIT5678L', 'remark': 'Updated by Alice'},
        )
        self.assertRedirects(id_upd, reverse('person-detail', args=[rohit.pk]))
        rohit_pan.refresh_from_db()
        self.assertEqual(rohit_pan.remark, 'Updated by Alice')

        # 3. Rohit adds a child Aarav under his login, and Alice imports Aarav as her Nephew/Other Relative
        aarav = Person.objects.create(name='Aarav', managed_by=rohit_user, relation='son', gender='male', father_person=rohit)
        imp_resp = self.client.post(
            reverse('family-member-import'),
            {'person_id': aarav.pk, 'relation': 'other'},
        )
        self.assertRedirects(imp_resp, reverse('family-network'))
        self.assertTrue(FamilyMemberLink.objects.filter(user=self.user1, person=aarav, relation='other').exists())

        # Remove imported link cleanly
        link = FamilyMemberLink.objects.get(user=self.user1, person=aarav)
        self.client.post(reverse('family-member-import-remove', args=[link.pk]))
        self.assertFalse(FamilyMemberLink.objects.filter(pk=link.pk).exists())

    def test_edit_profile_succeeds_when_existing_image_missing_on_disk(self):
        self.person1.image = 'profile_images/missing_ephemeral_file.png'
        self.person1.save(update_fields=['image'])

        self.client.force_login(self.user1)
        resp = self.client.post(
            reverse('profile'),
            {
                'username': self.user1.username,
                'email': 'alice@example.com',
                'name': 'Alice',
                'gender': 'female',
                'vaccine': 'unknown',
            },
        )
        self.assertRedirects(resp, reverse('home'))
        self.person1.refresh_from_db()
        self.assertEqual(self.person1.gender, 'female')

        edit_resp = self.client.post(
            reverse('family-member-edit', args=[self.person1.pk]),
            {'name': 'Alice Updated', 'gender': 'female', 'vaccine': 'unknown'},
        )
        self.assertRedirects(edit_resp, reverse('home'))
        self.person1.refresh_from_db()
        self.assertEqual(self.person1.name, 'Alice Updated')

    def test_family_tree_places_children_under_parents_and_renders_grandchildren(self):
        dadaji = Person.objects.create(name='Hira Lal', managed_by=self.user1, relation='father', gender='male')
        dadi = Person.objects.create(name='Sumitra', managed_by=self.user1, relation='mother', gender='female')
        self.person1.gender = 'male'
        self.person1.father_person = dadaji
        self.person1.mother_person = dadi
        self.person1.save()

        wife = Person.objects.create(name='Priya', managed_by=self.user1, relation='wife', gender='female', spouse=self.person1)
        sib = Person.objects.create(
            name='Rohan',
            managed_by=self.user1,
            relation='brother',
            gender='male',
            father_person=dadaji,
            mother_person=dadi,
        )
        child = Person.objects.create(
            name='Vamika',
            managed_by=self.user1,
            relation='daughter',
            gender='female',
            father_person=self.person1,
            mother_person=wife,
        )

        self.client.force_login(self.user1)

        # 1. Focusing on middle generation nests Child under Alice & Priya inside .ft-subtree, separate from sibling
        alice_tree = self.client.get(reverse('family-tree'))
        self.assertEqual(alice_tree.status_code, 200)
        self.assertContains(alice_tree, 'Parents (Maa - Baap)')
        self.assertContains(alice_tree, 'Children of Alice')
        self.assertContains(alice_tree, child.name)
        self.assertContains(alice_tree, sib.name)
        self.assertNotContains(alice_tree, 'No spouse linked')

        # 2. Focusing on Dadaji auto-resolves co-parent Dadi as spouse and displays Grandchild Vamika under Alice & Priya
        dadaji_tree = self.client.get(reverse('family-tree-person', args=[dadaji.pk]))
        self.assertEqual(dadaji_tree.status_code, 200)
        self.assertContains(dadaji_tree, dadi.name)
        self.assertContains(dadaji_tree, self.person1.name)
        self.assertContains(dadaji_tree, wife.name)
        self.assertContains(dadaji_tree, child.name)
        self.assertContains(alice_tree, 'family-chart-payload')
        self.assertContains(alice_tree, 'Butterfly Graph')
        self.assertContains(alice_tree, 'Both-Side Siblings')

    def test_land_record_crud_move_print_and_zip_export(self):
        self.client.force_login(self.user1)

        doc = SimpleUploadedFile('deoghar.pdf', b'%PDF-1.4 land content', content_type='application/pdf')
        create_resp = self.client.post(
            reverse('land'),
            {
                'doc_type': 'register2',
                'district': 'Deoghar',
                'anchal': 'Deoghar',
                'mauza': 'Karnibagh',
                'khata_no': '37',
                'plot_no': '3.6',
                'area': '2000 sq ft',
                'receipt_or_ref': '618365',
                'record_date': '2010-08-07',
                'remark': 'Register-II copy',
                'document': doc,
            },
        )
        self.assertRedirects(create_resp, reverse('home'))
        lr = LandRecord.objects.get(person=self.person1, khata_no='37')
        self.assertEqual(lr.plot_no, '3.6')

        home_resp = self.client.get(reverse('home'))
        self.assertContains(home_resp, 'Land Records (1)')
        self.assertContains(home_resp, 'Karnibagh')

        print_resp = self.client.get(reverse('person-print', args=[self.person1.pk]))
        self.assertContains(print_resp, 'Land / Property Records')
        self.assertContains(print_resp, 'Deoghar / Deoghar / Karnibagh')

        doc_url = reverse('protected-document', args=['land', lr.pk, 'document'])
        self.assertEqual(self.client.get(doc_url).status_code, 200)

        zip_resp = self.client.get(reverse('person-export-zip', args=[self.person1.pk]))
        self.assertEqual(zip_resp.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
            names = zf.namelist()
            self.assertTrue(any(n.startswith('land_records/') for n in names))
            summary = zf.read('summary.txt').decode('utf-8')
            self.assertIn('=== Land / Property Records ===', summary)
            self.assertIn('Khata: 37', summary)

        # Update LandRecord
        update_resp = self.client.post(
            reverse('landupdate', args=[lr.pk]),
            {
                'person': self.person1.pk,
                'doc_type': 'khatiyan',
                'district': 'Deoghar',
                'anchal': 'Deoghar',
                'mauza': 'Karnibagh',
                'khata_no': '38',
                'plot_no': '4.0',
                'area': '2500 sq ft',
                'receipt_or_ref': '618366',
                'record_date': '2011-01-01',
                'remark': 'Updated khatiyan',
            },
        )
        self.assertRedirects(update_resp, reverse('home'))
        lr.refresh_from_db()
        self.assertEqual(lr.doc_type, 'khatiyan')
        self.assertEqual(lr.khata_no, '38')

        # Move an Identy document into LandRecord
        other_doc = SimpleUploadedFile('lagan.pdf', b'%PDF-1.4 lagan', content_type='application/pdf')
        ident = Identy.objects.create(person=self.person1, id_type='other', cert_no='LAGAN01', idcard=other_doc)
        move_resp = self.client.post(
            reverse('move-document', args=['identy', ident.pk, 'idcard']),
            {
                'target_person': self.person1.pk,
                'target_kind': 'land',
                'target_field': 'document',
                'land_doc_type': 'lagan',
                'district': 'Dumka',
                'khata_no': '12',
                'plot_no': '99',
                'delete_source': '1',
            },
        )
        self.assertRedirects(move_resp, reverse('home'))
        self.assertFalse(Identy.objects.filter(pk=ident.pk).exists())
        self.assertTrue(LandRecord.objects.filter(person=self.person1, doc_type='lagan', district='Dumka', khata_no='12').exists())

        # Delete LandRecord
        del_resp = self.client.post(reverse('land_del', args=[lr.pk]))
        self.assertRedirects(del_resp, reverse('home'))
        self.assertFalse(LandRecord.objects.filter(pk=lr.pk).exists())

    def test_land_record_co_owners_plot_breakdown_and_filtering(self):
        self.client.force_login(self.user1)
        co_owner = Person.objects.create(name='Brother Two', managed_by=self.user1, gender='male')
        map_doc = SimpleUploadedFile('naksha.pdf', b'%PDF-1.4 map', content_type='application/pdf')
        map_rec = LandRecord.objects.create(
            person=self.person1,
            doc_type='map',
            district='Deoghar',
            anchal='Sarwan',
            mauza='Bhalbinda',
            document=map_doc,
        )
        map_rec.co_owners.add(self.person1, co_owner)

        khatian_doc = SimpleUploadedFile('khatian.pdf', b'%PDF-1.4 khatian', content_type='application/pdf')
        khatian = LandRecord.objects.create(
            person=self.person1,
            doc_type='khatiyan',
            recorded_owners='Brother One, Brother Two',
            related_map=map_rec,
            district='Deoghar',
            anchal='Sarwan',
            mauza='Bhalbinda',
            khata_no='27',
            area='0.40 Acres',
            document=khatian_doc,
        )
        khatian.co_owners.add(self.person1, co_owner)
        LandPlot.objects.create(
            land_record=khatian,
            plot_no='81',
            land_name='Gharbari',
            land_class='Bari Awwal',
            area_text='0-19',
            area_decimals=19,
            possession_holder='Brother One',
            possession_person=self.person1,
            page_no=3,
        )
        LandPlot.objects.create(
            land_record=khatian,
            plot_no='84',
            land_name='Gharbari',
            land_class='Bari Awwal',
            area_text='0-21',
            area_decimals=21,
            possession_holder='Brother Two',
            possession_person=co_owner,
            page_no=3,
        )

        # Co-owner dashboard shows the shared LandRecord and plot breakdown
        co_dash = self.client.get(reverse('person-detail', args=[co_owner.pk]))
        self.assertEqual(co_dash.status_code, 200)
        self.assertContains(co_dash, 'Land Records (2)')
        self.assertContains(co_dash, '2 Plots Breakdown')

        # Detail view filters by holder and adds a new plot
        detail_url = reverse('land-detail', args=[khatian.pk])
        filtered = self.client.get(detail_url, {'holder': 'Brother Two'})
        self.assertEqual(filtered.status_code, 200)
        self.assertContains(filtered, 'Plot')
        self.assertContains(filtered, '84')
        self.assertNotContains(filtered, '<td><strong>81</strong></td>', html=False)

        add_plot = self.client.post(
            detail_url,
            {
                'plot_no': '85',
                'land_name': 'Gharbari',
                'land_class': 'Bari Doyam',
                'area_text': '0-16',
                'area_decimals': '16',
                'possession_holder': 'Ijmal (Joint)',
                'page_no': '3',
            },
        )
        self.assertRedirects(add_plot, detail_url)
        self.assertEqual(khatian.plots.count(), 3)

        # Interactive BhuNaksha map view works for both khatian and linked map record, and denies unauthorized users
        map_url = reverse('land-map', args=[khatian.pk])
        map_res = self.client.get(map_url, {'holder': 'Brother One'})
        self.assertEqual(map_res.status_code, 200)
        self.assertContains(map_res, 'bhalbinda_map.png')
        self.assertContains(map_res, 'Brother One')
        self.assertContains(map_res, '81')

        linked_map_res = self.client.get(reverse('land-map', args=[map_rec.pk]))
        self.assertEqual(linked_map_res.status_code, 200)
        self.assertContains(linked_map_res, 'bhalbinda_map.png')

        self.client.force_login(self.user2)
        self.assertEqual(self.client.get(map_url).status_code, 404)

    def test_seed_hasda_land_management_command_is_idempotent(self):
        from django.core.management import call_command

        call_command('seed_hasda_land', username=self.user1.username)
        rupo = Person.objects.get(managed_by=self.user1, name='Rupo Hasda')
        khatian = LandRecord.objects.get(person=rupo, doc_type='khatiyan')
        self.assertEqual(khatian.plots.count(), 71)
        self.assertEqual(khatian.plots.filter(possession_person=rupo).count(), 15)
        self.assertIsNotNone(khatian.related_map)

        # Second run does not duplicate records or plots
        call_command('seed_hasda_land', username=self.user1.username)
        self.assertEqual(Person.objects.filter(managed_by=self.user1, name='Rupo Hasda').count(), 1)
        self.assertEqual(LandRecord.objects.filter(person=rupo, doc_type='khatiyan').count(), 1)
        self.assertEqual(khatian.plots.count(), 71)

    def test_blood_group_and_deceased_status_web_flow(self):
        self.client.force_login(self.user1)

        # Validation rejects date_of_death before dob
        bad_resp = self.client.post(
            reverse('family-member-add'),
            {
                'name': 'Invalid Date Member',
                'dob': '1990-05-10',
                'date_of_death': '1980-01-01',
                'blood_group': 'O+',
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, 'Date of death cannot be earlier than date of birth.')

        # Entering date_of_death automatically marks person as deceased
        add_resp = self.client.post(
            reverse('family-member-add'),
            {
                'name': 'Grandpa Demo',
                'gender': 'male',
                'relation': 'grandfather',
                'dob': '1945-03-12',
                'blood_group': 'O+',
                'date_of_death': '2020-11-05',
            },
            follow=True,
        )
        self.assertEqual(add_resp.status_code, 200)
        gp = Person.objects.get(managed_by=self.user1, name='Grandpa Demo')
        self.assertEqual(gp.blood_group, 'O+')
        self.assertTrue(gp.is_deceased)
        self.assertEqual(gp.date_of_death.isoformat(), '2020-11-05')

        # Dashboard renders blood group and Late / Deceased badges
        self.assertContains(add_resp, 'O+')
        self.assertContains(add_resp, 'Late / Deceased')
        self.assertContains(add_resp, 'Nov. 5, 2020')

        # Print summary renders blood group and deceased info
        print_resp = self.client.get(reverse('person-print', args=[gp.pk]))
        self.assertEqual(print_resp.status_code, 200)
        self.assertContains(print_resp, 'Blood Group')
        self.assertContains(print_resp, 'O+')
        self.assertContains(print_resp, 'Deceased (Late)')

        # ZIP export summary includes blood group and status
        import io
        import zipfile

        zip_resp = self.client.get(reverse('person-export-zip', args=[gp.pk]))
        self.assertEqual(zip_resp.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(zip_resp.content), 'r') as zf:
            summary_txt = zf.read('summary.txt').decode('utf-8')
        self.assertIn('Blood Group: O+', summary_txt)
        self.assertIn('Status: Deceased (Late)', summary_txt)
        self.assertIn('Date of Death: 2020-11-05', summary_txt)

        # Family tree classic node and butterfly chart data include blood group & deceased
        tree_resp = self.client.get(reverse('family-tree-person', args=[gp.pk]))
        self.assertEqual(tree_resp.status_code, 200)
        self.assertContains(tree_resp, 'ft-deceased')
        self.assertContains(tree_resp, 'Late / Deceased')
        self.assertContains(tree_resp, 'O+')
        chart_node = next(n for n in tree_resp.context['chart_data']['nodes'] if n['id'] == str(gp.pk))
        self.assertEqual(chart_node['blood_group'], 'O+')
        self.assertTrue(chart_node['is_deceased'])
        self.assertEqual(chart_node['death_year'], '2020')

        # Superuser list view filters by deceased, living, and blood group (including unencoded +)
        admin_user = User.objects.create_superuser('admin_bg', 'a@example.com', 'pass12345')
        self.client.force_login(admin_user)
        dec_list = self.client.get(reverse('persons') + '?filter=deceased')
        self.assertContains(dec_list, 'Grandpa Demo')
        self.assertContains(dec_list, 'Late / Deceased')

        liv_list = self.client.get(reverse('persons') + '?filter=living')
        self.assertNotContains(liv_list, 'Grandpa Demo')

        bg_list = self.client.get(reverse('persons') + '?blood_group=O+')
        self.assertContains(bg_list, 'Grandpa Demo')
        bg_miss = self.client.get(reverse('persons') + '?blood_group=AB-')
        self.assertNotContains(bg_miss, 'Grandpa Demo')

    def test_direct_sibling_link_without_known_parents_web(self):
        self.client.force_login(self.user1)

        # Create Uganti Devi with no father/mother
        add_uganti = self.client.post(
            reverse('family-member-add'),
            {'name': 'Uganti Devi', 'gender': 'female', 'relation': 'grandmother'},
            follow=True,
        )
        self.assertEqual(add_uganti.status_code, 200)
        uganti = Person.objects.get(managed_by=self.user1, name='Uganti Devi')

        # Create Jilu Tudu and link directly as sibling via form (save_m2m verified)
        add_jilu = self.client.post(
            reverse('family-member-add'),
            {
                'name': 'Jilu Tudu',
                'gender': 'male',
                'relation': 'other',
                'siblings': [uganti.pk],
            },
            follow=True,
        )
        self.assertEqual(add_jilu.status_code, 200)
        jilu = Person.objects.get(managed_by=self.user1, name='Jilu Tudu')

        # Symmetrical link verified both ways with no parents set
        self.assertIn(jilu, uganti.siblings.all())
        self.assertIn(uganti, jilu.siblings.all())
        self.assertIsNone(uganti.father)
        self.assertIsNone(jilu.father)

        # Dashboard and print summary show sibling
        uganti_dash = self.client.get(reverse('person-detail', args=[uganti.pk]))
        self.assertContains(uganti_dash, 'Jilu Tudu')
        uganti_print = self.client.get(reverse('person-print', args=[uganti.pk]))
        self.assertContains(uganti_print, 'Jilu Tudu')

        # Family tree classic & butterfly chart group them under virtual "Parents Unknown"
        tree_resp = self.client.get(reverse('family-tree-person', args=[uganti.pk]))
        self.assertEqual(tree_resp.status_code, 200)
        self.assertIn(jilu, tree_resp.context['siblings'])
        nodes_by_id = {n['id']: n for n in tree_resp.context['chart_data']['nodes']}
        u_node = nodes_by_id[str(uganti.pk)]
        j_node = nodes_by_id[str(jilu.pk)]
        self.assertIsNotNone(u_node['fid'])
        self.assertEqual(u_node['fid'], j_node['fid'])
        self.assertTrue(nodes_by_id[u_node['fid']]['is_virtual_parent'])
        self.assertEqual(nodes_by_id[u_node['fid']]['name'], 'Parents Unknown')

    def test_birth_place_and_living_place_web_flow(self):
        self.client.force_login(self.user1)

        resp = self.client.post(
            reverse('family-member-add'),
            {
                'name': 'Place Demo Member',
                'gender': 'male',
                'birth_place': 'Bhalbinda, Deoghar',
                'living_place': 'Ranchi, Jharkhand',
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        member = Person.objects.get(managed_by=self.user1, name='Place Demo Member')
        self.assertEqual(member.birth_place, 'Bhalbinda, Deoghar')
        self.assertEqual(member.living_place, 'Ranchi, Jharkhand')

        # Dashboard, print summary, and family tree render places
        self.assertContains(resp, 'Bhalbinda, Deoghar')
        self.assertContains(resp, 'Ranchi, Jharkhand')
        print_resp = self.client.get(reverse('person-print', args=[member.pk]))
        self.assertContains(print_resp, 'Bhalbinda, Deoghar')
        self.assertContains(print_resp, 'Ranchi, Jharkhand')

        tree_resp = self.client.get(reverse('family-tree-person', args=[member.pk]))
        self.assertContains(tree_resp, 'Ranchi, Jharkhand')
        node = next(n for n in tree_resp.context['chart_data']['nodes'] if n['id'] == str(member.pk))
        self.assertEqual(node['birth_place'], 'Bhalbinda, Deoghar')
        self.assertEqual(node['living_place'], 'Ranchi, Jharkhand')

        # ZIP export summary includes places
        import io
        import zipfile

        zip_resp = self.client.get(reverse('person-export-zip', args=[member.pk]))
        with zipfile.ZipFile(io.BytesIO(zip_resp.content), 'r') as zf:
            summary_txt = zf.read('summary.txt').decode('utf-8')
        self.assertIn('Birth Place: Bhalbinda, Deoghar', summary_txt)
        self.assertIn('Living Place: Ranchi, Jharkhand', summary_txt)

        # Admin list search matches birth_place & living_place
        admin_user = User.objects.create_superuser('admin_place', 'ap@example.com', 'pass12345')
        self.client.force_login(admin_user)
        self.assertContains(self.client.get(reverse('persons') + '?q=Bhalbinda'), 'Place Demo Member')
        self.assertContains(self.client.get(reverse('persons') + '?q=Ranchi'), 'Place Demo Member')









