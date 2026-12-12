from django.urls import path

from . import views

urlpatterns = [
    path('persons', views.PersonListView.as_view(), name='persons'),
    path('person/<int:pk>', views.PersonDetailView.as_view(), name='person-detail'),
    path('person/<int:pk>/print/', views.person_print, name='person-print'),
    path('person/<int:pk>/export-zip/', views.person_export_zip, name='person-export-zip'),
    path('register/', views.register, name='register'),
    path('profile/', views.profile, name='profile'),
    path('family/add/', views.family_member_add, name='family-member-add'),
    path('family/<int:pk>/edit/', views.family_member_edit, name='family-member-edit'),
    path('family/<int:pk>/delete/', views.family_member_delete, name='family-member-delete'),
    path('family-tree/', views.family_tree, name='family-tree'),
    path('family-tree/<int:pk>/', views.family_tree, name='family-tree-person'),
    path('activity/', views.activity_log, name='activity-log'),
    path('identy/', views.identy, name='identy'),
    path('jharsewa/', views.jharsewa, name='jharsewa'),
    path('education/', views.edu, name='education'),
    path('special/', views.special, name='special'),
    path('', views.index, name='index'),
    path('idupdate/<int:pk>/update', views.idupdate, name='idupdate'),
    path('eduupdate/<int:pk>/update', views.eduupdate, name='eduupdate'),
    path('jharupdate/<int:pk>/update', views.jharupdate, name='jharupdate'),
    path('specialupdate/<int:pk>/update', views.specialupdate, name='specialupdate'),
    path('iddel/<int:pk>/delete', views.id_del, name='id_del'),
    path('jhardel/<int:pk>/delete', views.jhar_del, name='jhar_del'),
    path('edudel/<int:pk>/delete', views.edu_del, name='edu_del'),
    path('specialdel/<int:pk>/delete', views.special_del, name='special_del'),
    path('home/', views.home, name='home'),
    path('idview/<int:pk>/pdf/', views.pdf, name='pdf'),
    path('document/<str:kind>/<int:pk>/<str:field>/', views.protected_document, name='protected-document'),
]
