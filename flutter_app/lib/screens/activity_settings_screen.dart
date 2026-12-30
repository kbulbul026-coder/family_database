import 'package:flutter/material.dart';

import '../config/app_config.dart';
import '../models/family_models.dart';
import '../services/biometric_service.dart';
import '../services/family_service.dart';
import '../services/notification_service.dart';
import '../widgets/video_guide_helper.dart';

class ActivitySettingsScreen extends StatefulWidget {
  final FamilyService service;
  final BiometricService biometricService;
  final NotificationService notificationService;
  final UserProfile user;
  final VoidCallback onLogout;

  const ActivitySettingsScreen({
    super.key,
    required this.service,
    required this.biometricService,
    required this.notificationService,
    required this.user,
    required this.onLogout,
  });

  @override
  State<ActivitySettingsScreen> createState() => _ActivitySettingsScreenState();
}

class _ActivitySettingsScreenState extends State<ActivitySettingsScreen> {
  bool _biometricSupported = false;
  bool _biometricEnabled = false;
  List<ActivityLogItem> _logs = [];
  bool _loadingLogs = true;

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    final supported = await widget.biometricService.isSupported();
    final enabled = await widget.biometricService.isLockEnabled();
    List<ActivityLogItem> logs = [];
    try {
      logs = await widget.service.fetchActivityLog();
    } catch (_) {}
    if (!mounted) return;
    setState(() {
      _biometricSupported = supported;
      _biometricEnabled = enabled;
      _logs = logs;
      _loadingLogs = false;
    });
  }

  Future<void> _toggleBiometric(bool value) async {
    if (value) {
      final ok = await widget.biometricService.authenticate(reason: 'Enable biometric lock');
      if (!ok) return;
    }
    await widget.biometricService.setLockEnabled(value);
    if (mounted) setState(() => _biometricEnabled = value);
  }

  Future<void> _syncNotifications() async {
    try {
      final alerts = await widget.service.fetchAllExpiringAlerts();
      final count = await widget.notificationService.scheduleExpiryAlerts(alerts);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Synced ${alerts.length} alerts, scheduled $count reminders.')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not sync alerts: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _init,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          Card(
            child: Column(
              children: [
                ListTile(
                  leading: const Icon(Icons.person_outline),
                  title: Text(widget.user.personName),
                  subtitle: Text('${widget.user.username} (${widget.user.email})'),
                ),
                SwitchListTile(
                  secondary: const Icon(Icons.fingerprint),
                  title: const Text('Biometric App Lock'),
                  subtitle: Text(_biometricSupported
                      ? 'Require Fingerprint / Face ID when opening app'
                      : 'Biometric hardware not available on this device'),
                  value: _biometricEnabled,
                  onChanged: _biometricSupported ? _toggleBiometric : null,
                ),
                ListTile(
                  leading: const Icon(Icons.notifications_active_outlined),
                  title: const Text('Sync Expiry Notifications'),
                  subtitle: const Text('Schedule 30d / 7d / 1d local alerts'),
                  onTap: _syncNotifications,
                ),
                ListTile(
                  leading: const Icon(Icons.delete_sweep_outlined),
                  title: const Text('Clear Offline Cache'),
                  onTap: () async {
                    await widget.service.cache.clearAll();
                    if (context.mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: Text('Offline cache cleared.')),
                      );
                    }
                  },
                ),
                ListTile(
                  leading: const Icon(Icons.ondemand_video_outlined, color: Colors.red),
                  title: const Text('Watch Guide Video (Hindi)'),
                  subtitle: const Text('What is in the app, benefits & how to use'),
                  onTap: () => openGuideVideo(context),
                ),
                ListTile(
                  leading: const Icon(Icons.info_outline),
                  title: const Text('App Version'),
                  subtitle: const Text(
                    'Family Digilocker v${AppConfig.appVersion}\nUpdated: ${AppConfig.appUpdatedAt}',
                  ),
                  isThreeLine: true,
                ),
                ListTile(
                  leading: const Icon(Icons.logout, color: Colors.red),
                  title: const Text('Sign Out', style: TextStyle(color: Colors.red)),
                  onTap: widget.onLogout,
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 4),
            child: Text('Recent Activity', style: Theme.of(context).textTheme.titleMedium),
          ),
          const SizedBox(height: 6),
          if (_loadingLogs)
            const Center(child: Padding(padding: EdgeInsets.all(20), child: CircularProgressIndicator()))
          else if (_logs.isEmpty)
            const Card(child: ListTile(title: Text('No activity recorded yet.')))
          else
            ..._logs.map(
              (l) => Card(
                child: ListTile(
                  dense: true,
                  leading: const Icon(Icons.history),
                  title: Text(l.detail),
                  subtitle: Text('${l.action.toUpperCase()} • ${l.personName} • ${l.createdAt}'),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
