from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from person.models import (
    ActivityLog,
    Education,
    FamilyConnection,
    FamilyMemberLink,
    Identy,
    Jharsewa,
    LandRecord,
    Parent,
    Person,
    ProfileHandover,
    Special,
)
from person.services import (
    accept_profile_handover,
    accessible_people_qs,
    build_land_map_payload,
    build_person_dashboard_context,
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
    doc_viewable_people_qs,
    get_all_expiring_documents_for_user,
    get_connected_tree_owner_map,
    get_family_chart_data,
    get_family_tree_data,
    get_user_person,
    import_connected_family_member,
    land_records_for_person,
    log_activity,
    move_uploaded_document,
    remove_family_connection,
    remove_imported_family_member,
    respond_family_connection,
    tree_visible_people_qs,
    update_family_connection,
    user_can_access_land_record,
    user_can_access_person,
)

from .serializers import (
    ActivityLogSerializer,
    CustomTokenObtainPairSerializer,
    EducationSerializer,
    FamilyConnectionSerializer,
    FamilyMemberLinkSerializer,
    IdentySerializer,
    JharsewaSerializer,
    LandRecordSerializer,
    PersonSerializer,
    ProfileHandoverSerializer,
    RegisterSerializer,
    SpecialSerializer,
    user_payload,
)


def _flatten_choices(choices):
    """Flatten Django choices (including optgroup tuples) into [{value, label, group}]."""
    items = []
    for key, val in choices:
        if isinstance(val, (list, tuple)):
            for sub_key, sub_label in val:
                items.append({'value': sub_key, 'label': f'{key}: {sub_label}', 'group': key})
        else:
            items.append({'value': key, 'label': val, 'group': ''})
    return items


def _parse_int_query_param(raw_value, param_name):
    """Parse an optional positive integer query parameter or raise HTTP 400."""
    if raw_value in (None, ''):
        return None
    try:
        return int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValidationError({param_name: f'Invalid {param_name} ID.'}) from exc


class ScopedThrottleMixin:
    """Apply DRF ScopedRateThrottle outside automated test runs."""

    throttle_scope = None

    def get_throttles(self):
        if getattr(settings, 'IS_TESTING', False) or not self.throttle_scope:
            return []
        return [ScopedRateThrottle()]


class CustomTokenObtainPairView(ScopedThrottleMixin, TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer
    throttle_scope = 'auth'


class RegisterAPIView(ScopedThrottleMixin, APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
                'user': user_payload(user),
            },
            status=status.HTTP_201_CREATED,
        )


