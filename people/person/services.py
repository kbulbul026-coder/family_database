import io
import mimetypes
import os
import secrets
import zipfile
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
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
    FamilyConnection,
    FamilyMemberLink,
    Identy,
    Jharsewa,
    Parent,
    Person,
    ProfileHandover,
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
    """Return queryset of Person records the user is allowed to edit/manage (own, managed, or allow_edit connections)."""
    if user.is_superuser:
        return Person.objects.all()
    edit_ids = editable_connected_person_ids(user)
    if not edit_ids:
        return Person.objects.filter(Q(django_username=user) | Q(managed_by=user))
    return Person.objects.filter(Q(django_username=user) | Q(managed_by=user) | Q(pk__in=edit_ids))


def accepted_connections_for_user(user):
    """Return accepted FamilyConnection records involving `user`."""
    if not user or not getattr(user, 'is_authenticated', False):
        return FamilyConnection.objects.none()
    return FamilyConnection.objects.filter(status='accepted').filter(
        Q(from_user=user) | Q(to_user=user)
    ).select_related('from_user', 'to_user')


def get_connection_metadata_map(user):
    """Map connected login's primary Person.pk -> connection metadata from `user`'s perspective."""
    if not user or not getattr(user, 'is_authenticated', False):
        return {}
    conns = list(accepted_connections_for_user(user))
    if not conns:
        return {}

    other_user_ids = [
        c.to_user_id if c.from_user_id == user.id else c.from_user_id
        for c in conns
    ]
    people_by_uid = {
        p.django_username_id: p
        for p in Person.objects.filter(django_username_id__in=other_user_ids)
    }
    rel_labels = dict(Person.RELATION_CHOICES)
    result = {}
    for conn in conns:
        if conn.from_user_id == user.id:
            other_user = conn.to_user
            my_rel = conn.from_relation
            can_edit_other = conn.allow_edit_to
            i_allow_edit = conn.allow_edit_from
            can_view_docs = conn.share_docs_to or can_edit_other
            i_share_docs = conn.share_docs_from
            can_view_tree = conn.share_tree_to
            i_share_tree = conn.share_tree_from
        else:
            other_user = conn.from_user
            my_rel = conn.to_relation
            can_edit_other = conn.allow_edit_from
            i_allow_edit = conn.allow_edit_to
            can_view_docs = conn.share_docs_from or can_edit_other
            i_share_docs = conn.share_docs_to
            can_view_tree = conn.share_tree_from
            i_share_tree = conn.share_tree_to
        other_person = people_by_uid.get(other_user.id)
        if not other_person:
            continue
        result[other_person.pk] = {
            'connection': conn,
            'other_user': other_user,
            'person': other_person,
            'relation': my_rel,
            'relation_display': rel_labels.get(my_rel, ''),
            'can_view_docs': can_view_docs,
            'i_share_docs': i_share_docs,
            'can_view_tree': can_view_tree,
            'i_share_tree': i_share_tree,
            'can_edit_other': can_edit_other,
            'i_allow_edit': i_allow_edit,
        }
    return result


def get_connected_tree_owner_map(user):
    """Map every connected Person.pk (primary login + their managed tree members + imported links) -> metadata."""
    conn_map = get_connection_metadata_map(user)
    if not conn_map:
        return {}
    expanded = dict(conn_map)
    tree_shared_by_uid = {
        meta['other_user'].id: meta
        for meta in conn_map.values()
        if meta['can_view_tree']
    }
    if tree_shared_by_uid:
        for member in Person.objects.filter(managed_by_id__in=tree_shared_by_uid.keys()):
            if member.pk not in expanded:
                parent_meta = tree_shared_by_uid[member.managed_by_id]
                expanded[member.pk] = {
                    **parent_meta,
                    'person': member,
                    'is_managed_tree_member': True,
                    'relation': member.relation,
                    'relation_display': member.get_relation_display() if member.relation else '',
                }

    # Apply any explicit FamilyMemberLink imports for members belonging to connected logins.
    rel_labels = dict(Person.RELATION_CHOICES)
    for link in FamilyMemberLink.objects.filter(user=user, person_id__in=expanded.keys()).select_related('person'):
        meta = expanded.get(link.person_id)
        if meta is not None:
            meta = dict(meta)
            meta['is_imported'] = True
            meta['import_link_id'] = link.id
            if link.relation:
                meta['relation'] = link.relation
                meta['relation_display'] = rel_labels.get(link.relation, '')
            expanded[link.person_id] = meta

    return expanded


def editable_connected_person_ids(user):
    """Return list of connected Person IDs that granted `user` edit access."""
    if not user or not getattr(user, 'is_authenticated', False):
        return []
    return [pid for pid, meta in get_connected_tree_owner_map(user).items() if meta.get('can_edit_other')]


def connected_person_ids(user):
    """Return list of Person IDs visible via accepted FamilyConnection (including whole managed trees when shared)."""
    return list(get_connected_tree_owner_map(user).keys())


def doc_shared_person_ids(user):
    """Return list of connected Person IDs whose documents `user` may view read-only or edit."""
    return [pid for pid, meta in get_connected_tree_owner_map(user).items() if meta['can_view_docs']]


def tree_visible_people_qs(user):
    """Return manageable people plus accepted connected family accounts."""
    if user.is_superuser:
        return Person.objects.all()
    conn_ids = connected_person_ids(user)
    if not conn_ids:
        return accessible_people_qs(user)
    return Person.objects.filter(
        Q(django_username=user) | Q(managed_by=user) | Q(pk__in=conn_ids)
    )


