from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from .models import (
    Education,
    Identy,
    Jharsewa,
    Parent,
    Person,
    Special,
    normalize_and_validate_id_number,
)


def _resolve_parent(typed_name, selected_parent):
    """Return an existing or newly created Parent from typed_name, or fall back to selected_parent."""
    clean_name = (typed_name or '').strip()
    if clean_name:
        existing = Parent.objects.filter(name__iexact=clean_name).first()
        if existing:
            return existing
        return Parent.objects.create(name=clean_name)
    return selected_parent


class DateInput(forms.DateInput):
    input_type = 'date'


class EducationForm(forms.ModelForm):
    class Meta:
        model = Education
        exclude = ['person']
        widgets = {
            'year_of_pass': DateInput(),
        }


class SpecialForm(forms.ModelForm):
    class Meta:
        model = Special
        exclude = ['person']
        widgets = {
            'year_of_pass': DateInput(),
        }


class JharsewaForm(forms.ModelForm):
    class Meta:
        model = Jharsewa
        exclude = ['person']
        widgets = {
            'date_of_issue': DateInput(),
            'expiry_date': DateInput(),
        }


class UserRegisterForm(UserCreationForm):
    email = forms.EmailField()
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
        fields = ['username', 'email', 'father', 'father_name', 'mother', 'mother_name', 'password1', 'password2']

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            person, _ = Person.objects.get_or_create(django_username=user)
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
            'image',
            'father',
            'father_name',
            'mother',
            'mother_name',
            'phone',
            'dob',
            'vaccine',
        ]
        widgets = {
            'dob': DateInput(),
        }

    def save(self, commit=True):
        person = super().save(commit=False)
        person.father = _resolve_parent(self.cleaned_data.get('father_name'), self.cleaned_data.get('father'))
        person.mother = _resolve_parent(self.cleaned_data.get('mother_name'), self.cleaned_data.get('mother'))
        if commit:
            person.save()
        return person


class FamilyMemberForm(ProfileUpdateForm):
    """Form for adding or editing a managed family member without a separate login."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name'].required = True


class IdentyUpdateForm(forms.ModelForm):
    class Meta:
        model = Identy
        exclude = ['person']
        widgets = {
            'expiry_date': DateInput(),
        }
        help_texts = {
            'cert_no': 'Aadhaar: 12 digits (e.g. 123456789012) | PAN: 10 chars AAAAA9999A (e.g. ABCDE1234F)',
        }

    def __init__(self, *args, person=None, **kwargs):
        self._target_person = person
        super().__init__(*args, **kwargs)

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

            owner = self._target_person or getattr(self.instance, 'person', None)
            if owner:
                dup_qs = Identy.objects.filter(person=owner, id_type=id_type, cert_no__iexact=normalized)
                if self.instance and self.instance.pk:
                    dup_qs = dup_qs.exclude(pk=self.instance.pk)
                if dup_qs.exists():
                    self.add_error('cert_no', 'This ID number is already added for this member.')
        return cleaned_data
