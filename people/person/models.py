import os
import re

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse

MAX_UPLOAD_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
ALLOWED_DOCUMENT_EXTENSIONS = {'.pdf', '.jpg', '.jpeg', '.png', '.webp'}


def _validate_upload(file_obj, allowed_extensions, label):
    """Validate file extension and size for uploaded files."""
    if not file_obj or getattr(file_obj, 'name', '') == 'default.jpg':
        return
    if getattr(file_obj, '_committed', False) and getattr(file_obj, '_file', None) is None:
        return
    ext = os.path.splitext(file_obj.name)[1].lower()
    if ext not in allowed_extensions:
        allowed_list = ', '.join(sorted(allowed_extensions))
        raise ValidationError(f'Unsupported {label} format ({ext or "unknown"}). Allowed: {allowed_list}.')
    try:
        size = getattr(file_obj, 'size', None)
    except (FileNotFoundError, OSError):
        return
    if size is not None and size > MAX_UPLOAD_SIZE_BYTES:
        raise ValidationError(f'File size must be under {MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB.')


def validate_image_file(file_obj):
    _validate_upload(file_obj, ALLOWED_IMAGE_EXTENSIONS, 'image')


def validate_document_file(file_obj):
    _validate_upload(file_obj, ALLOWED_DOCUMENT_EXTENSIONS, 'document')


def normalize_and_validate_id_number(id_type, cert_no):
    """Normalize and validate government ID numbers according to their type."""
    raw = (cert_no or '').strip()
    if not raw:
        raise ValidationError('ID Number is required.')

    twelve_digit_labels = {
        'uida': ('Aadhaar number', '123456789012'),
        'eshram': ('e-Shram UAN', '123456789012'),
        'apy': ('APY PRAN', '500897530601'),
        'apaar': ('APAAR / ABC ID', '123456789012'),
    }
    if id_type in twelve_digit_labels:
        label, example = twelve_digit_labels[id_type]
        cleaned = re.sub(r'[\s-]+', '', raw)
        if not re.fullmatch(r'\d{12}', cleaned):
            raise ValidationError(f'{label} must be exactly 12 digits (e.g. {example}).')
        return cleaned

    if id_type == 'abha':
        cleaned = re.sub(r'[\s-]+', '', raw)
        if not re.fullmatch(r'\d{14}', cleaned):
            raise ValidationError('ABHA number must be exactly 14 digits (e.g. 91-1234-5678-9012).')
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

    if id_type in {'passport', 'dl', 'ration', 'bank', 'birth', '5paisa_partner', 'other'}:
        if len(raw) < 3:
            raise ValidationError('Document number must be at least 3 characters.')
        return raw.upper() if id_type in {'passport', 'dl'} else raw

    return raw


def land_directory_path(instance, filename):
    owner = instance.person_id or 'unassigned'
    return f'land/user_{owner}/{filename}'


def user_directory_path(instance, filename):
    # file will be uploaded to MEDIA_ROOT/user_<id>/<filename>
    return 'user_{0}/{1}'.format(instance.person.id, filename)


