import io
import mimetypes
import os
import zipfile
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import (
    ActivityLog,
    Education,
    Identy,
    Jharsewa,
    Parent,
    Person,
    Special,
    validate_document_file,
    validate_image_file,
)

PROTECTED_DOC_MODELS = {
    'person': (Person, {'image'}, lambda obj: obj),
    'identy': (Identy, {'idcard'}, lambda obj: obj.person),
    'jharsewa': (Jharsewa, {'document'}, lambda obj: obj.person),
    'education': (Education, {'passing', 'marksheet', 'admit'}, lambda obj: obj.person),
    'special': (Special, {'marksheet', 'admit'}, lambda obj: obj.person),
}


def resolve_parent(typed_name, selected_parent):
    """Return an existing or newly created Parent from typed_name, or fall back to selected_parent."""
    clean_name = (typed_name or '').strip()
    if clean_name:
        existing = Parent.objects.filter(name__iexact=clean_name).first()
        if existing:
            return existing
        return Parent.objects.create(name=clean_name)
    return selected_parent


def get_user_person(user):
    """Return the Person linked to `user`, creating one if missing."""
    person, _ = Person.objects.get_or_create(django_username=user)
    return person


def accessible_people_qs(user):
    """Return queryset of Person records the user is allowed to view/manage."""
    if user.is_superuser:
        return Person.objects.all()
    return Person.objects.filter(Q(django_username=user) | Q(managed_by=user))


def user_can_access_person(user, person):
    """Return True if `user` owns, manages, or is superuser for `person`."""
    if person is None:
        return user.is_superuser
    if user.is_superuser:
        return True
    return person.django_username_id == user.id or person.managed_by_id == user.id


def get_owned_object_or_404(model_class, user, pk):
    """Fetch `model_class` record owned by or managed by `user` (or any if superuser)."""
    if user.is_superuser:
        return get_object_or_404(model_class, pk=pk)
    return get_object_or_404(
        model_class,
        Q(person__django_username=user) | Q(person__managed_by=user),
        pk=pk,
    )


def log_activity(user, person, action, detail):
    """Record an audit entry in ActivityLog."""
    ActivityLog.objects.create(
        user=user if getattr(user, 'is_authenticated', False) else None,
        person=person,
        action=action,
        detail=detail[:255],
    )


def get_document_checklist(person):
    """Return completion checklist of essential documents for a member."""
    has_photo = bool(person.image and person.image.name and person.image.name != 'default.jpg')
    has_aadhaar = person.identy_set.filter(id_type='uida').exists()
    has_pan = person.identy_set.filter(id_type='pan').exists()
    has_edu = person.education_set.exists()
    has_vaccine = bool(person.vaccine and person.vaccine != 'unknown')
    return [
        {'label': 'Profile Photo', 'done': has_photo},
        {'label': 'Aadhaar (UIDAI)', 'done': has_aadhaar},
        {'label': 'PAN Card', 'done': has_pan},
        {'label': 'Education Record', 'done': has_edu},
        {'label': 'COVID-19 Vaccination', 'done': has_vaccine},
    ]


def get_expiring_documents(person, days=30):
    """Return Identity/Jharsewa items expired or expiring within `days` days."""
    today = timezone.localdate()
    cutoff = today + timedelta(days=days)
    alerts = []

    for ident in person.identy_set.filter(expiry_date__isnull=False, expiry_date__lte=cutoff):
        alerts.append({
            'kind': 'identy',
            'id': ident.id,
            'label': f'{ident.get_id_type_display()} ({ident.cert_no})',
            'expiry_date': ident.expiry_date,
            'expired': ident.expiry_date < today,
        })

    for jhar in person.jharsewa_set.filter(expiry_date__isnull=False, expiry_date__lte=cutoff):
        alerts.append({
            'kind': 'jharsewa',
            'id': jhar.id,
            'label': f'{jhar.get_type_display()} ({jhar.cert_no})',
            'expiry_date': jhar.expiry_date,
            'expired': jhar.expiry_date < today,
        })

    return sorted(alerts, key=lambda item: item['expiry_date'])


