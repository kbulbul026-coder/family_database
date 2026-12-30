import 'package:flutter/material.dart';

import 'models/family_models.dart';
import 'screens/biometric_gate_screen.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'services/api_client.dart';
import 'services/biometric_service.dart';
import 'services/family_service.dart';
import 'services/notification_service.dart';
import 'services/offline_cache_service.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const FamilyDigilockerApp());
}

class FamilyDigilockerApp extends StatefulWidget {
  final ApiClient? apiClient;
  final BiometricService? biometricService;
  final NotificationService? notificationService;
  final OfflineCacheService? offlineCacheService;

  const FamilyDigilockerApp({
    super.key,
    this.apiClient,
    this.biometricService,
    this.notificationService,
    this.offlineCacheService,
  });

  @override
  State<FamilyDigilockerApp> createState() => _FamilyDigilockerAppState();
}

class _FamilyDigilockerAppState extends State<FamilyDigilockerApp> with WidgetsBindingObserver {
  static const _relockAfterBackground = Duration(seconds: 30);

  late final ApiClient _apiClient;
  late final OfflineCacheService _cache;
  late final BiometricService _biometric;
  late final NotificationService _notifications;
  late final FamilyService _service;

  UserProfile? _user;
  bool _initializing = true;
  bool _biometricLocked = false;
  DateTime? _pausedAt;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _apiClient = widget.apiClient ?? ApiClient();
    _cache = widget.offlineCacheService ?? OfflineCacheService();
    _biometric = widget.biometricService ?? BiometricService();
    _notifications = widget.notificationService ?? NotificationService();
    _service = FamilyService(_apiClient, _cache);
    _bootstrap();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused) {
      _pausedAt = DateTime.now();
    } else if (state == AppLifecycleState.resumed) {
      final pausedAt = _pausedAt;
      _pausedAt = null;
      if (pausedAt != null &&
          _user != null &&
          !_biometricLocked &&
          DateTime.now().difference(pausedAt) >= _relockAfterBackground) {
        _checkRelockOnResume();
      }
    }
  }

  Future<void> _checkRelockOnResume() async {
    final lockEnabled = await _biometric.isLockEnabled();
    if (lockEnabled && mounted && _user != null && !_biometricLocked) {
      setState(() => _biometricLocked = true);
    }
  }

  Future<void> _bootstrap() async {
    await _apiClient.init();

    UserProfile? activeUser = _apiClient.currentUser;
    if (_apiClient.isAuthenticated) {
      try {
        activeUser = await _service.fetchMe();
      } on ApiException catch (e) {
        if (e.statusCode == 401) {
          await _apiClient.clearSession();
          activeUser = null;
        }
      } catch (_) {
        // Offline startup: keep cached session so offline documents remain accessible.
      }
    }

    final lockEnabled = activeUser != null && await _biometric.isLockEnabled();

    if (!mounted) return;
    setState(() {
      _user = activeUser;
      _biometricLocked = lockEnabled;
      _initializing = false;
    });
  }

  Future<void> _logout() async {
    await _apiClient.clearSession();
    await _cache.clearAll();
    if (!mounted) return;
    setState(() {
      _user = null;
      _biometricLocked = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    Widget body;
    if (_initializing) {
      body = const Scaffold(body: Center(child: CircularProgressIndicator()));
    } else if (_user == null) {
      body = LoginScreen(
        apiClient: _apiClient,
        onLoggedIn: (user) => setState(() {
          _user = user;
          _biometricLocked = false;
        }),
      );
    } else if (_biometricLocked) {
      body = BiometricGateScreen(
        biometricService: _biometric,
        onUnlocked: () => setState(() => _biometricLocked = false),
      );
    } else {
      body = HomeShell(
        service: _service,
        biometricService: _biometric,
        notificationService: _notifications,
        user: _user!,
        onLogout: _logout,
      );
    }

    return MaterialApp(
      title: 'Family Digilocker',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: Colors.teal,
        useMaterial3: true,
      ),
      home: body,
    );
  }
}