class Parent(models.Model):
    name = models.CharField(max_length=200, null=True, blank=True, verbose_name='Full Name')
    person = models.OneToOneField(
        'Person',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='parent_record',
        verbose_name='Linked Member Profile',
    )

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

    RELATION_CHOICES = [
        ('self', 'Self (Primary)'),
        ('wife', 'Wife'),
        ('husband', 'Husband'),
        ('father', 'Father'),
        ('mother', 'Mother'),
        ('son', 'Son'),
        ('daughter', 'Daughter'),
        ('brother', 'Brother'),
        ('sister', 'Sister'),
        ('grandfather', 'Grandfather'),
        ('grandmother', 'Grandmother'),
        ('other', 'Other Relative'),
    ]

    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
    ]

    BLOOD_GROUP_CHOICES = [
        ('A+', 'A+'),
        ('A-', 'A-'),
        ('B+', 'B+'),
        ('B-', 'B-'),
        ('AB+', 'AB+'),
        ('AB-', 'AB-'),
        ('O+', 'O+'),
        ('O-', 'O-'),
    ]

    MALE_RELATIONS = {'father', 'husband', 'son', 'brother', 'grandfather'}
    FEMALE_RELATIONS = {'mother', 'wife', 'daughter', 'sister', 'grandmother'}

    @classmethod
    def infer_gender_from_relation(cls, relation):
        rel = (relation or '').strip().lower()
        if rel in cls.MALE_RELATIONS:
            return 'male'
        if rel in cls.FEMALE_RELATIONS:
            return 'female'
        return ''

    name = models.CharField(max_length=200, null=True, verbose_name='Full Name')
    gender = models.CharField(
        max_length=16,
        blank=True,
        default='',
        choices=GENDER_CHOICES,
        verbose_name='Gender',
    )
    django_username = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        max_length=200,
        blank=True,
        null=True,
        verbose_name='Account Username',
    )
    managed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='managed_people',
        verbose_name='Managed By Account',
    )
    image = models.ImageField(
        blank=True,
        upload_to='profile_images',
        null=False,
        default='',
        validators=[validate_image_file],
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
    father_person = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        related_name='children_as_father',
        blank=True,
        null=True,
        verbose_name='Father (Member Profile)',
    )
    mother_person = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        related_name='children_as_mother',
        blank=True,
        null=True,
        verbose_name='Mother (Member Profile)',
    )
    relation = models.CharField(
        max_length=32,
        blank=True,
        default='',
        choices=RELATION_CHOICES,
        verbose_name='Relationship',
    )
    spouse = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name='spouse_reverse',
        verbose_name='Spouse (Wife / Husband)',
    )
    siblings = models.ManyToManyField(
        'self',
        blank=True,
        symmetrical=True,
        verbose_name='Siblings (Brothers / Sisters)',
        help_text='Link brothers or sisters directly even if parents are unknown.',
    )
    phone = models.CharField(max_length=200, null=True, blank=True, verbose_name='Phone Number')
    dob = models.DateField(auto_now=False, auto_now_add=False, null=True, blank=True, verbose_name='Date of Birth')
    birth_place = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name='Birth Place',
    )
    living_place = models.CharField(
        max_length=200,
        blank=True,
        default='',
        verbose_name='Living Place / Current Address',
    )
    blood_group = models.CharField(
        max_length=8,
        blank=True,
        default='',
        choices=BLOOD_GROUP_CHOICES,
        verbose_name='Blood Group',
    )
    is_deceased = models.BooleanField(
        default=False,
        verbose_name='Deceased (Late / Mrit)',
    )
    date_of_death = models.DateField(
        auto_now=False,
        auto_now_add=False,
        null=True,
        blank=True,
        verbose_name='Date of Death',
    )
    vaccine = models.CharField(
        max_length=200,
        blank=True,
        null=True,
        choices=VAC,
        verbose_name='COVID-19 Vaccination',
    )

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None and self.date_of_death and not self.is_deceased:
            self.is_deceased = True
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name or str(self.django_username or f'Person #{self.pk}')

    def get_absolute_url(self):
        """Returns the url to access a detail record for this person."""
        return reverse('person-detail', args=[str(self.id)])


