import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/family_models.dart';
import '../services/family_service.dart';

Future<bool> showHandoverCreateDialog(
  BuildContext context, {
  required FamilyService service,
  required PersonModel member,
}) async {
  final usernameCtrl = TextEditingController();
  var keepConnected = true;
  var saving = false;
  String? error;
  ProfileHandoverItem? created;

  final changed = await showDialog<bool>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) {
        if (created != null) {
          return AlertDialog(
            title: const Text('Handover Ready'),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Share this claim code with ${member.name.isNotEmpty ? member.name : "them"} so they can import all their records into their own login:',
                ),
                const SizedBox(height: 12),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Colors.indigo.shade50,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: Colors.indigo.shade200),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: SelectableText(
                          created!.claimCode,
                          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold, letterSpacing: 1.2),
                        ),
                      ),
                      IconButton(
                        tooltip: 'Copy Code',
                        icon: const Icon(Icons.copy),
                        onPressed: () {
                          Clipboard.setData(ClipboardData(text: created!.claimCode));
                          ScaffoldMessenger.of(ctx).showSnackBar(
                            const SnackBar(content: Text('Claim code copied!')),
                          );
                        },
                      ),
                    ],
                  ),
                ),
                if (created!.targetUsername.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  Text('Also sent directly to @${created!.targetUsername}.'),
                ],
              ],
            ),
            actions: [
              FilledButton(
                onPressed: () => Navigator.pop(ctx, true),
                child: const Text('Done'),
              ),
            ],
          );
        }

        return AlertDialog(
          title: Text('Hand Over ${member.name.isNotEmpty ? member.name : "Member"}'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text(
                  'Transfer all profile info and uploaded documents into their own Family Digilocker login.',
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: usernameCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Their Username (optional)',
                    hintText: 'Leave blank to generate a claim code',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 8),
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  value: keepConnected,
                  title: const Text('Keep connected in Family Tree'),
                  subtitle: const Text('Allows them to add you as their family member'),
                  onChanged: saving ? null : (v) => setState(() => keepConnected = v ?? true),
                ),
                if (error != null)
                  Text(error!, style: const TextStyle(color: Colors.red)),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: saving ? null : () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: saving
                  ? null
                  : () async {
                      setState(() {
                        saving = true;
                        error = null;
                      });
                      try {
                        final res = await service.createHandover(
                          personId: member.id,
                          targetUsername: usernameCtrl.text,
                          keepConnected: keepConnected,
                        );
                        setState(() {
                          created = res;
                          saving = false;
                        });
                      } catch (e) {
                        setState(() {
                          error = e.toString();
                          saving = false;
                        });
                      }
                    },
              child: saving
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                  : const Text('Create Handover'),
            ),
          ],
        );
      },
    ),
  );
  return changed == true;
}

