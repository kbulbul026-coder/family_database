import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:family_digilocker/main.dart';
import 'package:family_digilocker/models/family_models.dart';
import 'package:family_digilocker/services/api_client.dart';
import 'package:family_digilocker/services/biometric_service.dart';
import 'package:family_digilocker/services/notification_service.dart';
import 'package:family_digilocker/services/offline_cache_service.dart';

class _MemorySecureStorage extends FlutterSecureStorage {
  final Map<String, String> _store = {};

  @override
  Future<String?> read({
    required String key,
    AppleOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
  }) async =>
      _store[key];

  @override
  Future<void> write({
    required String key,
    required String? value,
    AppleOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {
    if (value == null) {
      _store.remove(key);
    } else {
      _store[key] = value;
    }
  }

  @override
  Future<void> delete({
    required String key,
    AppleOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    AppleOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {
    _store.remove(key);
  }
}

class _StubBiometricService extends BiometricService {
  @override
  Future<bool> isSupported() async => false;

  @override
  Future<bool> isLockEnabled() async => false;
}

class _StubNotificationService extends NotificationService {
  @override
  Future<void> init() async {}

  @override
  Future<int> scheduleExpiryAlerts(List<ExpiringAlert> alerts) async => 0;
}

void main() {
  testWidgets('renders login screen when unauthenticated', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    final apiClient = ApiClient(secureStorage: _MemorySecureStorage());

    await tester.pumpWidget(
      FamilyDigilockerApp(
        apiClient: apiClient,
        biometricService: _StubBiometricService(),
        notificationService: _StubNotificationService(),
      ),
    );
    await tester.pump();
    await tester.pumpAndSettle();

    expect(find.text('Family Digilocker'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Login'), findsOneWidget);
  });

  test('MemberDashboard parses JSON and supports offline cache flag', () {
    final dash = MemberDashboard.fromJson(
      {
        'person': {
          'id': 1,
          'name': 'Alice',
          'father_display': 'Mohan',
          'mother_display': 'Sita',
          'phone': '9876543210',
          'vaccine': 'CS2nd',
          'vaccine_display': 'Covishield - 2nd Dose',
          'is_own_account': true,
        },
        'checklist': [
          {'label': 'Aadhaar (UIDAI)', 'done': true},
        ],
        'checklist_done': 1,
        'checklist_total': 5,
        'expiring_docs': [],
        'managed_members': [],
        'identies': [
          {
            'id': 10,
            'person': 1,
            'id_type': 'uida',
            'id_type_display': 'Aadhaar (UIDAI)',
            'cert_no': '123456789012',
            'masked_cert_no': 'XXXX XXXX 9012',
            'remark': '',
          }
        ],
        'jharsewa': [],
        'educations': [],
        'specials': [],
      },
      fromCache: true,
    );

    expect(dash.fromCache, isTrue);
    expect(dash.person.name, 'Alice');
    expect(dash.identies.first.maskedCertNo, 'XXXX XXXX 9012');
  });

  test('OfflineCacheService detects true file extension from bytes and headers', () {
    final jpgBytes = Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xE0]);
    final pngBytes = Uint8List.fromList([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A]);
    final pdfBytes = Uint8List.fromList([0x25, 0x50, 0x44, 0x46, 0x2D]);

    expect(
      OfflineCacheService.detectExtension(jpgBytes, filename: 'id_1.pdf'),
      '.jpg',
    );
    expect(
      OfflineCacheService.detectExtension(pngBytes, filename: 'id_2'),
      '.png',
    );
    expect(
      OfflineCacheService.detectExtension(pdfBytes, filename: 'id_3'),
      '.pdf',
    );
  });
}
