import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import generic

from .forms import (
    EducationForm,
    FamilyMemberForm,
    IdentyUpdateForm,
    JharsewaForm,
    LandPlotForm,
    LandRecordForm,
    ProfileUpdateForm,
    SpecialForm,
    UserRegisterForm,
    UserUpdateForm,
)
from .models import ActivityLog, Education, FamilyConnection, FamilyMemberLink, Identy, Jharsewa, LandPlot, LandRecord, Parent, Person, ProfileHandover, Special
from .services import (
    _get_protected_doc_spec_and_object,
    accept_profile_handover,
    accessible_people_qs as _accessible_people_qs,
    build_land_map_payload,
    build_person_dashboard_context as _build_person_dashboard_context,
    build_person_export_zip_bytes,
    build_protected_document_response,
    cancel_profile_handover,
    claim_handover_by_code,
    convert_parent_to_person,
    convert_person_to_parent,
    create_family_connection_request,
    create_login_for_managed_member,
    create_profile_handover,
    decline_profile_handover,
    detect_file_format,
    doc_viewable_people_qs,
    get_connected_tree_owner_map,
    get_connection_metadata_map,
    get_family_chart_data,
    get_family_tree_data,
    get_owned_object_or_404 as _get_owned_object_or_404,
    get_user_person as _get_user_person,
    import_connected_family_member,
    land_records_for_person,
    log_activity as _log_activity,
    move_uploaded_document,
    remove_family_connection,
    remove_imported_family_member,
    respond_family_connection,
    suggest_inverse_relation,
    sync_person_relationships,
    tree_visible_people_qs,
    update_family_connection,
    user_can_access_land_record,
    user_can_access_person,
)


def _get_target_person(request):
    """Resolve target Person from ?person=<id> or POST person_id, enforcing access control."""
    person_id = request.POST.get('person_id') or request.GET.get('person')
    if person_id:
        return get_object_or_404(_accessible_people_qs(request.user), pk=person_id)
    return _get_user_person(request.user)


def _redirect_for_person(request, person):
    if person.django_username_id == request.user.id:
        return redirect('home')
    return redirect('person-detail', pk=person.pk)


def _handle_child_create(request, form_class, template_name, context_key, success_message, label):
    """Shared handler for creating a Person-owned child record."""
    target_person = _get_target_person(request)
    extra_kwargs = {}
    if form_class is IdentyUpdateForm:
        extra_kwargs = {'person': target_person}
    elif form_class is LandRecordForm:
        extra_kwargs = {'user': request.user}

    if request.method == 'POST':
        form = form_class(request.POST, request.FILES, **extra_kwargs)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.person = target_person
            obj.save()
            form.save_m2m()
            _log_activity(request.user, target_person, 'create', f'Added {label}: {obj}')
            messages.success(request, success_message)
            return _redirect_for_person(request, target_person)
    else:
        form = form_class(**extra_kwargs)

    return render(request, template_name, {context_key: form, 'target_person': target_person})


