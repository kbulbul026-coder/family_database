import os

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from person.models import (
    ActivityLog,
    Education,
    Identy,
    Jharsewa,
    Parent,
    Person,
    Special,
    normalize_and_validate_id_number,
)
from person.services import (
    ensure_parent_for_person,
    get_user_person,
    resolve_parent,
    sync_person_relationships,
    user_can_access_person,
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
    relation_display = serializers.CharField(source='get_relation_display', read_only=True, default='')
    spouse_display = serializers.SerializerMethodField()
    is_parent = serializers.SerializerMethodField()
    vaccine_display = serializers.CharField(source='get_vaccine_display', read_only=True, default='')
    image_url = serializers.SerializerMethodField()
    is_own_account = serializers.SerializerMethodField()

    class Meta:
        model = Person
        fields = [
            'id',
            'name',
            'django_username',
            'managed_by',
            'relation',
            'relation_display',
            'spouse',
            'spouse_display',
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
            'vaccine',
            'vaccine_display',
            'image',
            'image_url',
            'is_own_account',
        ]
        read_only_fields = ['django_username', 'managed_by']

    def get_spouse_display(self, obj):
        if obj.spouse_id and obj.spouse:
            return obj.spouse.name or str(obj.spouse.django_username or f'Member #{obj.spouse_id}')
        return ''

    def get_is_parent(self, obj):
        return Parent.objects.filter(person=obj).exists()

    def get_image_url(self, obj):
        return _protected_doc_url('person', obj.pk, 'image', obj.image)

    def get_is_own_account(self, obj):
        request = self.context.get('request')
        return bool(request and obj.django_username_id == request.user.id)

    def _validate_related_person(self, value, label):
        if value is None:
            return None
        if self.instance and value.pk == self.instance.pk:
            raise serializers.ValidationError(f'A member cannot be set as their own {label}.')
        request = self.context.get('request')
        if request and not user_can_access_person(request.user, value):
            raise serializers.ValidationError(f'You do not have access to the selected {label} profile.')
        return value

    def validate_spouse(self, value):
        return self._validate_related_person(value, 'spouse')

    def validate_father_person(self, value):
        return self._validate_related_person(value, 'father')

    def validate_mother_person(self, value):
        return self._validate_related_person(value, 'mother')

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


class ActivityLogSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True, default='')
    person_name = serializers.CharField(source='person.name', read_only=True, default='')

    class Meta:
        model = ActivityLog
        fields = ['id', 'username', 'person', 'person_name', 'action', 'detail', 'created_at']
