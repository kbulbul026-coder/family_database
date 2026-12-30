from django.contrib import admin

from .models import (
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
)


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ('name', 'relation', 'gender', 'blood_group', 'is_deceased', 'living_place', 'django_username', 'managed_by')
    list_filter = ('relation', 'gender', 'blood_group', 'is_deceased', 'vaccine')
    search_fields = ('name', 'phone', 'birth_place', 'living_place', 'django_username__username', 'managed_by__username')
    list_select_related = ('django_username', 'managed_by', 'father', 'mother', 'spouse')


@admin.register(Parent)
class ParentAdmin(admin.ModelAdmin):
    list_display = ('name', 'person')
    search_fields = ('name', 'person__name')
    list_select_related = ('person',)


@admin.register(Identy)
class IdentyAdmin(admin.ModelAdmin):
    list_display = ('person', 'id_type', 'masked_cert_no_display', 'expiry_date', 'remark')
    list_filter = ('id_type',)
    search_fields = ('person__name', 'cert_no', 'remark')
    list_select_related = ('person',)

    @admin.display(description='ID Number (Masked)')
    def masked_cert_no_display(self, obj):
        return obj.masked_cert_no


@admin.register(Jharsewa)
class JharsewaAdmin(admin.ModelAdmin):
    list_display = ('person', 'type', 'cert_no', 'token_no', 'date_of_issue', 'expiry_date')
    list_filter = ('type',)
    search_fields = ('person__name', 'cert_no', 'token_no')
    list_select_related = ('person',)


@admin.register(Education)
class EducationAdmin(admin.ModelAdmin):
    list_display = ('person', 'exam_passed', 'board', 'year_of_pass', 'roll_no', 'scored', 'cgpa_perc')
    list_filter = ('exam_passed', 'board', 'cgpa_perc')
    search_fields = ('person__name', 'roll_no')
    list_select_related = ('person',)


@admin.register(Special)
class SpecialAdmin(admin.ModelAdmin):
    list_display = ('person', 'exam_passed', 'specialisation', 'roll_no', 'reg_no', 'year_of_pass', 'scored', 'sgpa', 'cgpa_perc')
    list_filter = ('exam_passed', 'cgpa_perc')
    search_fields = ('person__name', 'specialisation', 'roll_no', 'reg_no')
    list_select_related = ('person',)


@admin.register(LandRecord)
class LandRecordAdmin(admin.ModelAdmin):
    list_display = ('doc_type', 'mauza', 'anchal', 'district', 'khata_no', 'plot_no', 'area', 'person', 'record_date')
    list_filter = ('doc_type', 'district', 'anchal')
    search_fields = ('person__name', 'recorded_owners', 'mauza', 'khata_no', 'plot_no', 'receipt_or_ref', 'remark')
    list_select_related = ('person', 'related_map')


@admin.register(LandPlot)
class LandPlotAdmin(admin.ModelAdmin):
    list_display = ('plot_no', 'land_record', 'land_name', 'land_class', 'area_text', 'area_decimals', 'possession_holder', 'possession_person', 'page_no')
    list_filter = ('land_class',)
    search_fields = ('plot_no', 'land_name', 'possession_holder', 'possession_person__name', 'notes')
    list_select_related = ('land_record', 'possession_person')


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'action', 'user', 'person', 'detail')
    list_filter = ('action',)
    search_fields = ('user__username', 'person__name', 'detail')
    readonly_fields = ('created_at',)
    list_select_related = ('user', 'person')


@admin.register(ProfileHandover)
class ProfileHandoverAdmin(admin.ModelAdmin):
    list_display = ('source_person_name', 'from_user', 'target_username', 'status', 'keep_connected', 'created_at', 'accepted_at')
    list_filter = ('status', 'keep_connected')
    search_fields = ('source_person_name', 'claim_code', 'from_user__username', 'target_username')
    readonly_fields = ('created_at', 'accepted_at')
    list_select_related = ('from_user', 'target_user', 'source_person')


@admin.register(FamilyConnection)
class FamilyConnectionAdmin(admin.ModelAdmin):
    list_display = ('from_user', 'to_user', 'from_relation', 'to_relation', 'status', 'share_docs_from', 'share_docs_to', 'updated_at')
    list_filter = ('status', 'share_tree_from', 'share_tree_to', 'share_docs_from', 'share_docs_to')
    search_fields = ('from_user__username', 'to_user__username')
    readonly_fields = ('created_at', 'updated_at')
    list_select_related = ('from_user', 'to_user')


@admin.register(FamilyMemberLink)
class FamilyMemberLinkAdmin(admin.ModelAdmin):
    list_display = ('user', 'person', 'relation', 'created_at')
    list_filter = ('relation',)
    search_fields = ('user__username', 'person__name')
    readonly_fields = ('created_at',)
    list_select_related = ('user', 'person')