Future<bool> showCreateMemberLoginDialog(
  BuildContext context, {
  required FamilyService service,
  required PersonModel member,
}) async {
  final usernameCtrl = TextEditingController();
  final emailCtrl = TextEditingController();
  final passwordCtrl = TextEditingController();
  var keepConnected = true;
  var shareDocsWithCreator = true;
  var allowEditByCreator = true;
  var shareMyDocs = false;
  var allowMemberEditMe = false;
  var saving = false;
  String? error;

  final created = await showDialog<bool>(
    context: context,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setState) => AlertDialog(
        title: Text('Create Login for ${member.name.isNotEmpty ? member.name : "Member"}'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text(
                'Create a username and password so this family member can log in directly with all their records.',
              ),
              const SizedBox(height: 12),
              TextField(
                controller: usernameCtrl,
                decoration: const InputDecoration(labelText: 'New Username *', border: OutlineInputBorder()),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: emailCtrl,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(labelText: 'Email (optional)', border: OutlineInputBorder()),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: passwordCtrl,
                obscureText: true,
                decoration: const InputDecoration(labelText: 'Password * (min 8 chars)', border: OutlineInputBorder()),
              ),
              const SizedBox(height: 6),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: keepConnected,
                title: const Text('Keep connected in Family Tree'),
                onChanged: saving ? null : (v) => setState(() => keepConnected = v ?? true),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: shareDocsWithCreator,
                title: const Text('Allow me to view their docs'),
                onChanged: saving ? null : (v) => setState(() => shareDocsWithCreator = v ?? true),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: allowEditByCreator,
                title: const Text('Allow me to update their data'),
                onChanged: saving ? null : (v) => setState(() => allowEditByCreator = v ?? true),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: shareMyDocs,
                title: const Text('Share my docs with them'),
                onChanged: saving ? null : (v) => setState(() => shareMyDocs = v ?? false),
              ),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: allowMemberEditMe,
                title: const Text('Allow them to update my data'),
                onChanged: saving ? null : (v) => setState(() => allowMemberEditMe = v ?? false),
              ),
              if (error != null) Text(error!, style: const TextStyle(color: Colors.red)),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: saving ? null : () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: saving
                ? null
                : () async {
                    if (usernameCtrl.text.trim().isEmpty || passwordCtrl.text.length < 8) {
                      setState(() => error = 'Username and an 8+ character password are required.');
                      return;
                    }
                    setState(() {
                      saving = true;
                      error = null;
                    });
                    try {
                      await service.createMemberLogin(
                        personId: member.id,
                        username: usernameCtrl.text,
                        password: passwordCtrl.text,
                        email: emailCtrl.text,
                        keepConnected: keepConnected,
                        allowEditByCreator: allowEditByCreator,
                        shareDocsWithCreator: shareDocsWithCreator,
                        shareMyDocs: shareMyDocs,
                        allowMemberEditMe: allowMemberEditMe,
                      );
                      if (ctx.mounted) Navigator.pop(ctx, true);
                    } catch (e) {
                      setState(() {
                        error = e.toString();
                        saving = false;
                      });
                    }
                  },
            child: saving
                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Create Login'),
          ),
        ],
      ),
    ),
  );
  return created == true;
}

Future<bool> showFamilyNetworkSheet(
  BuildContext context, {
  required FamilyService service,
  required AppChoices choices,
  ValueChanged<int>? onOpenMember,
}) async {
  var changed = false;
  await showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    builder: (ctx) => DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.88,
      minChildSize: 0.5,
      maxChildSize: 0.95,
      builder: (_, scrollCtrl) => _FamilyNetworkBody(
        service: service,
        choices: choices,
        scrollController: scrollCtrl,
        onChanged: () => changed = true,
        onOpenMember: onOpenMember,
      ),
    ),
  );
  return changed;
}

class _FamilyNetworkBody extends StatefulWidget {
  final FamilyService service;
  final AppChoices choices;
  final ScrollController scrollController;
  final VoidCallback onChanged;
  final ValueChanged<int>? onOpenMember;

  const _FamilyNetworkBody({
    required this.service,
    required this.choices,
    required this.scrollController,
    required this.onChanged,
    this.onOpenMember,
  });

  @override
  State<_FamilyNetworkBody> createState() => _FamilyNetworkBodyState();
}

class _FamilyNetworkBodyState extends State<_FamilyNetworkBody> {
  HandoversSummary _handovers = const HandoversSummary();
  ConnectionsSummary _connections = const ConnectionsSummary();
  ImportedMembersSummary _importedSummary = const ImportedMembersSummary();
  bool _loading = true;
  String? _error;

  final _claimCodeCtrl = TextEditingController();
  String _claimRelation = '';
  bool _claimShareDocs = false;

