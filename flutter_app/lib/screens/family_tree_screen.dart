import 'package:flutter/material.dart';

import '../models/family_models.dart';
import '../services/family_service.dart';

class FamilyTreeScreen extends StatefulWidget {
  final FamilyService service;
  final ValueChanged<int> onOpenMember;

  const FamilyTreeScreen({
    super.key,
    required this.service,
    required this.onOpenMember,
  });

  @override
  State<FamilyTreeScreen> createState() => _FamilyTreeScreenState();
}

class _FamilyTreeScreenState extends State<FamilyTreeScreen> {
  int? _focusPersonId;
  FamilyTreeData? _tree;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final tree = await widget.service.fetchFamilyTree(personId: _focusPersonId);
      if (!mounted) return;
      setState(() {
        _tree = tree;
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

  Future<void> _convertParentToPerson(ParentRef parentRef, {String relation = ''}) async {
    try {
      final member = await widget.service.convertParentToPerson(
        parentRef.id,
        relation: relation,
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Converted "${member.name}" to a Member Profile.')),
      );
      setState(() => _focusPersonId = member.id);
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  Future<void> _showConvertPersonToParentDialog(FamilyTreeData tree) async {
    final p = tree.person;
    final candidates = tree.accessiblePeople.where((m) => m.id != p.id).toList();
    var role = (p.relation == 'mother' || p.relation == 'wife') ? 'mother' : 'father';
    final selectedChildren = <int>{
      for (final c in tree.children) c.id,
    };
    var saving = false;

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlgState) => AlertDialog(
          title: Text('Convert ${p.name.isNotEmpty ? p.name : "Member"} to Parent'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                DropdownButtonFormField<String>(
                  value: role,
                  decoration: const InputDecoration(
                    labelText: 'Role as Parent',
                    border: OutlineInputBorder(),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'father', child: Text('Father')),
                    DropdownMenuItem(value: 'mother', child: Text('Mother')),
                  ],
                  onChanged: saving ? null : (v) => setDlgState(() => role = v ?? 'father'),
                ),
                const SizedBox(height: 12),
                const Text('Link Related Children:', style: TextStyle(fontWeight: FontWeight.w600)),
                const SizedBox(height: 4),
                if (candidates.isEmpty)
                  const Text('No other family members yet. Add members first to link as children.')
                else
                  ...candidates.map(
                    (c) => CheckboxListTile(
                      dense: true,
                      contentPadding: EdgeInsets.zero,
                      value: selectedChildren.contains(c.id),
                      title: Text(
                        c.relationDisplay.isNotEmpty
                            ? '${c.name.isNotEmpty ? c.name : "Member #${c.id}"} (${c.relationDisplay})'
                            : (c.name.isNotEmpty ? c.name : 'Member #${c.id}'),
                      ),
                      onChanged: saving
                          ? null
                          : (checked) {
                              setDlgState(() {
                                if (checked == true) {
                                  selectedChildren.add(c.id);
                                } else {
                                  selectedChildren.remove(c.id);
                                }
                              });
                            },
                    ),
                  ),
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
                      setDlgState(() => saving = true);
                      try {
                        await widget.service.convertPersonToParent(
                          p.id,
                          role: role,
                          childIds: selectedChildren.toList(),
                        );
                        if (ctx.mounted) Navigator.pop(ctx, true);
                      } catch (e) {
                        setDlgState(() => saving = false);
                        if (ctx.mounted) {
                          ScaffoldMessenger.of(ctx).showSnackBar(
                            SnackBar(content: Text(e.toString())),
                          );
                        }
                      }
                    },
              child: saving
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Text('Save'),
            ),
          ],
        ),
      ),
    );

    if (saved == true) {
      await _load();
    }
  }

  Widget _memberChip(PersonModel p) {
    final name = p.name.isNotEmpty ? p.name : 'Member #${p.id}';
    final label = p.relationDisplay.isNotEmpty ? '$name (${p.relationDisplay})' : name;
    return ActionChip(
      avatar: const Icon(Icons.person, size: 16),
      label: Text(label),
      onPressed: () {
        setState(() => _focusPersonId = p.id);
        _load();
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_error != null && _tree == null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(_error!, style: const TextStyle(color: Colors.red)),
            const SizedBox(height: 8),
            FilledButton(onPressed: _load, child: const Text('Retry')),
          ],
        ),
      );
    }

    final tree = _tree!;
    final p = tree.person;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (tree.accessiblePeople.isNotEmpty)
            DropdownButtonFormField<int>(
              value: tree.accessiblePeople.any((e) => e.id == p.id) ? p.id : tree.accessiblePeople.first.id,
              decoration: const InputDecoration(labelText: 'Focus Member', border: OutlineInputBorder()),
              items: tree.accessiblePeople
                  .map((m) => DropdownMenuItem<int>(
                        value: m.id,
                        child: Text(m.name.isNotEmpty ? m.name : 'Member #${m.id}'),
                      ))
                  .toList(),
              onChanged: (id) {
                if (id != null) {
                  setState(() => _focusPersonId = id);
                  _load();
                }
              },
            ),
          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.family_restroom, size: 20),
                      const SizedBox(width: 8),
                      Text('Parents', style: Theme.of(context).textTheme.titleSmall),
                    ],
                  ),
                  const SizedBox(height: 8),
                  if (tree.fatherPerson != null || tree.motherPerson != null)
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        if (tree.fatherPerson != null) _memberChip(tree.fatherPerson!),
                        if (tree.motherPerson != null) _memberChip(tree.motherPerson!),
                      ],
                    ),
                  if (tree.fatherPerson == null) ...[
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text('Father: ${p.fatherDisplay.isEmpty ? "Not set" : p.fatherDisplay}'),
                        if (tree.fatherParent != null)
                          ActionChip(
                            avatar: const Icon(Icons.person_add, size: 16),
                            label: const Text('Convert -> Person'),
                            onPressed: () => _convertParentToPerson(tree.fatherParent!, relation: 'father'),
                          ),
                      ],
                    ),
                  ],
                  if (tree.motherPerson == null) ...[
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text('Mother: ${p.motherDisplay.isEmpty ? "Not set" : p.motherDisplay}'),
                        if (tree.motherParent != null)
                          ActionChip(
                            avatar: const Icon(Icons.person_add, size: 16),
                            label: const Text('Convert -> Person'),
                            onPressed: () => _convertParentToPerson(tree.motherParent!, relation: 'mother'),
                          ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
          Card(
            color: Theme.of(context).colorScheme.primaryContainer,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Column(
                children: [
                  ListTile(
                    leading: const Icon(Icons.account_circle),
                    title: Text(
                      p.relationDisplay.isNotEmpty
                          ? '${p.name.isNotEmpty ? p.name : "Member #${p.id}"} (${p.relationDisplay})'
                          : (p.name.isNotEmpty ? p.name : 'Member #${p.id}'),
                    ),
                    subtitle: Text(tree.isParent ? 'Selected Member • Parent Enabled' : 'Selected Member'),
                    trailing: TextButton(
                      onPressed: () => widget.onOpenMember(p.id),
                      child: const Text('Docs'),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                    child: Align(
                      alignment: Alignment.centerLeft,
                      child: OutlinedButton.icon(
                        onPressed: () => _showConvertPersonToParentDialog(tree),
                        icon: const Icon(Icons.escalator_warning, size: 18),
                        label: const Text('Convert to Parent / Link Children'),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          Text('Spouse (Wife / Husband)', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          tree.spouse == null
              ? const Text('No spouse linked yet.')
              : Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    _memberChip(tree.spouse!),
                    TextButton.icon(
                      onPressed: () => widget.onOpenMember(tree.spouse!.id),
                      icon: const Icon(Icons.folder_open, size: 18),
                      label: const Text('Spouse Docs'),
                    ),
                  ],
                ),
          const SizedBox(height: 12),
          Text('Siblings (${tree.siblings.length})', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          tree.siblings.isEmpty
              ? const Text('No siblings found.')
              : Wrap(spacing: 8, runSpacing: 8, children: tree.siblings.map(_memberChip).toList()),
          const SizedBox(height: 16),
          Text('Related Children (${tree.children.length})', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          tree.children.isEmpty
              ? const Text('No related children found.')
              : Column(
                  children: tree.children
                      .map(
                        (child) => Card(
                          child: ListTile(
                            leading: const Icon(Icons.child_care),
                            title: Text(
                              child.relationDisplay.isNotEmpty
                                  ? '${child.name.isNotEmpty ? child.name : "Member #${child.id}"} (${child.relationDisplay})'
                                  : (child.name.isNotEmpty ? child.name : 'Member #${child.id}'),
                            ),
                            onTap: () {
                              setState(() => _focusPersonId = child.id);
                              _load();
                            },
                            trailing: TextButton(
                              onPressed: () => widget.onOpenMember(child.id),
                              child: const Text('Docs'),
                            ),
                          ),
                        ),
                      )
                      .toList(),
                ),
          if (tree.unlinkedParents.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text(
              'Convert Parent Names -> Person Profiles',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: tree.unlinkedParents
                  .map(
                    (up) => ActionChip(
                      avatar: const Icon(Icons.person_add_alt_1, size: 16),
                      label: Text('Convert "${up.name}"'),
                      onPressed: () => _convertParentToPerson(up),
                    ),
                  )
                  .toList(),
            ),
          ],
        ],
      ),
    );
  }
}
