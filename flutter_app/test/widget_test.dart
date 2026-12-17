import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:family_digilocker/main.dart';
import 'package:family_digilocker/models/family_models.dart';
import 'package:family_digilocker/services/api_client.dart';
import 'package:family_digilocker/services/biometric_service.dart';
import 'package:family_digilocker/services/family_service.dart';
import 'package:family_digilocker/services/notification_service.dart';
import 'package:family_digilocker/services/offline_cache_service.dart';
import 'package:family_digilocker/widgets/document_viewer.dart';
import 'package:family_digilocker/widgets/manual_crop_screen.dart';
import 'package:family_digilocker/widgets/record_forms.dart';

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
    expect(find.text('Watch Guide Video (Hindi)'), findsOneWidget);
    expect(find.textContaining('Updated:'), findsOneWidget);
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
        'land_records': [
          {
            'id': 1,
            'person': 1,
            'doc_type': 'register2',
            'doc_type_display': 'Register-II (Jamabandi)',
            'district': 'Deoghar',
            'anchal': 'Deoghar',
            'mauza': 'Karnibagh',
            'khata_no': '37',
            'plot_no': '3.6',
            'area': '2000 sq ft',
            'receipt_or_ref': '618365',
            'remark': '',
          }
        ],
      },
      fromCache: true,
    );

    expect(dash.fromCache, isTrue);
    expect(dash.person.name, 'Alice');
    expect(dash.identies.first.maskedCertNo, 'XXXX XXXX 9012');
    expect(dash.landRecords.first.khataNo, '37');
  });

  test('OfflineCacheService detects true file extension and format from bytes and headers', () {
    final jpgBytes = Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xE0]);
    final pngBytes = Uint8List.fromList([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A]);
    final webpBytes = Uint8List.fromList([
      0x52, 0x49, 0x46, 0x46, 0x00, 0x00, 0x00, 0x00, 0x57, 0x45, 0x42, 0x50,
    ]);
    final pdfBytes = Uint8List.fromList([0x25, 0x50, 0x44, 0x46, 0x2D]);
    final pdfWithBomAndSpace = Uint8List.fromList([0xEF, 0xBB, 0xBF, 0x20, 0x25, 0x50, 0x44, 0x46, 0x2D]);

    expect(
      OfflineCacheService.detectExtension(jpgBytes, filename: 'id_1.pdf'),
      '.jpg',
    );
    expect(
      OfflineCacheService.detectFormat(jpgBytes, filename: 'id_1.pdf').isImage,
      isTrue,
    );
    expect(
      OfflineCacheService.detectExtension(pngBytes, filename: 'id_2'),
      '.png',
    );
    expect(
      OfflineCacheService.detectFormat(webpBytes, filename: 'id_4.pdf').mimeType,
      'image/webp',
    );
    expect(
      OfflineCacheService.detectExtension(pdfBytes, filename: 'id_3'),
      '.pdf',
    );
    final shiftedPdf = OfflineCacheService.detectFormat(
      pdfWithBomAndSpace,
      filename: 'scan.jpg',
    );
    expect(shiftedPdf.isPdf, isTrue);
    expect(shiftedPdf.extension, '.pdf');
  });

  testWidgets('DocumentViewerScreen displays detected format label for image documents', (WidgetTester tester) async {
    final tempFile = File('${Directory.systemTemp.path}/viewer_test_photo.pdf');
    const format = DetectedFileFormat(
      kind: DocumentKind.image,
      extension: '.jpg',
      mimeType: 'image/jpeg',
      label: 'JPEG Photo',
    );

    await tester.pumpWidget(
      MaterialApp(
        home: DocumentViewerScreen(
          file: tempFile,
          displayName: 'aadhaar_front.jpg',
          format: format,
        ),
      ),
    );
    await tester.pump();

    expect(find.text('aadhaar_front.jpg'), findsOneWidget);
    expect(find.text('JPEG Photo'), findsOneWidget);
    expect(find.byTooltip('Open in External App'), findsOneWidget);
    expect(find.byTooltip('Share'), findsOneWidget);
  });

  test('CropMath computes display rect, aspect ratio, hit test, and drag bounds', () {
    final imgRect = CropMath.imageDisplayRect(const Size(400, 400), 1000, 500);
    expect(imgRect, const Rect.fromLTWH(0, 100, 400, 200));

    final squareCrop = CropMath.applyAspectRatio(
      const Rect.fromLTRB(0.1, 0.1, 0.9, 0.9),
      1.0,
      1000,
      500,
    );
    final pixelSquare = CropMath.toPixelRect(squareCrop, 1000, 500);
    expect((pixelSquare.width - pixelSquare.height).abs() <= 2, isTrue);

    final screenCrop = CropMath.toScreenRect(const Rect.fromLTRB(0.25, 0.25, 0.75, 0.75), imgRect);
    expect(
      CropMath.hitTestHandle(screenCrop.topLeft, screenCrop),
      CropHandle.topLeft,
    );
    expect(
      CropMath.hitTestHandle(screenCrop.center, screenCrop),
      CropHandle.move,
    );
    expect(
      CropMath.hitTestHandle(const Offset(10, 10), screenCrop),
      isNull,
    );

    final moved = CropMath.dragCropRect(
      current: const Rect.fromLTRB(0.2, 0.2, 0.6, 0.6),
      handle: CropHandle.move,
      normalizedDelta: const Offset(0.8, 0.8),
      pixelAspectRatio: null,
      imageWidth: 1000,
      imageHeight: 500,
    );
    expect(moved.right, closeTo(1.0, 1e-6));
    expect(moved.bottom, closeTo(1.0, 1e-6));
    expect(moved.width, closeTo(0.4, 1e-6));
  });

  testWidgets('ManualImageCropScreen renders controls and supports Use Original', (WidgetTester tester) async {
    final tempFile = File('${Directory.systemTemp.path}/crop_test_dummy.png');
    File? result;

    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: Center(
              child: FilledButton(
                onPressed: () async {
                  result = await showManualImageCropper(context, imageFile: tempFile);
                },
                child: const Text('Open Cropper'),
              ),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Open Cropper'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.text('Crop & Rotate'), findsOneWidget);
    expect(find.text('Use Original'), findsOneWidget);
    expect(find.text('Apply'), findsOneWidget);
    expect(find.text('Free'), findsOneWidget);
    expect(find.text('1:1'), findsOneWidget);
    expect(find.text('Rotate Left'), findsOneWidget);
    expect(find.text('Rotate Right'), findsOneWidget);

    await tester.tap(find.text('Use Original'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));

    expect(result?.path, tempFile.path);
  });

  testWidgets('showMoveDocumentSheet renders member and category selectors', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    final service = FamilyService(
      ApiClient(secureStorage: _MemorySecureStorage()),
      OfflineCacheService(),
    );
    final choices = AppChoices.fromJson(const {
      'id_types': [
        {'value': 'uida', 'label': 'Aadhaar (UIDAI)', 'group': ''},
        {'value': 'pan', 'label': 'PAN Card', 'group': ''},
      ],
      'jharsewa_types': [
        {'value': 'cast', 'label': 'Caste Certificate', 'group': ''},
      ],
      'land_doc_types': [
        {'value': 'register2', 'label': 'Register-II (Jamabandi)', 'group': ''},
      ],
      'exams': [
        {'value': '10', 'label': '10th', 'group': ''},
      ],
      'boards': [
        {'value': 'cbse', 'label': 'CBSE', 'group': ''},
      ],
      'score_types': [
        {'value': 'percentage', 'label': 'Percentage', 'group': ''},
      ],
      'degree_choices': [
        {'value': 'sem1', 'label': 'Semester 1', 'group': ''},
      ],
      'vaccine_choices': [],
      'parents': [],
    });
    final people = [
      PersonModel.fromJson(const {'id': 1, 'name': 'Alice'}),
      PersonModel.fromJson(const {'id': 2, 'name': 'Child One'}),
    ];

    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: Center(
              child: FilledButton(
                onPressed: () {
                  showMoveDocumentSheet(
                    context,
                    service: service,
                    choices: choices,
                    people: people,
                    currentPersonId: 1,
                    sourceKind: 'identy',
                    sourceId: 10,
                    sourceSlots: const [
                      MoveSourceSlot(field: 'idcard', label: 'Aadhaar', filename: 'aadhaar.jpg'),
                    ],
                    initialCertNo: '123456789012',
                  );
                },
                child: const Text('Open Move'),
              ),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Open Move'));
    await tester.pumpAndSettle();

    expect(find.text('Move / Change Category'), findsOneWidget);
    expect(find.text('Destination Family Member'), findsOneWidget);
    expect(find.text('Destination Category'), findsOneWidget);
    expect(find.text('Move File'), findsOneWidget);
    expect(find.text('Remove original entry after moving'), findsOneWidget);
  });

  test('FamilyTreeData parses spouse, parent conversion refs, and related children', () {
    final tree = FamilyTreeData.fromJson(const {
      'person': {
        'id': 1,
        'name': 'Rahul',
        'relation': 'self',
        'relation_display': 'Self (Primary)',
        'spouse': 2,
        'spouse_display': 'Sunita',
        'is_parent': true,
      },
      'spouse': {
        'id': 2,
        'name': 'Sunita',
        'relation': 'wife',
        'relation_display': 'Wife',
      },
      'father_person': {
        'id': 3,
        'name': 'Mohan',
        'relation': 'father',
        'relation_display': 'Father',
      },
      'mother_person': null,
      'mother_parent': {'id': 9, 'name': 'Kamla'},
      'is_parent': true,
      'unlinked_parents': [
        {'id': 9, 'name': 'Kamla'},
      ],
      'siblings': [],
      'children': [
        {'id': 5, 'name': 'Aarav', 'relation': 'son', 'relation_display': 'Son'},
      ],
      'accessible_people': [],
    });

    expect(tree.person.spouseDisplay, 'Sunita');
    expect(tree.person.isParent, isTrue);
    expect(tree.spouse?.relationDisplay, 'Wife');
    expect(tree.fatherPerson?.name, 'Mohan');
    expect(tree.motherParent?.name, 'Kamla');
    expect(tree.isParent, isTrue);
    expect(tree.unlinkedParents.length, 1);
    expect(tree.children.first.name, 'Aarav');
  });

  test('PersonModel, HandoversSummary, and ConnectionsSummary parse gender and network fields', () {
    final p = PersonModel.fromJson(const {
      'id': 7,
      'name': 'Priya',
      'gender': 'female',
      'gender_display': 'Female',
      'relation': 'wife',
      'relation_display': 'Wife',
      'can_edit': false,
      'can_view_docs': true,
      'is_connected': true,
      'connected_username': 'priya_login',
    });
    expect(p.gender, 'female');
    expect(p.genderDisplay, 'Female');
    expect(p.canEdit, isFalse);
    expect(p.canViewDocs, isTrue);
    expect(p.isConnected, isTrue);
    expect(p.connectedUsername, 'priya_login');

    final handovers = HandoversSummary.fromJson(const {
      'incoming': [
        {
          'id': 1,
          'source_person_name': 'Priya',
          'from_username': 'rahul',
          'from_person_name': 'Rahul',
          'claim_code': 'FDL-AB12-CD34',
          'suggested_relation': 'husband',
          'status': 'pending',
          'status_display': 'Pending',
        }
      ],
      'outgoing': [],
    });
    expect(handovers.incoming.first.claimCode, 'FDL-AB12-CD34');
    expect(handovers.incoming.first.suggestedRelation, 'husband');

    final conns = ConnectionsSummary.fromJson(const {
      'accepted': [
        {
          'id': 3,
          'other_username': 'rahul',
          'other_person_id': 1,
          'other_person_name': 'Rahul',
          'other_gender': 'male',
          'my_relation': 'husband',
          'my_relation_display': 'Husband',
          'i_share_docs': true,
          'they_share_docs': false,
          'i_share_tree': true,
          'they_share_tree': true,
          'i_allow_edit': false,
          'they_allow_edit': true,
          'status': 'accepted',
        }
      ],
      'incoming_pending': [],
      'outgoing_pending': [],
    });
    expect(conns.accepted.first.otherGender, 'male');
    expect(conns.accepted.first.iShareDocs, isTrue);
    expect(conns.accepted.first.theyShareDocs, isFalse);
    expect(conns.accepted.first.iShareTree, isTrue);
    expect(conns.accepted.first.theyShareTree, isTrue);
    expect(conns.accepted.first.iAllowEdit, isFalse);
    expect(conns.accepted.first.theyAllowEdit, isTrue);

    final importedSummary = ImportedMembersSummary.fromJson(const {
      'imported': [
        {
          'id': 4,
          'person': 11,
          'person_name': 'Karan',
          'person_gender': 'male',
          'owner_username': 'meera',
          'relation': 'other',
          'relation_display': 'Other Relative',
        }
      ],
      'available_to_import': [
        {
          'id': 12,
          'name': 'Riya',
          'gender': 'female',
          'owner_username': 'meera',
          'their_relation_display': 'Daughter',
        }
      ],
    });
    expect(importedSummary.imported.first.personName, 'Karan');
    expect(importedSummary.availableToImport.first.ownerUsername, 'meera');

    final treeData = FamilyTreeData.fromJson(const {
      'person': {'id': 1, 'name': 'Hira Lal', 'gender': 'male'},
      'spouse': {'id': 2, 'name': 'Sumitra', 'gender': 'female'},
      'siblings': [],
      'children': [
        {'id': 3, 'name': 'Paresh', 'gender': 'male'},
      ],
      'child_families': [
        {
          'person': {'id': 3, 'name': 'Paresh', 'gender': 'male'},
          'spouse': {'id': 4, 'name': 'Bulbul', 'gender': 'female'},
          'children': [
            {'id': 5, 'name': 'Vamika', 'gender': 'female'},
          ],
        }
      ],
      'accessible_people': [
        {'id': 1, 'name': 'Hira Lal', 'gender': 'male'},
        {'id': 3, 'name': 'Paresh', 'gender': 'male'},
      ],
    });
    expect(treeData.childFamilies.length, 1);
    expect(treeData.childFamilies.first.spouse?.name, 'Bulbul');
    expect(treeData.childFamilies.first.children.first.name, 'Vamika');

    final chartData = FamilyChartData.fromJson(const {
      'main_id': '3',
      'spouse_id': '4',
      'nodes': [
        {
          'id': '3',
          'name': 'Paresh',
          'gender': 'male',
          'fid': '1',
          'mid': '2',
          'pids': ['4'],
          'photo_url': '/api/documents/person/3/image/',
          'birth_year': '1992',
          'side': 'self',
        },
        {
          'id': 'parent_9',
          'name': 'Ramesh',
          'gender': 'male',
          'is_virtual_parent': true,
          'parent_record_id': 9,
          'side': 'husband_side',
        }
      ],
    });
    expect(chartData.mainId, '3');
    expect(chartData.nodes.first.fid, '1');
    expect(chartData.nodes.first.pids, ['4']);
    expect(chartData.nodes.first.numericPersonId, 3);
    expect(chartData.nodes.last.isVirtualParent, isTrue);
    expect(chartData.nodes.last.numericPersonId, isNull);
  });
}
