import datetime
import json
import os
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from person.models import LandPlot, LandRecord, Person
from person.services import ensure_parent_for_person


class Command(BaseCommand):
    help = 'Idempotently seed Hasda family Bhalbinda/Karnibagh land records and 71 Khatiyan plots.'

    def add_arguments(self, parser):
        parser.add_argument('--username', default='', help='Target Django username that manages the family profiles.')

    def handle(self, *args, **options):
        username = (options.get('username') or '').strip()
        user = self._resolve_user(username)
        if user is None:
            self.stdout.write(self.style.WARNING('No user found in database; skipping Hasda land seed.'))
            return

        seed_path = Path(__file__).resolve().parents[2] / 'data' / 'hasda_land_seed.json'
        seed = json.loads(seed_path.read_text(encoding='utf-8'))

        with transaction.atomic():
            id_to_person = self._sync_people(user, seed['people'])
            id_to_record = self._sync_records(id_to_person, seed['land_records'], seed['co_owners'])
            plots_created, plots_updated = self._sync_plots(id_to_record, id_to_person, seed['land_plots'])

        self.stdout.write(
            self.style.SUCCESS(
                f'Hasda land seed complete for user={user.username}: '
                f'{len(id_to_person)} people, {len(id_to_record)} records, '
                f'{plots_created} plots created, {plots_updated} plots updated.'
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

    def _sync_people(self, user, people_data):
        id_to_person = {}
        for row in people_data:
            person = Person.objects.filter(managed_by=user, name__iexact=row['name']).first()
            if person is None:
                person = Person.objects.filter(django_username=user, name__iexact=row['name']).first()
            if person is None:
                dob_val = datetime.date.fromisoformat(row['dob']) if row.get('dob') else None
                person = Person.objects.create(
                    name=row['name'],
                    relation=row.get('relation') or '',
                    gender=row.get('gender') or '',
                    dob=dob_val,
                    managed_by=user,
                )
            else:
                changed = False
                if not person.relation and row.get('relation'):
                    person.relation = row['relation']
                    changed = True
                if not person.gender and row.get('gender'):
                    person.gender = row['gender']
                    changed = True
                if not person.dob and row.get('dob'):
                    person.dob = datetime.date.fromisoformat(row['dob'])
                    changed = True
                if changed:
                    person.save()
            ensure_parent_for_person(person)
            id_to_person[row['id']] = person

        for row in people_data:
            father_seed_id = row.get('father_person_id')
            if father_seed_id and father_seed_id in id_to_person:
                person = id_to_person[row['id']]
                if person.father_person_id is None:
                    person.father_person = id_to_person[father_seed_id]
                    person.save(update_fields=['father_person'])
        return id_to_person

    def _attach_document_if_missing(self, record, rel_path):
        if not rel_path:
            return
        if record.document and record.document.name:
            try:
                if record.document.storage.exists(record.document.name):
                    return
            except Exception:
                pass
        local_candidate = Path(settings.MEDIA_ROOT) / rel_path
        if not local_candidate.is_file():
            return
        data = local_candidate.read_bytes()
        # Preserve exact relative path if local filesystem storage, otherwise save basename
        if record.document.name != rel_path:
            record.document.save(os.path.basename(rel_path), ContentFile(data), save=True)

    def _sync_records(self, id_to_person, records_data, co_owners_data):
        id_to_record = {}
        for row in records_data:
            owner = id_to_person.get(row['person_id'])
            if owner is None:
                continue
            rec_date = datetime.date.fromisoformat(row['record_date']) if row.get('record_date') else None
            record = LandRecord.objects.filter(
                person=owner,
                doc_type=row['doc_type'],
                mauza=row['mauza'],
                khata_no=row['khata_no'],
            ).first()
            defaults = {
                'district': row['district'],
                'anchal': row['anchal'],
                'mauza': row['mauza'],
                'khata_no': row['khata_no'],
                'plot_no': row['plot_no'],
                'area': row['area'],
                'receipt_or_ref': row['receipt_or_ref'],
                'record_date': rec_date,
                'remark': row['remark'],
                'recorded_owners': row['recorded_owners'],
            }
            if record is None:
                record = LandRecord.objects.create(person=owner, doc_type=row['doc_type'], **defaults)
            else:
                for field, value in defaults.items():
                    setattr(record, field, value)
                record.save()
            self._attach_document_if_missing(record, row.get('document') or '')
            id_to_record[row['id']] = record

        for row in records_data:
            rel_map_id = row.get('related_map_id')
            if rel_map_id and rel_map_id in id_to_record and row['id'] in id_to_record:
                rec = id_to_record[row['id']]
                map_rec = id_to_record[rel_map_id]
                if rec.related_map_id != map_rec.pk:
                    rec.related_map = map_rec
                    rec.save(update_fields=['related_map'])

        for co in co_owners_data:
            rec = id_to_record.get(co['landrecord_id'])
            person = id_to_person.get(co['person_id'])
            if rec is not None and person is not None:
                rec.co_owners.add(person)

        return id_to_record

    LEGACY_MISREAD_BHALBINDA_PLOTS = frozenset({
        '46', '79', '80', '81', '82', '83', '84', '85', '86', '87', '88',
        '168', '263', '264', '265', '266', '358', '368', '466', '486', '487', '506',
    })

    def _sync_plots(self, id_to_record, id_to_person, plots_data):
        created = 0
        updated = 0
        seeded_plot_nos = {row['plot_no'] for row in plots_data}
        stale_to_remove = self.LEGACY_MISREAD_BHALBINDA_PLOTS - seeded_plot_nos
        for rec in id_to_record.values():
            if rec.doc_type == 'khatiyan' and 'bhalbinda' in (rec.mauza or '').lower() and stale_to_remove:
                LandPlot.objects.filter(land_record=rec, plot_no__in=stale_to_remove).delete()
        for row in plots_data:
            rec = id_to_record.get(row['land_record_id'])
            if rec is None:
                continue
            pos_person = id_to_person.get(row.get('possession_person_id'))
            defaults = {
                'land_name': row['land_name'],
                'land_class': row['land_class'],
                'area_text': row['area_text'],
                'area_decimals': Decimal(row['area_decimals']),
                'possession_holder': row['possession_holder'],
                'possession_person': pos_person,
                'boundaries': row['boundaries'],
                'notes': row['notes'],
                'page_no': row['page_no'],
            }
            _, was_created = LandPlot.objects.update_or_create(
                land_record=rec,
                plot_no=row['plot_no'],
                defaults=defaults,
            )
            if was_created:
                created += 1
            else:
                updated += 1
        return created, updated
