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

  Widget _memberChip(PersonModel p) {
    return ActionChip(
      avatar: const Icon(Icons.person, size: 16),
      label: Text(p.name.isNotEmpty ? p.name : 'Member #${p.id}'),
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
            child: ListTile(
              title: const Text('Parents'),
              subtitle: Text(
                'Father: ${p.fatherDisplay.isEmpty ? "Not set" : p.fatherDisplay}\n'
                'Mother: ${p.motherDisplay.isEmpty ? "Not set" : p.motherDisplay}',
              ),
              leading: const Icon(Icons.family_restroom),
            ),
          ),
          const SizedBox(height: 8),
          Card(
            color: Theme.of(context).colorScheme.primaryContainer,
            child: ListTile(
              leading: const Icon(Icons.account_circle),
              title: Text(p.name.isNotEmpty ? p.name : 'Member #${p.id}'),
              subtitle: const Text('Selected Member'),
              trailing: TextButton(
                onPressed: () => widget.onOpenMember(p.id),
                child: const Text('Docs'),
              ),
            ),
          ),
          const SizedBox(height: 12),
          Text('Siblings (${tree.siblings.length})', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          tree.siblings.isEmpty
              ? const Text('No siblings found.')
              : Wrap(spacing: 8, runSpacing: 8, children: tree.siblings.map(_memberChip).toList()),
          const SizedBox(height: 16),
          Text('Children (${tree.children.length})', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          tree.children.isEmpty
              ? const Text('No children found.')
              : Wrap(spacing: 8, runSpacing: 8, children: tree.children.map(_memberChip).toList()),
        ],
      ),
    );
  }
}