class Jharsewa(models.Model):
    JHAR = (
        ('resident', 'Residential / Domicile Certificate'),
        ('cast', 'Caste Certificate'),
        ('income', 'Income Certificate'),
    )

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    date_of_issue = models.DateField(verbose_name='Date of Issue')
    expiry_date = models.DateField(null=True, blank=True, verbose_name='Valid Until / Expiry Date')
    type = models.CharField(max_length=200, null=True, choices=JHAR, verbose_name='Certificate Type')
    cert_no = models.CharField(max_length=200, null=True, verbose_name='Registration / Certificate Number')
    token_no = models.CharField(max_length=200, null=True, verbose_name='Token Number')
    document = models.FileField(
        upload_to='jhar/',
        null=False,
        blank=True,
        default='',
        validators=[validate_document_file],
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
        ('passport', 'Passport'),
        ('dl', 'Driving Licence'),
        ('ration', 'Ration Card'),
        ('bank', 'Bank Passbook'),
        ('birth', 'Birth Certificate'),
        ('eshram', 'e-Shram Card (UAN)'),
        ('apy', 'Atal Pension Yojana (APY / PRAN)'),
        ('abha', 'ABHA Health Card (ABDM)'),
        ('apaar', 'APAAR / ABC ID'),
        ('5paisa_partner', '5paisa Partner e-Visiting Card'),
        ('other', 'Other Document'),
    )

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    id_type = models.CharField(max_length=200, null=True, choices=ID, verbose_name='ID Type')
    cert_no = models.CharField(max_length=200, null=True, verbose_name='ID Number')
    expiry_date = models.DateField(null=True, blank=True, verbose_name='Expiry Date (if applicable)')
    remark = models.CharField(max_length=200, null=True, blank=True, verbose_name='Notes / Remark')
    idcard = models.FileField(
        upload_to=user_directory_path,
        blank=True,
        validators=[validate_document_file],
        verbose_name='Upload ID Document (PDF / Image)',
    )

    @property
    def masked_cert_no(self):
        if not self.cert_no:
            return ''
        val = self.cert_no.strip()
        if self.id_type in {'uida', 'eshram', 'apy', 'apaar'} and len(val) >= 4:
            return f'XXXX XXXX {val[-4:]}'
        if self.id_type == 'abha' and len(val) >= 4:
            return f'XX-XXXX-XXXX-{val[-4:]}'
        if self.id_type in {'pan', 'passport', 'bank'} and len(val) > 4:
            return f'{"X" * (len(val) - 4)}{val[-4:]}'
        return val

    def clean(self):
        super().clean()
        if self.id_type and self.cert_no is not None:
            try:
                self.cert_no = normalize_and_validate_id_number(self.id_type, self.cert_no)
            except ValidationError as exc:
                raise ValidationError({'cert_no': exc})
            if self.person_id:
                dup_qs = Identy.objects.filter(
                    person_id=self.person_id,
                    id_type=self.id_type,
                    cert_no__iexact=self.cert_no,
                )
                if self.pk:
                    dup_qs = dup_qs.exclude(pk=self.pk)
                if dup_qs.exists():
                    raise ValidationError({'cert_no': 'This ID number is already added for this member.'})

    def __str__(self):
        return '%s %s' % (self.id_type, self.cert_no)


