import io
import mimetypes
import os
import zipfile
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import generic

from .forms import (
    EducationForm,
    FamilyMemberForm,
    IdentyUpdateForm,
    JharsewaForm,
    ProfileUpdateForm,
    SpecialForm,
    UserRegisterForm,
    UserUpdateForm,
)
from .models import ActivityLog, Education, Identy, Jharsewa, Person, Special

PROTECTED_DOC_MODELS = {
    'person': (Person, {'image'}, lambda obj: obj),
    'identy': (Identy, {'idcard'}, lambda obj: obj.person),
    'jharsewa': (Jharsewa, {'document'}, lambda obj: obj.person),
    'education': (Education, {'passing', 'marksheet', 'admit'}, lambda obj: obj.person),
    'special': (Special, {'marksheet', 'admit'}, lambda obj: obj.person),
}


def _get_user_person(user):
    """Return the Person linked to `user`, creating one if missing."""
    person, _ = Person.objects.get_or_create(django_username=user)
    return person


def _accessible_people_qs(user):
    """Return queryset of Person records the user is allowed to view/manage."""
    if user.is_superuser:
        return Person.objects.all()
    return Person.objects.filter(Q(django_username=user) | Q(managed_by=user))


def _user_can_access_person(user, person):
    if person is None:
        return user.is_superuser
    if user.is_superuser:
        return True
    return person.django_username_id == user.id or person.managed_by_id == user.id


def _get_target_person(request):
    """Resolve target Person from ?person=<id> or POST person_id, enforcing access control."""
    person_id = request.POST.get('person_id') or request.GET.get('person')
    if person_id:
        return get_object_or_404(_accessible_people_qs(request.user), pk=person_id)
    return _get_user_person(request.user)


def _get_owned_object_or_404(model_class, user, pk):
    """Fetch `model_class` record owned by or managed by `user` (or any if superuser)."""
    if user.is_superuser:
        return get_object_or_404(model_class, pk=pk)
    return get_object_or_404(
        model_class,
        Q(person__django_username=user) | Q(person__managed_by=user),
        pk=pk,
    )


def _redirect_for_person(request, person):
    if person.django_username_id == request.user.id:
        return redirect('home')
    return redirect('person-detail', pk=person.pk)


def _log_activity(user, person, action, detail):
    ActivityLog.objects.create(
        user=user if getattr(user, 'is_authenticated', False) else None,
        person=person,
        action=action,
        detail=detail[:255],
    )


def _get_document_checklist(person):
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


def _get_expiring_documents(person, days=30):
    """Return Identity/Jharsewa items expired or expiring within `days` days."""
    today = timezone.localdate()
    cutoff = today + timedelta(days=days)
    alerts = []

    for ident in person.identy_set.filter(expiry_date__isnull=False, expiry_date__lte=cutoff):
        alerts.append({
            'label': f'{ident.get_id_type_display()} ({ident.cert_no})',
            'expiry_date': ident.expiry_date,
            'expired': ident.expiry_date < today,
        })

    for jhar in person.jharsewa_set.filter(expiry_date__isnull=False, expiry_date__lte=cutoff):
        alerts.append({
            'label': f'{jhar.get_type_display()} ({jhar.cert_no})',
            'expiry_date': jhar.expiry_date,
            'expired': jhar.expiry_date < today,
        })

    return sorted(alerts, key=lambda item: item['expiry_date'])


def _build_person_dashboard_context(user, person):
    checklist = _get_document_checklist(person)
    done_count = sum(1 for item in checklist if item['done'])
    return {
        'person': person,
        'checklist': checklist,
        'checklist_done': done_count,
        'checklist_total': len(checklist),
        'expiring_docs': _get_expiring_documents(person),
        'managed_members': Person.objects.filter(managed_by=user).order_by('name'),
    }


