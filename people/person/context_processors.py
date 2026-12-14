from django.conf import settings


def app_links(request):
    """Expose public Android APK download URL and release metadata to templates."""
    return {
        'flutter_apk_url': getattr(settings, 'FLUTTER_APK_URL', ''),
        'flutter_app_version': getattr(settings, 'FLUTTER_APP_VERSION', ''),
        'flutter_app_updated_date': getattr(settings, 'FLUTTER_APP_UPDATED_DATE', ''),
        'flutter_app_features': getattr(settings, 'FLUTTER_APP_FEATURES', []),
    }
