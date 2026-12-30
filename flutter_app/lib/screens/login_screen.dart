import 'package:flutter/material.dart';

import '../config/app_config.dart';
import '../models/family_models.dart';
import '../services/api_client.dart';
import '../widgets/video_guide_helper.dart';

class LoginScreen extends StatefulWidget {
  final ApiClient apiClient;
  final ValueChanged<UserProfile> onLoggedIn;

  const LoginScreen({
    super.key,
    required this.apiClient,
    required this.onLoggedIn,
  });

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _usernameCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  final _emailCtrl = TextEditingController();
  final _nameCtrl = TextEditingController();
  final _fatherCtrl = TextEditingController();
  final _motherCtrl = TextEditingController();

  bool _isRegister = false;
  bool _loading = false;
  bool _obscure = true;
  String? _error;

  @override
  void dispose() {
    _usernameCtrl.dispose();
    _passwordCtrl.dispose();
    _emailCtrl.dispose();
    _nameCtrl.dispose();
    _fatherCtrl.dispose();
    _motherCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final username = _usernameCtrl.text.trim();
    final password = _passwordCtrl.text;
    if (username.isEmpty || password.isEmpty) {
      setState(() => _error = 'Username and password are required.');
      return;
    }
    if (_isRegister && _emailCtrl.text.trim().isEmpty) {
      setState(() => _error = 'Email is required for registration.');
      return;
    }

    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final UserProfile user;
      if (_isRegister) {
        user = await widget.apiClient.register(
          username: username,
          email: _emailCtrl.text.trim(),
          password: password,
          name: _nameCtrl.text.trim(),
          fatherName: _fatherCtrl.text.trim(),
          motherName: _motherCtrl.text.trim(),
        );
      } else {
        user = await widget.apiClient.login(username, password);
      }
      if (!mounted) return;
      widget.onLoggedIn(user);
    } catch (e) {
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  Future<void> _configureServerUrl() async {
    final ctrl = TextEditingController(text: widget.apiClient.baseUrl);
    String? dialogError;
    final updated = await showDialog<String>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Server URL'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              TextField(
                controller: ctrl,
                keyboardType: TextInputType.url,
                decoration: InputDecoration(
                  labelText: 'Render / Django API URL',
                  hintText: 'https://your-app.onrender.com',
                  border: const OutlineInputBorder(),
                  errorText: dialogError,
                ),
              ),
              const SizedBox(height: 6),
              const Text(
                'Use https:// for production servers.',
                style: TextStyle(fontSize: 12, color: Colors.black54),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            FilledButton(
              onPressed: () {
                final normalized = AppConfig.normalizeBaseUrl(ctrl.text);
                final uri = Uri.tryParse(normalized);
                if (uri == null || !{'http', 'https'}.contains(uri.scheme) || uri.host.isEmpty) {
                  setDialogState(() => dialogError = 'Enter a valid http:// or https:// URL.');
                  return;
                }
                Navigator.pop(ctx, normalized);
              },
              child: const Text('Save'),
            ),
          ],
        ),
      ),
    );
    ctrl.dispose();
    if (updated != null) {
      await widget.apiClient.setBaseUrl(updated);
      if (mounted) setState(() {});
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Family Digilocker'),
        actions: [
          IconButton(
            icon: const Icon(Icons.ondemand_video_outlined),
            tooltip: 'Watch Guide Video',
            onPressed: () => openGuideVideo(context),
          ),
          IconButton(
            icon: const Icon(Icons.dns_outlined),
            tooltip: 'Server URL',
            onPressed: _configureServerUrl,
          ),
        ],
      ),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Icon(Icons.folder_shared, size: 52, color: Theme.of(context).colorScheme.primary),
                    const SizedBox(height: 8),
                    Text(
                      _isRegister ? 'Create Family Account' : 'Sign In',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      widget.apiClient.baseUrl,
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                    const SizedBox(height: 16),
                    TextField(
                      controller: _usernameCtrl,
                      decoration: const InputDecoration(labelText: 'Username', border: OutlineInputBorder()),
                    ),
                    const SizedBox(height: 12),
                    if (_isRegister) ...[
                      TextField(
                        controller: _emailCtrl,
                        keyboardType: TextInputType.emailAddress,
                        decoration: const InputDecoration(labelText: 'Email', border: OutlineInputBorder()),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _nameCtrl,
                        decoration: const InputDecoration(labelText: 'Full Name', border: OutlineInputBorder()),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _fatherCtrl,
                        decoration: const InputDecoration(labelText: "Father's Name (optional)", border: OutlineInputBorder()),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _motherCtrl,
                        decoration: const InputDecoration(labelText: "Mother's Name (optional)", border: OutlineInputBorder()),
                      ),
                      const SizedBox(height: 12),
                    ],
                    TextField(
                      controller: _passwordCtrl,
                      obscureText: _obscure,
                      decoration: InputDecoration(
                        labelText: 'Password',
                        border: const OutlineInputBorder(),
                        suffixIcon: IconButton(
                          icon: Icon(_obscure ? Icons.visibility : Icons.visibility_off),
                          onPressed: () => setState(() => _obscure = !_obscure),
                        ),
                      ),
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 10),
                      Text(_error!, style: const TextStyle(color: Colors.red)),
                    ],
                    const SizedBox(height: 16),
                    FilledButton(
                      onPressed: _loading ? null : _submit,
                      child: _loading
                          ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2))
                          : Text(_isRegister ? 'Register' : 'Login'),
                    ),
                    const SizedBox(height: 8),
                    TextButton(
                      onPressed: _loading
                          ? null
                          : () => setState(() {
                                _isRegister = !_isRegister;
                                _error = null;
                              }),
                      child: Text(
                        _isRegister ? 'Already have an account? Login' : 'New user? Create account',
                      ),
                    ),
                    OutlinedButton.icon(
                      onPressed: _loading ? null : () => openGuideVideo(context),
                      icon: const Icon(Icons.play_circle_outline),
                      label: const Text('Watch Guide Video (Hindi)'),
                    ),
                    const SizedBox(height: 10),
                    Text(
                      'v${AppConfig.appVersion} • Updated: ${AppConfig.appUpdatedAt}',
                      textAlign: TextAlign.center,
                      style: Theme.of(context).textTheme.bodySmall?.copyWith(color: Colors.grey.shade600),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