def get_all_expiring_documents_for_user(user, days=30):
    """Return expiry alerts across all accessible members (used for mobile notification scheduling)."""
    today = timezone.localdate()
    cutoff = today + timedelta(days=days)
    alerts = []
    for person in accessible_people_qs(user).prefetch_related('identy_set', 'jharsewa_set'):
        member_name = person.name or f'Member #{person.pk}'
        for ident in person.identy_set.filter(expiry_date__isnull=False):
            if ident.expiry_date <= cutoff or ident.expiry_date >= today:
                alerts.append({
                    'kind': 'identy',
                    'id': ident.id,
                    'person_id': person.id,
                    'person_name': member_name,
                    'label': f'{ident.get_id_type_display()} ({ident.masked_cert_no})',
                    'expiry_date': ident.expiry_date,
                    'expired': ident.expiry_date < today,
                    'expiring_soon': ident.expiry_date <= cutoff,
                })
        for jhar in person.jharsewa_set.filter(expiry_date__isnull=False):
            if jhar.expiry_date <= cutoff or jhar.expiry_date >= today:
                alerts.append({
                    'kind': 'jharsewa',
                    'id': jhar.id,
                    'person_id': person.id,
                    'person_name': member_name,
                    'label': f'{jhar.get_type_display()} ({jhar.cert_no})',
                    'expiry_date': jhar.expiry_date,
                    'expired': jhar.expiry_date < today,
                    'expiring_soon': jhar.expiry_date <= cutoff,
                })
    return sorted(alerts, key=lambda item: item['expiry_date'])


def build_person_dashboard_context(user, person):
    """Build checklist, expiring documents, and managed members summary for a Person."""
    checklist = get_document_checklist(person)
    done_count = sum(1 for item in checklist if item['done'])
    return {
        'person': person,
        'checklist': checklist,
        'checklist_done': done_count,
        'checklist_total': len(checklist),
        'expiring_docs': get_expiring_documents(person),
        'managed_members': Person.objects.filter(managed_by=user).order_by('name'),
    }


def ensure_parent_for_person(person):
    """Ensure `person` has a linked Parent record so every Person can act as a Parent."""
    if not person or not person.pk:
        return None
    existing = Parent.objects.filter(person=person).first()
    if existing:
        target_name = (person.name or f'Member #{person.pk}').strip()
        if existing.name != target_name:
            existing.name = target_name
            existing.save(update_fields=['name'])
        return existing
    return Parent.objects.create(
        name=(person.name or f'Member #{person.pk}').strip(),
        person=person,
    )


def convert_parent_to_person(user, parent, *, relation=''):
    """Convert an unlinked Parent record into a full Person profile and link all accessible children."""
    accessible = accessible_people_qs(user)
    if not user.is_superuser and not accessible.filter(Q(father=parent) | Q(mother=parent)).exists():
        raise Http404('Parent record not found.')

    if parent.person_id and user_can_access_person(user, parent.person):
        member = parent.person
        created = False
    else:
        clean_name = (parent.name or f'Parent #{parent.pk}').strip()
        existing_same_name = accessible.filter(name__iexact=clean_name).first() if clean_name else None
        if existing_same_name is not None:
            member = existing_same_name
            created = False
        else:
            inferred_relation = (relation or '').strip()
            if not inferred_relation and user and getattr(user, 'is_authenticated', False):
                primary = Person.objects.filter(django_username=user).first()
                if primary:
                    if primary.father_id == parent.pk:
                        inferred_relation = 'father'
                    elif primary.mother_id == parent.pk:
                        inferred_relation = 'mother'
            member = Person.objects.create(
                name=clean_name,
                managed_by=user if getattr(user, 'is_authenticated', False) else None,
                relation=inferred_relation if inferred_relation in dict(Person.RELATION_CHOICES) else '',
            )
            created = True

    # Attach Parent -> Person safely without leaking across unrelated users.
    inaccessible_refs = (
        Person.objects.exclude(pk__in=accessible.values('pk'))
        .filter(Q(father=parent) | Q(mother=parent))
        .exists()
    )
    if (
        parent.person_id is None
        and not inaccessible_refs
        and not Parent.objects.filter(person=member).exclude(pk=parent.pk).exists()
    ):
        parent.person = member
        if member.name and parent.name != member.name:
            parent.name = member.name
            parent.save(update_fields=['person', 'name'])
        else:
            parent.save(update_fields=['person'])
        target_parent = parent
    else:
        target_parent = ensure_parent_for_person(member)

    for child in accessible.filter(father=parent).exclude(pk=member.pk):
        child.father_person = member
        child.father = target_parent
        child.save(update_fields=['father_person', 'father'])

    for child in accessible.filter(mother=parent).exclude(pk=member.pk):
        child.mother_person = member
        child.mother = target_parent
        child.save(update_fields=['mother_person', 'mother'])

    if created:
        log_activity(user, member, 'create', f'Converted parent "{member.name}" to member profile')
    else:
        log_activity(user, member, 'update', f'Linked parent "{member.name}" to member profile')
    return member, created


