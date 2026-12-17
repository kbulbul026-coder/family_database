import datetime
import os

from django.core.files.base import ContentFile
from django.db import migrations


def move_deoghar_identy_to_land(apps, schema_editor):
    Identy = apps.get_model('person', 'Identy')
    LandRecord = apps.get_model('person', 'LandRecord')

    for ident in Identy.objects.filter(id_type='other'):
        haystack = f'{ident.remark or ""} {ident.idcard.name if ident.idcard else ""}'.lower()
        if 'register-ii' not in haystack and 'deoghar.pdf' not in haystack:
            continue

        land = LandRecord(
            person=ident.person,
            doc_type='register2',
            district='Deoghar',
            anchal='Deoghar',
            mauza='Karnibagh',
            khata_no='37',
            plot_no='3.6',
            area='2000 sq ft',
            receipt_or_ref='618365 / Mc.no408/2010-2011',
            record_date=datetime.date(2010, 8, 7),
            remark='Bhag 1, Page 47, Thana No 11/0584 (Hira Lal Hansda, S/o Late Munshi Hansda)',
        )
        old_name = ident.idcard.name if ident.idcard else ''
        if old_name:
            try:
                with ident.idcard.open('rb') as src:
                    data = src.read()
                land.document.save(os.path.basename(old_name), ContentFile(data), save=False)
            except FileNotFoundError:
                pass
        land.save()

        if old_name and land.document.name != old_name:
            try:
                ident.idcard.storage.delete(old_name)
            except OSError:
                pass
        ident.delete()


class Migration(migrations.Migration):

    dependencies = [
        ('person', '0062_landrecord'),
    ]

    operations = [
        migrations.RunPython(move_deoghar_identy_to_land, migrations.RunPython.noop),
    ]