def _handle_child_create(request, form_class, template_name, context_key, success_message, label):
    """Shared handler for creating a Person-owned child record."""
    target_person = _get_target_person(request)
    extra_kwargs = {'person': target_person} if form_class is IdentyUpdateForm else {}

    if request.method == 'POST':
        form = form_class(request.POST, request.FILES, **extra_kwargs)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.person = target_person
            obj.save()
            _log_activity(request.user, target_person, 'create', f'Added {label}: {obj}')
            messages.success(request, success_message)
            return _redirect_for_person(request, target_person)
    else:
        form = form_class(**extra_kwargs)

    return render(request, template_name, {context_key: form, 'target_person': target_person})


def _handle_child_update(request, model_class, form_class, template_name, context_key, pk, success_message, label):
    """Shared handler for updating a Person-owned child record with IDOR check."""
    instance = _get_owned_object_or_404(model_class, request.user, pk)
    if request.method == 'POST':
        form = form_class(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.person = instance.person
            obj.save()
            _log_activity(request.user, instance.person, 'update', f'Updated {label}: {obj}')
            messages.success(request, success_message)
            return _redirect_for_person(request, instance.person)
    else:
        form = form_class(instance=instance)

    return render(request, template_name, {context_key: form, 'target_person': instance.person})


def _handle_child_delete(request, model_class, pk, success_message, label):
    """Shared handler for deleting a Person-owned child record with IDOR check."""
    instance = _get_owned_object_or_404(model_class, request.user, pk)
    owner = instance.person
    if request.method == 'POST':
        summary = str(instance)
        instance.delete()
        _log_activity(request.user, owner, 'delete', f'Deleted {label}: {summary}')
        messages.success(request, success_message)
        return _redirect_for_person(request, owner)
    return render(request, 'person/id_del.html', {'target_person': owner})


class PersonListView(LoginRequiredMixin, UserPassesTestMixin, generic.ListView):
    model = Person

    def test_func(self):
        return self.request.user.is_superuser

    def get_queryset(self):
        qs = Person.objects.select_related('django_username', 'father', 'mother').order_by('name', 'id')
        query = (self.request.GET.get('q') or '').strip()
        if query:
            qs = qs.filter(
                Q(name__icontains=query)
                | Q(phone__icontains=query)
                | Q(django_username__username__icontains=query)
            )
        status_filter = self.request.GET.get('filter', '')
        if status_filter == 'unvaccinated':
            qs = qs.filter(Q(vaccine__isnull=True) | Q(vaccine='') | Q(vaccine='unknown'))
        elif status_filter == 'missing_aadhaar':
            qs = qs.exclude(identy__id_type='uida')
        elif status_filter == 'missing_pan':
            qs = qs.exclude(identy__id_type='pan')
        return qs.distinct()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['query'] = self.request.GET.get('q', '')
        ctx['status_filter'] = self.request.GET.get('filter', '')
        return ctx


class PersonDetailView(LoginRequiredMixin, generic.DetailView):
    model = Person

    def get_queryset(self):
        return _accessible_people_qs(self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(_build_person_dashboard_context(self.request.user, self.object))
        return ctx


def index(request):
    """View function for home page of site."""
    num_person = Person.objects.count()
    num_id = Identy.objects.count()
    num_jhar = Jharsewa.objects.count()
    num_edu = Education.objects.count()

    num_visits = request.session.get('num_visits', 0)
    request.session['num_visits'] = num_visits + 1

    context = {
        'num_person': num_person,
        'num_id': num_id,
        'num_jhar': num_jhar,
        'num_edu': num_edu,
        'num_visits': num_visits,
    }
    return render(request, 'person/index.html', context=context)


def register(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your account has been created! You are now able to log in')
            return redirect('login')
    else:
        form = UserRegisterForm()
    return render(request, 'person/register.html', {'form': form})


@login_required
def profile(request):
    person = _get_user_person(request.user)
    if request.method == 'POST':
        u_form = UserUpdateForm(request.POST, instance=request.user)
        p_form = ProfileUpdateForm(request.POST, request.FILES, instance=person)
        if u_form.is_valid() and p_form.is_valid():
            updated_person = p_form.save(commit=False)
            updated_person.django_username = request.user
            updated_person.save()
            u_form.save()
            _log_activity(request.user, updated_person, 'update', 'Updated profile details')
            messages.success(request, 'Your account has been updated!')
            return redirect('home')
    else:
        u_form = UserUpdateForm(instance=request.user)
        p_form = ProfileUpdateForm(instance=person)

    return render(request, 'person/profile.html', {'u_form': u_form, 'p_form': p_form})


@login_required
def family_member_add(request):
    if request.method == 'POST':
        form = FamilyMemberForm(request.POST, request.FILES)
        if form.is_valid():
            member = form.save(commit=False)
            member.managed_by = request.user
            member.save()
            _log_activity(request.user, member, 'create', f'Added family member: {member.name}')
            messages.success(request, f'{member.name} has been added to your managed family members!')
            return redirect('person-detail', pk=member.pk)
    else:
        form = FamilyMemberForm()
    return render(request, 'person/family_member_form.html', {'form': form, 'is_edit': False})


@login_required
def family_member_edit(request, pk):
    member = get_object_or_404(_accessible_people_qs(request.user), pk=pk)
    if request.method == 'POST':
        form = FamilyMemberForm(request.POST, request.FILES, instance=member)
        if form.is_valid():
            updated = form.save()
            _log_activity(request.user, updated, 'update', f'Updated family member: {updated.name}')
            messages.success(request, f'{updated.name} has been updated!')
            return _redirect_for_person(request, updated)
    else:
        form = FamilyMemberForm(instance=member)
    return render(request, 'person/family_member_form.html', {'form': form, 'member': member, 'is_edit': True})


@login_required
def family_member_delete(request, pk):
    qs = Person.objects.all() if request.user.is_superuser else Person.objects.filter(managed_by=request.user)
    member = get_object_or_404(qs, pk=pk)
    if request.method == 'POST':
        name = member.name or f'Member #{member.pk}'
        member.delete()
        _log_activity(request.user, None, 'delete', f'Removed managed family member: {name}')
        messages.success(request, f'{name} has been removed.')
        return redirect('home')
    return render(request, 'person/id_del.html', {'target_person': member})


@login_required
def identy(request):
    return _handle_child_create(
        request,
        IdentyUpdateForm,
        'person/identy.html',
        'i_form',
        'Identity card has been added!',
        'Identity Card',
    )


@login_required
def jharsewa(request):
    return _handle_child_create(
        request,
        JharsewaForm,
        'person/jharsewa.html',
        'form',
        'State certificate has been added!',
        'State Certificate',
    )


@login_required
def edu(request):
    return _handle_child_create(
        request,
        EducationForm,
        'person/edu.html',
        'form',
        'Education record has been added!',
        'Education Record',
    )


@login_required
def special(request):
    return _handle_child_create(
        request,
        SpecialForm,
        'person/special.html',
        'form',
        'Higher education record has been added!',
        'Higher Education Record',
    )


@login_required
def idupdate(request, pk):
    return _handle_child_update(
        request,
        Identy,
        IdentyUpdateForm,
        'person/identy.html',
        'i_form',
        pk,
        'Identity card has been updated!',
        'Identity Card',
    )


@login_required
def jharupdate(request, pk):
    return _handle_child_update(
        request,
        Jharsewa,
        JharsewaForm,
        'person/jharsewa.html',
        'form',
        pk,
        'State certificate has been updated!',
        'State Certificate',
    )


@login_required
def eduupdate(request, pk):
    return _handle_child_update(
        request,
        Education,
        EducationForm,
        'person/edu.html',
        'form',
        pk,
        'Education record has been updated!',
        'Education Record',
    )


@login_required
def specialupdate(request, pk):
    return _handle_child_update(
        request,
        Special,
        SpecialForm,
        'person/special.html',
        'form',
        pk,
        'Higher education record has been updated!',
        'Higher Education Record',
    )


@login_required
def id_del(request, pk):
    return _handle_child_delete(request, Identy, pk, 'Identity card has been deleted!', 'Identity Card')


@login_required
def jhar_del(request, pk):
    return _handle_child_delete(request, Jharsewa, pk, 'State certificate has been deleted!', 'State Certificate')


@login_required
def edu_del(request, pk):
    return _handle_child_delete(request, Education, pk, 'Education record has been deleted!', 'Education Record')


@login_required
def special_del(request, pk):
    return _handle_child_delete(
        request,
        Special,
        pk,
        'Higher education record has been deleted!',
        'Higher Education Record',
    )


@login_required
def home(request):
    person = _get_user_person(request.user)
    return render(request, 'person/detail.html', _build_person_dashboard_context(request.user, person))


@login_required
def protected_document(request, kind, pk, field):
    """Serve uploaded files only to authorized users (owner, manager, or superuser)."""
    spec = PROTECTED_DOC_MODELS.get(kind)
    if not spec:
        raise Http404('Unknown document type.')
    model_class, allowed_fields, owner_getter = spec
    if field not in allowed_fields:
        raise Http404('Invalid document field.')

    obj = get_object_or_404(model_class, pk=pk)
    owner_person = owner_getter(obj)
    if not _user_can_access_person(request.user, owner_person):
        raise Http404('Document not found.')

    file_field = getattr(obj, field, None)
    if not file_field or not file_field.name or file_field.name == 'default.jpg':
        raise Http404('No document uploaded.')

    content_type, _ = mimetypes.guess_type(file_field.name)
    try:
        with file_field.open('rb') as doc_file:
            data = doc_file.read()
    except FileNotFoundError as exc:
        raise Http404('Document file not found.') from exc

    is_download = request.GET.get('download') == '1'
    if is_download:
        _log_activity(request.user, owner_person, 'download', f'Downloaded {kind}:{field} ({os.path.basename(file_field.name)})')

    filename = os.path.basename(file_field.name)
    disposition = f'attachment; filename="{filename}"' if is_download else f'inline; filename="{filename}"'
    response = HttpResponse(data, content_type=content_type or 'application/pdf')
    response['Content-Disposition'] = disposition
    return response


@login_required
def pdf(request, pk):
    return protected_document(request, 'identy', pk, 'idcard')


@login_required
def family_tree(request, pk=None):
    if pk is not None:
        person = get_object_or_404(_accessible_people_qs(request.user), pk=pk)
    else:
        person = _get_user_person(request.user)

    siblings_q = Q()
    if person.father_id:
        siblings_q |= Q(father_id=person.father_id)
    if person.mother_id:
        siblings_q |= Q(mother_id=person.mother_id)

    siblings = (
        _accessible_people_qs(request.user).filter(siblings_q).exclude(pk=person.pk).distinct()
        if siblings_q
        else Person.objects.none()
    )

    if person.name:
        children = (
            _accessible_people_qs(request.user)
            .filter(Q(father__name__iexact=person.name) | Q(mother__name__iexact=person.name))
            .exclude(pk=person.pk)
            .distinct()
        )
    else:
        children = Person.objects.none()

    context = {
        'person': person,
        'siblings': siblings,
        'children': children,
        'accessible_people': _accessible_people_qs(request.user).order_by('name', 'id'),
    }
    return render(request, 'person/family_tree.html', context)


@login_required
def person_print(request, pk):
    person = get_object_or_404(_accessible_people_qs(request.user), pk=pk)
    return render(request, 'person/person_print.html', {'person': person})


@login_required
def person_export_zip(request, pk):
    person = get_object_or_404(_accessible_people_qs(request.user), pk=pk)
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

    _log_activity(request.user, person, 'export', f'Exported ZIP bundle for {person.name or person.pk}')
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="family_digilocker_{person.pk}.zip"'
    return response


@login_required
def activity_log(request):
    if request.user.is_superuser:
        logs = ActivityLog.objects.select_related('user', 'person')[:100]
    else:
        logs = ActivityLog.objects.select_related('user', 'person').filter(
            Q(user=request.user) | Q(person__django_username=request.user) | Q(person__managed_by=request.user)
        ).distinct()[:100]
    return render(request, 'person/activity_log.html', {'logs': logs})