  final _connectUserCtrl = TextEditingController();
  String _connectRelation = '';
  bool _connectShareDocs = false;
  bool _connectShareTree = true;
  bool _connectAllowEdit = false;
  int? _importPersonId;
  String _importRelation = '';

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _claimCodeCtrl.dispose();
    _connectUserCtrl.dispose();
    super.dispose();
  }

  List<ChoiceOption> get _relationOptions {
    final base = widget.choices.relationChoices.where((c) => c.value != 'self').toList();
    return [const ChoiceOption(value: '', label: 'Optional relation'), ...base];
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.service.fetchHandovers(),
        widget.service.fetchConnections(),
        widget.service.fetchImportedMembers(),
      ]);
      if (!mounted) return;
      final imp = results[2] as ImportedMembersSummary;
      setState(() {
        _handovers = results[0] as HandoversSummary;
        _connections = results[1] as ConnectionsSummary;
        _importedSummary = imp;
        if (!imp.availableToImport.any((m) => m.id == _importPersonId)) {
          _importPersonId = imp.availableToImport.isNotEmpty ? imp.availableToImport.first.id : null;
        }
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  void _snack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 8, 8),
          child: Row(
            children: [
              const Icon(Icons.hub_outlined),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Handover & Connected Accounts',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
              IconButton(
                icon: const Icon(Icons.refresh),
                onPressed: _load,
              ),
              IconButton(
                icon: const Icon(Icons.close),
                onPressed: () => Navigator.pop(context),
              ),
            ],
          ),
        ),
        const Divider(height: 1),
        Expanded(
          child: _loading
              ? const Center(child: CircularProgressIndicator())
              : ListView(
                  controller: widget.scrollController,
                  padding: const EdgeInsets.all(16),
                  children: [
                    if (_error != null)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: Text(_error!, style: const TextStyle(color: Colors.red)),
                      ),
                    if (_handovers.incoming.isNotEmpty) ...[
                      Text('Incoming Profile Handovers', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 6),
                      ..._handovers.incoming.map((h) => _IncomingHandoverCard(
                            handover: h,
                            relations: _relationOptions,
                            onAccept: (rel, shareDocs) async {
                              try {
                                await widget.service.acceptHandover(
                                  h.id,
                                  addSenderAsRelation: rel,
                                  shareDocsWithSender: shareDocs,
                                );
                                widget.onChanged();
                                _snack('Imported "${h.sourcePersonName}" into your profile!');
                                await _load();
                              } catch (e) {
                                _snack(e.toString());
                              }
                            },
                            onDecline: () async {
                              try {
                                await widget.service.declineHandover(h.id);
                                widget.onChanged();
                                await _load();
                              } catch (e) {
                                _snack(e.toString());
                              }
                            },
                          )),
                      const SizedBox(height: 12),
                    ],
                    if (_connections.incomingPending.isNotEmpty) ...[
                      Text('Incoming Family Link Requests', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 6),
                      ..._connections.incomingPending.map((c) => _IncomingConnectionCard(
                            connection: c,
                            relations: _relationOptions,
                            onRespond: (action, rel, shareDocs, shareTree, allowEdit) async {
                              try {
                                await widget.service.respondConnection(
                                  c.id,
                                  action: action,
                                  relation: rel,
                                  shareDocs: shareDocs,
                                  shareTree: shareTree,
                                  allowEdit: allowEdit,
                                );
                                widget.onChanged();
                                _snack(action == 'accept' ? 'Connected with @${c.otherUsername}!' : 'Request declined.');
                                await _load();
                              } catch (e) {
                                _snack(e.toString());
                              }
                            },
                          )),
                      const SizedBox(height: 12),
                    ],
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text('Add Existing Login User as Family Member', style: Theme.of(context).textTheme.titleSmall),
                            const SizedBox(height: 8),
                            TextField(
                              controller: _connectUserCtrl,
                              decoration: const InputDecoration(
                                labelText: 'Their Username',
                                hintText: 'e.g. alice',
                                border: OutlineInputBorder(),
                              ),
                            ),
                            const SizedBox(height: 8),
                            DropdownButtonFormField<String>(
                              value: _connectRelation,
                              isExpanded: true,
                              decoration: const InputDecoration(
                                labelText: 'Who are they to you?',
                                border: OutlineInputBorder(),
                              ),
                              items: _relationOptions
                                  .map((o) => DropdownMenuItem(value: o.value, child: Text(o.label)))
                                  .toList(),
                              onChanged: (v) => setState(() => _connectRelation = v ?? ''),
                            ),
                            CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              value: _connectShareTree,
                              title: const Text('Connect whole family tree'),
                              subtitle: const Text('Share your managed family members in their tree'),
                              onChanged: (v) => setState(() => _connectShareTree = v ?? true),
                            ),
                            CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              value: _connectShareDocs,
                              title: const Text('Also share my documents (read-only)'),
                              onChanged: (v) => setState(() => _connectShareDocs = v ?? false),
                            ),
                            CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              value: _connectAllowEdit,
                              title: const Text('Allow them to update my profile & documents'),
                              onChanged: (v) => setState(() => _connectAllowEdit = v ?? false),
                            ),
                            FilledButton.icon(
                              icon: const Icon(Icons.person_add_alt_1),
                              label: const Text('Send Family Link Request'),
                              onPressed: () async {
                                if (_connectUserCtrl.text.trim().isEmpty) {
                                  _snack('Enter their username.');
                                  return;
                                }
                                try {
                                  await widget.service.requestConnection(
                                    username: _connectUserCtrl.text,
                                    relation: _connectRelation,
                                    shareDocs: _connectShareDocs,
                                    shareTree: _connectShareTree,
                                    allowEdit: _connectAllowEdit,
                                  );
                                  _connectUserCtrl.clear();
                                  widget.onChanged();
                                  _snack('Family link request sent!');
                                  await _load();
                                } catch (e) {
                                  _snack(e.toString());
                                }
                              },
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 10),
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text('Claim Handover by Code', style: Theme.of(context).textTheme.titleSmall),
                            const SizedBox(height: 8),
                            TextField(
                              controller: _claimCodeCtrl,
                              textCapitalization: TextCapitalization.characters,
                              decoration: const InputDecoration(
                                labelText: 'Handover Claim Code',
                                hintText: 'FDL-XXXX-XXXX',
                                border: OutlineInputBorder(),
                              ),
                            ),
                            const SizedBox(height: 8),
                            DropdownButtonFormField<String>(
                              value: _claimRelation,
                              isExpanded: true,
                              decoration: const InputDecoration(
                                labelText: 'Add sender as my... (optional)',
                                border: OutlineInputBorder(),
                              ),
                              items: _relationOptions
                                  .map((o) => DropdownMenuItem(value: o.value, child: Text(o.label)))
                                  .toList(),
                              onChanged: (v) => setState(() => _claimRelation = v ?? ''),
                            ),
                            CheckboxListTile(
                              contentPadding: EdgeInsets.zero,
                              value: _claimShareDocs,
                              title: const Text('Allow sender to view my docs (read-only)'),
                              onChanged: (v) => setState(() => _claimShareDocs = v ?? false),
                            ),
                            OutlinedButton.icon(
                              icon: const Icon(Icons.qr_code_2),
                              label: const Text('Claim Profile Data'),
                              onPressed: () async {
                                if (_claimCodeCtrl.text.trim().isEmpty) {
                                  _snack('Enter the claim code.');
                                  return;
                                }
                                try {
                                  await widget.service.claimHandoverCode(
                                    _claimCodeCtrl.text,
                                    addSenderAsRelation: _claimRelation,
                                    shareDocsWithSender: _claimShareDocs,
                                  );
                                  _claimCodeCtrl.clear();
                                  widget.onChanged();
                                  _snack('Profile claimed successfully!');
                                  await _load();
                                } catch (e) {
                                  _snack(e.toString());
                                }
                              },
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      'Connected Family Accounts (${_connections.accepted.length})',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 6),
                    if (_connections.accepted.isEmpty)
                      const Card(child: ListTile(title: Text('No connected accounts yet.')))
                    else
                      ..._connections.accepted.map((c) => Card(
                            child: Padding(
                              padding: const EdgeInsets.all(10),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Icon(
                                        c.otherGender == 'female'
                                            ? Icons.female
                                            : (c.otherGender == 'male' ? Icons.male : Icons.person),
                                        color: c.otherGender == 'female'
                                            ? Colors.pink
                                            : (c.otherGender == 'male' ? Colors.blue : Colors.grey),
                                      ),
                                      const SizedBox(width: 8),
                                      Expanded(
                                        child: Text(
                                          '${c.otherPersonName} (@${c.otherUsername})${c.myRelationDisplay.isNotEmpty ? " • ${c.myRelationDisplay}" : ""}',
                                          style: const TextStyle(fontWeight: FontWeight.w600),
                                        ),
                                      ),
                                      if (c.theyShareDocs && c.otherPersonId != null && widget.onOpenMember != null)
                                        TextButton(
                                          onPressed: () {
                                            Navigator.pop(context);
                                            widget.onOpenMember!(c.otherPersonId!);
                                          },
                                          child: const Text('Docs'),
                                        ),
                                    ],
                                  ),
                                  SwitchListTile(
                                    dense: true,
                                    contentPadding: EdgeInsets.zero,
                                    title: const Text('Share my whole family tree'),
                                    subtitle: Text(c.theyShareTree ? 'Their whole family tree is connected' : 'Only their own profile is visible'),
                                    value: c.iShareTree,
                                    onChanged: (v) async {
                                      try {
                                        await widget.service.updateConnection(c.id, shareTree: v);
                                        widget.onChanged();
                                        await _load();
                                      } catch (e) {
                                        _snack(e.toString());
                                      }
                                    },
                                  ),
                                  SwitchListTile(
                                    dense: true,
                                    contentPadding: EdgeInsets.zero,
                                    title: const Text('Share my documents (read-only)'),
                                    subtitle: Text(c.theyShareDocs ? 'They share their docs with you' : 'Their docs are private (tree only)'),
                                    value: c.iShareDocs,
                                    onChanged: (v) async {
                                      try {
                                        await widget.service.updateConnection(c.id, shareDocs: v);
                                        widget.onChanged();
                                        await _load();
                                      } catch (e) {
                                        _snack(e.toString());
                                      }
                                    },
                                  ),
                                  SwitchListTile(
                                    dense: true,
                                    contentPadding: EdgeInsets.zero,
                                    title: const Text('Allow them to update my data'),
                                    subtitle: Text(c.theyAllowEdit ? 'You can edit their shared profile & docs' : 'Read-only access to their side'),
                                    value: c.iAllowEdit,
                                    onChanged: (v) async {
                                      try {
                                        await widget.service.updateConnection(c.id, allowEdit: v);
                                        widget.onChanged();
                                        await _load();
                                      } catch (e) {
                                        _snack(e.toString());
                                      }
                                    },
                                  ),
                                  Align(
                                    alignment: Alignment.centerRight,
                                    child: TextButton.icon(
                                      icon: const Icon(Icons.link_off, size: 16, color: Colors.red),
                                      label: const Text('Disconnect', style: TextStyle(color: Colors.red)),
                                      onPressed: () async {
                                        try {
                                          await widget.service.removeConnection(c.id);
                                          widget.onChanged();
                                          await _load();
                                        } catch (e) {
                                          _snack(e.toString());
                                        }
                                      },
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          )),
                    if (_importedSummary.availableToImport.isNotEmpty || _importedSummary.imported.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      Text('Import Mutual Family Members', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 6),
                      if (_importedSummary.availableToImport.isNotEmpty)
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                DropdownButtonFormField<int>(
                                  value: _importPersonId,
                                  isExpanded: true,
                                  decoration: const InputDecoration(
                                    labelText: 'Connected Family Member',
                                    border: OutlineInputBorder(),
                                  ),
                                  items: _importedSummary.availableToImport
                                      .map((m) => DropdownMenuItem<int>(
                                            value: m.id,
                                            child: Text(
                                              '${m.name} (from @${m.ownerUsername}${m.theirRelationDisplay.isNotEmpty ? " - ${m.theirRelationDisplay}" : ""})',
                                              overflow: TextOverflow.ellipsis,
                                            ),
                                          ))
                                      .toList(),
                                  onChanged: (v) => setState(() => _importPersonId = v),
                                ),
                                const SizedBox(height: 8),
                                DropdownButtonFormField<String>(
                                  value: _importRelation,
                                  isExpanded: true,
                                  decoration: const InputDecoration(
                                    labelText: 'Import as my relation',
                                    border: OutlineInputBorder(),
                                  ),
                                  items: _relationOptions
                                      .map((o) => DropdownMenuItem(value: o.value, child: Text(o.label)))
                                      .toList(),
                                  onChanged: (v) => setState(() => _importRelation = v ?? ''),
                                ),
                                const SizedBox(height: 8),
                                FilledButton.icon(
                                  icon: const Icon(Icons.group_add),
                                  label: const Text('Import into My Family'),
                                  onPressed: _importPersonId == null
                                      ? null
                                      : () async {
                                          try {
                                            await widget.service.importConnectedMember(
                                              _importPersonId!,
                                              relation: _importRelation,
                                            );
                                            widget.onChanged();
                                            _snack('Imported family member!');
                                            await _load();
                                          } catch (e) {
                                            _snack(e.toString());
                                          }
                                        },
                                ),
                              ],
                            ),
                          ),
                        ),
                      ..._importedSummary.imported.map((link) => Card(
                            child: ListTile(
                              title: Text(link.personName),
                              subtitle: Text(
                                [
                                  if (link.relationDisplay.isNotEmpty) link.relationDisplay,
                                  if (link.ownerUsername.isNotEmpty) 'From @${link.ownerUsername}',
                                ].join(' • '),
                              ),
                              trailing: IconButton(
                                icon: const Icon(Icons.delete_outline, color: Colors.red),
                                onPressed: () async {
                                  try {
                                    await widget.service.removeImportedMember(link.id);
                                    widget.onChanged();
                                    await _load();
                                  } catch (e) {
                                    _snack(e.toString());
                                  }
                                },
                              ),
                            ),
                          )),
                    ],
                    if (_handovers.outgoing.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      Text('Sent Handovers', style: Theme.of(context).textTheme.titleMedium),
                      const SizedBox(height: 6),
                      ..._handovers.outgoing.map((h) => Card(
                            child: ListTile(
                              title: Text('${h.sourcePersonName} • ${h.claimCode}'),
                              subtitle: Text(
                                '${h.statusDisplay}${h.targetUsername.isNotEmpty ? " • To @${h.targetUsername}" : ""}',
                              ),
                              trailing: h.status == 'pending'
                                  ? TextButton(
                                      onPressed: () async {
                                        try {
                                          await widget.service.cancelHandover(h.id);
                                          widget.onChanged();
                                          await _load();
                                        } catch (e) {
                                          _snack(e.toString());
                                        }
                                      },
                                      child: const Text('Cancel', style: TextStyle(color: Colors.red)),
                                    )
                                  : null,
                            ),
                          )),
                    ],
                  ],
                ),
        ),
      ],
    );
  }
}

