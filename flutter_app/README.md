# Family Digilocker — Flutter Mobile App

Native Flutter client connected to the `family_database` Django REST API (`/api/...`) using JWT authentication (`SimpleJWT`).

## Features
- **Offline Cache**: Caches member profiles, IDs, certificates, education records, and downloaded PDFs/images locally so you can view them without internet.
- **Biometric Lock**: Optional Fingerprint / Face ID app lock (`local_auth`) + encrypted token storage (`flutter_secure_storage`) + tap-to-reveal masked Aadhaar.
- **Expiry Notifications**: Local notifications (`flutter_local_notifications`) scheduled for IDs and Jharsewa certificates expiring soon.
- **Family Management**: Add/edit/delete managed family members, view Family Tree, upload documents via camera/file picker, export ZIP bundles, and inspect activity logs.

## Local Build & Run
```bash
cd flutter_app
flutter create --platforms=android --org com.kbulbul --project-name family_digilocker .
flutter pub get
flutter analyze
flutter test
flutter run
```

## Cloud APK Build (GitHub Actions)
Push to `master`/`main` (touching `flutter_app/**`) or trigger **Actions → Build Flutter Android APK** in GitHub to download `family-digilocker-apk`.
