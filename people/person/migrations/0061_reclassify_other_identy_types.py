import re
from django.db import migrations


def reclassify_other_identities(apps, schema_editor):
    Identy = apps.get_model('person', 'Identy')
    rules = (
        ('eshram', ('e-shram', 'uan_card')),
        ('apy', ('atal pension yojana', 'apy / pran', 'apy_card')),
        ('5paisa_partner', ('5paisa',)),
    )
    for ident in Identy.objects.filter(id_type='other'):
        haystack = f'{ident.remark or ""} {ident.idcard.name if ident.idcard else ""}'.lower()
        for target_type, keywords in rules:
            if any(kw in haystack for kw in keywords):
                update_fields = ['id_type']
                ident.id_type = target_type
                if target_type in {'eshram', 'apy'} and ident.cert_no:
                    cleaned = re.sub(r'[\s-]+', '', ident.cert_no.strip())
                    if re.fullmatch(r'\d{12}', cleaned) and cleaned != ident.cert_no:
                        ident.cert_no = cleaned
                        update_fields.append('cert_no')
                ident.save(update_fields=update_fields)
                break


def reverse_reclassify_identities(apps, schema_editor):
    Identy = apps.get_model('person', 'Identy')
    Identy.objects.filter(id_type__in=('eshram', 'apy', '5paisa_partner')).update(id_type='other')


class Migration(migrations.Migration):

    dependencies = [
        ('person', '0060_alter_identy_id_type'),
    ]

    operations = [
        migrations.RunPython(reclassify_other_identities, reverse_reclassify_identities),
    ]
