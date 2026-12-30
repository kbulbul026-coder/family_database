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

from .models import Education, Identy, Jharsewa, LandPlot, LandRecord, Parent, Person, Special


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
        id_type_values = {item['value'] for item in res.data['id_types']}
        self.assertTrue({'eshram', 'apy', 'abha', 'apaar', '5paisa_partner'}.issubset(id_type_values))
        self.assertIn('jharsewa_types', res.data)
        self.assertIn('land_doc_types', res.data)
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

    def test_move_records_and_files_between_family_members_and_categories(self):
        self._auth_as('api_alice')
        child = Person.objects.create(name='Child Two', managed_by=self.user1)

        # Create an Identity card under Alice
        ident = Identy.objects.create(
            person=self.person1,
            id_type='other',
            cert_no='TMP-999',
            remark='Actually caste cert',
            idcard=SimpleUploadedFile('caste_scan.pdf', b'%PDF-1.4 caste scan', content_type='application/pdf'),
        )

        # 1. Move Identy to managed child & change id_type via PATCH
        patch_res = self.client.patch(
            reverse('api-identies-detail', args=[ident.pk]),
            {'person': child.pk, 'id_type': 'voter_id', 'cert_no': 'VOTER12345'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        ident.refresh_from_db()
        self.assertEqual(ident.person_id, child.pk)
        self.assertEqual(ident.id_type, 'voter_id')

        # Unauthorized PATCH reassignment to Bob must be rejected
        forbidden_patch = self.client.patch(
            reverse('api-identies-detail', args=[ident.pk]),
            {'person': self.person2.pk},
            format='json',
        )
        self.assertEqual(forbidden_patch.status_code, status.HTTP_403_FORBIDDEN)

        # 2. Move uploaded file from Identy (child) -> Jharsewa (Alice) and delete source
        move_res = self.client.post(
            reverse('api_move_document', args=['identy', ident.pk, 'idcard']),
            {
                'target_person': self.person1.pk,
                'target_kind': 'jharsewa',
                'target_field': 'document',
                'type': 'cast',
                'cert_no': 'JHCC/2026/77',
                'token_no': 'TOK77',
                'date_of_issue': '2026-01-15',
                'delete_source': True,
            },
            format='json',
        )
        self.assertEqual(move_res.status_code, status.HTTP_200_OK)
        self.assertEqual(move_res.data['target_kind'], 'jharsewa')
        self.assertEqual(move_res.data['target_person_id'], self.person1.pk)
        self.assertFalse(Identy.objects.filter(pk=ident.pk).exists())

        new_jhar = Jharsewa.objects.get(pk=move_res.data['target_id'])
        self.assertEqual(new_jhar.person_id, self.person1.pk)
        self.assertEqual(new_jhar.type, 'cast')
        with new_jhar.document.open('rb') as f:
            self.assertEqual(f.read(), b'%PDF-1.4 caste scan')

        # 3. Move Education admit -> marksheet on the same record
        edu = Education.objects.create(
            person=self.person1,
            year_of_pass=date(2020, 5, 1),
            board='cbse',
            exam_passed='10',
            roll_no='8877',
            cgpa_perc='percentage',
            scored='91',
            admit=SimpleUploadedFile('wrong_slot.pdf', b'%PDF-1.4 marksheet bytes', content_type='application/pdf'),
        )
        slot_move = self.client.post(
            reverse('api_move_document', args=['education', edu.pk, 'admit']),
            {
                'target_person': self.person1.pk,
                'target_kind': 'education',
                'target_field': 'marksheet',
                'target_record_id': edu.pk,
            },
            format='json',
        )
        self.assertEqual(slot_move.status_code, status.HTTP_200_OK)
        edu.refresh_from_db()
        self.assertFalse(bool(edu.admit.name))
        with edu.marksheet.open('rb') as f:
            self.assertEqual(f.read(), b'%PDF-1.4 marksheet bytes')

        # 4. IDOR: Bob cannot move Alice's Jharsewa file, nor move to Bob
        self._auth_as('api_bob')
        self.assertEqual(
            self.client.post(
                reverse('api_move_document', args=['jharsewa', new_jhar.pk, 'document']),
                {'target_person': self.person2.pk, 'target_kind': 'jharsewa'},
                format='json',
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_protected_document_sniffs_real_format_over_mismatched_extension(self):
        self._auth_as('api_alice')

        # JPEG bytes stored with a .pdf filename must be served as image/jpeg with .jpg disposition
        misnamed_photo = Identy.objects.create(
            person=self.person1,
            id_type='dl',
            cert_no='DL12345678',
            idcard=SimpleUploadedFile('dl_scan.pdf', b'\xff\xd8\xff\xe0\x00\x10JFIF', content_type='application/pdf'),
        )
        photo_resp = self.client.get(
            reverse('api_protected_document', args=['identy', misnamed_photo.pk, 'idcard'])
        )
        self.assertEqual(photo_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(photo_resp['Content-Type'], 'image/jpeg')
        self.assertEqual(photo_resp['X-Detected-Format'], 'image')
        self.assertIn('.jpg"', photo_resp['Content-Disposition'])

        # PDF bytes (even with leading whitespace) stored with a .jpg filename must be served as application/pdf
        misnamed_pdf = Identy.objects.create(
            person=self.person1,
            id_type='passport',
            cert_no='P9988776',
            idcard=SimpleUploadedFile('passport_photo.jpg', b'  \n%PDF-1.5 body', content_type='image/jpeg'),
        )
        pdf_resp = self.client.get(
            reverse('api_protected_document', args=['identy', misnamed_pdf.pk, 'idcard'])
        )
        self.assertEqual(pdf_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')
        self.assertEqual(pdf_resp['X-Detected-Format'], 'pdf')
        self.assertIn('.pdf"', pdf_resp['Content-Disposition'])

    def test_api_wife_and_parents_relationships_and_family_tree(self):
        self._auth_as('api_alice')

        choices_res = self.client.get(reverse('api_choices'))
        self.assertEqual(choices_res.status_code, status.HTTP_200_OK)
        rel_values = [item['value'] for item in choices_res.data['relation_choices']]
        self.assertIn('wife', rel_values)
        self.assertIn('father', rel_values)
        self.assertIn('mother', rel_values)

        wife_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Priya', 'relation': 'wife', 'phone': '9000011111'},
            format='json',
        )
        self.assertEqual(wife_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(wife_res.data['relation'], 'wife')
        self.assertEqual(wife_res.data['relation_display'], 'Wife')
        self.assertEqual(wife_res.data['spouse'], self.person1.pk)

        father_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Suresh', 'relation': 'father'},
            format='json',
        )
        self.assertEqual(father_res.status_code, status.HTTP_201_CREATED)
        mother_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Meena', 'relation': 'mother'},
            format='json',
        )
        self.assertEqual(mother_res.status_code, status.HTTP_201_CREATED)

        spouse_list = self.client.get(reverse('api-people-list') + '?filter=spouse')
        self.assertEqual(spouse_list.status_code, status.HTTP_200_OK)
        spouse_names = [p['name'] for p in spouse_list.data]
        self.assertIn('Priya', spouse_names)

        parents_list = self.client.get(reverse('api-people-list') + '?filter=parents')
        self.assertEqual(parents_list.status_code, status.HTTP_200_OK)
        parent_names = [p['name'] for p in parents_list.data]
        self.assertEqual(set(parent_names), {'Suresh', 'Meena'})

        tree_res = self.client.get(reverse('api_family_tree'))
        self.assertEqual(tree_res.status_code, status.HTTP_200_OK)
        self.assertEqual(tree_res.data['spouse']['name'], 'Priya')
        self.assertEqual(tree_res.data['father_person']['name'], 'Suresh')
        self.assertEqual(tree_res.data['mother_person']['name'], 'Meena')

    def test_api_convert_parent_to_person_and_person_to_parent(self):
        self._auth_as('api_alice')

        # 1. Parent -> Person conversion links related children
        legacy_mom = Parent.objects.create(name='Shanti Devi')
        self.person1.mother = legacy_mom
        self.person1.save()
        sister = Person.objects.create(name='Neha', managed_by=self.user1, mother=legacy_mom)

        conv_res = self.client.post(
            reverse('api_convert_parent_to_person', args=[legacy_mom.pk]),
            {'relation': 'mother'},
            format='json',
        )
        self.assertEqual(conv_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(conv_res.data['created'])
        mom_id = conv_res.data['person']['id']

        mom_tree = self.client.get(reverse('api_person_family_tree', args=[mom_id]))
        self.assertEqual(mom_tree.status_code, status.HTTP_200_OK)
        self.assertTrue(mom_tree.data['is_parent'])
        mom_children = {c['name'] for c in mom_tree.data['children']}
        self.assertEqual(mom_children, {self.person1.name, 'Neha'})

        # 2. Person -> Parent conversion and direct father_person child creation
        son = Person.objects.create(name='Kabir', managed_by=self.user1)
        p2p_res = self.client.post(
            reverse('api_convert_person_to_parent', args=[self.person1.pk]),
            {'role': 'father', 'child_ids': [son.pk]},
            format='json',
        )
        self.assertEqual(p2p_res.status_code, status.HTTP_200_OK)

        daughter_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Diya', 'relation': 'daughter', 'father_person': self.person1.pk},
            format='json',
        )
        self.assertEqual(daughter_res.status_code, status.HTTP_201_CREATED)

        alice_tree = self.client.get(reverse('api_family_tree'))
        self.assertEqual(alice_tree.status_code, status.HTTP_200_OK)
        alice_children = {c['name'] for c in alice_tree.data['children']}
        self.assertEqual(alice_children, {'Kabir', 'Diya'})

        daughter_tree = self.client.get(reverse('api_person_family_tree', args=[daughter_res.data['id']]))
        self.assertEqual(daughter_tree.data['father_person']['id'], self.person1.pk)

        # 3. IDOR: Bob cannot convert Alice's Parent or Person
        self._auth_as('api_bob')
        self.assertEqual(
            self.client.post(reverse('api_convert_parent_to_person', args=[legacy_mom.pk])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.post(reverse('api_convert_person_to_parent', args=[self.person1.pk])).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_api_gender_handover_claim_code_and_mutual_connection(self):
        # 1. Alice creates a managed member (relation='brother' auto-infers gender='male') + ID doc
        self._auth_as('api_alice')
        choices_res = self.client.get(reverse('api_choices'))
        self.assertEqual(choices_res.status_code, status.HTTP_200_OK)
        self.assertEqual([g['value'] for g in choices_res.data['gender_choices']], ['male', 'female', 'other'])

        self.client.patch(reverse('api_me'), {'gender': 'female'}, format='json')
        create_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Rohit Kumar', 'relation': 'brother', 'phone': '9001122334'},
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data['gender'], 'male')
        managed_id = create_res.data['id']

        id_res = self.client.post(
            reverse('api-identies-list'),
            {'person': managed_id, 'id_type': 'pan', 'cert_no': 'ROHIT1234P'},
            format='json',
        )
        self.assertEqual(id_res.status_code, status.HTTP_201_CREATED)
        ident_id = id_res.data['id']

        # Filter by gender
        males = self.client.get(reverse('api-people-list') + '?filter=male')
        self.assertTrue(any(p['id'] == managed_id for p in males.data))

        # 2. Alice creates an open handover with a claim code (no target_username)
        ho_res = self.client.post(
            reverse('api_handovers'),
            {'person_id': managed_id, 'keep_connected': True},
            format='json',
        )
        self.assertEqual(ho_res.status_code, status.HTTP_201_CREATED)
        claim_code = ho_res.data['claim_code']

        # 3. Bob claims using claim_code and adds Alice as his Sister
        self._auth_as('api_bob')
        claim_res = self.client.post(
            reverse('api_handover_claim'),
            {
                'claim_code': claim_code,
                'add_sender_as_relation': 'sister',
                'share_docs_with_sender': False,
            },
            format='json',
        )
        self.assertEqual(claim_res.status_code, status.HTTP_200_OK)
        self.assertEqual(claim_res.data['person']['gender'], 'male')
        self.assertEqual(claim_res.data['connection']['my_relation'], 'sister')

        # Bob now owns the PAN card; Alice appears in Bob's tree & people list
        bob_dash = self.client.get(reverse('api_my_dashboard'))
        self.assertTrue(any(i['id'] == ident_id for i in bob_dash.data['identies']))
        bob_tree = self.client.get(reverse('api_family_tree'))
        self.assertTrue(any(s['id'] == self.person1.pk for s in bob_tree.data['siblings']))

        # 4. Alice sees Bob in tree, cannot edit Bob or view Bob's private docs until Bob enables share_docs
        self._auth_as('api_alice')
        self.assertEqual(
            self.client.get(reverse('api_person_dashboard', args=[self.person2.pk])).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            self.client.patch(reverse('api-people-detail', args=[self.person2.pk]), {'name': 'Hacked'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # 5. Third user joins and sends a direct FamilyConnection request to Bob
        charlie = User.objects.create_user(username='api_charlie', email='c@example.com', password='Password123!')
        charlie.person.name = 'Charlie'
        charlie.person.gender = 'male'
        charlie.person.save()
        self._auth_as('api_charlie')
        req_res = self.client.post(
            reverse('api_connections'),
            {'username': 'api_bob', 'relation': 'son', 'share_docs': True},
            format='json',
        )
        self.assertEqual(req_res.status_code, status.HTTP_201_CREATED)
        conn_id = req_res.data['id']

        self._auth_as('api_bob')
        acc_res = self.client.post(
            reverse('api_connection_respond', args=[conn_id]),
            {'action': 'accept', 'relation': 'father', 'share_docs': False},
            format='json',
        )
        self.assertEqual(acc_res.status_code, status.HTTP_200_OK)
        self.assertEqual(acc_res.data['status'], 'accepted')

        bob_tree_after = self.client.get(reverse('api_family_tree'))
        self.assertEqual(bob_tree_after.data['father_person']['id'], charlie.person.pk)

        # Charlie can view Bob's dashboard? No (Bob set share_docs=False). Bob can view Charlie's? Yes (Charlie set share_docs=True).
        bob_views_charlie = self.client.get(reverse('api_person_dashboard', args=[charlie.person.pk]))
        self.assertEqual(bob_views_charlie.status_code, status.HTTP_200_OK)
        self.assertFalse(bob_views_charlie.data['can_edit'])

        # Disconnect cleanly
        del_res = self.client.delete(reverse('api_connection_detail', args=[conn_id]))
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)
        self.person2.refresh_from_db()
        self.assertIsNone(self.person2.father_person_id)

    def test_api_whole_family_tree_shared_between_two_logins(self):
        # Alice has daughter Maya & dad Suresh; Bob has son Aarav & mom Kamla
        suresh = Person.objects.create(name='Suresh', managed_by=self.user1, relation='father', gender='male')
        self.person1.father_person = suresh
        self.person1.gender = 'female'
        self.person1.save()
        maya = Person.objects.create(name='Maya', managed_by=self.user1, relation='daughter', gender='female', mother_person=self.person1)

        kamla = Person.objects.create(name='Kamla', managed_by=self.user2, relation='mother', gender='female')
        self.person2.mother_person = kamla
        self.person2.gender = 'male'
        self.person2.save()
        aarav = Person.objects.create(name='Aarav', managed_by=self.user2, relation='son', gender='male', father_person=self.person2)

        # Alice requests connection with Bob (share_tree=True by default)
        self._auth_as('api_alice')
        req = self.client.post(
            reverse('api_connections'),
            {'username': 'api_bob', 'relation': 'husband', 'share_docs': False, 'share_tree': True},
            format='json',
        )
        self.assertEqual(req.status_code, status.HTTP_201_CREATED)
        conn_id = req.data['id']

        self._auth_as('api_bob')
        acc = self.client.post(
            reverse('api_connection_respond', args=[conn_id]),
            {'action': 'accept', 'relation': 'wife', 'share_docs': False, 'share_tree': True},
            format='json',
        )
        self.assertEqual(acc.status_code, status.HTTP_200_OK)
        self.assertTrue(acc.data['i_share_tree'])
        self.assertTrue(acc.data['they_share_tree'])

        # Bob's tree includes Alice, Alice's father (spouse_father_person), and Alice's daughter Maya alongside Aarav
        bob_tree = self.client.get(reverse('api_family_tree'))
        self.assertEqual(bob_tree.status_code, status.HTTP_200_OK)
        self.assertEqual(bob_tree.data['spouse']['id'], self.person1.pk)
        self.assertEqual(bob_tree.data['spouse_father_person']['id'], suresh.pk)
        bob_child_ids = {c['id'] for c in bob_tree.data['children']}
        self.assertEqual(bob_child_ids, {aarav.pk, maya.pk})

        # Alice's tree includes Bob, Bob's mother (spouse_mother_person), and Aarav alongside Maya
        self._auth_as('api_alice')
        alice_tree = self.client.get(reverse('api_family_tree'))
        self.assertEqual(alice_tree.data['spouse']['id'], self.person2.pk)
        self.assertEqual(alice_tree.data['spouse_mother_person']['id'], kamla.pk)
        alice_child_ids = {c['id'] for c in alice_tree.data['children']}
        self.assertEqual(alice_child_ids, {aarav.pk, maya.pk})

        # Turning off share_tree on Bob's side hides Bob's managed members from Alice while keeping Bob connected
        self._auth_as('api_bob')
        self.client.patch(reverse('api_connection_detail', args=[conn_id]), {'share_tree': False}, format='json')
        self._auth_as('api_alice')
        alice_tree_limited = self.client.get(reverse('api_family_tree'))
        self.assertIsNone(alice_tree_limited.data['spouse_mother_person'])
        self.assertEqual({c['id'] for c in alice_tree_limited.data['children']}, {maya.pk})

    def test_api_create_member_login_allow_edit_and_import_mutual_member(self):
        # 1. Alice creates managed daughter Meera with an ID, then creates Meera's login directly
        self._auth_as('api_alice')
        meera_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Meera', 'relation': 'daughter', 'gender': 'female'},
            format='json',
        )
        self.assertEqual(meera_res.status_code, status.HTTP_201_CREATED)
        meera_id = meera_res.data['id']

        id_res = self.client.post(
            reverse('api-identies-list'),
            {'person': meera_id, 'id_type': 'pan', 'cert_no': 'MEERA1234F'},
            format='json',
        )
        self.assertEqual(id_res.status_code, status.HTTP_201_CREATED)
        pan_id = id_res.data['id']

        login_res = self.client.post(
            reverse('api_create_member_login', args=[meera_id]),
            {
                'username': 'meera_login',
                'password': 'StrongPassword123!',
                'email': 'meera@example.com',
                'keep_connected': True,
                'allow_edit_by_creator': True,
                'share_docs_with_creator': True,
            },
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(login_res.data['user']['username'], 'meera_login')
        self.assertEqual(login_res.data['person']['id'], meera_id)
        self.assertTrue(login_res.data['connection']['they_allow_edit'])

        # 2. Meera logs in and adds her husband Karan
        self._auth_as('meera_login', password='StrongPassword123!')
        meera_dash = self.client.get(reverse('api_my_dashboard'))
        self.assertTrue(any(i['id'] == pan_id for i in meera_dash.data['identies']))
        karan_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Karan', 'relation': 'husband', 'gender': 'male'},
            format='json',
        )
        self.assertEqual(karan_res.status_code, status.HTTP_201_CREATED)
        karan_id = karan_res.data['id']

        # 3. Alice (with allow_edit_by_creator=True) can update Meera's profile & PAN, AND import Karan as her relation
        self._auth_as('api_alice')
        upd_meera = self.client.patch(
            reverse('api-people-detail', args=[meera_id]),
            {'phone': '9111222333'},
            format='json',
        )
        self.assertEqual(upd_meera.status_code, status.HTTP_200_OK)
        self.assertEqual(upd_meera.data['phone'], '9111222333')
        self.assertTrue(upd_meera.data['can_edit'])
        self.assertFalse(upd_meera.data['can_delete'])

        upd_pan = self.client.patch(
            reverse('api-identies-detail', args=[pan_id]),
            {'remark': 'Verified by Mom'},
            format='json',
        )
        self.assertEqual(upd_pan.status_code, status.HTTP_200_OK)
        self.assertEqual(upd_pan.data['remark'], 'Verified by Mom')

        imp_list = self.client.get(reverse('api_imported_members'))
        self.assertTrue(any(m['id'] == karan_id for m in imp_list.data['available_to_import']))
        imp_res = self.client.post(
            reverse('api_imported_members'),
            {'person_id': karan_id, 'relation': 'other'},
            format='json',
        )
        self.assertEqual(imp_res.status_code, status.HTTP_201_CREATED)
        link_id = imp_res.data['id']

        people_after = self.client.get(reverse('api-people-list'))
        karan_item = next(p for p in people_after.data if p['id'] == karan_id)
        self.assertTrue(karan_item['is_imported'])
        self.assertEqual(karan_item['connection_relation'], 'other')

        # 4. Meera revokes allow_edit -> Alice can no longer edit Meera
        conn_id = login_res.data['connection']['id']
        self._auth_as('meera_login', password='StrongPassword123!')
        self.client.patch(reverse('api_connection_detail', args=[conn_id]), {'allow_edit': False}, format='json')
        self._auth_as('api_alice')
        self.assertEqual(
            self.client.patch(reverse('api-people-detail', args=[meera_id]), {'phone': '000'}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Clean up import link
        self.assertEqual(
            self.client.delete(reverse('api_imported_member_delete', args=[link_id])).status_code,
            status.HTTP_204_NO_CONTENT,
        )

    def test_api_family_tree_returns_co_parent_and_child_families_grandchildren(self):
        self._auth_as('api_alice')
        dad = Person.objects.create(name='Hira Lal', managed_by=self.user1, relation='father', gender='male')
        mom = Person.objects.create(name='Sumitra', managed_by=self.user1, relation='mother', gender='female')
        self.person1.father_person = dad
        self.person1.mother_person = mom
        self.person1.gender = 'male'
        self.person1.save()

        wife = Person.objects.create(name='Bulbul', managed_by=self.user1, relation='wife', gender='female', spouse=self.person1)
        grandchild = Person.objects.create(
            name='Vamika',
            managed_by=self.user1,
            relation='daughter',
            gender='female',
            father_person=self.person1,
            mother_person=wife,
        )

        dad_tree = self.client.get(reverse('api_person_family_tree', args=[dad.pk]))
        self.assertEqual(dad_tree.status_code, status.HTTP_200_OK)
        self.assertEqual(dad_tree.data['spouse']['id'], mom.pk)
        alice_cf = next(cf for cf in dad_tree.data['child_families'] if cf['person']['id'] == self.person1.pk)
        self.assertEqual(alice_cf['spouse']['id'], wife.pk)
        self.assertEqual([gc['id'] for gc in alice_cf['children']], [grandchild.pk])

    def test_api_family_tree_chart_flat_json_both_sides_and_descendants(self):
        self._auth_as('api_alice')
        self.person1.gender = 'male'
        h_dad = Person.objects.create(name='H Dad', managed_by=self.user1, relation='father', gender='male')
        h_mom = Person.objects.create(name='H Mom', managed_by=self.user1, relation='mother', gender='female')
        self.person1.father_person = h_dad
        self.person1.mother_person = h_mom
        w_dad = Person.objects.create(name='W Dad', managed_by=self.user1, gender='male')
        w_mom = Person.objects.create(name='W Mom', managed_by=self.user1, gender='female')
        wife = Person.objects.create(
            name='Wife Priya',
            managed_by=self.user1,
            relation='wife',
            gender='female',
            spouse=self.person1,
            father_person=w_dad,
            mother_person=w_mom,
        )
        self.person1.spouse = wife
        self.person1.save()

        h_sister = Person.objects.create(
            name='H Sister',
            managed_by=self.user1,
            relation='sister',
            gender='female',
            father_person=h_dad,
            mother_person=h_mom,
        )
        w_brother = Person.objects.create(
            name='W Brother',
            managed_by=self.user1,
            gender='male',
            father_person=w_dad,
            mother_person=w_mom,
        )
        child = Person.objects.create(
            name='Child Aarav',
            managed_by=self.user1,
            relation='son',
            gender='male',
            father_person=self.person1,
            mother_person=wife,
        )
        grandchild = Person.objects.create(
            name='Grandchild Ira',
            managed_by=self.user1,
            gender='female',
            father_person=child,
        )

        res = self.client.get(reverse('api_family_tree_chart'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['main_id'], str(self.person1.pk))
        self.assertEqual(res.data['spouse_id'], str(wife.pk))

        nodes_by_id = {n['id']: n for n in res.data['nodes']}
        self.assertEqual(nodes_by_id[str(self.person1.pk)]['side'], 'self')
        self.assertEqual(nodes_by_id[str(wife.pk)]['side'], 'spouse')
        self.assertEqual(nodes_by_id[str(h_dad.pk)]['side'], 'husband_side')
        self.assertEqual(nodes_by_id[str(h_sister.pk)]['side'], 'husband_side')
        self.assertEqual(nodes_by_id[str(w_dad.pk)]['side'], 'wife_side')
        self.assertEqual(nodes_by_id[str(w_brother.pk)]['side'], 'wife_side')
        self.assertEqual(nodes_by_id[str(child.pk)]['side'], 'descendant')
        self.assertEqual(nodes_by_id[str(grandchild.pk)]['side'], 'descendant')

        # Flat keys and reciprocal rels match family-chart requirements
        child_node = nodes_by_id[str(child.pk)]
        self.assertEqual(child_node['fid'], str(self.person1.pk))
        self.assertEqual(child_node['mid'], str(wife.pk))
        self.assertIn(str(child.pk), nodes_by_id[str(self.person1.pk)]['rels']['children'])
        self.assertIn(str(wife.pk), nodes_by_id[str(self.person1.pk)]['pids'])
        self.assertIn(str(self.person1.pk), nodes_by_id[str(wife.pk)]['rels']['spouses'])

    def test_land_record_api_crud_dashboard_and_move(self):
        self._auth_as('api_alice')
        doc = SimpleUploadedFile('register2.pdf', b'%PDF-1.4 reg2', content_type='application/pdf')
        create_res = self.client.post(
            reverse('api-land-records-list'),
            {
                'person': self.person1.pk,
                'doc_type': 'register2',
                'district': 'Deoghar',
                'anchal': 'Deoghar',
                'mauza': 'Karnibagh',
                'khata_no': '37',
                'plot_no': '3.6',
                'area': '2000 sq ft',
                'receipt_or_ref': '618365',
                'record_date': '2010-08-07',
                'remark': 'Register II',
                'document': doc,
            },
            format='multipart',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        land_id = create_res.data['id']
        self.assertEqual(create_res.data['doc_type_display'], 'Register-II (Jamabandi)')

        dash_res = self.client.get(reverse('api_my_dashboard'))
        self.assertEqual(dash_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(dash_res.data['land_records']), 1)
        self.assertEqual(dash_res.data['land_records'][0]['khata_no'], '37')

        # Add plot + co-owner and verify owner_summary & shared visibility on co-owner dashboard
        co_owner = Person.objects.create(name='Co Owner', managed_by=self.user1)
        lr_obj = LandRecord.objects.get(pk=land_id)
        lr_obj.co_owners.add(co_owner)
        LandPlot.objects.create(
            land_record=lr_obj,
            plot_no='3.6',
            land_name='Register Plot',
            land_class='Bari',
            area_text='0-20',
            area_decimals=20,
            possession_holder='Co Owner',
            possession_person=co_owner,
        )
        co_dash = self.client.get(reverse('api_person_dashboard', args=[co_owner.pk]))
        self.assertEqual(co_dash.status_code, status.HTTP_200_OK)
        self.assertEqual(len(co_dash.data['land_records']), 1)
        self.assertEqual(co_dash.data['land_records'][0]['plots'][0]['plot_no'], '3.6')
        self.assertEqual(co_dash.data['land_records'][0]['owner_summary'][0]['holder'], 'Co Owner')

        # BhuNaksha map data API returns plot payload and rejects unauthorized user
        lr_obj.mauza = 'Bhalbinda'
        lr_obj.save(update_fields=['mauza'])
        LandPlot.objects.create(
            land_record=lr_obj,
            plot_no='81',
            land_name='Gharbari',
            land_class='Bari Awwal',
            area_text='0-19',
            area_decimals=19,
            possession_holder='Rupo Hasda',
        )
        map_api_url = reverse('api_land_map_data', args=[lr_obj.pk])
        map_res = self.client.get(map_api_url)
        self.assertEqual(map_res.status_code, status.HTTP_200_OK)
        self.assertTrue(map_res.data['has_cadastral_map'])
        plot_81 = next(p for p in map_res.data['plots'] if p['plot_no'] == '81')
        self.assertIsNotNone(plot_81['polygon'])
        self.assertIsNotNone(plot_81['center'])

        self.client.force_authenticate(user=self.user2)
        self.assertEqual(self.client.get(map_api_url).status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(user=self.user1)

        patch_res = self.client.patch(
            reverse('api-land-records-detail', args=[land_id]),
            {'area': '2200 sq ft'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['area'], '2200 sq ft')

        # Move LandRecord document to a managed member
        child = Person.objects.create(name='Managed Child', managed_by=self.user1)
        move_res = self.client.post(
            reverse('api_move_document', args=['land', land_id, 'document']),
            {
                'target_person': child.pk,
                'target_kind': 'land',
                'target_field': 'document',
                'doc_type': 'khatiyan',
                'district': 'Dumka',
                'delete_source': True,
            },
            format='json',
        )
        self.assertEqual(move_res.status_code, status.HTTP_200_OK)
        lr = LandRecord.objects.get(pk=land_id)
        self.assertEqual(lr.person_id, child.pk)
        self.assertEqual(lr.doc_type, 'khatiyan')
        self.assertEqual(lr.district, 'Dumka')

        del_res = self.client.delete(reverse('api-land-records-detail', args=[land_id]))
        self.assertEqual(del_res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(LandRecord.objects.filter(pk=land_id).exists())

    def test_api_blood_group_and_deceased_status(self):
        self._auth_as('api_alice')

        # Choices include blood_group_choices
        choices_res = self.client.get(reverse('api_choices'))
        self.assertEqual(choices_res.status_code, status.HTTP_200_OK)
        bg_values = [item['value'] for item in choices_res.data['blood_group_choices']]
        self.assertIn('O+', bg_values)
        self.assertIn('AB-', bg_values)

        # Reject date_of_death earlier than dob
        bad_res = self.client.post(
            reverse('api-people-list'),
            {
                'name': 'Bad Dates',
                'dob': '1990-01-01',
                'date_of_death': '1985-01-01',
                'blood_group': 'B+',
            },
            format='json',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Creating with date_of_death auto-sets is_deceased=True
        create_res = self.client.post(
            reverse('api-people-list'),
            {
                'name': 'Late Ancestor',
                'gender': 'male',
                'relation': 'grandfather',
                'dob': '1940-04-01',
                'blood_group': 'AB+',
                'date_of_death': '2018-09-15',
            },
            format='json',
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        pid = create_res.data['id']
        self.assertEqual(create_res.data['blood_group'], 'AB+')
        self.assertEqual(create_res.data['blood_group_display'], 'AB+')
        self.assertTrue(create_res.data['is_deceased'])
        self.assertEqual(create_res.data['date_of_death'], '2018-09-15')

        # Patch living member blood group
        patch_res = self.client.patch(
            reverse('api_me'),
            {'blood_group': 'O-'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['person']['blood_group'], 'O-')

        # Filters: deceased, living, blood_group (including unencoded +)
        dec_res = self.client.get(reverse('api-people-list') + '?filter=deceased')
        self.assertEqual([p['id'] for p in dec_res.data], [pid])

        liv_res = self.client.get(reverse('api-people-list') + '?filter=living')
        self.assertNotIn(pid, [p['id'] for p in liv_res.data])

        bg_res = self.client.get(reverse('api-people-list') + '?blood_group=AB+')
        self.assertEqual([p['id'] for p in bg_res.data], [pid])

        bg_me = self.client.get(reverse('api-people-list') + '?blood_group=O-')
        self.assertEqual([p['id'] for p in bg_me.data], [self.person1.pk])

        # Family chart payload exposes blood_group & deceased fields
        chart_res = self.client.get(reverse('api_family_tree_chart'))
        self.assertEqual(chart_res.status_code, status.HTTP_200_OK)
        node = next(n for n in chart_res.data['nodes'] if n['id'] == str(pid))
        self.assertEqual(node['blood_group'], 'AB+')
        self.assertTrue(node['is_deceased'])
        self.assertEqual(node['death_year'], '2018')
        self.assertEqual(node['data']['blood_group'], 'AB+')
        self.assertTrue(node['data']['is_deceased'])

    def test_api_direct_sibling_link_without_parents(self):
        self._auth_as('api_alice')

        u_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Uganti Devi', 'gender': 'female', 'relation': 'grandmother'},
            format='json',
        )
        self.assertEqual(u_res.status_code, status.HTTP_201_CREATED)
        u_id = u_res.data['id']

        j_res = self.client.post(
            reverse('api-people-list'),
            {'name': 'Jilu Tudu', 'gender': 'male', 'relation': 'other', 'siblings': [u_id]},
            format='json',
        )
        self.assertEqual(j_res.status_code, status.HTTP_201_CREATED)
        j_id = j_res.data['id']
        self.assertEqual(j_res.data['siblings'], [u_id])
        self.assertEqual(j_res.data['sibling_names'], ['Uganti Devi'])

        # Symmetrical read on Uganti
        u_get = self.client.get(reverse('api-people-detail', args=[u_id]))
        self.assertEqual(u_get.data['siblings'], [j_id])
        self.assertEqual(u_get.data['sibling_names'], ['Jilu Tudu'])

        # Family tree API returns sibling directly even without parents
        tree_res = self.client.get(reverse('api_person_family_tree', args=[u_id]))
        self.assertEqual(tree_res.status_code, status.HTTP_200_OK)
        self.assertIn(j_id, [s['id'] for s in tree_res.data['siblings']])

        # Chart API groups both under shared virtual parent node
        chart_res = self.client.get(reverse('api_person_family_tree_chart', args=[u_id]))
        self.assertEqual(chart_res.status_code, status.HTTP_200_OK)
        nodes = {n['id']: n for n in chart_res.data['nodes']}
        self.assertIsNotNone(nodes[str(u_id)]['fid'])
        self.assertEqual(nodes[str(u_id)]['fid'], nodes[str(j_id)]['fid'])
        shared = nodes[nodes[str(u_id)]['fid']]
        self.assertTrue(shared['is_virtual_parent'])
        self.assertIn(str(u_id), shared['rels']['children'])
        self.assertIn(str(j_id), shared['rels']['children'])

        # IDOR protection: cannot link another user's person as sibling
        bad_res = self.client.patch(
            reverse('api-people-detail', args=[u_id]),
            {'siblings': [self.person2.pk]},
            format='json',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_api_birth_place_and_living_place(self):
        self._auth_as('api_alice')

        res = self.client.post(
            reverse('api-people-list'),
            {
                'name': 'Place API Member',
                'birth_place': 'Deoghar',
                'living_place': 'Bengaluru',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        pid = res.data['id']
        self.assertEqual(res.data['birth_place'], 'Deoghar')
        self.assertEqual(res.data['living_place'], 'Bengaluru')

        # Search by birth_place and living_place
        self.assertEqual([p['id'] for p in self.client.get(reverse('api-people-list') + '?q=Deoghar').data], [pid])
        self.assertEqual([p['id'] for p in self.client.get(reverse('api-people-list') + '?q=Bengaluru').data], [pid])

        # Patch /me
        me_res = self.client.patch(
            reverse('api_me'),
            {'birth_place': 'Dumka', 'living_place': 'Patna'},
            format='json',
        )
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['person']['birth_place'], 'Dumka')
        self.assertEqual(me_res.data['person']['living_place'], 'Patna')

        # Chart API exposes birth_place & living_place
        chart_res = self.client.get(reverse('api_family_tree_chart'))
        node = next(n for n in chart_res.data['nodes'] if n['id'] == str(pid))
        self.assertEqual(node['birth_place'], 'Deoghar')
        self.assertEqual(node['living_place'], 'Bengaluru')
        self.assertEqual(node['data']['birth_place'], 'Deoghar')
        self.assertEqual(node['data']['living_place'], 'Bengaluru')

    def test_special_bed_and_metadata_fields(self):
        self.client.force_authenticate(user=self.user1)
        choices_res = self.client.get(reverse('api_choices'))
        self.assertEqual(choices_res.status_code, status.HTTP_200_OK)
        exam_values = [item['value'] for item in choices_res.data['exams']]
        degree_values = [item['value'] for item in choices_res.data['degree_choices']]
        self.assertIn('B.Ed', exam_values)
        self.assertIn('bed_final', degree_values)

        res = self.client.post(
            reverse('api-specials-list'),
            {
                'person': self.person1.pk,
                'year_of_pass': '2024-08-13',
                'exam_passed': 'bed_final',
                'specialisation': 'B.Ed (SKMU, 2022-2024)',
                'roll_no': '221056000449',
                'reg_no': 'SKMU2200232/2022',
                'sgpa': '81.29% (1138/1400)',
                'cgpa_perc': 'CGPA',
                'scored': '8.41',
            },
            format='json',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data['exam_passed_display'], 'B.Ed - Final / Consolidated')
        self.assertEqual(res.data['roll_no'], '221056000449')
        self.assertEqual(res.data['reg_no'], 'SKMU2200232/2022')
        self.assertEqual(res.data['sgpa'], '81.29% (1138/1400)')

        # Invalid ?person= filter returns 400 rather than 500
        bad = self.client.get(reverse('api-specials-list') + '?person=notanumber')
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

    def test_abha_and_apaar_id_validation_and_masking(self):
        self.client.force_authenticate(user=self.user1)

        bad_abha = self.client.post(
            reverse('api-identies-list'),
            {'id_type': 'abha', 'cert_no': '123456789012'},
            format='json',
        )
        self.assertEqual(bad_abha.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('14 digits', str(bad_abha.data))

        good_abha = self.client.post(
            reverse('api-identies-list'),
            {'id_type': 'abha', 'cert_no': '91-1234-5678-9012', 'remark': 'test@abdm'},
            format='json',
        )
        self.assertEqual(good_abha.status_code, status.HTTP_201_CREATED)
        self.assertEqual(good_abha.data['cert_no'], '91123456789012')
        self.assertEqual(good_abha.data['masked_cert_no'], 'XX-XXXX-XXXX-9012')
        self.assertEqual(good_abha.data['id_type_display'], 'ABHA Health Card (ABDM)')

        bad_apaar = self.client.post(
            reverse('api-identies-list'),
            {'id_type': 'apaar', 'cert_no': '12345'},
            format='json',
        )
        self.assertEqual(bad_apaar.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('12 digits', str(bad_apaar.data))

        good_apaar = self.client.post(
            reverse('api-identies-list'),
            {'id_type': 'apaar', 'cert_no': '111-222-333-444'},
            format='json',
        )
        self.assertEqual(good_apaar.status_code, status.HTTP_201_CREATED)
        self.assertEqual(good_apaar.data['cert_no'], '111222333444')
        self.assertEqual(good_apaar.data['masked_cert_no'], 'XXXX XXXX 3444')
        self.assertEqual(good_apaar.data['id_type_display'], 'APAAR / ABC ID')





