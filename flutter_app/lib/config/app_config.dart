class AppConfig {
  static const String defaultBaseUrl = 'https://family-digilocker.onrender.com';
  static const String appVersion = '1.0.5';
  static const String appUpdatedAt = String.fromEnvironment(
    'APP_UPDATED_AT',
    defaultValue: '15 Dec 2026, 03:03 PM IST',
  );
  static const String tutorialVideoUrl = 'https://youtu.be/ws_rcdSIyjA';

  static String normalizeBaseUrl(String raw) {
    var url = raw.trim();
    if (url.isEmpty) {
      return defaultBaseUrl;
    }
    while (url.endsWith('/')) {
      url = url.substring(0, url.length - 1);
    }
    return url;
  }
}