def convert_person_to_parent(user, parent_person, *, role='father', child_ids=None):
    """Register any Person as a Parent and optionally link selected accessible children."""
    if not user_can_access_person(user, parent_person):
        raise Http404('Family member not found.')

    parent_obj = ensure_parent_for_person(parent_person)
    clean_role = 'mother' if (role or '').strip().lower() == 'mother' else 'father'

    if child_ids:
        accessible = accessible_people_qs(user)
        for child in accessible.filter(pk__in=child_ids).exclude(pk=parent_person.pk):
            if clean_role == 'mother':
                child.mother_person = parent_person
                child.mother = parent_obj
                child.save(update_fields=['mother_person', 'mother'])
            else:
                child.father_person = parent_person
                child.father = parent_obj
                child.save(update_fields=['father_person', 'father'])
            sync_person_relationships(user, child)

    log_activity(
        user,
        parent_person,
        'update',
        f'Enabled {parent_person.name or parent_person.pk} as Parent ({clean_role})',
    )
    return parent_obj


def sync_person_relationships(user, person, *, previous_spouse_id=None):
    """Synchronize spouse links, parent<->person links, and primary parent links when saving a Person."""
    if not person or not person.pk:
        return

    fields_to_save = []
    if person.spouse_id == person.pk:
        person.spouse = None
        fields_to_save.append('spouse')
    if person.father_person_id == person.pk:
        person.father_person = None
        fields_to_save.append('father_person')
    if person.mother_person_id == person.pk:
        person.mother_person = None
        fields_to_save.append('mother_person')

    if person.father_person_id and user_can_access_person(user, person.father_person):
        father_parent = ensure_parent_for_person(person.father_person)
        if father_parent and person.father_id != father_parent.pk:
            person.father = father_parent
            fields_to_save.append('father')
    elif person.father_id and person.father and person.father.person_id:
        if user_can_access_person(user, person.father.person) and person.father_person_id != person.father.person_id:
            person.father_person = person.father.person
            fields_to_save.append('father_person')

    if person.mother_person_id and user_can_access_person(user, person.mother_person):
        mother_parent = ensure_parent_for_person(person.mother_person)
        if mother_parent and person.mother_id != mother_parent.pk:
            person.mother = mother_parent
            fields_to_save.append('mother')
    elif person.mother_id and person.mother and person.mother.person_id:
        if user_can_access_person(user, person.mother.person) and person.mother_person_id != person.mother.person_id:
            person.mother_person = person.mother.person
            fields_to_save.append('mother_person')

    if fields_to_save:
        person.save(update_fields=list(dict.fromkeys(fields_to_save)))

    linked_parent = Parent.objects.filter(person=person).first()
    if linked_parent and person.name and linked_parent.name != person.name:
        linked_parent.name = person.name
        linked_parent.save(update_fields=['name'])

    if previous_spouse_id and previous_spouse_id != person.spouse_id:
        old_spouse = Person.objects.filter(pk=previous_spouse_id, spouse_id=person.pk).first()
        if old_spouse and user_can_access_person(user, old_spouse):
            old_spouse.spouse = None
            old_spouse.save(update_fields=['spouse'])

    if person.spouse_id:
        target_spouse = person.spouse
        if user_can_access_person(user, target_spouse) and target_spouse.spouse_id != person.pk:
            if target_spouse.spouse_id is None:
                target_spouse.spouse = person
                target_spouse.save(update_fields=['spouse'])

    if user and getattr(user, 'is_authenticated', False):
        primary_person = Person.objects.filter(django_username=user).first()
        if primary_person and primary_person.pk != person.pk:
            if person.relation in {'wife', 'husband'} and person.spouse_id is None:
                if primary_person.spouse_id in (None, person.pk):
                    person.spouse = primary_person
                    person.save(update_fields=['spouse'])
                    if primary_person.spouse_id != person.pk:
                        primary_person.spouse = person
                        primary_person.save(update_fields=['spouse'])
            elif person.relation == 'father' and person.name:
                father_parent = ensure_parent_for_person(person)
                primary_updates = []
                if not primary_person.father_person_id:
                    primary_person.father_person = person
                    primary_updates.append('father_person')
                if not primary_person.father_id and father_parent:
                    primary_person.father = father_parent
                    primary_updates.append('father')
                if primary_updates:
                    primary_person.save(update_fields=primary_updates)
            elif person.relation == 'mother' and person.name:
                mother_parent = ensure_parent_for_person(person)
                primary_updates = []
                if not primary_person.mother_person_id:
                    primary_person.mother_person = person
                    primary_updates.append('mother_person')
                if not primary_person.mother_id and mother_parent:
                    primary_person.mother = mother_parent
                    primary_updates.append('mother')
                if primary_updates:
                    primary_person.save(update_fields=primary_updates)


