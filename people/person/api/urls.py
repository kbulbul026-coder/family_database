from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    ActivityLogAPIView,
    ChoicesAPIView,
    ConvertParentToPersonAPIView,
    ConvertPersonToParentAPIView,
    CreateMemberLoginAPIView,
    CustomTokenObtainPairView,
    EducationViewSet,
    ExpiringAlertsAPIView,
    FamilyConnectionDetailAPIView,
    FamilyConnectionListCreateAPIView,
    FamilyConnectionRespondAPIView,
    FamilyMemberLinkDeleteAPIView,
    FamilyMemberLinkListCreateAPIView,
    FamilyTreeAPIView,
    FamilyTreeChartAPIView,
    HandoverActionAPIView,
    HandoverClaimAPIView,
    HandoverListCreateAPIView,
    IdentyViewSet,
    JharsewaViewSet,
    LandRecordMapDataAPIView,
    LandRecordViewSet,
    MeAPIView,
    MoveDocumentAPIView,
    PersonDashboardAPIView,
    PersonExportZipAPIView,
    PersonViewSet,
    ProtectedDocumentAPIView,
    RegisterAPIView,
    SpecialViewSet,
)

router = DefaultRouter()
router.register('people', PersonViewSet, basename='api-people')
router.register('identies', IdentyViewSet, basename='api-identies')
router.register('jharsewa', JharsewaViewSet, basename='api-jharsewa')
router.register('educations', EducationViewSet, basename='api-educations')
router.register('specials', SpecialViewSet, basename='api-specials')
router.register('land-records', LandRecordViewSet, basename='api-land-records')

urlpatterns = [
    # Auth
    path('auth/register/', RegisterAPIView.as_view(), name='api_register'),
    path('auth/login/', CustomTokenObtainPairView.as_view(), name='api_login'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='api_token_refresh'),
    path('auth/me/', MeAPIView.as_view(), name='api_me'),

    # Metadata & Dashboard
    path('choices/', ChoicesAPIView.as_view(), name='api_choices'),
    path('dashboard/', PersonDashboardAPIView.as_view(), name='api_my_dashboard'),
    path('people/<int:pk>/dashboard/', PersonDashboardAPIView.as_view(), name='api_person_dashboard'),
    path('people/<int:pk>/family-tree/', FamilyTreeAPIView.as_view(), name='api_person_family_tree'),
    path('people/<int:pk>/family-tree/chart/', FamilyTreeChartAPIView.as_view(), name='api_person_family_tree_chart'),
    path('people/<int:pk>/convert-to-parent/', ConvertPersonToParentAPIView.as_view(), name='api_convert_person_to_parent'),
    path('people/<int:pk>/create-login/', CreateMemberLoginAPIView.as_view(), name='api_create_member_login'),
    path('parents/<int:pk>/convert/', ConvertParentToPersonAPIView.as_view(), name='api_convert_parent_to_person'),
    path('people/<int:pk>/export-zip/', PersonExportZipAPIView.as_view(), name='api_person_export_zip'),
    path('family-tree/', FamilyTreeAPIView.as_view(), name='api_family_tree'),
    path('family-tree/chart/', FamilyTreeChartAPIView.as_view(), name='api_family_tree_chart'),

    # Handovers, Connected Accounts & Mutual Member Imports
    path('handovers/', HandoverListCreateAPIView.as_view(), name='api_handovers'),
    path('handovers/claim/', HandoverClaimAPIView.as_view(), name='api_handover_claim'),
    path('handovers/<int:pk>/<str:action>/', HandoverActionAPIView.as_view(), name='api_handover_action'),
    path('connections/', FamilyConnectionListCreateAPIView.as_view(), name='api_connections'),
    path('connections/<int:pk>/respond/', FamilyConnectionRespondAPIView.as_view(), name='api_connection_respond'),
    path('connections/<int:pk>/', FamilyConnectionDetailAPIView.as_view(), name='api_connection_detail'),
    path('imported-members/', FamilyMemberLinkListCreateAPIView.as_view(), name='api_imported_members'),
    path('imported-members/<int:pk>/', FamilyMemberLinkDeleteAPIView.as_view(), name='api_imported_member_delete'),

    # Documents, Alerts & Activity
    path('documents/<str:kind>/<int:pk>/<str:field>/move/', MoveDocumentAPIView.as_view(), name='api_move_document'),
    path('documents/<str:kind>/<int:pk>/<str:field>/', ProtectedDocumentAPIView.as_view(), name='api_protected_document'),
    path('alerts/expiring/', ExpiringAlertsAPIView.as_view(), name='api_expiring_alerts'),
    path('activity/', ActivityLogAPIView.as_view(), name='api_activity_log'),

    # Router endpoints
    path('land-records/<int:pk>/map-data/', LandRecordMapDataAPIView.as_view(), name='api_land_map_data'),
    path('', include(router.urls)),
]
