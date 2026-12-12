import re

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse


def normalize_and_validate_id_number(id_type, cert_no):
    """Normalize and validate government ID numbers according to their type."""
    raw = (cert_no or '').strip()
    if not raw:
        raise ValidationError('ID Number is required.')

    if id_type == 'uida':
        cleaned = re.sub(r'[\s-]+', '', raw)
        if not re.fullmatch(r'\d{12}', cleaned):
            raise ValidationError('Aadhaar number must be exactly 12 digits (e.g. 123456789012).')
        return cleaned

    if id_type == 'pan':
        cleaned = re.sub(r'\s+', '', raw).upper()
        if not re.fullmatch(r'[A-Z]{5}[0-9]{4}[A-Z]', cleaned):
            raise ValidationError('PAN number must be 10 characters in the format AAAAA9999A (5 letters, 4 digits, 1 letter).')
        return cleaned

    if id_type == 'voter_id':
        cleaned = re.sub(r'\s+', '', raw).upper()
        if not re.fullmatch(r'[A-Z0-9/-]{6,20}', cleaned):
            raise ValidationError('Voter ID must be 6 to 20 letters/digits (e.g. ABC1234567).')
        return cleaned

    if id_type == 'covid':
        if len(raw) < 4:
            raise ValidationError('COVID-19 Certificate ID must be at least 4 characters.')
        return raw

    return raw


def user_directory_path(instance, filename):
    # file will be uploaded to MEDIA_ROOT/user_<id>/<filename>
    return 'user_{0}/{1}'.format(instance.person.id, filename)


class Parent(models.Model):
    name = models.CharField(max_length=200, null=True, blank=True, verbose_name='Full Name')

    def __str__(self):
        return self.name or ''


class Person(models.Model):
    VAC = [
        (
            'Covishield',
            (
                ('CS1st', 'Covishield - 1st Dose'),
                ('CS2nd', 'Covishield - 2nd Dose'),
                ('CS3rd', 'Covishield - Precaution / 3rd Dose'),
            ),
        ),
        (
            'Covaxin',
            (
                ('CW1st', 'Covaxin - 1st Dose'),
                ('CW2nd', 'Covaxin - 2nd Dose'),
                ('CW3rd', 'Covaxin - Precaution / 3rd Dose'),
            ),
        ),
        ('unknown', 'Not Vaccinated / Unknown'),
    ]

    name = models.CharField(max_length=200, null=True, verbose_name='Full Name')
    django_username = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        max_length=200,
        blank=True,
        null=True,
        verbose_name='Account Username',
    )
    image = models.ImageField(
        blank=False,
        upload_to='profile_images',
        null=False,
        default='default.jpg',
        verbose_name='Profile Photo',
    )
    father = models.ForeignKey(
        Parent,
        on_delete=models.SET_NULL,
        related_name='beta',
        max_length=200,
        blank=True,
        null=True,
        verbose_name="Father's Name",
    )
    mother = models.ForeignKey(
        Parent,
        on_delete=models.SET_NULL,
        related_name='child',
        max_length=200,
        blank=True,
        null=True,
        verbose_name="Mother's Name",
    )
    phone = models.CharField(max_length=200, null=True, blank=True, verbose_name='Phone Number')
    dob = models.DateField(auto_now=False, auto_now_add=False, null=True, blank=True, verbose_name='Date of Birth')
    vaccine = models.CharField(
        max_length=200,
        blank=True,
        null=True,
        choices=VAC,
        verbose_name='COVID-19 Vaccination',
    )

    def __str__(self):
        return str(self.django_username)

    def get_absolute_url(self):
        """Returns the url to access a detail record for this person."""
        return reverse('person-detail', args=[str(self.id)])


class Jharsewa(models.Model):
    JHAR = (
        ('resident', 'Residential / Domicile Certificate'),
        ('cast', 'Caste Certificate'),
    )

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    date_of_issue = models.DateField(verbose_name='Date of Issue')
    type = models.CharField(max_length=200, null=True, choices=JHAR, verbose_name='Certificate Type')
    cert_no = models.CharField(max_length=200, null=True, verbose_name='Registration / Certificate Number')
    token_no = models.CharField(max_length=200, null=True, verbose_name='Token Number')
    document = models.FileField(
        upload_to='jhar/',
        null=False,
        blank=False,
        default='default.jpg',
        verbose_name='Certificate File',
    )

    def __str__(self):
        return '%s %s' % (self.date_of_issue, self.cert_no)


