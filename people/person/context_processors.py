from urllib.parse import parse_qs, urlparse

from django.conf import settings


def _youtube_embed_url(raw_url):
    url = (raw_url or '').strip()
    if not url:
        return ''
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    video_id = ''
    if 'youtu.be' in host:
        video_id = parsed.path.lstrip('/').split('/')[0]
    elif 'youtube.com' in host:
        if parsed.path.startswith('/embed/'):
            video_id = parsed.path.split('/embed/', 1)[1].split('/')[0]
        else:
            video_id = parse_qs(parsed.query).get('v', [''])[0]
    if video_id:
        return f'https://www.youtube.com/embed/{video_id}'
    return ''


def _resolve_apk_zip_url(apk_url, configured_zip_url):
    zip_url = (configured_zip_url or '').strip()
    if zip_url:
        return zip_url
    clean_apk = (apk_url or '').strip()
    if clean_apk.lower().endswith('.apk'):
        return f'{clean_apk[:-4]}.zip'
    return ''


def app_links(request):
    """Expose public Android APK / ZIP download URLs, video guide URL, and release metadata to templates."""
    video_url = getattr(settings, 'TUTORIAL_VIDEO_URL', '')
    apk_url = getattr(settings, 'FLUTTER_APK_URL', '')
    apk_zip_url = _resolve_apk_zip_url(apk_url, getattr(settings, 'FLUTTER_APK_ZIP_URL', ''))
    updated_date = getattr(settings, 'FLUTTER_APP_UPDATED_DATE', '').strip()
    updated_time = getattr(settings, 'FLUTTER_APP_UPDATED_TIME', '').strip()
    if updated_date and updated_time:
        updated_at = f'{updated_date}, {updated_time}'
    else:
        updated_at = updated_date or updated_time
    return {
        'flutter_apk_url': apk_url,
        'flutter_apk_zip_url': apk_zip_url,
        'flutter_app_version': getattr(settings, 'FLUTTER_APP_VERSION', ''),
        'flutter_app_updated_date': updated_date,
        'flutter_app_updated_time': updated_time,
        'flutter_app_updated_at': updated_at,
        'flutter_app_features': getattr(settings, 'FLUTTER_APP_FEATURES', []),
        'tutorial_video_url': video_url,
        'tutorial_video_embed_url': _youtube_embed_url(video_url),
    }
