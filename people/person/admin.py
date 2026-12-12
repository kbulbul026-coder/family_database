from django.contrib import admin

from .models import ActivityLog, Education, Identy, Jharsewa, Parent, Person, Special

admin.site.register([Person, Education, Jharsewa, Identy, Parent, Special, ActivityLog])