class Identy(models.Model):
    ID = (
        ('uida', 'Aadhaar (UIDAI)'),
        ('pan', 'PAN Card'),
        ('voter_id', 'Voter ID'),
        ('covid', 'COVID-19 Certificate'),
    )

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    id_type = models.CharField(max_length=200, null=True, choices=ID, verbose_name='ID Type')
    cert_no = models.CharField(max_length=200, null=True, verbose_name='ID Number')
    remark = models.CharField(max_length=200, null=True, verbose_name='Notes / Remark')
    idcard = models.FileField(
        upload_to=user_directory_path,
        blank=True,
        verbose_name='Upload ID Document (PDF / Image)',
    )

    def clean(self):
        super().clean()
        if self.id_type and self.cert_no is not None:
            try:
                self.cert_no = normalize_and_validate_id_number(self.id_type, self.cert_no)
            except ValidationError as exc:
                raise ValidationError({'cert_no': exc})

    def __str__(self):
        return '%s %s' % (self.id_type, self.cert_no)


class Education(models.Model):
    CGPA_PERC = (
        ('CGPA', 'CGPA'),
        ('percentage', 'Percentage (%)'),
    )
    EXAM = (
        ('ITI', 'ITI'),
        ('10', '10th (Matric)'),
        ('12', '12th (Intermediate)'),
        ('diploma', 'Diploma'),
        ('Graduation', 'Graduation'),
    )
    BOARD = (
        ('cbse', 'CBSE'),
        ('JAC', 'JAC (Jharkhand)'),
        ('skmu', 'SKMU'),
        ('bbkmu', 'BBMKU'),
        ('sbtej', 'SBTE, Jharkhand'),
    )

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    year_of_pass = models.DateField(verbose_name='Year of Passing')
    board = models.CharField(max_length=200, null=True, choices=BOARD, verbose_name='Board / University')
    exam_passed = models.CharField(max_length=200, null=True, choices=EXAM, verbose_name='Exam / Class')
    admit = models.FileField(upload_to='admit/', null=True, blank=True, verbose_name='Admit Card')
    marksheet = models.FileField(upload_to='marksheet/', null=True, blank=True, verbose_name='Marksheet')
    passing = models.FileField(upload_to='pass/', null=True, blank=True, verbose_name='Passing Certificate')
    roll_no = models.CharField(max_length=200, null=True, verbose_name='Roll Number')
    cgpa_perc = models.CharField(max_length=200, null=True, choices=CGPA_PERC, verbose_name='Score Type')
    scored = models.CharField(max_length=200, null=True, verbose_name='Marks / Score')

    def __str__(self):
        return '%s %s %s' % (self.year_of_pass, self.scored, self.exam_passed)


class Special(models.Model):
    CGPA_PERC = (
        ('CGPA', 'CGPA'),
        ('percentage', 'Percentage (%)'),
    )
    DEGREE = [
        (
            'Technical / B.Tech',
            (
                ('sem1', 'Semester 1'),
                ('sem2', 'Semester 2'),
                ('sem3', 'Semester 3'),
                ('sem4', 'Semester 4'),
                ('sem5', 'Semester 5'),
                ('sem6', 'Semester 6'),
                ('sem7', 'Semester 7'),
                ('sem8', 'Semester 8'),
            ),
        ),
        (
            'General Graduation (6 Semesters)',
            (
                ('sem1', 'Semester 1'),
                ('sem2', 'Semester 2'),
                ('sem3', 'Semester 3'),
                ('sem4', 'Semester 4'),
                ('sem5', 'Semester 5'),
                ('sem6', 'Semester 6'),
            ),
        ),
        (
            'General Graduation (3-Year Part)',
            (
                ('part1', 'Part 1'),
                ('part2', 'Part 2'),
                ('part3', 'Part 3'),
            ),
        ),
        ('final', 'Final Degree / Consolidated'),
    ]

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    year_of_pass = models.DateField(verbose_name='Year of Passing')
    exam_passed = models.CharField(max_length=200, null=True, choices=DEGREE, verbose_name='Semester / Part')
    admit = models.FileField(upload_to='admit_sp/', null=True, blank=True, verbose_name='Admit Card')
    marksheet = models.FileField(upload_to='marksheet_sp/', null=True, blank=True, verbose_name='Marksheet')
    specialisation = models.CharField(max_length=200, null=True, verbose_name='Course / Specialisation')
    cgpa_perc = models.CharField(max_length=200, null=True, choices=CGPA_PERC, verbose_name='Score Type')
    scored = models.CharField(max_length=200, null=True, verbose_name='Marks / Score')

    def __str__(self):
        return '%s %s %s' % (self.year_of_pass, self.scored, self.exam_passed)
