import 'package:flutter/material.dart';

import '../services/biometric_service.dart';

class BiometricGateScreen extends StatefulWidget {
  final BiometricService biometricService;
  final VoidCallback onUnlocked;

  const BiometricGateScreen({
    super.key,
    required this.biometricService,
    required this.onUnlocked,
  });

  @override
  State<BiometricGateScreen> createState() => _BiometricGateScreenState();
}

class _BiometricGateScreenState extends State<BiometricGateScreen> {
  String? _status;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _unlock();
  }

  Future<void> _unlock() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _status = null;
    });
    final ok = await widget.biometricService.authenticate(
      reason: 'Verify identity to open Family Digilocker',
    );
    if (!mounted) return;
    if (ok) {
      widget.onUnlocked();
    } else {
      setState(() {
        _busy = false;
        _status = 'Authentication cancelled or failed.';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.fingerprint, size: 72, color: Theme.of(context).colorScheme.primary),
              const SizedBox(height: 16),
              Text('Family Digilocker Locked', style: Theme.of(context).textTheme.headlineSmall),
              const SizedBox(height: 8),
              const Text('Use your Fingerprint, Face ID, or device PIN to access saved family documents.'),
              if (_status != null) ...[
                const SizedBox(height: 12),
                Text(_status!, style: const TextStyle(color: Colors.red)),
              ],
              const SizedBox(height: 20),
              FilledButton.icon(
                onPressed: _busy ? null : _unlock,
                icon: const Icon(Icons.lock_open),
                label: const Text('Unlock'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
