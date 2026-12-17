from django.contrib import admin

from .models import ActivityLog, Education, FamilyConnection, FamilyMemberLink, Identy, Jharsewa, LandPlot, LandRecord, Parent, Person, ProfileHandover, Special

admin.site.register([Person, Education, Jharsewa, Identy, LandRecord, LandPlot, Parent, Special, ActivityLog, ProfileHandover, FamilyConnection, FamilyMemberLink])
