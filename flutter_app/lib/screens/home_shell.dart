import 'package:flutter/material.dart';

import '../models/family_models.dart';
import '../services/biometric_service.dart';
import '../services/family_service.dart';
import '../services/notification_service.dart';
import '../widgets/video_guide_helper.dart';
import 'activity_settings_screen.dart';
import 'family_members_screen.dart';
import 'family_tree_screen.dart';
import 'member_dashboard_screen.dart';

class HomeShell extends StatefulWidget {
  final FamilyService service;
  final BiometricService biometricService;
  final NotificationService notificationService;
  final UserProfile user;
  final VoidCallback onLogout;

  const HomeShell({
    super.key,
    required this.service,
    required this.biometricService,
    required this.notificationService,
    required this.user,
    required this.onLogout,
  });

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _tab = 0;
  final GlobalKey<MemberDashboardScreenState> _dashboardKey = GlobalKey<MemberDashboardScreenState>();

  void _openMemberDashboard(int personId) {
    setState(() => _tab = 0);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _dashboardKey.currentState?.selectPerson(personId);
    });
  }

  @override
  Widget build(BuildContext context) {
    const titles = ['Family Digilocker', 'Family Members', 'Family Tree', 'Activity & Settings'];

    return Scaffold(
      appBar: AppBar(
        title: Text(titles[_tab]),
        actions: [
          IconButton(
            icon: const Icon(Icons.ondemand_video_outlined),
            tooltip: 'Watch Guide Video',
            onPressed: () => openGuideVideo(context),
          ),
        ],
      ),
      body: IndexedStack(
        index: _tab,
        children: [
          MemberDashboardScreen(
            key: _dashboardKey,
            service: widget.service,
            biometricService: widget.biometricService,
            notificationService: widget.notificationService,
          ),
          FamilyMembersScreen(
            service: widget.service,
            onOpenMember: _openMemberDashboard,
          ),
          FamilyTreeScreen(
            service: widget.service,
            onOpenMember: _openMemberDashboard,
          ),
          ActivitySettingsScreen(
            service: widget.service,
            biometricService: widget.biometricService,
            notificationService: widget.notificationService,
            user: widget.user,
            onLogout: widget.onLogout,
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (idx) => setState(() => _tab = idx),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.folder_shared_outlined), selectedIcon: Icon(Icons.folder_shared), label: 'Locker'),
          NavigationDestination(icon: Icon(Icons.group_outlined), selectedIcon: Icon(Icons.group), label: 'Members'),
          NavigationDestination(icon: Icon(Icons.account_tree_outlined), selectedIcon: Icon(Icons.account_tree), label: 'Tree'),
          NavigationDestination(icon: Icon(Icons.settings_outlined), selectedIcon: Icon(Icons.settings), label: 'Settings'),
        ],
      ),
    );
  }
}
