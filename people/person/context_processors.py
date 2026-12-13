from django.conf import settings


def app_links(request):
    """Expose public Android APK download URL to templates."""
    return {
        'flutter_apk_url': getattr(settings, 'FLUTTER_APK_URL', ''),
    }