def doc_viewable_people_qs(user):
    """Return manageable people plus connected accounts that enabled document sharing or edit access."""
    if user.is_superuser:
        return Person.objects.all()
    shared_ids = doc_shared_person_ids(user)
    if not shared_ids:
        return accessible_people_qs(user)
    return Person.objects.filter(
        Q(django_username=user) | Q(managed_by=user) | Q(pk__in=shared_ids)
    )


def user_can_access_person(user, person):
    """Return True if `user` owns, manages, is superuser, or has allow_edit permission for `person`."""
    if person is None:
        return user.is_superuser
    if user.is_superuser:
        return True
    if person.django_username_id == user.id or person.managed_by_id == user.id:
        return True
    return person.pk in editable_connected_person_ids(user)


def user_can_link_person(user, person):
    """Return True if `user` can link `person` in their family tree (manageable or connected)."""
    if user_can_access_person(user, person):
        return True
    return person is not None and person.pk in connected_person_ids(user)


def user_can_view_person_docs(user, person):
    """Return True if `user` can view/download documents for `person`."""
    if user_can_access_person(user, person):
        return True
    return person is not None and person.pk in doc_shared_person_ids(user)


def get_owned_object_or_404(model_class, user, pk):
    """Fetch `model_class` record owned/managed by `user` or editable via connection (or any if superuser)."""
    if user.is_superuser:
        return get_object_or_404(model_class, pk=pk)
    edit_ids = editable_connected_person_ids(user)
    q = Q(person__django_username=user) | Q(person__managed_by=user)
    if edit_ids:
        q |= Q(person_id__in=edit_ids)
    return get_object_or_404(model_class, q, pk=pk)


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
    """Build checklist, expiring documents, and managed/connected members summary for a Person."""
    checklist = get_document_checklist(person)
    done_count = sum(1 for item in checklist if item['done'])
    conn_map = get_connection_metadata_map(user)
    can_edit = user_can_access_person(user, person)
    conn_meta = conn_map.get(person.pk)
    pending_handovers = ProfileHandover.objects.filter(target_user=user, status='pending').count()
    pending_connections = FamilyConnection.objects.filter(to_user=user, status='pending').count()
    return {
        'person': person,
        'can_edit': can_edit,
        'connection_meta': conn_meta,
        'checklist': checklist,
        'checklist_done': done_count,
        'checklist_total': len(checklist),
        'expiring_docs': get_expiring_documents(person),
        'managed_members': Person.objects.filter(managed_by=user).order_by('name'),
        'connected_members': list(conn_map.values()),
        'pending_handovers_count': pending_handovers,
        'pending_connections_count': pending_connections,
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
            valid_rel = inferred_relation if inferred_relation in dict(Person.RELATION_CHOICES) else ''
            member = Person.objects.create(
                name=clean_name,
                managed_by=user if getattr(user, 'is_authenticated', False) else None,
                relation=valid_rel,
                gender=Person.infer_gender_from_relation(valid_rel),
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
    if not parent_person.gender:
        parent_person.gender = 'female' if clean_role == 'mother' else 'male'
        parent_person.save(update_fields=['gender'])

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
    if not person.gender and person.relation:
        inferred_gender = Person.infer_gender_from_relation(person.relation)
        if inferred_gender:
            person.gender = inferred_gender
            fields_to_save.append('gender')

    if person.spouse_id == person.pk:
        person.spouse = None
        fields_to_save.append('spouse')
    if person.father_person_id == person.pk:
        person.father_person = None
        fields_to_save.append('father_person')
    if person.mother_person_id == person.pk:
        person.mother_person = None
        fields_to_save.append('mother_person')

    if person.father_person_id and user_can_link_person(user, person.father_person):
        father_parent = ensure_parent_for_person(person.father_person)
        if father_parent and person.father_id != father_parent.pk:
            person.father = father_parent
            fields_to_save.append('father')
    elif person.father_id and person.father and person.father.person_id:
        if user_can_link_person(user, person.father.person) and person.father_person_id != person.father.person_id:
            person.father_person = person.father.person
            fields_to_save.append('father_person')

    if person.mother_person_id and user_can_link_person(user, person.mother_person):
        mother_parent = ensure_parent_for_person(person.mother_person)
        if mother_parent and person.mother_id != mother_parent.pk:
            person.mother = mother_parent
            fields_to_save.append('mother')
    elif person.mother_id and person.mother and person.mother.person_id:
        if user_can_link_person(user, person.mother.person) and person.mother_person_id != person.mother.person_id:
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

    owner_user_id = person.managed_by_id or (user.id if user and getattr(user, 'is_authenticated', False) else None)
    if owner_user_id and person.django_username_id != owner_user_id:
        primary_person = Person.objects.filter(django_username_id=owner_user_id).first()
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
    """Find the accessible spouse Person via direct link, reverse link, co-parent link, or relation."""
    if person.spouse_id:
        direct = accessible.filter(pk=person.spouse_id).exclude(pk=person.pk).first()
        if direct is not None:
            return direct
    reverse = accessible.filter(spouse_id=person.pk).exclude(pk=person.pk).first()
    if reverse is not None:
        return reverse
    if person.django_username_id:
        managed_spouse = (
            accessible.filter(managed_by_id=person.django_username_id, relation__in=['wife', 'husband'])
            .exclude(pk=person.pk)
            .first()
        )
        if managed_spouse is not None:
            return managed_spouse
    if person.relation in {'wife', 'husband'} and person.managed_by_id:
        owner_spouse = accessible.filter(django_username_id=person.managed_by_id).exclude(pk=person.pk).first()
        if owner_spouse is not None:
            return owner_spouse

    # Co-parent inference: if a child links both father_person and mother_person, resolve the co-parent.
    co_mother_ids = list(
        accessible.filter(
            Q(father_person_id=person.pk) | Q(father__person_id=person.pk),
            mother_person_id__isnull=False,
        )
        .exclude(mother_person_id=person.pk)
        .values_list('mother_person_id', flat=True)
    )
    if co_mother_ids:
        co_mother = accessible.filter(pk__in=co_mother_ids).first()
        if co_mother is not None:
            return co_mother
    co_father_ids = list(
        accessible.filter(
            Q(mother_person_id=person.pk) | Q(mother__person_id=person.pk),
            father_person_id__isnull=False,
        )
        .exclude(father_person_id=person.pk)
        .values_list('father_person_id', flat=True)
    )
    if co_father_ids:
        co_father = accessible.filter(pk__in=co_father_ids).first()
        if co_father is not None:
            return co_father

    if person.managed_by_id and person.relation in {'father', 'mother'}:
        pair_rel = 'mother' if person.relation == 'father' else 'father'
        pair_candidates = list(
            accessible.filter(managed_by_id=person.managed_by_id, relation=pair_rel)
            .exclude(pk=person.pk)[:2]
        )
        if len(pair_candidates) == 1:
            return pair_candidates[0]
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


def _resolve_children_for_person(user, visible, person, *, spouse=None, conn_map=None, tree_conn_map=None, exclude_ids=None):
    """Resolve sorted direct children for `person` (and `spouse`) without cyclic or ancestor duplicates."""
    excluded = set(exclude_ids or set()) | {person.pk}
    if spouse is not None:
        excluded.add(spouse.pk)

    children_q = (
        Q(father_person_id=person.pk)
        | Q(mother_person_id=person.pk)
        | Q(father__person_id=person.pk)
        | Q(mother__person_id=person.pk)
    )
    if person.name:
        children_q |= Q(father__name__iexact=person.name) | Q(mother__name__iexact=person.name)
    if spouse is not None:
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
    if spouse is not None and spouse.django_username_id:
        children_q |= Q(managed_by_id=spouse.django_username_id, relation__in=['son', 'daughter'])

    children_list = list(visible.filter(children_q).exclude(pk__in=excluded).distinct())
    seen_child = {c.pk for c in children_list}
    if person.django_username_id == user.id:
        for map_src in (conn_map or {}, tree_conn_map or {}):
            for meta in map_src.values():
                other_p = meta.get('person')
                if not other_p or other_p.pk in seen_child or other_p.pk in excluded:
                    continue
                if meta.get('relation') in {'son', 'daughter'}:
                    children_list.append(other_p)
                    seen_child.add(other_p.pk)

    children_list.sort(key=lambda c: ((c.name or '').lower(), c.pk))
    return children_list


def get_family_tree_data(user, person):
    """Return spouse, parent profiles, convertible parent records, siblings, children, and child subtrees."""
    visible = tree_visible_people_qs(user)
    conn_map = get_connection_metadata_map(user)
    tree_conn_map = get_connected_tree_owner_map(user)
    spouse = _resolve_spouse_for_tree(visible, person)

    father_person = _resolve_parent_person_for_tree(visible, person, 'father')
    mother_person = _resolve_parent_person_for_tree(visible, person, 'mother')

    # Also resolve connected accounts via FamilyConnection relations when viewing own profile.
    if person.django_username_id == user.id:
        for meta in conn_map.values():
            rel = meta['relation']
            other_p = meta['person']
            if other_p.pk == person.pk:
                continue
            if rel in {'wife', 'husband'} and spouse is None:
                spouse = other_p
            elif rel == 'father' and father_person is None:
                father_person = other_p
            elif rel == 'mother' and mother_person is None:
                mother_person = other_p

    spouse_father_person = _resolve_parent_person_for_tree(visible, spouse, 'father') if spouse else None
    spouse_mother_person = _resolve_parent_person_for_tree(visible, spouse, 'mother') if spouse else None

    grandparents = {
        'paternal_grandfather': _resolve_parent_person_for_tree(visible, father_person, 'father') if father_person else None,
        'paternal_grandmother': _resolve_parent_person_for_tree(visible, father_person, 'mother') if father_person else None,
        'maternal_grandfather': _resolve_parent_person_for_tree(visible, mother_person, 'father') if mother_person else None,
        'maternal_grandmother': _resolve_parent_person_for_tree(visible, mother_person, 'mother') if mother_person else None,
    }

    ancestor_and_focus_ids = {
        p_obj.pk
        for p_obj in [
            person,
            spouse,
            father_person,
            mother_person,
            spouse_father_person,
            spouse_mother_person,
            *grandparents.values(),
        ]
        if p_obj is not None
    }

    children_list = _resolve_children_for_person(
        user,
        visible,
        person,
        spouse=spouse,
        conn_map=conn_map,
        tree_conn_map=tree_conn_map,
        exclude_ids=ancestor_and_focus_ids,
    )
    child_ids = {c.pk for c in children_list}

    child_families = []
    used_grandchild_ids = set(ancestor_and_focus_ids) | child_ids
    for child in children_list:
        c_spouse = _resolve_spouse_for_tree(visible, child)
        if c_spouse is not None and c_spouse.pk in used_grandchild_ids:
            c_spouse = None
        c_exclude = set(used_grandchild_ids)
        if c_spouse is not None:
            c_exclude.add(c_spouse.pk)
        c_children = _resolve_children_for_person(
            user,
            visible,
            child,
            spouse=c_spouse,
            conn_map=conn_map,
            tree_conn_map=tree_conn_map,
            exclude_ids=c_exclude,
        )
        used_grandchild_ids.update(gc.pk for gc in c_children)
        child_families.append(
            {
                'person': child,
                'spouse': c_spouse,
                'children': c_children,
            }
        )

    siblings_q = Q()
    if person.father_person_id:
        siblings_q |= Q(father_person_id=person.father_person_id)
    if person.mother_person_id:
        siblings_q |= Q(mother_person_id=person.mother_person_id)
    if person.father_id:
        siblings_q |= Q(father_id=person.father_id)
    if person.mother_id:
        siblings_q |= Q(mother_id=person.mother_id)
    if person.django_username_id:
        siblings_q |= Q(managed_by_id=person.django_username_id, relation__in=['brother', 'sister'])

    sib_exclude = set(ancestor_and_focus_ids) | child_ids
    siblings_list = (
        list(visible.filter(siblings_q).exclude(pk__in=sib_exclude).distinct())
        if siblings_q
        else []
    )
    if person.django_username_id == user.id:
        seen_sib = {s.pk for s in siblings_list}
        for map_src in (conn_map, tree_conn_map):
            for meta in map_src.values():
                other_p = meta.get('person')
                if not other_p or other_p.pk in seen_sib or other_p.pk in sib_exclude:
                    continue
                if meta.get('relation') in {'brother', 'sister'}:
                    siblings_list.append(other_p)
                    seen_sib.add(other_p.pk)
    siblings_list.sort(key=lambda s: ((s.name or '').lower(), s.pk))

    unlinked_parents = (
        Parent.objects.filter(person__isnull=True)
        .filter(Q(beta__in=accessible_people_qs(user)) | Q(child__in=accessible_people_qs(user)))
        .exclude(name__isnull=True)
        .exclude(name='')
        .distinct()
        .order_by('name')
    )
    viewable_doc_ids = set(doc_viewable_people_qs(user).values_list('pk', flat=True))
    editable_ids = set(accessible_people_qs(user).values_list('pk', flat=True))
    relation_overrides = {
        pid: meta['relation_display']
        for pid, meta in tree_conn_map.items()
        if meta.get('relation_display')
    }
    connected_owner_usernames = {
        pid: meta['other_user'].username
        for pid, meta in tree_conn_map.items()
    }

    return {
        'person': person,
        'spouse': spouse,
        'father_person': father_person,
        'mother_person': mother_person,
        'spouse_father_person': spouse_father_person,
        'spouse_mother_person': spouse_mother_person,
        'father_parent': person.father if (person.father_id and father_person is None) else None,
        'mother_parent': person.mother if (person.mother_id and mother_person is None) else None,
        'grandparents': grandparents,
        'has_grandparents': any(grandparents.values()),
        'is_parent': Parent.objects.filter(person=person).exists() or bool(children_list),
        'unlinked_parents': unlinked_parents,
        'siblings': siblings_list,
        'children': children_list,
        'child_families': child_families,
        'accessible_people': visible.order_by('name', 'id'),
        'connection_map': tree_conn_map,
        'connected_owner_usernames': connected_owner_usernames,
        'viewable_doc_ids': viewable_doc_ids,
        'editable_ids': editable_ids,
        'relation_overrides': relation_overrides,
    }


def build_person_export_zip_bytes(user, person):
    """Create a ZIP bundle containing summary.txt and all uploaded documents for `person`."""
    buffer = io.BytesIO()
    summary_lines = [
        f'Name: {person.name or ""}',
        f'Gender: {person.get_gender_display() or ""}',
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


def _get_protected_doc_spec_and_object(user, kind, pk, field, *, for_view=False):
    """Validate document kind/field and fetch object after verifying ownership or shared access."""
    spec = PROTECTED_DOC_MODELS.get(kind)
    if not spec:
        raise Http404('Unknown document type.')
    model_class, allowed_fields, owner_getter = spec
    if field not in allowed_fields:
        raise Http404('Invalid document field.')

    obj = get_object_or_404(model_class, pk=pk)
    owner_person = owner_getter(obj)
    allowed = user_can_view_person_docs(user, owner_person) if for_view else user_can_access_person(user, owner_person)
    if not allowed:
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
    obj, owner_person = _get_protected_doc_spec_and_object(user, kind, pk, field, for_view=True)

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


_INVERSE_RELATION_MAP = {
    'wife': ('husband', 'husband'),
    'husband': ('wife', 'wife'),
    'father': ('son', 'daughter'),
    'mother': ('son', 'daughter'),
    'son': ('father', 'mother'),
    'daughter': ('father', 'mother'),
    'brother': ('brother', 'sister'),
    'sister': ('brother', 'sister'),
}


def suggest_inverse_relation(relation, target_gender=''):
    """Suggest the reciprocal relationship label given a relation and the other person's gender."""
    rel = (relation or '').strip().lower()
    pair = _INVERSE_RELATION_MAP.get(rel)
    if not pair:
        if rel in {'grandfather', 'grandmother'}:
            return 'other'
        return ''
    male_opt, female_opt = pair
    if target_gender == 'female':
        return female_opt
    if target_gender == 'male':
        return male_opt
    return male_opt if male_opt == female_opt else ''


def _generate_claim_code():
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    for _ in range(20):
        part1 = ''.join(secrets.choice(alphabet) for _ in range(4))
        part2 = ''.join(secrets.choice(alphabet) for _ in range(4))
        code = f'FDL-{part1}-{part2}'
        if not ProfileHandover.objects.filter(claim_code=code).exists():
            return code
    return f'FDL-{secrets.token_hex(4).upper()}'


def _apply_connection_tree_links(viewer_user, other_user, relation_for_other):
    """If `relation_for_other` is spouse/father/mother, populate unset FK on viewer's Person."""
    rel = (relation_for_other or '').strip().lower()
    if rel not in {'wife', 'husband', 'father', 'mother'}:
        return
    viewer_person = get_user_person(viewer_user)
    other_person = get_user_person(other_user)
    if viewer_person.pk == other_person.pk:
        return
    updates = []
    if rel in {'wife', 'husband'} and not viewer_person.spouse_id:
        viewer_person.spouse = other_person
        updates.append('spouse')
    elif rel == 'father' and not viewer_person.father_person_id:
        viewer_person.father_person = other_person
        updates.append('father_person')
        father_parent = ensure_parent_for_person(other_person)
        if father_parent and not viewer_person.father_id:
            viewer_person.father = father_parent
            updates.append('father')
    elif rel == 'mother' and not viewer_person.mother_person_id:
        viewer_person.mother_person = other_person
        updates.append('mother_person')
        mother_parent = ensure_parent_for_person(other_person)
        if mother_parent and not viewer_person.mother_id:
            viewer_person.mother = mother_parent
            updates.append('mother')
    if updates:
        viewer_person.save(update_fields=updates)


def _clear_connection_tree_links(viewer_user, other_person):
    """Remove direct FK references to `other_person` on `viewer_user`'s manageable people when disconnecting."""
    if not other_person:
        return
    Person.objects.filter(Q(django_username=viewer_user) | Q(managed_by=viewer_user), spouse=other_person).update(spouse=None)
    Person.objects.filter(Q(django_username=viewer_user) | Q(managed_by=viewer_user), father_person=other_person).update(father_person=None)
    Person.objects.filter(Q(django_username=viewer_user) | Q(managed_by=viewer_user), mother_person=other_person).update(mother_person=None)


def create_profile_handover(user, person, *, target_username='', keep_connected=True):
    """Initiate handover of a managed Person profile (and all its documents) to their own login."""
    if not user_can_access_person(user, person):
        raise ValidationError('You do not have permission to hand over this family member.')
    if person.django_username_id is not None:
        raise ValidationError('This profile is already linked to a login account.')
    if not user.is_superuser and person.managed_by_id != user.id:
        raise ValidationError('Only the managing account can hand over this profile.')

    clean_username = (target_username or '').strip()
    target_user = None
    if clean_username:
        target_user = User.objects.filter(username__iexact=clean_username).first()
        if target_user is None:
            raise ValidationError(f'No user account found with username "{clean_username}". Leave blank to generate a claim code instead.')
        if target_user.id == user.id:
            raise ValidationError('You cannot hand over a profile to your own login account.')

    with transaction.atomic():
        ProfileHandover.objects.filter(source_person=person, status='pending').update(status='cancelled')
        handover = ProfileHandover.objects.create(
            source_person=person,
            source_person_name=person.name or f'Member #{person.pk}',
            source_relation=person.relation or '',
            from_user=user,
            target_user=target_user,
            target_username=target_user.username if target_user else clean_username,
            claim_code=_generate_claim_code(),
            keep_connected=bool(keep_connected),
            status='pending',
        )
    log_activity(
        user,
        person,
        'handover_create',
        f'Created handover ({handover.claim_code}) for {handover.source_person_name}'
        + (f' to {target_user.username}' if target_user else ''),
    )
    return handover


def accept_profile_handover(user, handover, *, add_sender_as_relation='', share_docs_with_sender=False):
    """Transfer all profile data & documents from a pending handover into `user`'s own Person."""
    if handover.status != 'pending':
        raise ValidationError('This handover request is no longer pending.')
    if handover.from_user_id == user.id:
        raise ValidationError('You cannot accept your own handover request.')
    if handover.target_user_id is not None and handover.target_user_id != user.id:
        raise ValidationError('This handover request is addressed to a different user account.')

    source_person = handover.source_person
    if source_person is None:
        raise ValidationError('The source family member profile is no longer available.')

    clean_rel = (add_sender_as_relation or '').strip()
    if clean_rel and clean_rel not in dict(Person.RELATION_CHOICES):
        raise ValidationError('Invalid relationship choice.')

    with transaction.atomic():
        target_person = get_user_person(user)
        sender_person = get_user_person(handover.from_user)

        # Merge basic fields without erasing data the recipient already set.
        updated_fields = []
        if source_person.name and (not target_person.name or target_person.name.strip().lower() == user.username.lower()):
            target_person.name = source_person.name
            updated_fields.append('name')
        if source_person.gender and not target_person.gender:
            target_person.gender = source_person.gender
            updated_fields.append('gender')
        if source_person.phone and not target_person.phone:
            target_person.phone = source_person.phone
            updated_fields.append('phone')
        if source_person.dob and not target_person.dob:
            target_person.dob = source_person.dob
            updated_fields.append('dob')
        if source_person.vaccine and source_person.vaccine != 'unknown' and (not target_person.vaccine or target_person.vaccine == 'unknown'):
            target_person.vaccine = source_person.vaccine
            updated_fields.append('vaccine')
        if source_person.image and source_person.image.name and source_person.image.name != 'default.jpg':
            if not target_person.image or not target_person.image.name or target_person.image.name == 'default.jpg':
                target_person.image = source_person.image.name
                updated_fields.append('image')
        if source_person.father_id and not target_person.father_id:
            target_person.father = source_person.father
            updated_fields.append('father')
        if source_person.mother_id and not target_person.mother_id:
            target_person.mother = source_person.mother
            updated_fields.append('mother')
        if updated_fields:
            target_person.save(update_fields=updated_fields)

        # Move child document records to target_person.
        Jharsewa.objects.filter(person=source_person).update(person=target_person)
        Education.objects.filter(person=source_person).update(person=target_person)
        Special.objects.filter(person=source_person).update(person=target_person)
        ActivityLog.objects.filter(person=source_person).update(person=target_person)

        for ident in list(Identy.objects.filter(person=source_person)):
            dup = Identy.objects.filter(
                person=target_person,
                id_type=ident.id_type,
                cert_no__iexact=ident.cert_no or '',
            ).first()
            if dup:
                if (not dup.idcard or not dup.idcard.name) and ident.idcard and ident.idcard.name:
                    dup.idcard = ident.idcard.name
                    dup.save(update_fields=['idcard'])
                ident.delete()
            else:
                ident.person = target_person
                ident.save(update_fields=['person'])

        # Re-point family tree references from source_person -> target_person.
        Person.objects.filter(spouse=source_person).exclude(pk=target_person.pk).update(spouse=target_person)
        Person.objects.filter(father_person=source_person).exclude(pk=target_person.pk).update(father_person=target_person)
        Person.objects.filter(mother_person=source_person).exclude(pk=target_person.pk).update(mother_person=target_person)

        old_parent = Parent.objects.filter(person=source_person).first()
        if old_parent:
            existing_target_parent = Parent.objects.filter(person=target_person).first()
            if existing_target_parent and existing_target_parent.pk != old_parent.pk:
                Person.objects.filter(father=old_parent).update(father=existing_target_parent)
                Person.objects.filter(mother=old_parent).update(mother=existing_target_parent)
                old_parent.delete()
            else:
                old_parent.person = target_person
                if target_person.name:
                    old_parent.name = target_person.name
                old_parent.save(update_fields=['person', 'name'])

        # Create/accept bidirectional FamilyConnection if keeping connected or adding sender.
        connection = None
        if handover.keep_connected or clean_rel:
            effective_sender_rel = clean_rel or suggest_inverse_relation(
                handover.source_relation,
                sender_person.gender,
            )
            connection = FamilyConnection.objects.filter(
                Q(from_user=handover.from_user, to_user=user)
                | Q(from_user=user, to_user=handover.from_user)
            ).first()
            if connection is None:
                connection = FamilyConnection.objects.create(
                    from_user=handover.from_user,
                    to_user=user,
                    from_relation=handover.source_relation,
                    to_relation=effective_sender_rel,
                    share_docs_from=False,
                    share_docs_to=bool(share_docs_with_sender),
                    status='accepted',
                )
            else:
                connection.status = 'accepted'
                if handover.keep_connected:
                    connection.share_tree_from = True
                    connection.share_tree_to = True
                if connection.from_user_id == handover.from_user_id:
                    if handover.source_relation and not connection.from_relation:
                        connection.from_relation = handover.source_relation
                    if effective_sender_rel:
                        connection.to_relation = effective_sender_rel
                    connection.share_docs_to = bool(share_docs_with_sender)
                else:
                    if effective_sender_rel:
                        connection.from_relation = effective_sender_rel
                    if handover.source_relation and not connection.to_relation:
                        connection.to_relation = handover.source_relation
                    connection.share_docs_from = bool(share_docs_with_sender)
                connection.save()

            _apply_connection_tree_links(user, handover.from_user, effective_sender_rel)
            _apply_connection_tree_links(handover.from_user, user, handover.source_relation)

        source_name = handover.source_person_name or source_person.name or user.username
        handover.source_person = None
        handover.target_user = user
        handover.target_username = user.username
        handover.accepted_by = user
        handover.accepted_at = timezone.now()
        handover.status = 'accepted'
        handover.save()

        source_person.delete()

    log_activity(user, target_person, 'handover_accept', f'Accepted profile handover ({source_name}) from {handover.from_user.username}')
    log_activity(handover.from_user, sender_person, 'handover_accept', f'{user.username} accepted profile handover ({source_name})')
    return target_person, handover, connection


def claim_handover_by_code(user, code, *, add_sender_as_relation='', share_docs_with_sender=False):
    """Look up a pending handover by claim_code and accept it for `user`."""
    clean_code = (code or '').strip().upper()
    if not clean_code:
        raise ValidationError('Handover claim code is required.')
    handover = ProfileHandover.objects.filter(claim_code__iexact=clean_code, status='pending').first()
    if handover is None:
        raise ValidationError('No pending handover found with that code.')
    return accept_profile_handover(
        user,
        handover,
        add_sender_as_relation=add_sender_as_relation,
        share_docs_with_sender=share_docs_with_sender,
    )


def decline_profile_handover(user, handover):
    if handover.status != 'pending':
        raise ValidationError('This handover is no longer pending.')
    if handover.target_user_id != user.id:
        raise ValidationError('You cannot decline this handover.')
    handover.status = 'declined'
    handover.save(update_fields=['status'])
    log_activity(user, get_user_person(user), 'handover_decline', f'Declined handover {handover.claim_code}')
    return handover


def cancel_profile_handover(user, handover):
    if handover.status != 'pending':
        raise ValidationError('This handover is no longer pending.')
    if handover.from_user_id != user.id and not user.is_superuser:
        raise ValidationError('You cannot cancel this handover.')
    handover.status = 'cancelled'
    handover.save(update_fields=['status'])
    log_activity(user, handover.source_person, 'handover_cancel', f'Cancelled handover {handover.claim_code}')
    return handover


def create_family_connection_request(user, *, target_username, relation='', share_docs=False, share_tree=True, allow_edit=False):
    """Send a mutual family link request to another registered user account."""
    clean_username = (target_username or '').strip()
    if not clean_username:
        raise ValidationError('Username is required.')
    target_user = User.objects.filter(username__iexact=clean_username).first()
    if target_user is None:
        raise ValidationError(f'No user account found with username "{clean_username}".')
    if target_user.id == user.id:
        raise ValidationError('You cannot add yourself as a connected family account.')

    clean_rel = (relation or '').strip()
    if clean_rel and clean_rel not in dict(Person.RELATION_CHOICES):
        raise ValidationError('Invalid relationship choice.')

    effective_share_docs = bool(share_docs) or bool(allow_edit)
    existing = FamilyConnection.objects.filter(
        Q(from_user=user, to_user=target_user) | Q(from_user=target_user, to_user=user)
    ).first()
    if existing:
        if existing.status == 'accepted':
            raise ValidationError(f'You are already connected with {target_user.username}.')
        if existing.status == 'pending':
            if existing.from_user_id == target_user.id:
                return respond_family_connection(
                    user,
                    existing,
                    action='accept',
                    relation=clean_rel,
                    share_docs=effective_share_docs,
                    share_tree=share_tree,
                    allow_edit=allow_edit,
                )
            raise ValidationError(f'A connection request to {target_user.username} is already pending.')
        # Previously declined: allow re-sending cleanly.
        existing.from_user = user
        existing.to_user = target_user
        existing.from_relation = clean_rel
        existing.to_relation = ''
        existing.share_docs_from = effective_share_docs
        existing.share_docs_to = False
        existing.share_tree_from = bool(share_tree)
        existing.share_tree_to = True
        existing.allow_edit_from = bool(allow_edit)
        existing.allow_edit_to = False
        existing.status = 'pending'
        existing.save()
        conn = existing
    else:
        conn = FamilyConnection.objects.create(
            from_user=user,
            to_user=target_user,
            from_relation=clean_rel,
            share_docs_from=effective_share_docs,
            share_tree_from=bool(share_tree),
            allow_edit_from=bool(allow_edit),
            status='pending',
        )

    log_activity(user, get_user_person(user), 'connect_request', f'Sent family link request to {target_user.username}')
    return conn


def respond_family_connection(user, connection, *, action, relation='', share_docs=False, share_tree=True, allow_edit=False):
    """Accept or decline a pending incoming FamilyConnection request."""
    if connection.status != 'pending':
        raise ValidationError('This connection request is no longer pending.')
    if connection.to_user_id != user.id:
        raise ValidationError('Only the recipient can respond to this request.')

    clean_action = (action or '').strip().lower()
    if clean_action == 'decline':
        connection.status = 'declined'
        connection.save(update_fields=['status', 'updated_at'])
        log_activity(user, get_user_person(user), 'connect_decline', f'Declined family link request from {connection.from_user.username}')
        return connection

    if clean_action != 'accept':
        raise ValidationError('Action must be "accept" or "decline".')

    clean_rel = (relation or '').strip()
    if clean_rel and clean_rel not in dict(Person.RELATION_CHOICES):
        raise ValidationError('Invalid relationship choice.')

    sender_person = get_user_person(connection.from_user)
    if not clean_rel:
        clean_rel = suggest_inverse_relation(connection.from_relation, sender_person.gender)

    effective_share_docs = bool(share_docs) or bool(allow_edit)
    with transaction.atomic():
        connection.status = 'accepted'
        connection.to_relation = clean_rel
        connection.share_docs_to = effective_share_docs
        connection.share_tree_to = bool(share_tree)
        connection.allow_edit_to = bool(allow_edit)
        connection.save(update_fields=['status', 'to_relation', 'share_docs_to', 'share_tree_to', 'allow_edit_to', 'updated_at'])

        _apply_connection_tree_links(user, connection.from_user, clean_rel)
        _apply_connection_tree_links(connection.from_user, user, connection.from_relation)

    log_activity(user, get_user_person(user), 'connect_accept', f'Connected in family network with {connection.from_user.username}')
    return connection


def update_family_connection(user, connection, *, share_docs=None, share_tree=None, allow_edit=None, relation=None):
    """Allow either connected user to update their relation label, tree/doc sharing, or edit permission."""
    if connection.status != 'accepted':
        raise ValidationError('Only accepted connections can be updated.')
    if user.id not in (connection.from_user_id, connection.to_user_id):
        raise ValidationError('You are not part of this family connection.')

    is_sender = (connection.from_user_id == user.id)
    fields = ['updated_at']
    if share_docs is not None:
        if is_sender:
            connection.share_docs_from = bool(share_docs)
            fields.append('share_docs_from')
        else:
            connection.share_docs_to = bool(share_docs)
            fields.append('share_docs_to')

    if share_tree is not None:
        if is_sender:
            connection.share_tree_from = bool(share_tree)
            fields.append('share_tree_from')
        else:
            connection.share_tree_to = bool(share_tree)
            fields.append('share_tree_to')

    if allow_edit is not None:
        allow_val = bool(allow_edit)
        if is_sender:
            connection.allow_edit_from = allow_val
            fields.append('allow_edit_from')
            if allow_val and not connection.share_docs_from:
                connection.share_docs_from = True
                fields.append('share_docs_from')
        else:
            connection.allow_edit_to = allow_val
            fields.append('allow_edit_to')
            if allow_val and not connection.share_docs_to:
                connection.share_docs_to = True
                fields.append('share_docs_to')

    if relation is not None:
        clean_rel = str(relation).strip()
        if clean_rel and clean_rel not in dict(Person.RELATION_CHOICES):
            raise ValidationError('Invalid relationship choice.')
        if is_sender:
            connection.from_relation = clean_rel
            fields.append('from_relation')
            _apply_connection_tree_links(user, connection.to_user, clean_rel)
        else:
            connection.to_relation = clean_rel
            fields.append('to_relation')
            _apply_connection_tree_links(user, connection.from_user, clean_rel)

    connection.save(update_fields=list(dict.fromkeys(fields)))
    return connection


def remove_family_connection(user, connection):
    """Disconnect a FamilyConnection and clear direct tree FK references & imported links on both sides."""
    if user.id not in (connection.from_user_id, connection.to_user_id) and not user.is_superuser:
        raise ValidationError('You are not part of this family connection.')
    from_user = connection.from_user
    to_user = connection.to_user
    from_person = Person.objects.filter(django_username=from_user).first()
    to_person = Person.objects.filter(django_username=to_user).first()
    with transaction.atomic():
        _clear_connection_tree_links(from_user, to_person)
        _clear_connection_tree_links(to_user, from_person)
        FamilyMemberLink.objects.filter(user=from_user).filter(
            Q(person__django_username=to_user) | Q(person__managed_by=to_user)
        ).delete()
        FamilyMemberLink.objects.filter(user=to_user).filter(
            Q(person__django_username=from_user) | Q(person__managed_by=from_user)
        ).delete()
        connection.delete()
    log_activity(user, get_user_person(user), 'connect_remove', f'Disconnected family link ({from_user.username} <-> {to_user.username})')


def import_connected_family_member(user, target_person, *, relation=''):
    """Import/link a family member from a connected login into `user`'s own family tree with a chosen relation."""
    if target_person is None or not user_can_link_person(user, target_person):
        raise ValidationError('You can only import family members from your connected family network.')
    if target_person.django_username_id == user.id or target_person.managed_by_id == user.id:
        raise ValidationError('This member is already in your own account.')

    clean_rel = (relation or '').strip()
    if clean_rel and clean_rel not in dict(Person.RELATION_CHOICES):
        raise ValidationError('Invalid relationship choice.')

    with transaction.atomic():
        link, _ = FamilyMemberLink.objects.update_or_create(
            user=user,
            person=target_person,
            defaults={'relation': clean_rel},
        )
        if target_person.django_username_id:
            conn = FamilyConnection.objects.filter(status='accepted').filter(
                Q(from_user=user, to_user=target_person.django_username)
                | Q(from_user=target_person.django_username, to_user=user)
            ).first()
            if conn and clean_rel:
                update_family_connection(user, conn, relation=clean_rel)
        elif clean_rel in {'wife', 'husband', 'father', 'mother'}:
            my_person = get_user_person(user)
            updates = []
            if clean_rel in {'wife', 'husband'} and not my_person.spouse_id:
                my_person.spouse = target_person
                updates.append('spouse')
            elif clean_rel == 'father' and not my_person.father_person_id:
                my_person.father_person = target_person
                updates.append('father_person')
                fp = ensure_parent_for_person(target_person)
                if fp and not my_person.father_id:
                    my_person.father = fp
                    updates.append('father')
            elif clean_rel == 'mother' and not my_person.mother_person_id:
                my_person.mother_person = target_person
                updates.append('mother_person')
                mp = ensure_parent_for_person(target_person)
                if mp and not my_person.mother_id:
                    my_person.mother = mp
                    updates.append('mother')
            if updates:
                my_person.save(update_fields=updates)

    log_activity(
        user,
        target_person,
        'import_member',
        f'Imported {target_person.name or target_person.pk} as {link.get_relation_display() or "Family Member"}',
    )
    return link


def remove_imported_family_member(user, link):
    """Remove an imported mutual family member link for `user`."""
    if link.user_id != user.id and not user.is_superuser:
        raise ValidationError('You cannot remove this imported member.')
    target_person = link.person
    with transaction.atomic():
        _clear_connection_tree_links(user, target_person)
        link.delete()
    log_activity(user, target_person, 'import_remove', f'Removed imported family member link: {target_person.name or target_person.pk}')


def create_login_for_managed_member(
    user,
    member,
    *,
    username,
    password,
    email='',
    keep_connected=True,
    allow_edit_by_creator=True,
    share_docs_with_creator=True,
    share_my_docs=False,
    allow_member_edit_me=False,
):
    """Create a Django login account directly for a managed family member and connect both logins."""
    if not user.is_superuser and member.managed_by_id != user.id:
        raise ValidationError('Only the managing account can create a login for this family member.')
    if member.django_username_id is not None:
        raise ValidationError('This family member already has a login account.')

    clean_username = (username or '').strip()
    if not clean_username:
        raise ValidationError('Username is required.')
    if User.objects.filter(username__iexact=clean_username).exists():
        raise ValidationError(f'Username "{clean_username}" is already taken.')
    if not password:
        raise ValidationError('Password is required.')
    validate_password(password)

    clean_email = (email or '').strip()
    original_relation = member.relation or ''

    with transaction.atomic():
        new_user = User.objects.create_user(
            username=clean_username,
            email=clean_email,
            password=password,
        )
        # Remove the empty auto-created shell Person so `member` keeps its ID and all documents/links.
        Person.objects.filter(django_username=new_user).exclude(pk=member.pk).delete()

        member.django_username = new_user
        member.managed_by = None
        member.relation = 'self'
        member.save(update_fields=['django_username', 'managed_by', 'relation'])

        # Cancel any pending handovers for this member since login is now created directly.
        ProfileHandover.objects.filter(source_person=member, status='pending').update(status='cancelled')

        connection = None
        if keep_connected:
            creator_person = get_user_person(user)
            inverse_rel = suggest_inverse_relation(original_relation, creator_person.gender)
            eff_share_docs_to = bool(share_docs_with_creator) or bool(allow_edit_by_creator)
            eff_share_docs_from = bool(share_my_docs) or bool(allow_member_edit_me)
            connection = FamilyConnection.objects.create(
                from_user=user,
                to_user=new_user,
                from_relation=original_relation,
                to_relation=inverse_rel,
                share_docs_from=eff_share_docs_from,
                share_docs_to=eff_share_docs_to,
                share_tree_from=True,
                share_tree_to=True,
                allow_edit_from=bool(allow_member_edit_me),
                allow_edit_to=bool(allow_edit_by_creator),
                status='accepted',
            )
            _apply_connection_tree_links(new_user, user, inverse_rel)
            _apply_connection_tree_links(user, new_user, original_relation)

    log_activity(
        user,
        member,
        'create_member_login',
        f'Created login @{new_user.username} for {member.name or member.pk}',
    )
    return new_user, member, connection
