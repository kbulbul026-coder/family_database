import io
import mimetypes
import os
import zipfile
from datetime import timedelta

from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import ActivityLog, Education, Identy, Jharsewa, Parent, Person, Special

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


def get_family_tree_data(user, person):
    """Return siblings, children, and accessible_people querysets for a Person."""
    siblings_q = Q()
    if person.father_id:
        siblings_q |= Q(father_id=person.father_id)
    if person.mother_id:
        siblings_q |= Q(mother_id=person.mother_id)

    siblings = (
        accessible_people_qs(user).filter(siblings_q).exclude(pk=person.pk).distinct()
        if siblings_q
        else Person.objects.none()
    )

    if person.name:
        children = (
            accessible_people_qs(user)
            .filter(Q(father__name__iexact=person.name) | Q(mother__name__iexact=person.name))
            .exclude(pk=person.pk)
            .distinct()
        )
    else:
        children = Person.objects.none()

    return {
        'person': person,
        'siblings': siblings,
        'children': children,
        'accessible_people': accessible_people_qs(user).order_by('name', 'id'),
    }


def build_person_export_zip_bytes(user, person):
    """Create a ZIP bundle containing summary.txt and all uploaded documents for `person`."""
    buffer = io.BytesIO()
    summary_lines = [
        f'Name: {person.name or ""}',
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


def build_protected_document_response(user, kind, pk, field, is_download=False):
    """Validate access and return an HttpResponse for a protected file field."""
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

    file_field = getattr(obj, field, None)
    if not file_field or not file_field.name or file_field.name == 'default.jpg':
        raise Http404('No document uploaded.')

    content_type, _ = mimetypes.guess_type(file_field.name)
    if not content_type:
        ext = os.path.splitext(file_field.name)[1].lower()
        content_type = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.webp': 'image/webp',
            '.pdf': 'application/pdf',
        }.get(ext, 'application/octet-stream')
    try:
        with file_field.open('rb') as doc_file:
            data = doc_file.read()
    except FileNotFoundError as exc:
        raise Http404('Document file not found.') from exc

    if is_download:
        log_activity(user, owner_person, 'download', f'Downloaded {kind}:{field} ({os.path.basename(file_field.name)})')

    filename = os.path.basename(file_field.name)
    disposition = f'attachment; filename="{filename}"' if is_download else f'inline; filename="{filename}"'
    response = HttpResponse(data, content_type=content_type or 'application/pdf')
    response['Content-Disposition'] = disposition
    return response