def _resolve_spouse_for_tree(accessible, person):
    """Find the accessible spouse Person via direct link, reverse link, or wife/husband relation."""
    if person.spouse_id:
        direct = accessible.filter(pk=person.spouse_id).exclude(pk=person.pk).first()
        if direct is not None:
            return direct
    reverse = accessible.filter(spouse_id=person.pk).exclude(pk=person.pk).first()
    if reverse is not None:
        return reverse
    if person.django_username_id:
        return (
            accessible.filter(managed_by_id=person.django_username_id, relation__in=['wife', 'husband'])
            .exclude(pk=person.pk)
            .first()
        )
    if person.relation in {'wife', 'husband'} and person.managed_by_id:
        return accessible.filter(django_username_id=person.managed_by_id).exclude(pk=person.pk).first()
    return None


def _resolve_parent_person_for_tree(accessible, person, role):
    """Resolve an accessible Person profile for `person`'s father or mother."""
    parent_person_id = person.father_person_id if role == 'father' else person.mother_person_id
    parent_obj = person.father if role == 'father' else person.mother

    if parent_person_id:
        direct = accessible.filter(pk=parent_person_id).exclude(pk=person.pk).first()
        if direct is not None:
            return direct
    if parent_obj and parent_obj.person_id:
        via_parent = accessible.filter(pk=parent_obj.person_id).exclude(pk=person.pk).first()
        if via_parent is not None:
            return via_parent
    if parent_obj and parent_obj.name:
        by_name = accessible.filter(name__iexact=parent_obj.name).exclude(pk=person.pk).first()
        if by_name is not None:
            return by_name
    if person.django_username_id:
        return (
            accessible.filter(managed_by_id=person.django_username_id, relation=role)
            .exclude(pk=person.pk)
            .first()
        )
    return None


