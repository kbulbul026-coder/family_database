import os

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from person.models import (
    ActivityLog,
    Education,
    FamilyConnection,
    FamilyMemberLink,
    Identy,
    Jharsewa,
    LandPlot,
    LandRecord,
    Parent,
    Person,
    ProfileHandover,
    Special,
    normalize_and_validate_id_number,
)
from person.services import (
    ensure_parent_for_person,
    get_connected_tree_owner_map,
    get_user_person,
    resolve_parent,
    suggest_inverse_relation,
    sync_person_relationships,
    user_can_access_person,
    user_can_link_person,
    user_can_view_person_docs,
)


def _protected_doc_url(kind, pk, field_name, file_field):
    if not file_field or not getattr(file_field, 'name', '') or file_field.name == 'default.jpg':
        return None
    return f'/api/documents/{kind}/{pk}/{field_name}/'


def _doc_filename(file_field):
    if not file_field or not getattr(file_field, 'name', '') or file_field.name == 'default.jpg':
        return None
    return os.path.basename(file_field.name)


def user_payload(user):
    """Consistent user + linked Person summary for auth and /me responses."""
    person = get_user_person(user)
    return {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'is_superuser': user.is_superuser,
        'person_id': person.id,
        'person_name': person.name or user.username,
    }


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Include user and linked Person metadata alongside JWT tokens."""

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = user_payload(self.user)
        return data


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    gender = serializers.ChoiceField(
        choices=[('', '')] + Person.GENDER_CHOICES,
        required=False,
        allow_blank=True,
    )
    blood_group = serializers.ChoiceField(
        choices=[('', '')] + Person.BLOOD_GROUP_CHOICES,
        required=False,
        allow_blank=True,
    )
    birth_place = serializers.CharField(max_length=200, required=False, allow_blank=True)
    living_place = serializers.CharField(max_length=200, required=False, allow_blank=True)
    father_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    mother_name = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_username(self, value):
        clean = value.strip()
        if not clean:
            raise serializers.ValidationError('Username is required.')
        if User.objects.filter(username__iexact=clean).exists():
            raise serializers.ValidationError('This username is already taken.')
        return clean

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'].strip(),
            password=validated_data['password'],
        )
        person = get_user_person(user)
        name = (validated_data.get('name') or '').strip()
        if name:
            person.name = name
        gender = (validated_data.get('gender') or '').strip()
        if gender:
            person.gender = gender
        blood_group = (validated_data.get('blood_group') or '').strip()
        if blood_group:
            person.blood_group = blood_group
        birth_place = (validated_data.get('birth_place') or '').strip()
        if birth_place:
            person.birth_place = birth_place
        living_place = (validated_data.get('living_place') or '').strip()
        if living_place:
            person.living_place = living_place
        father = resolve_parent(validated_data.get('father_name'), None)
        mother = resolve_parent(validated_data.get('mother_name'), None)
        if father is not None:
            person.father = father
        if mother is not None:
            person.mother = mother
        person.save()
        return user


class PersonSerializer(serializers.ModelSerializer):
    father_name = serializers.CharField(required=False, allow_blank=True, write_only=True)
    mother_name = serializers.CharField(required=False, allow_blank=True, write_only=True)
    father_display = serializers.CharField(source='father.name', read_only=True, default='')
    mother_display = serializers.CharField(source='mother.name', read_only=True, default='')
    gender_display = serializers.CharField(source='get_gender_display', read_only=True, default='')
    blood_group_display = serializers.CharField(source='get_blood_group_display', read_only=True, default='')
    relation_display = serializers.CharField(source='get_relation_display', read_only=True, default='')
    spouse_display = serializers.SerializerMethodField()
    siblings = serializers.PrimaryKeyRelatedField(
        queryset=Person.objects.all(),
        many=True,
        required=False,
    )
    sibling_names = serializers.SerializerMethodField()
    is_parent = serializers.SerializerMethodField()
    vaccine_display = serializers.CharField(source='get_vaccine_display', read_only=True, default='')
    image_url = serializers.SerializerMethodField()
    is_own_account = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    can_view_docs = serializers.SerializerMethodField()
    is_connected = serializers.SerializerMethodField()
    is_imported = serializers.SerializerMethodField()
    import_link_id = serializers.SerializerMethodField()
    connected_username = serializers.SerializerMethodField()
    connection_id = serializers.SerializerMethodField()
    connection_relation = serializers.SerializerMethodField()
    connection_relation_display = serializers.SerializerMethodField()

    class Meta:
        model = Person
        fields = [
            'id',
            'name',
            'gender',
            'gender_display',
            'django_username',
            'managed_by',
            'relation',
            'relation_display',
            'spouse',
            'spouse_display',
            'siblings',
            'sibling_names',
            'father_person',
            'father',
            'father_name',
            'father_display',
            'mother_person',
            'mother',
            'mother_name',
            'mother_display',
            'is_parent',
            'phone',
            'dob',
            'birth_place',
            'living_place',
            'blood_group',
            'blood_group_display',
            'is_deceased',
            'date_of_death',
            'vaccine',
            'vaccine_display',
            'image',
            'image_url',
            'is_own_account',
            'can_edit',
            'can_delete',
            'can_view_docs',
            'is_connected',
            'is_imported',
            'import_link_id',
            'connected_username',
            'connection_id',
            'connection_relation',
            'connection_relation_display',
        ]
        read_only_fields = ['django_username', 'managed_by']

    def _conn_meta(self, obj):
        request = self.context.get('request')
        if not request or not getattr(request.user, 'is_authenticated', False):
            return None
        cache = self.context.get('_conn_map_cache')
        if cache is None:
            cache = get_connected_tree_owner_map(request.user)
            self.context['_conn_map_cache'] = cache
        return cache.get(obj.pk)

    def get_spouse_display(self, obj):
        if obj.spouse_id and obj.spouse:
            return obj.spouse.name or str(obj.spouse.django_username or f'Member #{obj.spouse_id}')
        return ''

    def get_sibling_names(self, obj):
        return [
            s.name or str(s.django_username or f'Member #{s.pk}')
            for s in sorted(obj.siblings.all(), key=lambda s: ((s.name or '').lower(), s.id))
        ]

    def get_is_parent(self, obj):
        return hasattr(obj, 'parent_record')

    def get_image_url(self, obj):
        request = self.context.get('request')
        if request and not user_can_view_person_docs(request.user, obj):
            return None
        return _protected_doc_url('person', obj.pk, 'image', obj.image)

    def get_is_own_account(self, obj):
        request = self.context.get('request')
        return bool(request and obj.django_username_id == request.user.id)

    def get_can_edit(self, obj):
        request = self.context.get('request')
        return bool(request and user_can_access_person(request.user, obj))

    def get_can_delete(self, obj):
        request = self.context.get('request')
        return bool(request and (request.user.is_superuser or obj.managed_by_id == request.user.id))

    def get_can_view_docs(self, obj):
        request = self.context.get('request')
        return bool(request and user_can_view_person_docs(request.user, obj))

    def get_is_connected(self, obj):
        return self._conn_meta(obj) is not None

    def get_is_imported(self, obj):
        meta = self._conn_meta(obj)
        return bool(meta and meta.get('is_imported'))

    def get_import_link_id(self, obj):
        meta = self._conn_meta(obj)
        return meta.get('import_link_id') if meta else None

    def get_connected_username(self, obj):
        meta = self._conn_meta(obj)
        if meta:
            return meta['other_user'].username
        if obj.django_username_id and obj.django_username:
            return obj.django_username.username
        return ''

    def get_connection_id(self, obj):
        meta = self._conn_meta(obj)
        return meta['connection'].id if meta else None

    def get_connection_relation(self, obj):
        meta = self._conn_meta(obj)
        return meta['relation'] if meta else ''

    def get_connection_relation_display(self, obj):
        meta = self._conn_meta(obj)
        return meta['relation_display'] if meta else ''

    def _validate_related_person(self, value, label):
        if value is None:
            return None
        if self.instance and value.pk == self.instance.pk:
            raise serializers.ValidationError(f'A member cannot be set as their own {label}.')
        request = self.context.get('request')
        if request and not user_can_link_person(request.user, value):
            raise serializers.ValidationError(f'You do not have access to the selected {label} profile.')
        return value

    def validate_spouse(self, value):
        return self._validate_related_person(value, 'spouse')

    def validate_father_person(self, value):
        return self._validate_related_person(value, 'father')

    def validate_mother_person(self, value):
        return self._validate_related_person(value, 'mother')

    def validate_siblings(self, value):
        return [self._validate_related_person(sib, 'sibling') for sib in value]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        dob = attrs.get('dob', getattr(self.instance, 'dob', None))
        date_of_death = attrs.get('date_of_death', getattr(self.instance, 'date_of_death', None))
        if date_of_death is not None:
            attrs['is_deceased'] = True
            if dob and date_of_death < dob:
                raise serializers.ValidationError({'date_of_death': 'Date of death cannot be earlier than date of birth.'})
        return attrs

    def _apply_parents(self, validated_data, instance=None):
        father_typed = validated_data.pop('father_name', None)
        mother_typed = validated_data.pop('mother_name', None)
        father_person = validated_data.get('father_person', instance.father_person if instance else None)
        mother_person = validated_data.get('mother_person', instance.mother_person if instance else None)
        if father_person is not None:
            validated_data['father'] = ensure_parent_for_person(father_person)
        elif father_typed is not None or 'father' in validated_data:
            selected = validated_data.get('father', instance.father if instance else None)
            validated_data['father'] = resolve_parent(father_typed, selected)
        if mother_person is not None:
            validated_data['mother'] = ensure_parent_for_person(mother_person)
        elif mother_typed is not None or 'mother' in validated_data:
            selected = validated_data.get('mother', instance.mother if instance else None)
            validated_data['mother'] = resolve_parent(mother_typed, selected)
        return validated_data

    def create(self, validated_data):
        validated_data = self._apply_parents(validated_data)
        instance = super().create(validated_data)
        request = self.context.get('request')
        sync_person_relationships(request.user if request else None, instance)
        return instance

    def update(self, instance, validated_data):
        prev_spouse_id = instance.spouse_id
        validated_data = self._apply_parents(validated_data, instance=instance)
        updated = super().update(instance, validated_data)
        request = self.context.get('request')
        sync_person_relationships(
            request.user if request else None,
            updated,
            previous_spouse_id=prev_spouse_id,
        )
        return updated


class IdentySerializer(serializers.ModelSerializer):
    id_type_display = serializers.CharField(source='get_id_type_display', read_only=True, default='')
    masked_cert_no = serializers.CharField(read_only=True)
    document_url = serializers.SerializerMethodField()
    document_name = serializers.SerializerMethodField()

    class Meta:
        model = Identy
        fields = [
            'id',
            'person',
            'id_type',
            'id_type_display',
            'cert_no',
            'masked_cert_no',
            'expiry_date',
            'remark',
            'idcard',
            'document_url',
            'document_name',
        ]

    def get_document_url(self, obj):
        return _protected_doc_url('identy', obj.pk, 'idcard', obj.idcard)

    def get_document_name(self, obj):
        return _doc_filename(obj.idcard)

    def validate(self, attrs):
        id_type = attrs.get('id_type', getattr(self.instance, 'id_type', None))
        cert_no = attrs.get('cert_no', getattr(self.instance, 'cert_no', None))
        person = attrs.get('person', getattr(self.instance, 'person', None) or self.context.get('target_person'))

        if not id_type:
            raise serializers.ValidationError({'id_type': 'ID Type is required.'})
        if cert_no is not None:
            try:
                normalized = normalize_and_validate_id_number(id_type, cert_no)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({'cert_no': exc.messages})
            attrs['cert_no'] = normalized

            if person is not None:
                dup_qs = Identy.objects.filter(
                    person=person,
                    id_type=id_type,
                    cert_no__iexact=normalized,
                )
                if self.instance and self.instance.pk:
                    dup_qs = dup_qs.exclude(pk=self.instance.pk)
                if dup_qs.exists():
                    raise serializers.ValidationError({'cert_no': 'This ID number is already added for this member.'})
        return attrs


class JharsewaSerializer(serializers.ModelSerializer):
    type_display = serializers.CharField(source='get_type_display', read_only=True, default='')
    document_url = serializers.SerializerMethodField()
    document_name = serializers.SerializerMethodField()

    class Meta:
        model = Jharsewa
        fields = [
            'id',
            'person',
            'date_of_issue',
            'expiry_date',
            'type',
            'type_display',
            'cert_no',
            'token_no',
            'document',
            'document_url',
            'document_name',
        ]

    def get_document_url(self, obj):
        return _protected_doc_url('jharsewa', obj.pk, 'document', obj.document)

    def get_document_name(self, obj):
        return _doc_filename(obj.document)


class EducationSerializer(serializers.ModelSerializer):
    board_display = serializers.CharField(source='get_board_display', read_only=True, default='')
    exam_passed_display = serializers.CharField(source='get_exam_passed_display', read_only=True, default='')
    cgpa_perc_display = serializers.CharField(source='get_cgpa_perc_display', read_only=True, default='')
    admit_url = serializers.SerializerMethodField()
    admit_name = serializers.SerializerMethodField()
    marksheet_url = serializers.SerializerMethodField()
    marksheet_name = serializers.SerializerMethodField()
    passing_url = serializers.SerializerMethodField()
    passing_name = serializers.SerializerMethodField()

    class Meta:
        model = Education
        fields = [
            'id',
            'person',
            'year_of_pass',
            'board',
            'board_display',
            'exam_passed',
            'exam_passed_display',
            'roll_no',
            'cgpa_perc',
            'cgpa_perc_display',
            'scored',
            'admit',
            'admit_url',
            'admit_name',
            'marksheet',
            'marksheet_url',
            'marksheet_name',
            'passing',
            'passing_url',
            'passing_name',
        ]

    def get_admit_url(self, obj):
        return _protected_doc_url('education', obj.pk, 'admit', obj.admit)

    def get_admit_name(self, obj):
        return _doc_filename(obj.admit)

    def get_marksheet_url(self, obj):
        return _protected_doc_url('education', obj.pk, 'marksheet', obj.marksheet)

    def get_marksheet_name(self, obj):
        return _doc_filename(obj.marksheet)

    def get_passing_url(self, obj):
        return _protected_doc_url('education', obj.pk, 'passing', obj.passing)

    def get_passing_name(self, obj):
        return _doc_filename(obj.passing)


class SpecialSerializer(serializers.ModelSerializer):
    exam_passed_display = serializers.CharField(source='get_exam_passed_display', read_only=True, default='')
    cgpa_perc_display = serializers.CharField(source='get_cgpa_perc_display', read_only=True, default='')
    admit_url = serializers.SerializerMethodField()
    admit_name = serializers.SerializerMethodField()
    marksheet_url = serializers.SerializerMethodField()
    marksheet_name = serializers.SerializerMethodField()

    class Meta:
        model = Special
        fields = [
            'id',
            'person',
            'year_of_pass',
            'exam_passed',
            'exam_passed_display',
            'specialisation',
            'roll_no',
            'reg_no',
            'sgpa',
            'cgpa_perc',
            'cgpa_perc_display',
            'scored',
            'admit',
            'admit_url',
            'admit_name',
            'marksheet',
            'marksheet_url',
            'marksheet_name',
        ]

    def get_admit_url(self, obj):
        return _protected_doc_url('special', obj.pk, 'admit', obj.admit)

    def get_admit_name(self, obj):
        return _doc_filename(obj.admit)

    def get_marksheet_url(self, obj):
        return _protected_doc_url('special', obj.pk, 'marksheet', obj.marksheet)

    def get_marksheet_name(self, obj):
        return _doc_filename(obj.marksheet)


class LandPlotSerializer(serializers.ModelSerializer):
    possession_person_name = serializers.CharField(source='possession_person.name', read_only=True, default='')

    class Meta:
        model = LandPlot
        fields = [
            'id',
            'plot_no',
            'land_name',
            'land_class',
            'area_text',
            'area_decimals',
            'possession_holder',
            'possession_person',
            'possession_person_name',
            'boundaries',
            'notes',
            'page_no',
        ]


class LandRecordSerializer(serializers.ModelSerializer):
    doc_type_display = serializers.CharField(source='get_doc_type_display', read_only=True, default='')
    document_url = serializers.SerializerMethodField()
    document_name = serializers.SerializerMethodField()
    related_map_url = serializers.SerializerMethodField()
    related_map_name = serializers.SerializerMethodField()
    co_owner_names = serializers.SerializerMethodField()
    owner_summary = serializers.SerializerMethodField()
    plots = LandPlotSerializer(many=True, read_only=True)

    class Meta:
        model = LandRecord
        fields = [
            'id',
            'person',
            'co_owners',
            'co_owner_names',
            'recorded_owners',
            'related_map',
            'related_map_url',
            'related_map_name',
            'doc_type',
            'doc_type_display',
            'district',
            'anchal',
            'mauza',
            'khata_no',
            'plot_no',
            'area',
            'receipt_or_ref',
            'record_date',
            'remark',
            'document',
            'document_url',
            'document_name',
            'owner_summary',
            'plots',
        ]

    def get_document_url(self, obj):
        return _protected_doc_url('land', obj.pk, 'document', obj.document)

    def get_document_name(self, obj):
        return _doc_filename(obj.document)

    def get_related_map_url(self, obj):
        if obj.related_map_id and obj.related_map.document:
            return _protected_doc_url('land', obj.related_map_id, 'document', obj.related_map.document)
        return None

    def get_related_map_name(self, obj):
        if obj.related_map_id and obj.related_map.document:
            return _doc_filename(obj.related_map.document)
        return None

    def get_co_owner_names(self, obj):
        return [co.name or f'Member #{co.pk}' for co in obj.co_owners.all()]

    def get_owner_summary(self, obj):
        return obj.get_owner_share_summary()


class ActivityLogSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True, default='')
    person_name = serializers.CharField(source='person.name', read_only=True, default='')

    class Meta:
        model = ActivityLog
        fields = ['id', 'username', 'person', 'person_name', 'action', 'detail', 'created_at']


class ProfileHandoverSerializer(serializers.ModelSerializer):
    from_username = serializers.CharField(source='from_user.username', read_only=True, default='')
    from_person_name = serializers.SerializerMethodField()
    suggested_relation = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True, default='')

    class Meta:
        model = ProfileHandover
        fields = [
            'id',
            'source_person',
            'source_person_name',
            'source_relation',
            'from_user',
            'from_username',
            'from_person_name',
            'target_user',
            'target_username',
            'claim_code',
            'keep_connected',
            'suggested_relation',
            'status',
            'status_display',
            'created_at',
            'accepted_at',
        ]

    def _from_person(self, obj):
        cache = self.context.setdefault('_handover_from_person_cache', {})
        if obj.from_user_id not in cache:
            cache[obj.from_user_id] = Person.objects.filter(django_username_id=obj.from_user_id).first()
        return cache[obj.from_user_id]

    def get_from_person_name(self, obj):
        p = self._from_person(obj)
        return (p.name if p and p.name else obj.from_user.username)

    def get_suggested_relation(self, obj):
        p = self._from_person(obj)
        return suggest_inverse_relation(obj.source_relation, p.gender if p else '')


class FamilyConnectionSerializer(serializers.ModelSerializer):
    from_username = serializers.CharField(source='from_user.username', read_only=True, default='')
    to_username = serializers.CharField(source='to_user.username', read_only=True, default='')
    other_username = serializers.SerializerMethodField()
    other_person_id = serializers.SerializerMethodField()
    other_person_name = serializers.SerializerMethodField()
    other_gender = serializers.SerializerMethodField()
    my_relation = serializers.SerializerMethodField()
    my_relation_display = serializers.SerializerMethodField()
    their_relation = serializers.SerializerMethodField()
    i_share_docs = serializers.SerializerMethodField()
    they_share_docs = serializers.SerializerMethodField()
    i_share_tree = serializers.SerializerMethodField()
    they_share_tree = serializers.SerializerMethodField()
    i_allow_edit = serializers.SerializerMethodField()
    they_allow_edit = serializers.SerializerMethodField()
    suggested_relation = serializers.SerializerMethodField()

    class Meta:
        model = FamilyConnection
        fields = [
            'id',
            'from_user',
            'from_username',
            'to_user',
            'to_username',
            'other_username',
            'other_person_id',
            'other_person_name',
            'other_gender',
            'from_relation',
            'to_relation',
            'my_relation',
            'my_relation_display',
            'their_relation',
            'i_share_docs',
            'they_share_docs',
            'i_share_tree',
            'they_share_tree',
            'i_allow_edit',
            'they_allow_edit',
            'suggested_relation',
            'status',
            'created_at',
            'updated_at',
        ]

    def _other_user(self, obj):
        request = self.context.get('request')
        if request and obj.from_user_id == request.user.id:
            return obj.to_user, True
        return obj.from_user, False

    def _other_person(self, obj):
        other_user, _ = self._other_user(obj)
        cache = self.context.setdefault('_conn_other_person_cache', {})
        if other_user.id not in cache:
            cache[other_user.id] = Person.objects.filter(django_username_id=other_user.id).first()
        return cache[other_user.id]

    def get_other_username(self, obj):
        other_user, _ = self._other_user(obj)
        return other_user.username

    def get_other_person_id(self, obj):
        p = self._other_person(obj)
        return p.id if p else None

    def get_other_person_name(self, obj):
        other_user, _ = self._other_user(obj)
        p = self._other_person(obj)
        return p.name if p and p.name else other_user.username

    def get_other_gender(self, obj):
        p = self._other_person(obj)
        return p.gender if p else ''

    def get_my_relation(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.from_relation if is_sender else obj.to_relation

    def get_my_relation_display(self, obj):
        rel = self.get_my_relation(obj)
        return dict(Person.RELATION_CHOICES).get(rel, '')

    def get_their_relation(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.to_relation if is_sender else obj.from_relation

    def get_i_share_docs(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.share_docs_from if is_sender else obj.share_docs_to

    def get_they_share_docs(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.share_docs_to if is_sender else obj.share_docs_from

    def get_i_share_tree(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.share_tree_from if is_sender else obj.share_tree_to

    def get_they_share_tree(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.share_tree_to if is_sender else obj.share_tree_from

    def get_i_allow_edit(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.allow_edit_from if is_sender else obj.allow_edit_to

    def get_they_allow_edit(self, obj):
        _, is_sender = self._other_user(obj)
        return obj.allow_edit_to if is_sender else obj.allow_edit_from

    def get_suggested_relation(self, obj):
        _, is_sender = self._other_user(obj)
        if is_sender:
            return obj.from_relation
        p = self._other_person(obj)
        return suggest_inverse_relation(obj.from_relation, p.gender if p else '')


class FamilyMemberLinkSerializer(serializers.ModelSerializer):
    person_name = serializers.CharField(source='person.name', read_only=True, default='')
    person_gender = serializers.CharField(source='person.gender', read_only=True, default='')
    person_gender_display = serializers.CharField(source='person.get_gender_display', read_only=True, default='')
    relation_display = serializers.CharField(source='get_relation_display', read_only=True, default='')
    owner_username = serializers.SerializerMethodField()

    class Meta:
        model = FamilyMemberLink
        fields = [
            'id',
            'person',
            'person_name',
            'person_gender',
            'person_gender_display',
            'owner_username',
            'relation',
            'relation_display',
            'created_at',
        ]

    def get_owner_username(self, obj):
        if obj.person.django_username_id and obj.person.django_username:
            return obj.person.django_username.username
        if obj.person.managed_by_id and obj.person.managed_by:
            return obj.person.managed_by.username
        return ''