def _handle_child_update(request, model_class, form_class, template_name, context_key, pk, success_message, label):
    """Shared handler for updating a Person-owned child record with IDOR check."""
    instance = _get_owned_object_or_404(model_class, request.user, pk)
    old_person = instance.person
    if request.method == 'POST':
        form = form_class(request.POST, request.FILES, instance=instance, user=request.user)
        if form.is_valid():
            obj = form.save(commit=False)
            new_person = obj.person or old_person
            if not user_can_access_person(request.user, new_person):
                return HttpResponse(status=403)
            obj.person = new_person
            obj.save()
            form.save_m2m()
            if old_person and new_person.pk != old_person.pk:
                _log_activity(
                    request.user,
                    new_person,
                    'move',
                    f'Moved {label} from {old_person.name or old_person.pk} to {new_person.name or new_person.pk}: {obj}',
                )
            else:
                _log_activity(request.user, new_person, 'update', f'Updated {label}: {obj}')
            messages.success(request, success_message)
            return _redirect_for_person(request, new_person)
    else:
        form = form_class(instance=instance, user=request.user)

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
                | Q(birth_place__icontains=query)
                | Q(living_place__icontains=query)
                | Q(django_username__username__icontains=query)
            )
        status_filter = self.request.GET.get('filter', '')
        if status_filter == 'unvaccinated':
            qs = qs.filter(Q(vaccine__isnull=True) | Q(vaccine='') | Q(vaccine='unknown'))
        elif status_filter == 'missing_aadhaar':
            qs = qs.exclude(identy__id_type='uida')
        elif status_filter == 'missing_pan':
            qs = qs.exclude(identy__id_type='pan')
        elif status_filter == 'spouse':
            qs = qs.filter(Q(relation__in=['wife', 'husband']) | Q(spouse__isnull=False))
        elif status_filter == 'parents':
            qs = qs.filter(relation__in=['father', 'mother'])
        elif status_filter == 'children':
            qs = qs.filter(relation__in=['son', 'daughter'])
        elif status_filter in {'male', 'female'}:
            qs = qs.filter(gender=status_filter)
        elif status_filter == 'deceased':
            qs = qs.filter(Q(is_deceased=True) | Q(date_of_death__isnull=False))
        elif status_filter == 'living':
            qs = qs.filter(is_deceased=False, date_of_death__isnull=True)
        raw_blood_group = self.request.GET.get('blood_group') or ''
        blood_group = raw_blood_group.strip().upper()
        if blood_group:
            if blood_group in {'A', 'B', 'AB', 'O'} and raw_blood_group.endswith(' '):
                blood_group = f'{blood_group}+'
            qs = qs.filter(blood_group=blood_group)
        return qs.distinct()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx['query'] = self.request.GET.get('q', '')
        ctx['status_filter'] = self.request.GET.get('filter', '')
        raw_bg = self.request.GET.get('blood_group') or ''
        bg = raw_bg.strip().upper()
        if bg in {'A', 'B', 'AB', 'O'} and raw_bg.endswith(' '):
            bg = f'{bg}+'
        ctx['blood_group_filter'] = bg
        ctx['blood_groups'] = Person.BLOOD_GROUP_CHOICES
        return ctx


class PersonDetailView(LoginRequiredMixin, generic.DetailView):
    model = Person

    def get_queryset(self):
        return doc_viewable_people_qs(self.request.user)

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
        p_form = ProfileUpdateForm(request.POST, request.FILES, instance=person, user=request.user)
        if u_form.is_valid() and p_form.is_valid():
            updated_person = p_form.save(commit=False)
            updated_person.django_username = request.user
            updated_person.save()
            p_form.save_m2m()
            sync_person_relationships(
                request.user,
                updated_person,
                previous_spouse_id=p_form._previous_spouse_id,
            )
            u_form.save()
            _log_activity(request.user, updated_person, 'update', 'Updated profile details')
            messages.success(request, 'Your account has been updated!')
            return redirect('home')
    else:
        u_form = UserUpdateForm(instance=request.user)
        p_form = ProfileUpdateForm(instance=person, user=request.user)

    return render(request, 'person/profile.html', {'u_form': u_form, 'p_form': p_form})


@login_required
def family_member_add(request):
    initial = {}
    prefill_rel = (request.GET.get('relation') or '').strip()
    if prefill_rel in dict(Person.RELATION_CHOICES):
        initial['relation'] = prefill_rel
        inferred_gender = Person.infer_gender_from_relation(prefill_rel)
        if inferred_gender:
            initial['gender'] = inferred_gender
    if request.method == 'POST':
        form = FamilyMemberForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            member = form.save(commit=False)
            member.managed_by = request.user
            member.save()
            form.save_m2m()
            sync_person_relationships(
                request.user,
                member,
                previous_spouse_id=form._previous_spouse_id,
            )
            _log_activity(request.user, member, 'create', f'Added family member: {member.name}')
            messages.success(request, f'{member.name} has been added to your managed family members!')
            return redirect('person-detail', pk=member.pk)
    else:
        form = FamilyMemberForm(user=request.user, initial=initial)
    return render(request, 'person/family_member_form.html', {'form': form, 'is_edit': False})


