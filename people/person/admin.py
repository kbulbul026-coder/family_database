from django.contrib import admin

from .models import ActivityLog, Education, FamilyConnection, FamilyMemberLink, Identy, Jharsewa, Parent, Person, ProfileHandover, Special

admin.site.register([Person, Education, Jharsewa, Identy, Parent, Special, ActivityLog, ProfileHandover, FamilyConnection, FamilyMemberLink])
