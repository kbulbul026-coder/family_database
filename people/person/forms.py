from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from .models import (
    Education,
    Identy,
    Jharsewa,
    LandPlot,
    LandRecord,
    Parent,
    Person,
    Special,
    normalize_and_validate_id_number,
)
from .services import (
    accessible_people_qs,
    ensure_parent_for_person,
    resolve_parent as _resolve_parent,
    sync_person_relationships,
    tree_visible_people_qs,
)


class DateInput(forms.DateInput):
    input_type = 'date'


class _PersonReassignFormMixin(forms.ModelForm):
    """Allow changing the owning family member when editing an existing record."""

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None and self.instance and self.instance.pk and 'person' in self.fields:
            self.fields['person'].queryset = accessible_people_qs(user).order_by('name', 'id')
            self.fields['person'].required = False
            self.fields['person'].empty_label = None
            self.fields['person'].label = 'Family Member'
        elif 'person' in self.fields:
            self.fields.pop('person')

    def clean_person(self):
        return self.cleaned_data.get('person') or getattr(self.instance, 'person', None)


class EducationForm(_PersonReassignFormMixin):
    class Meta:
        model = Education
        fields = ['person', 'year_of_pass', 'board', 'exam_passed', 'admit', 'marksheet', 'passing', 'roll_no', 'cgpa_perc', 'scored']
        widgets = {
            'year_of_pass': DateInput(),
        }


class SpecialForm(_PersonReassignFormMixin):
    class Meta:
        model = Special
        fields = ['person', 'year_of_pass', 'exam_passed', 'admit', 'marksheet', 'specialisation', 'roll_no', 'reg_no', 'sgpa', 'cgpa_perc', 'scored']
        widgets = {
            'year_of_pass': DateInput(),
        }


class JharsewaForm(_PersonReassignFormMixin):
    class Meta:
        model = Jharsewa
        fields = ['person', 'date_of_issue', 'expiry_date', 'type', 'cert_no', 'token_no', 'document']
        widgets = {
            'date_of_issue': DateInput(),
            'expiry_date': DateInput(),
        }


class LandRecordForm(_PersonReassignFormMixin):
    class Meta:
        model = LandRecord
        fields = [
            'person',
            'doc_type',
            'recorded_owners',
            'co_owners',
            'related_map',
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
        ]
        widgets = {
            'record_date': DateInput(),
            'co_owners': forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, user=user, **kwargs)
        if user is not None:
            people_qs = accessible_people_qs(user).order_by('name', 'id')
            self.fields['co_owners'].queryset = people_qs
            self.fields['related_map'].queryset = (
                LandRecord.objects.filter(doc_type='map', person__in=people_qs).order_by('mauza', 'id')
            )


class LandPlotForm(forms.ModelForm):
    class Meta:
        model = LandPlot
        fields = [
            'plot_no',
            'land_name',
            'land_class',
            'area_text',
            'area_decimals',
            'possession_holder',
            'possession_person',
            'boundaries',
            'notes',
            'page_no',
        ]

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields['possession_person'].queryset = accessible_people_qs(user).order_by('name', 'id')


class UserRegisterForm(UserCreationForm):
    email = forms.EmailField()
    gender = forms.ChoiceField(
        choices=[('', '--- Select Gender (optional) ---')] + Person.GENDER_CHOICES,
        required=False,
        label='Gender',
    )
    blood_group = forms.ChoiceField(
        choices=[('', '--- Select Blood Group (optional) ---')] + Person.BLOOD_GROUP_CHOICES,
        required=False,
        label='Blood Group',
    )
    birth_place = forms.CharField(max_length=200, required=False, label='Birth Place')
    living_place = forms.CharField(max_length=200, required=False, label='Living Place / Current Address')
    father = forms.ModelChoiceField(
        queryset=Parent.objects.order_by('name'),
        required=False,
        label='Father (Select if listed)',
    )
    father_name = forms.CharField(
        max_length=200,
        required=False,
        label="Father's Name",
        help_text="Type father's name if not listed in the dropdown above.",
    )
    mother = forms.ModelChoiceField(
        queryset=Parent.objects.order_by('name'),
        required=False,
        label='Mother (Select if listed)',
    )
    mother_name = forms.CharField(
        max_length=200,
        required=False,
        label="Mother's Name",
        help_text="Type mother's name if not listed in the dropdown above.",
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'gender', 'blood_group', 'birth_place', 'living_place', 'father', 'father_name', 'mother', 'mother_name', 'password1', 'password2']

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            person, _ = Person.objects.get_or_create(django_username=user)
            gender = (self.cleaned_data.get('gender') or '').strip()
            if gender:
                person.gender = gender
            blood_group = (self.cleaned_data.get('blood_group') or '').strip()
            if blood_group:
                person.blood_group = blood_group
            birth_place = (self.cleaned_data.get('birth_place') or '').strip()
            if birth_place:
                person.birth_place = birth_place
            living_place = (self.cleaned_data.get('living_place') or '').strip()
            if living_place:
                person.living_place = living_place
            father = _resolve_parent(self.cleaned_data.get('father_name'), self.cleaned_data.get('father'))
            mother = _resolve_parent(self.cleaned_data.get('mother_name'), self.cleaned_data.get('mother'))
            if father is not None:
                person.father = father
            if mother is not None:
                person.mother = mother
            person.save()
        return user