@login_required
def family_member_edit(request, pk):
    member = get_object_or_404(_accessible_people_qs(request.user), pk=pk)
    if request.method == 'POST':
        form = FamilyMemberForm(request.POST, request.FILES, instance=member, user=request.user)
        if form.is_valid():
            updated = form.save()
            _log_activity(request.user, updated, 'update', f'Updated family member: {updated.name}')
            messages.success(request, f'{updated.name} has been updated!')
            return _redirect_for_person(request, updated)
    else:
        form = FamilyMemberForm(instance=member, user=request.user)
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
def land(request):
    return _handle_child_create(
        request,
        LandRecordForm,
        'person/land.html',
        'form',
        'Land record has been added!',
        'Land Record',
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
def landupdate(request, pk):
    return _handle_child_update(
        request,
        LandRecord,
        LandRecordForm,
        'person/land.html',
        'form',
        pk,
        'Land record has been updated!',
        'Land Record',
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
def land_del(request, pk):
    return _handle_child_delete(request, LandRecord, pk, 'Land record has been deleted!', 'Land Record')


@login_required
def land_detail(request, pk):
    """Display full land record details, co-owners, owner-wise share summary, and plot breakdown."""
    land_record = get_object_or_404(
        LandRecord.objects.select_related('person', 'related_map').prefetch_related(
            'co_owners', 'plots', 'plots__possession_person'
        ),
        pk=pk,
    )
    if not user_can_access_land_record(request.user, land_record, for_view=True):
        return HttpResponse(status=404)

    can_edit = user_can_access_land_record(request.user, land_record, for_view=False)
    if request.method == 'POST':
        if not can_edit:
            return HttpResponse(status=403)
        plot_form = LandPlotForm(request.POST, user=request.user)
        if plot_form.is_valid():
            plot = plot_form.save(commit=False)
            plot.land_record = land_record
            plot.save()
            _log_activity(request.user, land_record.person, 'create', f'Added plot {plot.plot_no} to {land_record}')
            messages.success(request, f'Plot {plot.plot_no} added!')
            return redirect('land-detail', pk=land_record.pk)
    else:
        plot_form = LandPlotForm(user=request.user)

    holder_filter = (request.GET.get('holder') or '').strip()
    query = (request.GET.get('q') or '').strip()
    plots_qs = land_record.plots.all()
    if holder_filter:
        plots_qs = plots_qs.filter(possession_holder__iexact=holder_filter)
    if query:
        plots_qs = plots_qs.filter(
            Q(plot_no__icontains=query)
            | Q(land_name__icontains=query)
            | Q(land_class__icontains=query)
            | Q(possession_holder__icontains=query)
            | Q(boundaries__icontains=query)
            | Q(notes__icontains=query)
        )

    return render(
        request,
        'person/land_detail.html',
        {
            'land_record': land_record,
            'plots': plots_qs,
            'share_summary': land_record.get_owner_share_summary(),
            'holder_filter': holder_filter,
            'query': query,
            'can_edit': can_edit,
            'plot_form': plot_form,
        },
    )


@login_required
def land_map(request, pk):
    """Render Jharkhand BhuNaksha-style interactive zoom/pan cadastral map with owner share highlights."""
    land_record = get_object_or_404(
        LandRecord.objects.select_related('person', 'related_map').prefetch_related(
            'co_owners', 'plots', 'plots__possession_person', 'linked_records'
        ),
        pk=pk,
    )
    if not user_can_access_land_record(request.user, land_record, for_view=True):
        return HttpResponse(status=404)

    payload = build_land_map_payload(land_record)
    target_record = payload['target_record']
    raw_holder = (request.GET.get('holder') or '').strip()
    valid_holders = {p['possession_holder'].lower() for p in payload['plots_payload']}
    holder_filter = raw_holder if raw_holder.lower() in valid_holders else ''
    initial_plot = (request.GET.get('plot') or '').strip()

    return render(
        request,
        'person/land_map.html',
        {
            'land_record': target_record,
            'source_record': land_record,
            'map_record': payload['map_record'],
            'has_cadastral_map': payload['has_cadastral_map'],
            'map_image_url': payload['map_image_url'],
            'map_width': payload['map_width'],
            'map_height': payload['map_height'],
            'share_summary': payload['share_summary'],
            'plots_payload': payload['plots_payload'],
            'holder_filter': holder_filter,
            'initial_plot': initial_plot,
            'total_plots_count': len(payload['plots_payload']),
            'total_acres': f"{sum(p['area_decimals'] for p in payload['plots_payload']) / 100:.2f}",
        },
    )


@login_required
def home(request):
    person = _get_user_person(request.user)
    return render(request, 'person/detail.html', _build_person_dashboard_context(request.user, person))


@login_required
def protected_document(request, kind, pk, field):
    """Serve uploaded files only to authorized users (owner, manager, or superuser)."""
    return build_protected_document_response(
        request.user,
        kind,
        pk,
        field,
        is_download=request.GET.get('download') == '1',
    )


@login_required
def pdf(request, pk):
    return protected_document(request, 'identy', pk, 'idcard')


@login_required
def move_document(request, kind, pk, field):
    """Move an uploaded file to another family member and/or document category."""
    source_obj, source_owner = _get_protected_doc_spec_and_object(request.user, kind, pk, field)
    src_file = getattr(source_obj, field, None)
    if not src_file or not src_file.name or src_file.name == 'default.jpg':
        return HttpResponse(status=404)

    filename = os.path.basename(src_file.name)
    head = b''
    try:
        with src_file.open('rb') as doc_file:
            head = doc_file.read(1024)
    except OSError:
        head = b''
    _, _, category = detect_file_format(head, filename)
    is_image = category == 'image'
    accessible_people = _accessible_people_qs(request.user).order_by('name', 'id')
    today_iso = timezone.localdate().isoformat()
    error = None

    selected_person_id = source_owner.pk if source_owner else None
    selected_kind = kind
    selected_field = field

    if request.method == 'POST':
        selected_kind = request.POST.get('target_kind') or kind
        selected_field = request.POST.get('target_field') or ''
        raw_person_id = request.POST.get('target_person')
        target_person = get_object_or_404(accessible_people, pk=raw_person_id) if raw_person_id else source_owner
        selected_person_id = target_person.pk if target_person else selected_person_id

        metadata = {}
        if selected_kind == 'identy':
            metadata = {
                'id_type': request.POST.get('id_type', 'other'),
                'cert_no': request.POST.get('cert_no_identy', ''),
                'remark': request.POST.get('remark', ''),
            }
        elif selected_kind == 'jharsewa':
            metadata = {
                'type': request.POST.get('jhar_type', 'resident'),
                'cert_no': request.POST.get('cert_no_jhar', ''),
                'token_no': request.POST.get('token_no', ''),
                'date_of_issue': request.POST.get('date_of_issue', today_iso),
            }
        elif selected_kind == 'education':
            metadata = {
                'exam_passed': request.POST.get('edu_exam', '10'),
                'board': request.POST.get('board', 'cbse'),
                'roll_no': request.POST.get('roll_no', ''),
                'year_of_pass': request.POST.get('year_of_pass_edu', today_iso),
                'scored': request.POST.get('scored_edu', ''),
            }
        elif selected_kind == 'special':
            metadata = {
                'exam_passed': request.POST.get('special_exam', 'sem1'),
                'specialisation': request.POST.get('specialisation', ''),
                'year_of_pass': request.POST.get('year_of_pass_special', today_iso),
                'scored': request.POST.get('scored_special', ''),
            }
        elif selected_kind == 'land':
            metadata = {
                'doc_type': request.POST.get('land_doc_type', 'register2'),
                'district': request.POST.get('district', ''),
                'anchal': request.POST.get('anchal', ''),
                'mauza': request.POST.get('mauza', ''),
                'khata_no': request.POST.get('khata_no', ''),
                'plot_no': request.POST.get('plot_no', ''),
                'area': request.POST.get('area', ''),
                'receipt_or_ref': request.POST.get('receipt_or_ref', ''),
                'record_date': request.POST.get('record_date', ''),
                'remark': request.POST.get('land_remark', ''),
            }

        try:
            move_uploaded_document(
                request.user,
                source_kind=kind,
                source_pk=pk,
                source_field=field,
                target_person=target_person,
                target_kind=selected_kind,
                target_field=selected_field or None,
                metadata=metadata,
                delete_source=request.POST.get('delete_source') == '1',
            )
            messages.success(request, f'Moved {filename} successfully!')
            return _redirect_for_person(request, target_person)
        except ValidationError as exc:
            error = '; '.join(exc.messages)

    degree_options = []
    for key, val in Special.DEGREE:
        if isinstance(val, (list, tuple)):
            for sub_val, sub_label in val:
                degree_options.append((sub_val, f'{key}: {sub_label}'))
        else:
            degree_options.append((key, val))

    return render(
        request,
        'person/move_document.html',
        {
            'source_kind': kind,
            'source_pk': pk,
            'source_field': field,
            'source_owner': source_owner,
            'filename': filename,
            'is_image': is_image,
            'accessible_people': accessible_people,
            'selected_person_id': selected_person_id,
            'selected_kind': selected_kind,
            'selected_field': selected_field,
            'id_types': Identy.ID,
            'jhar_types': Jharsewa.JHAR,
            'land_types': LandRecord.DOC_TYPES,
            'exam_choices': Education.EXAM,
            'board_choices': Education.BOARD,
            'degree_options': degree_options,
            'prefill_id_type': getattr(source_obj, 'id_type', 'other') or 'other',
            'prefill_jhar_type': getattr(source_obj, 'type', 'resident') or 'resident',
            'prefill_cert_no': getattr(source_obj, 'cert_no', '') or os.path.splitext(filename)[0],
            'prefill_remark': getattr(source_obj, 'remark', '') or '',
            'prefill_token_no': getattr(source_obj, 'token_no', '') or '',
            'prefill_date_of_issue': (
                source_obj.date_of_issue.isoformat()
                if getattr(source_obj, 'date_of_issue', None)
                else today_iso
            ),
            'prefill_year_of_pass': (
                source_obj.year_of_pass.isoformat()
                if getattr(source_obj, 'year_of_pass', None)
                else today_iso
            ),
            'prefill_roll_no': getattr(source_obj, 'roll_no', '') or '',
            'prefill_scored': getattr(source_obj, 'scored', '') or '',
            'prefill_specialisation': getattr(source_obj, 'specialisation', '') or '',
            'prefill_land_doc_type': getattr(source_obj, 'doc_type', 'register2') or 'register2',
            'prefill_district': getattr(source_obj, 'district', '') or '',
            'prefill_anchal': getattr(source_obj, 'anchal', '') or '',
            'prefill_mauza': getattr(source_obj, 'mauza', '') or '',
            'prefill_khata_no': getattr(source_obj, 'khata_no', '') or '',
            'prefill_plot_no': getattr(source_obj, 'plot_no', '') or '',
            'prefill_area': getattr(source_obj, 'area', '') or '',
            'prefill_receipt_or_ref': getattr(source_obj, 'receipt_or_ref', '') or '',
            'prefill_record_date': (
                source_obj.record_date.isoformat()
                if getattr(source_obj, 'record_date', None)
                else ''
            ),
            'default_delete_source': kind in {'identy', 'jharsewa', 'land'},
            'error': error,
        },
    )


@login_required
def family_tree(request, pk=None):
    if pk is not None:
        person = get_object_or_404(tree_visible_people_qs(request.user), pk=pk)
    else:
        person = _get_user_person(request.user)

    context = get_family_tree_data(request.user, person)
    context['chart_data'] = get_family_chart_data(request.user, person, request=request, use_api_urls=False)
    return render(request, 'person/family_tree.html', context)


@login_required
def convert_parent_to_person_view(request, pk):
    if request.method != 'POST':
        return redirect('family-tree')
    parent = get_object_or_404(Parent, pk=pk)
    relation = (request.POST.get('relation') or '').strip()
    member, created = convert_parent_to_person(request.user, parent, relation=relation)
    if created:
        messages.success(request, f'Converted "{member.name}" into a Member Profile and linked related children!')
    else:
        messages.info(request, f'Linked "{member.name}" to existing Member Profile.')
    next_url = request.POST.get('next')
    if next_url:
        return redirect(next_url)
    return redirect('family-tree-person', pk=member.pk)


@login_required
def convert_person_to_parent_view(request, pk):
    if request.method != 'POST':
        return redirect('family-tree-person', pk=pk)
    parent_person = get_object_or_404(_accessible_people_qs(request.user), pk=pk)
    role = (request.POST.get('role') or 'father').strip()
    child_ids = [int(cid) for cid in request.POST.getlist('child_ids') if cid.isdigit()]
    convert_person_to_parent(request.user, parent_person, role=role, child_ids=child_ids)
    messages.success(request, f'{parent_person.name or "Member"} is now enabled as a Parent in the Family Tree!')
    return redirect('family-tree-person', pk=parent_person.pk)


@login_required
def person_print(request, pk):
    person = get_object_or_404(doc_viewable_people_qs(request.user), pk=pk)
    return render(
        request,
        'person/person_print.html',
        {
            'person': person,
            'land_records': land_records_for_person(person),
        },
    )


@login_required
def person_export_zip(request, pk):
    person = get_object_or_404(doc_viewable_people_qs(request.user), pk=pk)
    zip_bytes = build_person_export_zip_bytes(request.user, person)
    response = HttpResponse(zip_bytes, content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="family_digilocker_{person.pk}.zip"'
    return response


@login_required
def family_network(request):
    """Manage profile handovers and mutual family account connections."""
    incoming_handovers = []
    for h in ProfileHandover.objects.filter(target_user=request.user, status='pending').select_related('from_user', 'source_person'):
        sender_person = _get_user_person(h.from_user)
        incoming_handovers.append({
            'handover': h,
            'sender_person': sender_person,
            'suggested_relation': suggest_inverse_relation(h.source_relation, sender_person.gender),
        })

    outgoing_handovers = ProfileHandover.objects.filter(from_user=request.user).select_related('source_person', 'target_user')[:20]

    incoming_connections = []
    for c in FamilyConnection.objects.filter(to_user=request.user, status='pending').select_related('from_user'):
        sender_person = _get_user_person(c.from_user)
        incoming_connections.append({
            'connection': c,
            'sender_person': sender_person,
            'suggested_relation': suggest_inverse_relation(c.from_relation, sender_person.gender),
        })

    outgoing_connections = FamilyConnection.objects.filter(from_user=request.user, status='pending').select_related('to_user')
    conn_map = get_connection_metadata_map(request.user)
    tree_owner_map = get_connected_tree_owner_map(request.user)
    imported_links = list(
        FamilyMemberLink.objects.filter(user=request.user).select_related('person', 'person__django_username', 'person__managed_by')
    )
    imported_ids = {link.person_id for link in imported_links}
    available_to_import = [
        meta
        for pid, meta in tree_owner_map.items()
        if pid not in imported_ids
    ]
    managed_unlinked = Person.objects.filter(managed_by=request.user, django_username__isnull=True).order_by('name')

    return render(
        request,
        'person/family_network.html',
        {
            'incoming_handovers': incoming_handovers,
            'outgoing_handovers': outgoing_handovers,
            'incoming_connections': incoming_connections,
            'outgoing_connections': outgoing_connections,
            'connected_members': list(conn_map.values()),
            'imported_links': imported_links,
            'available_to_import': available_to_import,
            'managed_unlinked': managed_unlinked,
            'relation_choices': Person.RELATION_CHOICES,
        },
    )


@login_required
def create_member_login_view(request, pk):
    """Create a login account directly for a managed family member."""
    qs = Person.objects.all() if request.user.is_superuser else Person.objects.filter(managed_by=request.user)
    member = get_object_or_404(qs, pk=pk)
    if request.method == 'POST':
        username = request.POST.get('username', '')
        password = request.POST.get('password', '')
        email = request.POST.get('email', '')
        keep_connected = request.POST.get('keep_connected') == '1'
        allow_edit_by_creator = request.POST.get('allow_edit_by_creator') == '1'
        share_docs_with_creator = request.POST.get('share_docs_with_creator') == '1'
        share_my_docs = request.POST.get('share_my_docs') == '1'
        allow_member_edit_me = request.POST.get('allow_member_edit_me') == '1'
        try:
            new_user, updated_member, _ = create_login_for_managed_member(
                request.user,
                member,
                username=username,
                password=password,
                email=email,
                keep_connected=keep_connected,
                allow_edit_by_creator=allow_edit_by_creator,
                share_docs_with_creator=share_docs_with_creator,
                share_my_docs=share_my_docs,
                allow_member_edit_me=allow_member_edit_me,
            )
            messages.success(
                request,
                f'Created login @{new_user.username} for {updated_member.name or new_user.username}!',
            )
            return redirect('family-network')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return render(request, 'person/create_member_login.html', {'member': member})


@login_required
def import_member_view(request):
    if request.method == 'POST':
        person_id = request.POST.get('person_id')
        relation = request.POST.get('relation', '')
        target_person = get_object_or_404(Person, pk=person_id) if person_id else None
        try:
            link = import_connected_family_member(request.user, target_person, relation=relation)
            messages.success(
                request,
                f'Imported {link.person.name or link.person.pk} into your family as {link.get_relation_display() or "Family Member"}!',
            )
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def import_member_remove_view(request, pk):
    if request.method == 'POST':
        link = get_object_or_404(FamilyMemberLink, pk=pk, user=request.user)
        try:
            remove_imported_family_member(request.user, link)
            messages.info(request, 'Removed imported family member link.')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def handover_member(request, pk):
    """Initiate handover of a managed family member profile to their own login."""
    qs = Person.objects.all() if request.user.is_superuser else Person.objects.filter(managed_by=request.user)
    member = get_object_or_404(qs, pk=pk)
    if request.method == 'POST':
        target_username = request.POST.get('target_username', '')
        keep_connected = request.POST.get('keep_connected') == '1'
        try:
            handover = create_profile_handover(
                request.user,
                member,
                target_username=target_username,
                keep_connected=keep_connected,
            )
            messages.success(
                request,
                f'Handover created for {handover.source_person_name}! Claim code: {handover.claim_code}'
                + (f' (Sent to {handover.target_username})' if handover.target_username else ''),
            )
            return redirect('family-network')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return render(request, 'person/handover_form.html', {'member': member})


@login_required
def handover_accept(request, pk):
    if request.method != 'POST':
        return redirect('family-network')
    handover = get_object_or_404(ProfileHandover, pk=pk)
    rel = (request.POST.get('add_sender_as_relation') or '').strip()
    share_docs = request.POST.get('share_docs_with_sender') == '1'
    try:
        _, accepted, _ = accept_profile_handover(
            request.user,
            handover,
            add_sender_as_relation=rel,
            share_docs_with_sender=share_docs,
        )
        messages.success(request, f'Accepted "{accepted.source_person_name}" into your account!')
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def handover_claim(request):
    if request.method != 'POST':
        return redirect('family-network')
    code = request.POST.get('claim_code', '')
    rel = (request.POST.get('add_sender_as_relation') or '').strip()
    share_docs = request.POST.get('share_docs_with_sender') == '1'
    try:
        _, accepted, _ = claim_handover_by_code(
            request.user,
            code,
            add_sender_as_relation=rel,
            share_docs_with_sender=share_docs,
        )
        messages.success(request, f'Claimed "{accepted.source_person_name}" into your account!')
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def handover_decline(request, pk):
    if request.method == 'POST':
        handover = get_object_or_404(ProfileHandover, pk=pk, target_user=request.user)
        try:
            decline_profile_handover(request.user, handover)
            messages.info(request, 'Handover request declined.')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def handover_cancel(request, pk):
    if request.method == 'POST':
        handover = get_object_or_404(ProfileHandover, pk=pk, from_user=request.user)
        try:
            cancel_profile_handover(request.user, handover)
            messages.info(request, 'Handover cancelled.')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def connection_request(request):
    if request.method == 'POST':
        target_username = request.POST.get('target_username', '')
        relation = request.POST.get('relation', '')
        share_docs = request.POST.get('share_docs') == '1'
        share_tree = True if 'has_share_tree' not in request.POST else (request.POST.get('share_tree') == '1')
        allow_edit = False if 'has_allow_edit' not in request.POST else (request.POST.get('allow_edit') == '1')
        try:
            conn = create_family_connection_request(
                request.user,
                target_username=target_username,
                relation=relation,
                share_docs=share_docs,
                share_tree=share_tree,
                allow_edit=allow_edit,
            )
            if conn.status == 'accepted':
                messages.success(request, f'Connected with {target_username}!')
            else:
                messages.success(request, f'Family link request sent to {target_username}.')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def connection_respond(request, pk):
    if request.method == 'POST':
        conn = get_object_or_404(FamilyConnection, pk=pk, to_user=request.user)
        action = request.POST.get('action', 'accept')
        relation = request.POST.get('relation', '')
        share_docs = request.POST.get('share_docs') == '1'
        share_tree = True if 'has_share_tree' not in request.POST else (request.POST.get('share_tree') == '1')
        allow_edit = False if 'has_allow_edit' not in request.POST else (request.POST.get('allow_edit') == '1')
        try:
            respond_family_connection(
                request.user,
                conn,
                action=action,
                relation=relation,
                share_docs=share_docs,
                share_tree=share_tree,
                allow_edit=allow_edit,
            )
            messages.success(request, 'Family connection updated.')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def connection_toggle_docs(request, pk):
    if request.method == 'POST':
        conn = get_object_or_404(FamilyConnection, pk=pk)
        share_docs = request.POST.get('share_docs') == '1'
        share_tree = (request.POST.get('share_tree') == '1') if 'has_share_tree' in request.POST else None
        allow_edit = (request.POST.get('allow_edit') == '1') if 'has_allow_edit' in request.POST else None
        relation = request.POST.get('relation')
        try:
            update_family_connection(
                request.user,
                conn,
                share_docs=share_docs,
                share_tree=share_tree,
                allow_edit=allow_edit,
                relation=relation,
            )
            messages.success(request, 'Connection settings updated.')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def connection_remove(request, pk):
    if request.method == 'POST':
        conn = get_object_or_404(FamilyConnection, pk=pk)
        try:
            remove_family_connection(request.user, conn)
            messages.info(request, 'Disconnected family member.')
        except ValidationError as exc:
            messages.error(request, '; '.join(exc.messages))
    return redirect('family-network')


@login_required
def activity_log(request):
    if request.user.is_superuser:
        logs = ActivityLog.objects.select_related('user', 'person')[:100]
    else:
        logs = ActivityLog.objects.select_related('user', 'person').filter(
            Q(user=request.user) | Q(person__django_username=request.user) | Q(person__managed_by=request.user)
        ).distinct()[:100]
    return render(request, 'person/activity_log.html', {'logs': logs})
