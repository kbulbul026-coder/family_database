import json
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from person.models import Identy, Person
from person.services import ensure_parent_for_person


class Command(BaseCommand):
    help = 'Idempotently seed Bhalpahari (AC 42 Tundi, Part 51) 2026 Final Electoral Roll profiles (House 4, Sr. 739-750) and PDF excerpt.'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='', help='Target Django username that manages the family profiles.')

    def handle(self, *args, **options):
        username = (options.get('username') or '').strip()
        user = self._resolve_user(username)
        if user is None:
            self.stdout.write(self.style.WARNING('No user found in database; skipping Bhalpahari 2026 roll seed.'))
            return

        data_dir = Path(__file__).resolve().parents[2] / 'data'
        seed = json.loads((data_dir / 'bhalpahari_2026_roll_seed.json').read_text(encoding='utf-8'))
        source_pdf_path = data_dir / seed['source_pdf']
        default_living_place = seed.get('living_place') or ''

        with transaction.atomic():
            key_to_person, people_created = self._sync_people(user, seed['people'], default_living_place)
            ident_created, ident_updated = self._sync_identities(
                key_to_person,
                seed['identities'],
                source_pdf_path,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Bhalpahari 2026 roll seed complete for user={user.username}: '
                f'{len(key_to_person)} people ({people_created} created), '
                f'{ident_created} IDs created, {ident_updated} IDs updated.'
            )
        )

    def _resolve_user(self, username):
        if username:
            return User.objects.filter(username__iexact=username).first()
        for candidate in ('mystylepkh', 'kbulbul026-coder'):
            user = User.objects.filter(username__iexact=candidate).first()
            if user is not None:
                return user
        return User.objects.filter(is_superuser=True).order_by('id').first() or User.objects.order_by('id').first()

    def _sync_people(self, user, people_data, default_living_place):
        key_to_person = {}
        created_count = 0

        for row in people_data:
            person = Person.objects.filter(managed_by=user, name__iexact=row['name']).first()
            if person is None:
                person = Person.objects.create(
                    name=row['name'],
                    relation=row.get('relation') or '',
                    gender=row.get('gender') or '',
                    living_place=default_living_place,
                    managed_by=user,
                )
                created_count += 1
            else:
                changed = False
                if not person.relation and row.get('relation'):
                    person.relation = row['relation']
                    changed = True
                if not person.gender and row.get('gender'):
                    person.gender = row['gender']
                    changed = True
                if not person.living_place and default_living_place:
                    person.living_place = default_living_place
                    changed = True
                if changed:
                    person.save()
            ensure_parent_for_person(person)
            key_to_person[row['key']] = person

        for row in people_data:
            person = key_to_person[row['key']]
            update_fields = []

            father_key = row.get('father_key')
            if father_key and father_key in key_to_person:
                father_person = key_to_person[father_key]
                father_parent = ensure_parent_for_person(father_person)
                if person.father_person_id is None:
                    person.father_person = father_person
                    update_fields.append('father_person')
                if person.father_id is None and father_parent is not None:
                    person.father = father_parent
                    update_fields.append('father')

            mother_key = row.get('mother_key')
            if mother_key and mother_key in key_to_person:
                mother_person = key_to_person[mother_key]
                mother_parent = ensure_parent_for_person(mother_person)
                if person.mother_person_id is None:
                    person.mother_person = mother_person
                    update_fields.append('mother_person')
                if person.mother_id is None and mother_parent is not None:
                    person.mother = mother_parent
                    update_fields.append('mother')

            spouse_key = row.get('spouse_key')
            if spouse_key and spouse_key in key_to_person and person.spouse_id is None:
                person.spouse = key_to_person[spouse_key]
                update_fields.append('spouse')

            if update_fields:
                person.save(update_fields=update_fields)

            for sib_key in row.get('sibling_keys') or []:
                sib_person = key_to_person.get(sib_key)
                if sib_person is not None and sib_person.pk != person.pk:
                    person.siblings.add(sib_person)

        return key_to_person, created_count

    def _attach_pdf_if_missing(self, identy, source_pdf_path):
        if not source_pdf_path.is_file():
            self.stdout.write(self.style.WARNING(f'Source PDF not found: {source_pdf_path}'))
            return
        if identy.idcard and identy.idcard.name:
            try:
                if identy.idcard.storage.exists(identy.idcard.name):
                    return
            except Exception:
                pass
        data = source_pdf_path.read_bytes()
        identy.idcard.save(source_pdf_path.name, ContentFile(data), save=True)

    def _sync_identities(self, key_to_person, identities_data, source_pdf_path):
        created = 0
        updated = 0
        for row in identities_data:
            person = key_to_person.get(row['person_key'])
            if person is None:
                continue
            identy = Identy.objects.filter(
                person=person,
                id_type=row['id_type'],
                cert_no__iexact=row['cert_no'],
            ).first()
            if identy is None:
                identy = Identy(
                    person=person,
                    id_type=row['id_type'],
                    cert_no=row['cert_no'],
                    remark=row.get('remark') or '',
                )
                identy.full_clean()
                identy.save()
                created += 1
            else:
                if row.get('remark') and identy.remark != row['remark']:
                    identy.remark = row['remark']
                    identy.full_clean()
                    identy.save(update_fields=['remark'])
                    updated += 1
            if row.get('attach_source_pdf'):
                self._attach_pdf_if_missing(identy, source_pdf_path)
        return created, updated