class LandRecord(models.Model):
    DOC_TYPES = (
        ('register2', 'Register-II (Jamabandi)'),
        ('khatiyan', 'Khatiyan / Record of Rights'),
        ('sale_deed', 'Sale Deed / Registry (Kewala)'),
        ('mutation', 'Mutation Order / Correction Slip'),
        ('lagan', 'Land Revenue / Lagan Receipt'),
        ('lpc', 'Land Possession Certificate (LPC)'),
        ('map', 'Naksha / Plot Map'),
        ('other', 'Other Land Document'),
    )

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    co_owners = models.ManyToManyField(
        Person,
        blank=True,
        related_name='shared_land_records',
        verbose_name='Co-Owners / Family Share Holders',
    )
    recorded_owners = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name='Recorded Raiyats / Owners',
    )
    related_map = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='linked_records',
        verbose_name='Linked Naksha / Map',
    )
    doc_type = models.CharField(
        max_length=100,
        choices=DOC_TYPES,
        default='register2',
        verbose_name='Document Type',
    )
    district = models.CharField(max_length=150, blank=True, default='', verbose_name='District')
    anchal = models.CharField(max_length=150, blank=True, default='', verbose_name='Anchal / Circle')
    mauza = models.CharField(max_length=150, blank=True, default='', verbose_name='Mauza / Village')
    khata_no = models.CharField(max_length=100, blank=True, default='', verbose_name='Khata / Holding No')
    plot_no = models.CharField(max_length=100, blank=True, default='', verbose_name='Plot / Khasra No')
    area = models.CharField(max_length=100, blank=True, default='', verbose_name='Area / Rakba')
    receipt_or_ref = models.CharField(
        max_length=150,
        blank=True,
        default='',
        verbose_name='Receipt / Deed / Case No',
    )
    record_date = models.DateField(null=True, blank=True, verbose_name='Document / Receipt Date')
    remark = models.CharField(max_length=255, blank=True, default='', verbose_name='Notes / Remark')
    document = models.FileField(
        upload_to=land_directory_path,
        blank=True,
        default='',
        validators=[validate_document_file],
        verbose_name='Land Document (PDF / Image)',
    )

    def get_owner_share_summary(self):
        """Return plot count and total area grouped by possession holder."""
        grouped = {}
        for plot in self.plots.all():
            holder = (plot.possession_holder or 'Unspecified').strip() or 'Unspecified'
            entry = grouped.setdefault(
                holder,
                {'holder': holder, 'plot_count': 0, 'total_decimals': 0.0, 'person_id': plot.possession_person_id},
            )
            entry['plot_count'] += 1
            entry['total_decimals'] += float(plot.area_decimals or 0)
            if not entry['person_id'] and plot.possession_person_id:
                entry['person_id'] = plot.possession_person_id
        summary = []
        for item in grouped.values():
            decimals = round(item['total_decimals'], 2)
            summary.append(
                {
                    'holder': item['holder'],
                    'plot_count': item['plot_count'],
                    'total_decimals': decimals,
                    'total_acres': f'{decimals / 100:.2f}',
                    'person_id': item['person_id'],
                }
            )
        summary.sort(key=lambda x: (-x['total_decimals'], x['holder']))
        return summary

    def __str__(self):
        ref = self.khata_no or self.plot_no or self.receipt_or_ref or self.pk
        return f'{self.get_doc_type_display()} ({ref})'


class LandPlot(models.Model):
    land_record = models.ForeignKey(LandRecord, on_delete=models.CASCADE, related_name='plots')
    plot_no = models.CharField(max_length=50, verbose_name='Plot / Khasra No')
    land_name = models.CharField(max_length=150, blank=True, default='', verbose_name='Land Name')
    land_class = models.CharField(max_length=150, blank=True, default='', verbose_name='Land Type / Class')
    area_text = models.CharField(max_length=50, blank=True, default='', verbose_name='Area (Acre-Decimal)')
    area_decimals = models.DecimalField(max_digits=8, decimal_places=2, default=0, verbose_name='Area (Decimals)')
    possession_holder = models.CharField(max_length=150, blank=True, default='', verbose_name='Possession / Share Holder')
    possession_person = models.ForeignKey(
        Person,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='possessed_land_plots',
        verbose_name='Linked Family Member',
    )
    boundaries = models.CharField(max_length=255, blank=True, default='', verbose_name='Boundaries (North / South)')
    notes = models.CharField(max_length=255, blank=True, default='', verbose_name='Remarks / Trees')
    page_no = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name='Khatian Page')

    class Meta:
        ordering = ['page_no', 'id']

    def __str__(self):
        return f'Plot {self.plot_no} ({self.possession_holder or "Joint"})'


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
        ('B.Ed', 'B.Ed'),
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
    admit = models.FileField(
        upload_to='admit/',
        null=True,
        blank=True,
        validators=[validate_document_file],
        verbose_name='Admit Card',
    )
    marksheet = models.FileField(
        upload_to='marksheet/',
        null=True,
        blank=True,
        validators=[validate_document_file],
        verbose_name='Marksheet',
    )
    passing = models.FileField(
        upload_to='pass/',
        null=True,
        blank=True,
        validators=[validate_document_file],
        verbose_name='Passing Certificate',
    )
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
        (
            'B.Ed (4 Semesters)',
            (
                ('bed_sem1', 'B.Ed - Semester 1'),
                ('bed_sem2', 'B.Ed - Semester 2'),
                ('bed_sem3', 'B.Ed - Semester 3'),
                ('bed_sem4', 'B.Ed - Semester 4'),
                ('bed_final', 'B.Ed - Final / Consolidated'),
            ),
        ),
        ('final', 'Final Degree / Consolidated'),
    ]

    person = models.ForeignKey(Person, on_delete=models.SET_NULL, null=True)
    year_of_pass = models.DateField(verbose_name='Year of Passing')
    exam_passed = models.CharField(max_length=200, null=True, choices=DEGREE, verbose_name='Semester / Part')
    admit = models.FileField(
        upload_to='admit_sp/',
        null=True,
        blank=True,
        validators=[validate_document_file],
        verbose_name='Admit Card',
    )
    marksheet = models.FileField(
        upload_to='marksheet_sp/',
        null=True,
        blank=True,
        validators=[validate_document_file],
        verbose_name='Marksheet',
    )
    specialisation = models.CharField(max_length=200, null=True, verbose_name='Course / Specialisation')
    roll_no = models.CharField(max_length=100, blank=True, default='', verbose_name='Roll Number')
    reg_no = models.CharField(max_length=100, blank=True, default='', verbose_name='Registration Number')
    sgpa = models.CharField(max_length=32, blank=True, default='', verbose_name='SGPA / Aggregate')
    cgpa_perc = models.CharField(max_length=200, null=True, choices=CGPA_PERC, verbose_name='Score Type')
    scored = models.CharField(max_length=200, null=True, verbose_name='Marks / Score')

    def __str__(self):
        return '%s %s %s' % (self.year_of_pass, self.scored, self.exam_passed)


class ActivityLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    person = models.ForeignKey(Person, on_delete=models.CASCADE, null=True, blank=True)
    action = models.CharField(max_length=50)
    detail = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.created_at:%Y-%m-%d %H:%M} {self.action}: {self.detail}'


class ProfileHandover(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('declined', 'Declined'),
        ('cancelled', 'Cancelled'),
    ]

    source_person = models.ForeignKey(
        Person,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='handovers_out',
    )
    source_person_name = models.CharField(max_length=200, blank=True, default='')
    source_relation = models.CharField(max_length=32, blank=True, default='')
    from_user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='sent_handovers',
    )
    target_user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='received_handovers',
    )
    target_username = models.CharField(max_length=150, blank=True, default='')
    claim_code = models.CharField(max_length=24, unique=True)
    keep_connected = models.BooleanField(default=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='pending')
    accepted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='accepted_handovers',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Handover {self.claim_code} ({self.source_person_name or "Member"} -> {self.target_username or "Any"})'


class FamilyConnection(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('declined', 'Declined'),
    ]

    from_user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='family_connections_sent',
    )
    to_user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='family_connections_received',
    )
    from_relation = models.CharField(
        max_length=32,
        blank=True,
        default='',
        choices=Person.RELATION_CHOICES,
        verbose_name='How sender sees recipient',
    )
    to_relation = models.CharField(
        max_length=32,
        blank=True,
        default='',
        choices=Person.RELATION_CHOICES,
        verbose_name='How recipient sees sender',
    )
    share_docs_from = models.BooleanField(default=False)
    share_docs_to = models.BooleanField(default=False)
    share_tree_from = models.BooleanField(default=True)
    share_tree_to = models.BooleanField(default=True)
    allow_edit_from = models.BooleanField(default=False)
    allow_edit_to = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at', '-created_at']

    def __str__(self):
        return f'{self.from_user} <-> {self.to_user} ({self.status})'


class FamilyMemberLink(models.Model):
    """Allows a user to import/link a connected family member into their own family list with a custom relation."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='imported_member_links',
    )
    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name='mutual_links',
    )
    relation = models.CharField(
        max_length=32,
        blank=True,
        default='',
        choices=Person.RELATION_CHOICES,
        verbose_name='Relationship to You',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'person')]
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.username} -> {self.person} ({self.relation or "linked"})'
