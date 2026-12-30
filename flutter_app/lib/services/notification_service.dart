import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:timezone/data/latest.dart' as tz_data;
import 'package:timezone/timezone.dart' as tz;

import '../models/family_models.dart';

class NotificationService {
  final FlutterLocalNotificationsPlugin _plugin = FlutterLocalNotificationsPlugin();
  bool _initialized = false;

  static const _channelId = 'family_digilocker_expiry';
  static const _channelName = 'Document Expiry Reminders';

  Future<void> init() async {
    if (_initialized) return;
    try {
      tz_data.initializeTimeZones();
      try {
        tz.setLocalLocation(tz.getLocation('Asia/Kolkata'));
      } catch (_) {}
      const androidSettings = AndroidInitializationSettings('@mipmap/ic_launcher');
      const initSettings = InitializationSettings(android: androidSettings);
      await _plugin.initialize(initSettings);
      await _plugin
          .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
          ?.requestNotificationsPermission();
      _initialized = true;
    } catch (_) {
      // Ignore initialization errors in headless/test environments.
    }
  }

  NotificationDetails _details() => const NotificationDetails(
        android: AndroidNotificationDetails(
          _channelId,
          _channelName,
          channelDescription: 'Alerts for expiring IDs and state certificates',
          importance: Importance.high,
          priority: Priority.high,
        ),
      );

  Future<int> scheduleExpiryAlerts(List<ExpiringAlert> alerts) async {
    if (!_initialized) {
      await init();
    }
    if (!_initialized) return 0;

    try {
      await _plugin.cancelAll();
    } catch (_) {
      return 0;
    }

    final now = DateTime.now();
    var scheduledCount = 0;

    for (final alert in alerts) {
      final expiry = DateTime.tryParse(alert.expiryDate);
      if (expiry == null) continue;

      final offsets = [30, 7, 1, 0];
      for (final daysBefore in offsets) {
        final targetDate = expiry.subtract(Duration(days: daysBefore));
        final fireAt = DateTime(targetDate.year, targetDate.month, targetDate.day, 9, 0);
        if (fireAt.isAfter(now)) {
          final id = ('${alert.kind}_${alert.id}_$daysBefore').hashCode & 0x7fffffff;
          final title = daysBefore == 0
              ? '${alert.personName}: Document Expires Today'
              : '${alert.personName}: Document Expiring in $daysBefore days';
          try {
            await _plugin.zonedSchedule(
              id,
              title,
              '${alert.label} (Expiry: ${alert.expiryDate})',
              tz.TZDateTime.from(fireAt, tz.local),
              _details(),
              androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
              uiLocalNotificationDateInterpretation: UILocalNotificationDateInterpretation.absoluteTime,
            );
            scheduledCount++;
          } catch (_) {}
        }
      }
    }

    final urgent = alerts.where((a) => a.expired || a.expiringSoon).toList();
    if (urgent.isNotEmpty) {
      try {
        await _plugin.show(
          999001,
          'Family Digilocker Expiry Alert',
          '${urgent.length} document(s) expired or expiring soon (e.g. ${urgent.first.label}).',
          _details(),
        );
      } catch (_) {}
    }

    return scheduledCount;
  }
}