def get_family_tree_data(user, person):
    """Return spouse, parent profiles, convertible parent records, siblings, and related children."""
    accessible = accessible_people_qs(user)
    spouse = _resolve_spouse_for_tree(accessible, person)

    father_person = _resolve_parent_person_for_tree(accessible, person, 'father')
    mother_person = _resolve_parent_person_for_tree(accessible, person, 'mother')

    siblings_q = Q()
    if person.father_person_id:
        siblings_q |= Q(father_person_id=person.father_person_id)
    if person.mother_person_id:
        siblings_q |= Q(mother_person_id=person.mother_person_id)
    if person.father_id:
        siblings_q |= Q(father_id=person.father_id)
    if person.mother_id:
        siblings_q |= Q(mother_id=person.mother_id)

    siblings = (
        accessible.filter(siblings_q).exclude(pk=person.pk).distinct()
        if siblings_q
        else Person.objects.none()
    )

    children_q = (
        Q(father_person_id=person.pk)
        | Q(mother_person_id=person.pk)
        | Q(father__person_id=person.pk)
        | Q(mother__person_id=person.pk)
    )
    if person.name:
        children_q |= Q(father__name__iexact=person.name) | Q(mother__name__iexact=person.name)
    if spouse:
        children_q |= (
            Q(father_person_id=spouse.pk)
            | Q(mother_person_id=spouse.pk)
            | Q(father__person_id=spouse.pk)
            | Q(mother__person_id=spouse.pk)
        )
        if spouse.name:
            children_q |= Q(father__name__iexact=spouse.name) | Q(mother__name__iexact=spouse.name)
    if person.django_username_id:
        children_q |= Q(managed_by_id=person.django_username_id, relation__in=['son', 'daughter'])
    elif spouse and spouse.django_username_id:
        children_q |= Q(managed_by_id=spouse.django_username_id, relation__in=['son', 'daughter'])

    children = accessible.filter(children_q).exclude(pk=person.pk).distinct()

    unlinked_parents = (
        Parent.objects.filter(person__isnull=True)
        .filter(Q(beta__in=accessible) | Q(child__in=accessible))
        .exclude(name__isnull=True)
        .exclude(name='')
        .distinct()
        .order_by('name')
    )

    return {
        'person': person,
        'spouse': spouse,
        'father_person': father_person,
        'mother_person': mother_person,
        'father_parent': person.father if (person.father_id and father_person is None) else None,
        'mother_parent': person.mother if (person.mother_id and mother_person is None) else None,
        'is_parent': Parent.objects.filter(person=person).exists() or children.exists(),
        'unlinked_parents': unlinked_parents,
        'siblings': siblings,
        'children': children,
        'accessible_people': accessible.order_by('name', 'id'),
    }


def build_person_export_zip_bytes(user, person):
    """Create a ZIP bundle containing summary.txt and all uploaded documents for `person`."""
    buffer = io.BytesIO()
    summary_lines = [
        f'Name: {person.name or ""}',
        f'Relationship: {person.get_relation_display() or ""}',
        f'Spouse: {person.spouse or ""}',
        f'Phone: {person.phone or ""}',
        f'Date of Birth: {person.dob or ""}',
        f"Father: {person.father or ''}",
        f"Mother: {person.mother or ''}",
        f'Vaccination: {person.get_vaccine_display() or ""}',
        '',
        '=== Identity Cards ===',
    ]
    for ident in person.identy_set.all():
        summary_lines.append(f'- {ident.get_id_type_display()}: {ident.cert_no} (Expiry: {ident.expiry_date or "N/A"})')

    summary_lines.append('')
    summary_lines.append('=== State Certificates (Jharsewa) ===')
    for jhar in person.jharsewa_set.all():
        summary_lines.append(
            f'- {jhar.get_type_display()}: {jhar.cert_no} | Issued: {jhar.date_of_issue} | Expiry: {jhar.expiry_date or "N/A"}'
        )

    summary_lines.append('')
    summary_lines.append('=== Education ===')
    for edu_item in person.education_set.all():
        summary_lines.append(
            f'- {edu_item.get_exam_passed_display()} ({edu_item.get_board_display()}) | {edu_item.year_of_pass} | Score: {edu_item.scored} {edu_item.get_cgpa_perc_display()}'
        )

    summary_lines.append('')
    summary_lines.append('=== Higher Education / Semesters ===')
    for sp in person.special_set.all():
        summary_lines.append(
            f'- {sp.get_exam_passed_display()} ({sp.specialisation}) | {sp.year_of_pass} | Score: {sp.scored} {sp.get_cgpa_perc_display()}'
        )

    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('summary.txt', '\n'.join(summary_lines))

        def _add_file(field_obj, folder):
            if not field_obj or not field_obj.name or field_obj.name == 'default.jpg':
                return
            try:
                with field_obj.open('rb') as f:
                    zf.writestr(f'{folder}/{os.path.basename(field_obj.name)}', f.read())
            except FileNotFoundError:
                pass

        _add_file(person.image, 'profile')
        for ident in person.identy_set.all():
            _add_file(ident.idcard, 'identity')
        for jhar in person.jharsewa_set.all():
            _add_file(jhar.document, 'certificates')
        for edu_item in person.education_set.all():
            _add_file(edu_item.passing, 'education')
            _add_file(edu_item.marksheet, 'education')
            _add_file(edu_item.admit, 'education')
        for sp in person.special_set.all():
            _add_file(sp.marksheet, 'higher_education')
            _add_file(sp.admit, 'higher_education')

    log_activity(user, person, 'export', f'Exported ZIP bundle for {person.name or person.pk}')
    buffer.seek(0)
    return buffer.getvalue()