class UserUpdateForm(forms.ModelForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ['username', 'email']


class ProfileUpdateForm(forms.ModelForm):
    father_name = forms.CharField(
        max_length=200,
        required=False,
        label="Or Type New Father's Name",
        help_text="Type father's name if not listed in the dropdown above.",
    )
    mother_name = forms.CharField(
        max_length=200,
        required=False,
        label="Or Type New Mother's Name",
        help_text="Type mother's name if not listed in the dropdown above.",
    )

    class Meta:
        model = Person
        fields = [
            'name',
            'gender',
            'relation',
            'spouse',
            'siblings',
            'image',
            'father_person',
            'father',
            'father_name',
            'mother_person',
            'mother',
            'mother_name',
            'phone',
            'dob',
            'birth_place',
            'living_place',
            'blood_group',
            'is_deceased',
            'date_of_death',
            'vaccine',
        ]
        widgets = {
            'dob': DateInput(),
            'date_of_death': DateInput(),
            'siblings': forms.CheckboxSelectMultiple(),
        }
        labels = {
            'is_deceased': 'Deceased (Late / Mrit)',
            'date_of_death': 'Date of Death (optional)',
        }
        help_texts = {
            'date_of_death': 'Entering a date of death automatically marks this person as deceased.',
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self._previous_spouse_id = self.instance.spouse_id if self.instance and self.instance.pk else None
        if 'relation' in self.fields:
            self.fields['relation'].required = False
        if 'gender' in self.fields:
            self.fields['gender'].required = False
        if 'blood_group' in self.fields:
            self.fields['blood_group'].required = False
        if user is not None:
            qs = tree_visible_people_qs(user).order_by('name', 'id')
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
        else:
            qs = Person.objects.none()

        for field_name, empty_label in (
            ('spouse', '--- None ---'),
            ('father_person', '--- Select Family Member as Father (optional) ---'),
            ('mother_person', '--- Select Family Member as Mother (optional) ---'),
        ):
            if field_name in self.fields:
                self.fields[field_name].queryset = qs
                self.fields[field_name].required = False
                self.fields[field_name].empty_label = empty_label
        if 'siblings' in self.fields:
            self.fields['siblings'].queryset = qs
            self.fields['siblings'].required = False

    def clean(self):
        cleaned_data = super().clean()
        dob = cleaned_data.get('dob')
        date_of_death = cleaned_data.get('date_of_death')
        if date_of_death:
            cleaned_data['is_deceased'] = True
            if dob and date_of_death < dob:
                self.add_error('date_of_death', 'Date of death cannot be earlier than date of birth.')
        return cleaned_data

    def save(self, commit=True):
        person = super().save(commit=False)
        if not person.gender and person.relation:
            person.gender = Person.infer_gender_from_relation(person.relation)
        if person.father_person_id:
            person.father = ensure_parent_for_person(person.father_person)
        else:
            person.father = _resolve_parent(self.cleaned_data.get('father_name'), self.cleaned_data.get('father'))
        if person.mother_person_id:
            person.mother = ensure_parent_for_person(person.mother_person)
        else:
            person.mother = _resolve_parent(self.cleaned_data.get('mother_name'), self.cleaned_data.get('mother'))
        if commit:
            person.save()
            self.save_m2m()
            sync_person_relationships(self.user, person, previous_spouse_id=self._previous_spouse_id)
        return person


class FamilyMemberForm(ProfileUpdateForm):
    """Form for adding or editing a managed family member without a separate login."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name'].required = True


class IdentyUpdateForm(_PersonReassignFormMixin):
    class Meta:
        model = Identy
        fields = ['person', 'id_type', 'cert_no', 'expiry_date', 'remark', 'idcard']
        widgets = {
            'expiry_date': DateInput(),
        }
        help_texts = {
            'cert_no': 'Aadhaar: 12 digits (e.g. 123456789012) | PAN: 10 chars AAAAA9999A (e.g. ABCDE1234F)',
        }

    def __init__(self, *args, person=None, user=None, **kwargs):
        self._target_person = person
        super().__init__(*args, user=user, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        id_type = cleaned_data.get('id_type')
        cert_no = cleaned_data.get('cert_no')
        if id_type and cert_no is not None:
            try:
                normalized = normalize_and_validate_id_number(id_type, cert_no)
                cleaned_data['cert_no'] = normalized
            except ValidationError as exc:
                self.add_error('cert_no', exc)
                return cleaned_data

            owner = cleaned_data.get('person') or self._target_person or getattr(self.instance, 'person', None)
            if owner:
                dup_qs = Identy.objects.filter(person=owner, id_type=id_type, cert_no__iexact=normalized)
                if self.instance and self.instance.pk:
                    dup_qs = dup_qs.exclude(pk=self.instance.pk)
                if dup_qs.exists():
                    self.add_error('cert_no', 'This ID number is already added for this member.')
        return cleaned_data
