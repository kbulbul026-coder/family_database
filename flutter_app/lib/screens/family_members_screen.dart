import 'package:flutter/material.dart';

import '../models/family_models.dart';
import '../services/family_service.dart';
import '../widgets/family_network_sheet.dart';
import '../widgets/record_forms.dart';

class FamilyMembersScreen extends StatefulWidget {
  final FamilyService service;
  final ValueChanged<int> onOpenMember;

  const FamilyMembersScreen({
    super.key,
    required this.service,
    required this.onOpenMember,
  });

  @override
  State<FamilyMembersScreen> createState() => _FamilyMembersScreenState();
}

class _FamilyMembersScreenState extends State<FamilyMembersScreen> {
  final _searchCtrl = TextEditingController();
  String _filter = '';
  List<PersonModel> _members = [];
  AppChoices? _choices;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.service.fetchPeople(query: _searchCtrl.text, filter: _filter),
        widget.service.fetchChoices(),
      ]);
      if (!mounted) return;
      setState(() {
        _members = results[0] as List<PersonModel>;
        _choices = results[1] as AppChoices;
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

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(12, 12, 12, 6),
              child: TextField(
                controller: _searchCtrl,
                decoration: InputDecoration(
                  hintText: 'Search member by name, phone, or place...',
                  prefixIcon: const Icon(Icons.search),
                  suffixIcon: IconButton(icon: const Icon(Icons.arrow_forward), onPressed: _load),
                  border: const OutlineInputBorder(),
                ),
                onSubmitted: (_) => _load(),
              ),
            ),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
              child: Row(
                children: [
                  for (final entry in const [
                    ('', 'All'),
                    ('living', 'Living'),
                    ('deceased', 'Deceased'),
                    ('male', 'Male'),
                    ('female', 'Female'),
                    ('spouse', 'Spouse'),
                    ('parents', 'Parents'),
                    ('children', 'Children'),
                    ('missing_aadhaar', 'Missing Aadhaar'),
                    ('missing_pan', 'Missing PAN'),
                    ('unvaccinated', 'Unvaccinated'),
                  ])
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(
                        label: Text(entry.$2),
                        selected: _filter == entry.$1,
                        onSelected: (_) {
                          setState(() => _filter = entry.$1);
                          _load();
                        },
                      ),
                    ),
                ],
              ),
            ),
            if (_choices != null)
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.fromLTRB(12, 0, 12, 4),
                child: Row(
                  children: [
                    for (final quick in const [
                      ('wife', 'Add Wife'),
                      ('father', 'Add Father'),
                      ('mother', 'Add Mother'),
                    ])
                      Padding(
                        padding: const EdgeInsets.only(right: 8),
                        child: ActionChip(
                          avatar: const Icon(Icons.person_add_alt_1, size: 16),
                          label: Text(quick.$2),
                          onPressed: () async {
                            final ok = await showPersonFormSheet(
                              context,
                              service: widget.service,
                              choices: _choices!,
                              people: _members,
                              initialRelation: quick.$1,
                            );
                            if (ok) await _load();
                          },
                        ),
                      ),
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ActionChip(
                        avatar: const Icon(Icons.hub_outlined, size: 16),
                        label: const Text('Handover / Connect'),
                        onPressed: () async {
                          final changed = await showFamilyNetworkSheet(
                            context,
                            service: widget.service,
                            choices: _choices!,
                            onOpenMember: widget.onOpenMember,
                          );
                          if (changed) await _load();
                        },
                      ),
                    ),
                  ],
                ),
              ),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator())
                  : _error != null && _members.isEmpty
                      ? Center(child: Text(_error!, style: const TextStyle(color: Colors.red)))
                      : RefreshIndicator(
                          onRefresh: _load,
                          child: ListView.builder(
                            padding: const EdgeInsets.fromLTRB(12, 4, 12, 80),
                            itemCount: _members.length,
                            itemBuilder: (_, i) {
                              final m = _members[i];
                              final displayName = m.name.isNotEmpty ? m.name : 'Member #${m.id}';
                              final roleLabel = m.connectionRelationDisplay.isNotEmpty
                                  ? m.connectionRelationDisplay
                                  : (m.relationDisplay.isNotEmpty
                                      ? m.relationDisplay
                                      : (m.isOwnAccount ? 'Primary Account' : ''));
                              final isMale = m.gender == 'male';
                              final isFemale = m.gender == 'female';
                              final avatarBg = m.isDeceased
                                  ? Colors.blueGrey.shade200
                                  : (isMale
                                      ? Colors.blue.shade100
                                      : (isFemale ? Colors.pink.shade100 : null));
                              final avatarFg = m.isDeceased
                                  ? Colors.blueGrey.shade900
                                  : (isMale
                                      ? Colors.blue.shade800
                                      : (isFemale ? Colors.pink.shade800 : null));
                              return Card(
                                color: m.isDeceased ? Colors.blueGrey.shade50 : null,
                                child: ListTile(
                                  leading: CircleAvatar(
                                    backgroundColor: avatarBg,
                                    foregroundColor: avatarFg,
                                    child: Text((m.name.isNotEmpty ? m.name[0] : 'M').toUpperCase()),
                                  ),
                                  title: Row(
                                    children: [
                                      Expanded(
                                        child: Text(
                                          () {
                                            final titled = m.isDeceased ? 'Late $displayName' : displayName;
                                            return roleLabel.isNotEmpty ? '$titled ($roleLabel)' : titled;
                                          }(),
                                        ),
                                      ),
                                      if (m.bloodGroup.isNotEmpty)
                                        Container(
                                          margin: const EdgeInsets.only(right: 4),
                                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                                          decoration: BoxDecoration(
                                            color: Colors.red.shade50,
                                            borderRadius: BorderRadius.circular(999),
                                            border: Border.all(color: Colors.red.shade200),
                                          ),
                                          child: Text(
                                            m.bloodGroup,
                                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Colors.red.shade800),
                                          ),
                                        ),
                                      if (isMale || isFemale)
                                        Icon(
                                          isMale ? Icons.male : Icons.female,
                                          size: 18,
                                          color: avatarFg,
                                        ),
                                    ],
                                  ),
                                  subtitle: Text(
                                    [
                                      if (m.isDeceased)
                                        (m.dateOfDeath != null && m.dateOfDeath!.isNotEmpty
                                            ? 'Deceased (${m.dateOfDeath})'
                                            : 'Deceased (Late)'),
                                      if (m.genderDisplay.isNotEmpty) m.genderDisplay,
                                      if (m.isConnected)
                                        m.canViewDocs
                                            ? 'Connected (@${m.connectedUsername}) • Docs Shared'
                                            : 'Connected (@${m.connectedUsername}) • Tree Only',
                                      if (m.spouseDisplay.isNotEmpty) 'Spouse: ${m.spouseDisplay}',
                                      if (m.livingPlace.isNotEmpty) 'Living: ${m.livingPlace}',
                                      if (m.birthPlace.isNotEmpty && m.livingPlace.isEmpty) 'Born: ${m.birthPlace}',
                                      if (m.phone.isNotEmpty) m.phone,
                                      if (m.fatherDisplay.isNotEmpty) 'S/D/o ${m.fatherDisplay}',
                                    ].join(' • '),
                                  ),
                                  onTap: () {
                                    if (m.canViewDocs) {
                                      widget.onOpenMember(m.id);
                                    } else {
                                      ScaffoldMessenger.of(context).showSnackBar(
                                        const SnackBar(
                                          content: Text('Tree-only connection: they have not enabled document sharing yet.'),
                                        ),
                                      );
                                    }
                                  },
                                  trailing: PopupMenuButton<String>(
                                    onSelected: (v) async {
                                      if (v == 'open' && m.canViewDocs) {
                                        widget.onOpenMember(m.id);
                                      } else if (v == 'edit' && _choices != null && m.canEdit) {
                                        final ok = await showPersonFormSheet(
                                          context,
                                          service: widget.service,
                                          choices: _choices!,
                                          existing: m,
                                          isOwnProfile: m.isOwnAccount,
                                          people: _members,
                                        );
                                        if (ok) await _load();
                                      } else if (v == 'create_login' && m.canEdit && !m.isOwnAccount && !m.isConnected) {
                                        final ok = await showCreateMemberLoginDialog(
                                          context,
                                          service: widget.service,
                                          member: m,
                                        );
                                        if (ok) await _load();
                                      } else if (v == 'handover' && m.canEdit && !m.isOwnAccount && !m.isConnected) {
                                        final ok = await showHandoverCreateDialog(
                                          context,
                                          service: widget.service,
                                          member: m,
                                        );
                                        if (ok) await _load();
                                      } else if (v == 'delete' && m.canDelete && !m.isOwnAccount) {
                                        try {
                                          await widget.service.deleteFamilyMember(m.id);
                                          await _load();
                                        } catch (e) {
                                          if (context.mounted) {
                                            ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
                                          }
                                        }
                                      }
                                    },
                                    itemBuilder: (_) => [
                                      if (m.canViewDocs) const PopupMenuItem(value: 'open', child: Text('Open Documents')),
                                      if (m.canEdit) const PopupMenuItem(value: 'edit', child: Text('Edit')),
                                      if (m.canEdit && !m.isOwnAccount && !m.isConnected)
                                        const PopupMenuItem(value: 'create_login', child: Text('Create Login for Member')),
                                      if (m.canEdit && !m.isOwnAccount && !m.isConnected)
                                        const PopupMenuItem(value: 'handover', child: Text('Hand Over to Login')),
                                      if (m.canDelete && !m.isOwnAccount) const PopupMenuItem(value: 'delete', child: Text('Delete')),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
            ),
          ],
        ),
        if (_choices != null)
          Positioned(
            right: 16,
            bottom: 16,
            child: FloatingActionButton.extended(
              heroTag: 'add_member',
              onPressed: () async {
                final ok = await showPersonFormSheet(
                  context,
                  service: widget.service,
                  choices: _choices!,
                  people: _members,
                );
                if (ok) await _load();
              },
              icon: const Icon(Icons.person_add),
              label: const Text('Add Member'),
            ),
          ),
      ],
    );
  }
}