class _IncomingHandoverCard extends StatefulWidget {
  final ProfileHandoverItem handover;
  final List<ChoiceOption> relations;
  final Future<void> Function(String relation, bool shareDocs) onAccept;
  final VoidCallback onDecline;

  const _IncomingHandoverCard({
    required this.handover,
    required this.relations,
    required this.onAccept,
    required this.onDecline,
  });

  @override
  State<_IncomingHandoverCard> createState() => _IncomingHandoverCardState();
}

class _IncomingHandoverCardState extends State<_IncomingHandoverCard> {
  late String _relation;
  bool _shareDocs = false;

  @override
  void initState() {
    super.initState();
    final valid = widget.relations.map((r) => r.value).toSet();
    _relation = valid.contains(widget.handover.suggestedRelation) ? widget.handover.suggestedRelation : '';
  }

  @override
  Widget build(BuildContext context) {
    final h = widget.handover;
    return Card(
      color: Colors.blue.shade50,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('${h.sourcePersonName} (${h.claimCode})', style: const TextStyle(fontWeight: FontWeight.bold)),
            Text('From ${h.fromPersonName} (@${h.fromUsername})'),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              value: _relation,
              isExpanded: true,
              decoration: InputDecoration(
                labelText: 'Add @${h.fromUsername} as my:',
                border: const OutlineInputBorder(),
              ),
              items: widget.relations
                  .map((o) => DropdownMenuItem(value: o.value, child: Text(o.label)))
                  .toList(),
              onChanged: (v) => setState(() => _relation = v ?? ''),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _shareDocs,
              title: const Text('Allow them to view my docs (read-only)'),
              onChanged: (v) => setState(() => _shareDocs = v ?? false),
            ),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                TextButton(onPressed: widget.onDecline, child: const Text('Decline')),
                const SizedBox(width: 8),
                FilledButton(
                  onPressed: () => widget.onAccept(_relation, _shareDocs),
                  child: const Text('Accept & Import'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _IncomingConnectionCard extends StatefulWidget {
  final FamilyConnectionItem connection;
  final List<ChoiceOption> relations;
  final Future<void> Function(String action, String relation, bool shareDocs, bool shareTree, bool allowEdit) onRespond;

  const _IncomingConnectionCard({
    required this.connection,
    required this.relations,
    required this.onRespond,
  });

  @override
  State<_IncomingConnectionCard> createState() => _IncomingConnectionCardState();
}

class _IncomingConnectionCardState extends State<_IncomingConnectionCard> {
  late String _relation;
  bool _shareDocs = false;
  bool _shareTree = true;
  bool _allowEdit = false;

  @override
  void initState() {
    super.initState();
    final valid = widget.relations.map((r) => r.value).toSet();
    _relation = valid.contains(widget.connection.suggestedRelation) ? widget.connection.suggestedRelation : '';
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.connection;
    return Card(
      color: Colors.amber.shade50,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('${c.otherPersonName} (@${c.otherUsername})', style: const TextStyle(fontWeight: FontWeight.bold)),
            if (c.fromRelation.isNotEmpty) Text('Listed you as: ${c.fromRelation}'),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              value: _relation,
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Who are they to you?',
                border: OutlineInputBorder(),
              ),
              items: widget.relations
                  .map((o) => DropdownMenuItem(value: o.value, child: Text(o.label)))
                  .toList(),
              onChanged: (v) => setState(() => _relation = v ?? ''),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _shareTree,
              title: const Text('Connect whole family tree'),
              onChanged: (v) => setState(() => _shareTree = v ?? true),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _shareDocs,
              title: const Text('Share my docs (read-only)'),
              onChanged: (v) => setState(() => _shareDocs = v ?? false),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              value: _allowEdit,
              title: const Text('Allow them to update my data'),
              onChanged: (v) => setState(() => _allowEdit = v ?? false),
            ),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                TextButton(
                  onPressed: () => widget.onRespond('decline', _relation, _shareDocs, _shareTree, _allowEdit),
                  child: const Text('Decline'),
                ),
                const SizedBox(width: 8),
                FilledButton(
                  onPressed: () => widget.onRespond('accept', _relation, _shareDocs, _shareTree, _allowEdit),
                  child: const Text('Accept'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