class MeAPIView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request):
        person = get_user_person(request.user)
        return Response(
            {
                'user': user_payload(request.user),
                'person': PersonSerializer(person, context={'request': request}).data,
            }
        )

    def patch(self, request):
        person = get_user_person(request.user)
        email = request.data.get('email')
        if email is not None:
            clean_email = str(email).strip()
            if clean_email:
                try:
                    validate_email(clean_email)
                except DjangoValidationError as exc:
                    raise ValidationError({'email': 'Enter a valid email address.'}) from exc
            request.user.email = clean_email
            request.user.save(update_fields=['email'])

        serializer = PersonSerializer(
            person,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        log_activity(request.user, updated, 'update', 'Updated profile via mobile API')
        return Response(
            {
                'user': user_payload(request.user),
                'person': PersonSerializer(updated, context={'request': request}).data,
            }
        )


class ChoicesAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        parents = [
            {'id': p.id, 'name': p.name}
            for p in Parent.objects.exclude(name__isnull=True).exclude(name='').order_by('name')
        ]
        return Response(
            {
                'id_types': _flatten_choices(Identy.ID),
                'jharsewa_types': _flatten_choices(Jharsewa.JHAR),
                'land_doc_types': _flatten_choices(LandRecord.DOC_TYPES),
                'exams': _flatten_choices(Education.EXAM),
                'boards': _flatten_choices(Education.BOARD),
                'score_types': _flatten_choices(Education.CGPA_PERC),
                'degree_choices': _flatten_choices(Special.DEGREE),
                'vaccine_choices': _flatten_choices(Person.VAC),
                'relation_choices': _flatten_choices(Person.RELATION_CHOICES),
                'gender_choices': _flatten_choices(Person.GENDER_CHOICES),
                'blood_group_choices': _flatten_choices(Person.BLOOD_GROUP_CHOICES),
                'parents': parents,
            }
        )


class PersonViewSet(viewsets.ModelViewSet):
    serializer_class = PersonSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        qs = (
            tree_visible_people_qs(self.request.user)
            .select_related('django_username', 'father', 'mother', 'spouse', 'parent_record')
            .prefetch_related('siblings')
            .order_by('name', 'id')
        )
        query = (self.request.query_params.get('q') or '').strip()
        if query:
            qs = qs.filter(
                Q(name__icontains=query)
                | Q(phone__icontains=query)
                | Q(birth_place__icontains=query)
                | Q(living_place__icontains=query)
                | Q(django_username__username__icontains=query)
            )
        status_filter = (self.request.query_params.get('filter') or '').strip()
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
        raw_blood_group = self.request.query_params.get('blood_group') or ''
        blood_group = raw_blood_group.strip().upper()
        if blood_group:
            if blood_group in {'A', 'B', 'AB', 'O'} and raw_blood_group.endswith(' '):
                blood_group = f'{blood_group}+'
            qs = qs.filter(blood_group=blood_group)
        return qs.distinct()

    def perform_create(self, serializer):
        name = (serializer.validated_data.get('name') or '').strip()
        if not name:
            raise ValidationError({'name': 'Full Name is required.'})
        member = serializer.save(managed_by=self.request.user)
        log_activity(self.request.user, member, 'create', f'Added family member: {member.name}')

    def perform_update(self, serializer):
        if not user_can_access_person(self.request.user, serializer.instance):
            raise PermissionDenied('You can only edit your own or managed family members.')
        updated = serializer.save()
        log_activity(self.request.user, updated, 'update', f'Updated family member: {updated.name or updated.pk}')

    def perform_destroy(self, instance):
        if not self.request.user.is_superuser and instance.managed_by_id != self.request.user.id:
            raise PermissionDenied('You can only delete family members you manage.')
        name = instance.name or f'Member #{instance.pk}'
        instance.delete()
        log_activity(self.request.user, None, 'delete', f'Removed managed family member: {name}')


class PersonDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        if pk is not None:
            person = get_object_or_404(doc_viewable_people_qs(request.user), pk=pk)
        else:
            person = get_user_person(request.user)

        ctx = build_person_dashboard_context(request.user, person)
        ser_ctx = {'request': request}
        return Response(
            {
                'person': PersonSerializer(person, context=ser_ctx).data,
                'can_edit': ctx['can_edit'],
                'pending_handovers_count': ctx['pending_handovers_count'],
                'pending_connections_count': ctx['pending_connections_count'],
                'checklist': ctx['checklist'],
                'checklist_done': ctx['checklist_done'],
                'checklist_total': ctx['checklist_total'],
                'expiring_docs': [
                    {
                        **item,
                        'expiry_date': item['expiry_date'].isoformat(),
                    }
                    for item in ctx['expiring_docs']
                ],
                'managed_members': PersonSerializer(ctx['managed_members'], many=True, context=ser_ctx).data,
                'identies': IdentySerializer(person.identy_set.all().order_by('id_type', 'id'), many=True, context=ser_ctx).data,
                'jharsewa': JharsewaSerializer(person.jharsewa_set.all().order_by('-date_of_issue', 'id'), many=True, context=ser_ctx).data,
                'educations': EducationSerializer(person.education_set.all().order_by('-year_of_pass', 'id'), many=True, context=ser_ctx).data,
                'specials': SpecialSerializer(person.special_set.all().order_by('-year_of_pass', 'id'), many=True, context=ser_ctx).data,
                'land_records': LandRecordSerializer(land_records_for_person(person), many=True, context=ser_ctx).data,
            }
        )


class FamilyTreeAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        if pk is not None:
            person = get_object_or_404(tree_visible_people_qs(request.user), pk=pk)
        else:
            person = get_user_person(request.user)

        data = get_family_tree_data(request.user, person)
        ser_ctx = {'request': request}
        father_parent = data['father_parent']
        mother_parent = data['mother_parent']
        gp = data['grandparents']
        return Response(
            {
                'person': PersonSerializer(data['person'], context=ser_ctx).data,
                'spouse': PersonSerializer(data['spouse'], context=ser_ctx).data if data['spouse'] else None,
                'father_person': PersonSerializer(data['father_person'], context=ser_ctx).data if data['father_person'] else None,
                'mother_person': PersonSerializer(data['mother_person'], context=ser_ctx).data if data['mother_person'] else None,
                'spouse_father_person': PersonSerializer(data['spouse_father_person'], context=ser_ctx).data if data['spouse_father_person'] else None,
                'spouse_mother_person': PersonSerializer(data['spouse_mother_person'], context=ser_ctx).data if data['spouse_mother_person'] else None,
                'father_parent': {'id': father_parent.id, 'name': father_parent.name or ''} if father_parent else None,
                'mother_parent': {'id': mother_parent.id, 'name': mother_parent.name or ''} if mother_parent else None,
                'grandparents': {
                    k: (PersonSerializer(v, context=ser_ctx).data if v else None)
                    for k, v in gp.items()
                },
                'is_parent': data['is_parent'],
                'unlinked_parents': [
                    {'id': p.id, 'name': p.name or ''}
                    for p in data['unlinked_parents']
                ],
                'siblings': PersonSerializer(data['siblings'], many=True, context=ser_ctx).data,
                'children': PersonSerializer(data['children'], many=True, context=ser_ctx).data,
                'child_families': [
                    {
                        'person': PersonSerializer(cf['person'], context=ser_ctx).data,
                        'spouse': PersonSerializer(cf['spouse'], context=ser_ctx).data if cf['spouse'] else None,
                        'children': PersonSerializer(cf['children'], many=True, context=ser_ctx).data,
                    }
                    for cf in data['child_families']
                ],
                'accessible_people': PersonSerializer(data['accessible_people'], many=True, context=ser_ctx).data,
            }
        )


class FamilyTreeChartAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk=None):
        if pk is not None:
            person = get_object_or_404(tree_visible_people_qs(request.user), pk=pk)
        else:
            person = get_user_person(request.user)
        return Response(get_family_chart_data(request.user, person, request=request, use_api_urls=True))


class ConvertParentToPersonAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        parent = get_object_or_404(Parent, pk=pk)
        relation = str(request.data.get('relation') or '').strip()
        member, created = convert_parent_to_person(request.user, parent, relation=relation)
        return Response(
            {
                'created': created,
                'person': PersonSerializer(member, context={'request': request}).data,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ConvertPersonToParentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        parent_person = get_object_or_404(accessible_people_qs(request.user), pk=pk)
        role = str(request.data.get('role') or 'father').strip()
        raw_child_ids = request.data.get('child_ids') or []
        if not isinstance(raw_child_ids, list):
            raise ValidationError({'child_ids': 'Expected a list of child member IDs.'})
        child_ids = []
        for cid in raw_child_ids:
            try:
                child_ids.append(int(cid))
            except (TypeError, ValueError) as exc:
                raise ValidationError({'child_ids': 'Invalid child ID.'}) from exc
        parent_obj = convert_person_to_parent(
            request.user,
            parent_person,
            role=role,
            child_ids=child_ids,
        )
        return Response(
            {
                'detail': 'Member enabled as Parent.',
                'parent': {'id': parent_obj.id, 'name': parent_obj.name or ''},
                'person': PersonSerializer(parent_person, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class PersonExportZipAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        person = get_object_or_404(doc_viewable_people_qs(request.user), pk=pk)
        zip_bytes = build_person_export_zip_bytes(request.user, person)
        response = HttpResponse(zip_bytes, content_type='application/zip')
        response['Content-Disposition'] = f'attachment; filename="family_digilocker_{person.pk}.zip"'
        return response


class BaseOwnedChildViewSet(viewsets.ModelViewSet):
    """Shared CRUD ViewSet for Person-owned records with strict IDOR enforcement."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    model_class = None
    record_label = 'Record'

    def get_queryset(self):
        qs = self.model_class.objects.select_related('person')
        if not self.request.user.is_superuser:
            qs = qs.filter(person__in=accessible_people_qs(self.request.user))
        person_id = _parse_int_query_param(self.request.query_params.get('person'), 'person')
        if person_id is not None:
            qs = qs.filter(person_id=person_id)
        return qs.order_by('-id')

    def _resolve_target_person(self):
        person_id = self.request.data.get('person') or self.request.query_params.get('person')
        if person_id:
            person = Person.objects.filter(pk=person_id).first()
            if person is None or not user_can_access_person(self.request.user, person):
                raise PermissionDenied('You do not have access to this member.')
            return person
        return get_user_person(self.request.user)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.action == 'create':
            ctx['target_person'] = self._resolve_target_person()
        return ctx

    def perform_create(self, serializer):
        target_person = self._resolve_target_person()
        obj = serializer.save(person=target_person)
        log_activity(self.request.user, target_person, 'create', f'Added {self.record_label}: {obj}')

    def perform_update(self, serializer):
        instance = self.get_object()
        old_person = instance.person
        new_person = serializer.validated_data.get('person', old_person)
        if new_person is None or not user_can_access_person(self.request.user, new_person):
            raise PermissionDenied('You do not have access to this member.')
        obj = serializer.save(person=new_person)
        if old_person and new_person.pk != old_person.pk:
            log_activity(
                self.request.user,
                new_person,
                'move',
                f'Moved {self.record_label} from {old_person.name or old_person.pk} to {new_person.name or new_person.pk}: {obj}',
            )
        else:
            log_activity(self.request.user, new_person, 'update', f'Updated {self.record_label}: {obj}')

    def perform_destroy(self, instance):
        owner = instance.person
        summary = str(instance)
        instance.delete()
        log_activity(self.request.user, owner, 'delete', f'Deleted {self.record_label}: {summary}')


class IdentyViewSet(BaseOwnedChildViewSet):
    model_class = Identy
    serializer_class = IdentySerializer
    record_label = 'Identity Card'


class JharsewaViewSet(BaseOwnedChildViewSet):
    model_class = Jharsewa
    serializer_class = JharsewaSerializer
    record_label = 'State Certificate'


class EducationViewSet(BaseOwnedChildViewSet):
    model_class = Education
    serializer_class = EducationSerializer
    record_label = 'Education Record'


class SpecialViewSet(BaseOwnedChildViewSet):
    model_class = Special
    serializer_class = SpecialSerializer
    record_label = 'Higher Education Record'


class LandRecordViewSet(BaseOwnedChildViewSet):
    model_class = LandRecord
    serializer_class = LandRecordSerializer
    record_label = 'Land Record'

    def get_queryset(self):
        qs = LandRecord.objects.select_related('person', 'related_map').prefetch_related(
            'co_owners', 'plots', 'plots__possession_person'
        )
        if not self.request.user.is_superuser:
            accessible = accessible_people_qs(self.request.user)
            qs = qs.filter(Q(person__in=accessible) | Q(co_owners__in=accessible))
        person_id = _parse_int_query_param(self.request.query_params.get('person'), 'person')
        if person_id is not None:
            qs = qs.filter(Q(person_id=person_id) | Q(co_owners__id=person_id))
        return qs.distinct().order_by('-record_date', '-id')


class LandRecordMapDataAPIView(APIView):
    """Return BhuNaksha-style map image, owner color summary, and plot polygons for a LandRecord."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        land_record = get_object_or_404(
            LandRecord.objects.select_related('person', 'related_map').prefetch_related(
                'co_owners', 'plots', 'plots__possession_person', 'linked_records'
            ),
            pk=pk,
        )
        if not user_can_access_land_record(request.user, land_record, for_view=True):
            return Response({'detail': 'Not found.'}, status=404)
        payload = build_land_map_payload(land_record)
        target = payload['target_record']
        return Response(
            {
                'record_id': target.pk,
                'mauza': target.mauza,
                'anchal': target.anchal,
                'district': target.district,
                'khata_no': target.khata_no,
                'recorded_owners': target.recorded_owners,
                'has_cadastral_map': payload['has_cadastral_map'],
                'map_image_url': payload['map_image_url'],
                'map_width': payload['map_width'],
                'map_height': payload['map_height'],
                'share_summary': payload['share_summary'],
                'plots': payload['plots_payload'],
            }
        )


class ProtectedDocumentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, kind, pk, field):
        return build_protected_document_response(
            request.user,
            kind,
            pk,
            field,
            is_download=request.GET.get('download') == '1',
        )


class MoveDocumentAPIView(APIView):
    """Move an uploaded document between accessible family members and/or categories."""

    permission_classes = [IsAuthenticated]

    _METADATA_KEYS = (
        'id_type',
        'cert_no',
        'expiry_date',
        'remark',
        'type',
        'token_no',
        'date_of_issue',
        'exam_passed',
        'board',
        'year_of_pass',
        'roll_no',
        'reg_no',
        'sgpa',
        'cgpa_perc',
        'scored',
        'specialisation',
        'doc_type',
        'district',
        'anchal',
        'mauza',
        'khata_no',
        'plot_no',
        'area',
        'receipt_or_ref',
        'record_date',
    )

    def post(self, request, kind, pk, field):
        target_person_id = request.data.get('target_person')
        target_person = None
        if target_person_id not in (None, ''):
            target_person = Person.objects.filter(pk=target_person_id).first()
            if target_person is None or not user_can_access_person(request.user, target_person):
                raise PermissionDenied('You do not have access to the destination member.')

        raw_record_id = request.data.get('target_record_id')
        target_record_id = None
        if raw_record_id not in (None, ''):
            try:
                target_record_id = int(raw_record_id)
            except (TypeError, ValueError) as exc:
                raise ValidationError({'target_record_id': 'Invalid target record ID.'}) from exc

        metadata = {}
        raw_meta = request.data.get('metadata')
        if isinstance(raw_meta, dict):
            metadata.update(raw_meta)
        for key in self._METADATA_KEYS:
            if key in request.data and key not in metadata:
                metadata[key] = request.data.get(key)

        raw_delete = request.data.get('delete_source', False)
        if isinstance(raw_delete, str):
            delete_source = raw_delete.strip().lower() in ('1', 'true', 'yes')
        else:
            delete_source = bool(raw_delete)

        try:
            result = move_uploaded_document(
                request.user,
                source_kind=kind,
                source_pk=pk,
                source_field=field,
                target_person=target_person,
                target_kind=request.data.get('target_kind'),
                target_field=request.data.get('target_field'),
                target_record_id=target_record_id,
                metadata=metadata,
                delete_source=delete_source,
            )
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, 'message_dict') else exc.messages
            raise ValidationError(detail) from exc

        return Response(
            {
                'detail': 'Document moved successfully.',
                **result,
                'document_url': (
                    f"/api/documents/{result['target_kind']}/"
                    f"{result['target_id']}/{result['target_field']}/"
                ),
            },
            status=status.HTTP_200_OK,
        )


class ExpiringAlertsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            days = int(request.query_params.get('days', 30))
        except (TypeError, ValueError):
            days = 30
        alerts = get_all_expiring_documents_for_user(request.user, days=max(1, min(days, 365)))
        return Response(
            {
                'alerts': [
                    {**item, 'expiry_date': item['expiry_date'].isoformat()}
                    for item in alerts
                ]
            }
        )


class ActivityLogAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.is_superuser:
            logs = ActivityLog.objects.select_related('user', 'person')[:100]
        else:
            logs = (
                ActivityLog.objects.select_related('user', 'person')
                .filter(
                    Q(user=request.user)
                    | Q(person__django_username=request.user)
                    | Q(person__managed_by=request.user)
                )
                .distinct()[:100]
            )
        return Response({'logs': ActivityLogSerializer(logs, many=True).data})


def _parse_bool_flag(raw, default=False):
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        return raw.strip().lower() in {'1', 'true', 'yes', 'on'}
    return bool(raw)


class HandoverListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        incoming = ProfileHandover.objects.filter(target_user=request.user, status='pending').select_related('from_user', 'source_person')
        outgoing = ProfileHandover.objects.filter(from_user=request.user).select_related('source_person', 'target_user')[:25]
        return Response(
            {
                'incoming': ProfileHandoverSerializer(incoming, many=True).data,
                'outgoing': ProfileHandoverSerializer(outgoing, many=True).data,
            }
        )

    def post(self, request):
        person_id = request.data.get('person_id')
        if not person_id:
            raise ValidationError({'person_id': 'person_id is required.'})
        member = get_object_or_404(accessible_people_qs(request.user), pk=person_id)
        target_username = str(request.data.get('target_username') or '').strip()
        keep_connected = _parse_bool_flag(request.data.get('keep_connected'), default=True)
        try:
            handover = create_profile_handover(
                request.user,
                member,
                target_username=target_username,
                keep_connected=keep_connected,
            )
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(ProfileHandoverSerializer(handover).data, status=status.HTTP_201_CREATED)


class HandoverClaimAPIView(ScopedThrottleMixin, APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'claim_code'

    def post(self, request):
        code = str(request.data.get('claim_code') or '').strip()
        rel = str(request.data.get('add_sender_as_relation') or '').strip()
        share_docs = _parse_bool_flag(request.data.get('share_docs_with_sender'), default=False)
        try:
            person, handover, conn = claim_handover_by_code(
                request.user,
                code,
                add_sender_as_relation=rel,
                share_docs_with_sender=share_docs,
            )
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(
            {
                'person': PersonSerializer(person, context={'request': request}).data,
                'handover': ProfileHandoverSerializer(handover).data,
                'connection': FamilyConnectionSerializer(conn, context={'request': request}).data if conn else None,
            }
        )


class HandoverActionAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, action):
        handover = get_object_or_404(ProfileHandover, pk=pk)
        try:
            if action == 'accept':
                rel = str(request.data.get('add_sender_as_relation') or '').strip()
                share_docs = _parse_bool_flag(request.data.get('share_docs_with_sender'), default=False)
                person, accepted, conn = accept_profile_handover(
                    request.user,
                    handover,
                    add_sender_as_relation=rel,
                    share_docs_with_sender=share_docs,
                )
                return Response(
                    {
                        'person': PersonSerializer(person, context={'request': request}).data,
                        'handover': ProfileHandoverSerializer(accepted).data,
                        'connection': FamilyConnectionSerializer(conn, context={'request': request}).data if conn else None,
                    }
                )
            if action == 'decline':
                declined = decline_profile_handover(request.user, handover)
                return Response(ProfileHandoverSerializer(declined).data)
            if action == 'cancel':
                cancelled = cancel_profile_handover(request.user, handover)
                return Response(ProfileHandoverSerializer(cancelled).data)
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        raise ValidationError({'detail': 'Invalid handover action.'})


class FamilyConnectionListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        accepted = FamilyConnection.objects.filter(status='accepted').filter(
            Q(from_user=request.user) | Q(to_user=request.user)
        ).select_related('from_user', 'to_user')
        incoming = FamilyConnection.objects.filter(status='pending', to_user=request.user).select_related('from_user', 'to_user')
        outgoing = FamilyConnection.objects.filter(status='pending', from_user=request.user).select_related('from_user', 'to_user')
        ctx = {'request': request}
        return Response(
            {
                'accepted': FamilyConnectionSerializer(accepted, many=True, context=ctx).data,
                'incoming_pending': FamilyConnectionSerializer(incoming, many=True, context=ctx).data,
                'outgoing_pending': FamilyConnectionSerializer(outgoing, many=True, context=ctx).data,
            }
        )

    def post(self, request):
        target_username = str(request.data.get('username') or request.data.get('target_username') or '').strip()
        relation = str(request.data.get('relation') or '').strip()
        share_docs = _parse_bool_flag(request.data.get('share_docs'), default=False)
        share_tree = _parse_bool_flag(request.data.get('share_tree'), default=True)
        allow_edit = _parse_bool_flag(request.data.get('allow_edit'), default=False)
        try:
            conn = create_family_connection_request(
                request.user,
                target_username=target_username,
                relation=relation,
                share_docs=share_docs,
                share_tree=share_tree,
                allow_edit=allow_edit,
            )
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(
            FamilyConnectionSerializer(conn, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class FamilyConnectionRespondAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        conn = get_object_or_404(FamilyConnection, pk=pk)
        action = str(request.data.get('action') or 'accept').strip()
        relation = str(request.data.get('relation') or '').strip()
        share_docs = _parse_bool_flag(request.data.get('share_docs'), default=False)
        share_tree = _parse_bool_flag(request.data.get('share_tree'), default=True)
        allow_edit = _parse_bool_flag(request.data.get('allow_edit'), default=False)
        try:
            updated = respond_family_connection(
                request.user,
                conn,
                action=action,
                relation=relation,
                share_docs=share_docs,
                share_tree=share_tree,
                allow_edit=allow_edit,
            )
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(FamilyConnectionSerializer(updated, context={'request': request}).data)


class FamilyConnectionDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        conn = get_object_or_404(FamilyConnection, pk=pk)
        share_docs = _parse_bool_flag(request.data.get('share_docs')) if 'share_docs' in request.data else None
        share_tree = _parse_bool_flag(request.data.get('share_tree')) if 'share_tree' in request.data else None
        allow_edit = _parse_bool_flag(request.data.get('allow_edit')) if 'allow_edit' in request.data else None
        relation = request.data.get('relation') if 'relation' in request.data else None
        try:
            updated = update_family_connection(
                request.user,
                conn,
                share_docs=share_docs,
                share_tree=share_tree,
                allow_edit=allow_edit,
                relation=relation,
            )
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(FamilyConnectionSerializer(updated, context={'request': request}).data)

    def delete(self, request, pk):
        conn = get_object_or_404(FamilyConnection, pk=pk)
        try:
            remove_family_connection(request.user, conn)
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class CreateMemberLoginAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        qs = Person.objects.all() if request.user.is_superuser else Person.objects.filter(managed_by=request.user)
        member = get_object_or_404(qs, pk=pk)
        username = str(request.data.get('username') or '').strip()
        password = str(request.data.get('password') or '')
        email = str(request.data.get('email') or '').strip()
        keep_connected = _parse_bool_flag(request.data.get('keep_connected'), default=True)
        allow_edit_by_creator = _parse_bool_flag(request.data.get('allow_edit_by_creator'), default=True)
        share_docs_with_creator = _parse_bool_flag(request.data.get('share_docs_with_creator'), default=True)
        share_my_docs = _parse_bool_flag(request.data.get('share_my_docs'), default=False)
        allow_member_edit_me = _parse_bool_flag(request.data.get('allow_member_edit_me'), default=False)
        try:
            new_user, updated_member, conn = create_login_for_managed_member(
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
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        ctx = {'request': request}
        return Response(
            {
                'user': user_payload(new_user),
                'person': PersonSerializer(updated_member, context=ctx).data,
                'connection': FamilyConnectionSerializer(conn, context=ctx).data if conn else None,
            },
            status=status.HTTP_201_CREATED,
        )


class FamilyMemberLinkListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        links = FamilyMemberLink.objects.filter(user=request.user).select_related('person', 'person__django_username', 'person__managed_by')
        imported_ids = {link.person_id for link in links}
        conn_map = get_connected_tree_owner_map(request.user)
        available = []
        for pid, meta in conn_map.items():
            if pid in imported_ids:
                continue
            p = meta['person']
            available.append(
                {
                    'id': p.id,
                    'name': p.name or meta['other_user'].username,
                    'gender': p.gender or '',
                    'gender_display': p.get_gender_display() if p.gender else '',
                    'owner_username': meta['other_user'].username,
                    'their_relation_display': meta.get('relation_display', ''),
                }
            )
        return Response(
            {
                'imported': FamilyMemberLinkSerializer(links, many=True).data,
                'available_to_import': available,
            }
        )

    def post(self, request):
        person_id = request.data.get('person_id')
        if not person_id:
            raise ValidationError({'person_id': 'person_id is required.'})
        target_person = get_object_or_404(Person, pk=person_id)
        relation = str(request.data.get('relation') or '').strip()
        try:
            link = import_connected_family_member(request.user, target_person, relation=relation)
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(FamilyMemberLinkSerializer(link).data, status=status.HTTP_201_CREATED)


class FamilyMemberLinkDeleteAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        link = get_object_or_404(FamilyMemberLink, pk=pk, user=request.user)
        try:
            remove_imported_family_member(request.user, link)
        except DjangoValidationError as exc:
            raise ValidationError({'detail': exc.messages}) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)