def _get_protected_doc_spec_and_object(user, kind, pk, field):
    """Validate document kind/field and fetch object after verifying ownership."""
    spec = PROTECTED_DOC_MODELS.get(kind)
    if not spec:
        raise Http404('Unknown document type.')
    model_class, allowed_fields, owner_getter = spec
    if field not in allowed_fields:
        raise Http404('Invalid document field.')

    obj = get_object_or_404(model_class, pk=pk)
    owner_person = owner_getter(obj)
    if not user_can_access_person(user, owner_person):
        raise Http404('Document not found.')
    return obj, owner_person


def _parse_optional_date(raw_value, field_label, default_value=None):
    """Parse an optional ISO date string or return default_value."""
    if raw_value is None or raw_value == '':
        return default_value
    if isinstance(raw_value, date):
        return raw_value
    try:
        return date.fromisoformat(str(raw_value).strip())
    except ValueError as exc:
        raise ValidationError(f'Invalid {field_label}. Expected YYYY-MM-DD.') from exc


_EXTENSION_TO_MIME = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.webp': 'image/webp',
    '.gif': 'image/gif',
    '.bmp': 'image/bmp',
    '.pdf': 'application/pdf',
    '.zip': 'application/zip',
}


def detect_file_format(data, filename=''):
    """Detect (content_type, extension, category) from file magic bytes, falling back to filename."""
    head = bytes(data[:1024]) if data else b''
    if head.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg', '.jpg', 'image'
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png', '.png', 'image'
    if len(head) >= 12 and head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image/webp', '.webp', 'image'
    if head[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif', '.gif', 'image'
    if head.startswith(b'BM'):
        return 'image/bmp', '.bmp', 'image'
    if b'%PDF-' in head:
        return 'application/pdf', '.pdf', 'pdf'
    if head[:4] in (b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08'):
        return 'application/zip', '.zip', 'zip'

    ext = os.path.splitext(filename or '')[1].lower()
    content_type = _EXTENSION_TO_MIME.get(ext) or mimetypes.guess_type(filename or '')[0] or 'application/octet-stream'
    if content_type.startswith('image/'):
        category = 'image'
    elif content_type == 'application/pdf' or ext == '.pdf':
        category = 'pdf'
        content_type = 'application/pdf'
        ext = '.pdf'
    elif content_type == 'application/zip' or ext == '.zip':
        category = 'zip'
    else:
        category = 'other'
    return content_type, ext, category


def normalize_filename_extension(filename, detected_ext):
    """Ensure filename ends with an extension matching the detected content format."""
    base = os.path.basename(filename or 'document')
    if not detected_ext:
        return base
    stem, cur_ext = os.path.splitext(base)
    if cur_ext.lower() == detected_ext.lower():
        return base
    if cur_ext.lower() in {'.jpg', '.jpeg'} and detected_ext.lower() in {'.jpg', '.jpeg'}:
        return base
    return f'{stem or "document"}{detected_ext}'


def build_protected_document_response(user, kind, pk, field, is_download=False):
    """Validate access and return an HttpResponse for a protected file field."""
    obj, owner_person = _get_protected_doc_spec_and_object(user, kind, pk, field)

    file_field = getattr(obj, field, None)
    if not file_field or not file_field.name or file_field.name == 'default.jpg':
        raise Http404('No document uploaded.')

    try:
        with file_field.open('rb') as doc_file:
            data = doc_file.read()
    except FileNotFoundError as exc:
        raise Http404('Document file not found.') from exc

    content_type, detected_ext, category = detect_file_format(data, file_field.name)
    filename = normalize_filename_extension(file_field.name, detected_ext)

    if is_download:
        log_activity(user, owner_person, 'download', f'Downloaded {kind}:{field} ({filename})')

    disposition = f'attachment; filename="{filename}"' if is_download else f'inline; filename="{filename}"'
    response = HttpResponse(data, content_type=content_type)
    response['Content-Disposition'] = disposition
    response['X-Content-Type-Options'] = 'nosniff'
    response['X-Detected-Format'] = category
    return response


DEFAULT_DOC_FIELDS = {
    'person': 'image',
    'identy': 'idcard',
    'jharsewa': 'document',
    'education': 'marksheet',
    'special': 'marksheet',
}


def move_uploaded_document(
    user,
    *,
    source_kind,
    source_pk,
    source_field,
    target_person=None,
    target_kind=None,
    target_field=None,
    target_record_id=None,
    metadata=None,
    delete_source=False,
):
    """Move an uploaded file to another family member and/or document category/slot."""
    source_obj, source_owner = _get_protected_doc_spec_and_object(user, source_kind, source_pk, source_field)
    src_file = getattr(source_obj, source_field, None)
    if not src_file or not src_file.name or src_file.name == 'default.jpg':
        raise ValidationError('No uploaded file found on the source record.')

    dest_person = target_person or source_owner
    if not user_can_access_person(user, dest_person):
        raise ValidationError('You do not have access to the destination family member.')

    dest_kind = (target_kind or source_kind).strip()
    dest_spec = PROTECTED_DOC_MODELS.get(dest_kind)
    if not dest_spec:
        raise ValidationError('Invalid destination document category.')
    dest_model, dest_allowed_fields, dest_owner_getter = dest_spec

    dest_field = (target_field or DEFAULT_DOC_FIELDS.get(dest_kind, '')).strip()
    if dest_field not in dest_allowed_fields:
        raise ValidationError(f'Invalid destination file slot "{dest_field}" for {dest_kind}.')

    meta = dict(metadata or {})
    filename = os.path.basename(src_file.name)
    try:
        with src_file.open('rb') as doc_file:
            file_bytes = doc_file.read()
    except FileNotFoundError as exc:
        raise ValidationError('Source document file is missing on storage.') from exc

    content_file = ContentFile(file_bytes, name=filename)
    if dest_kind == 'person':
        validate_image_file(content_file)
    else:
        validate_document_file(content_file)

    with transaction.atomic():
        # Fast-path for moving/reclassifying a single-file record in place when delete_source=True.
        if (
            target_record_id is None
            and delete_source
            and dest_kind == source_kind
            and dest_kind in {'identy', 'jharsewa'}
            and dest_field == source_field
        ):
            target_obj = source_obj
            target_obj.person = dest_person
            if dest_kind == 'identy':
                if meta.get('id_type'):
                    target_obj.id_type = meta['id_type']
                if meta.get('cert_no') is not None and str(meta['cert_no']).strip():
                    target_obj.cert_no = str(meta['cert_no']).strip()
                if 'expiry_date' in meta:
                    target_obj.expiry_date = _parse_optional_date(meta.get('expiry_date'), 'expiry date')
                if 'remark' in meta:
                    target_obj.remark = str(meta.get('remark') or '').strip()
                target_obj.clean()
            else:
                if meta.get('type'):
                    target_obj.type = meta['type']
                if meta.get('cert_no') is not None and str(meta['cert_no']).strip():
                    target_obj.cert_no = str(meta['cert_no']).strip()
                if 'token_no' in meta and meta.get('token_no') is not None:
                    target_obj.token_no = str(meta['token_no']).strip()
                if meta.get('date_of_issue'):
                    target_obj.date_of_issue = _parse_optional_date(meta.get('date_of_issue'), 'date of issue')
                if 'expiry_date' in meta:
                    target_obj.expiry_date = _parse_optional_date(meta.get('expiry_date'), 'expiry date')
            target_obj.save()
            log_activity(
                user,
                dest_person,
                'move',
                f'Moved {source_kind} ({filename}) to {dest_person.name or dest_person.pk} [{dest_kind}:{dest_field}]',
            )
            return {
                'target_kind': dest_kind,
                'target_id': target_obj.pk,
                'target_field': dest_field,
                'target_person_id': dest_person.pk,
            }

        if dest_kind == 'person':
            target_obj = dest_person
        elif target_record_id is not None:
            target_obj = get_object_or_404(dest_model, pk=target_record_id)
            if not user_can_access_person(user, dest_owner_getter(target_obj)):
                raise ValidationError('You do not have access to the destination record.')
            if (
                dest_kind == source_kind
                and target_obj.pk == source_obj.pk
                and dest_field == source_field
            ):
                raise ValidationError('Source and destination file slot are identical.')
        else:
            fallback_ref = (getattr(source_obj, 'cert_no', None) or os.path.splitext(filename)[0] or 'DOC')[:50]
            if dest_kind == 'identy':
                target_obj = Identy(
                    person=dest_person,
                    id_type=meta.get('id_type') or 'other',
                    cert_no=(meta.get('cert_no') or fallback_ref).strip(),
                    expiry_date=_parse_optional_date(meta.get('expiry_date'), 'expiry date'),
                    remark=(meta.get('remark') or getattr(source_obj, 'remark', '') or '').strip(),
                )
                target_obj.clean()
            elif dest_kind == 'jharsewa':
                target_obj = Jharsewa(
                    person=dest_person,
                    type=meta.get('type') or 'resident',
                    cert_no=(meta.get('cert_no') or fallback_ref).strip(),
                    token_no=(meta.get('token_no') or getattr(source_obj, 'token_no', '') or '').strip(),
                    date_of_issue=_parse_optional_date(
                        meta.get('date_of_issue'),
                        'date of issue',
                        default_value=getattr(source_obj, 'date_of_issue', None) or timezone.localdate(),
                    ),
                    expiry_date=_parse_optional_date(
                        meta.get('expiry_date'),
                        'expiry date',
                        default_value=getattr(source_obj, 'expiry_date', None),
                    ),
                )
            elif dest_kind == 'education':
                target_obj = Education(
                    person=dest_person,
                    exam_passed=meta.get('exam_passed') or '10',
                    board=meta.get('board') or 'cbse',
                    year_of_pass=_parse_optional_date(
                        meta.get('year_of_pass'),
                        'year of passing',
                        default_value=getattr(source_obj, 'year_of_pass', None) or timezone.localdate(),
                    ),
                    roll_no=(meta.get('roll_no') or getattr(source_obj, 'roll_no', '') or '').strip(),
                    cgpa_perc=meta.get('cgpa_perc') or 'percentage',
                    scored=(meta.get('scored') or getattr(source_obj, 'scored', '') or '').strip(),
                )
            else:  # special
                target_obj = Special(
                    person=dest_person,
                    exam_passed=meta.get('exam_passed') or 'sem1',
                    specialisation=(meta.get('specialisation') or getattr(source_obj, 'specialisation', '') or 'General').strip(),
                    year_of_pass=_parse_optional_date(
                        meta.get('year_of_pass'),
                        'year of passing',
                        default_value=getattr(source_obj, 'year_of_pass', None) or timezone.localdate(),
                    ),
                    cgpa_perc=meta.get('cgpa_perc') or 'CGPA',
                    scored=(meta.get('scored') or getattr(source_obj, 'scored', '') or '').strip(),
                )

        # Save copied file into target field
        getattr(target_obj, dest_field).save(filename, ContentFile(file_bytes), save=False)
        target_obj.save()

        # Clear or delete source unless moving within the same object's other slot
        same_record = (dest_kind == source_kind and target_obj.pk == source_obj.pk)
        if delete_source and source_kind != 'person' and not same_record:
            source_obj.delete()
        else:
            setattr(source_obj, source_field, '')
            source_obj.save(update_fields=[source_field])

        log_activity(
            user,
            dest_person,
            'move',
            f'Moved {source_kind}:{source_field} ({filename}) -> {dest_person.name or dest_person.pk} [{dest_kind}:{dest_field}]',
        )
        return {
            'target_kind': dest_kind,
            'target_id': target_obj.pk,
            'target_field': dest_field,
            'target_person_id': dest_person.pk,
        }
