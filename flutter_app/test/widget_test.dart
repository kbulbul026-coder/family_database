import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:family_digilocker/main.dart';
import 'package:family_digilocker/models/family_models.dart';

void main() {
  testWidgets('renders login screen when unauthenticated', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(const FamilyDigilockerApp());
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
}
