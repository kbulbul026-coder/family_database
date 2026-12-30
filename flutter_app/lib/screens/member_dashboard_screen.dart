import 'package:flutter/material.dart';

import '../models/family_models.dart';
import '../services/biometric_service.dart';
import '../services/family_service.dart';
import '../services/notification_service.dart';
import '../widgets/document_viewer.dart';
import '../widgets/family_network_sheet.dart';
import '../widgets/record_forms.dart';

class MemberDashboardScreen extends StatefulWidget {
  final FamilyService service;
  final BiometricService biometricService;
  final NotificationService notificationService;
  final int? initialPersonId;

  const MemberDashboardScreen({
    super.key,
    required this.service,
    required this.biometricService,
    required this.notificationService,
    this.initialPersonId,
  });

  @override
  State<MemberDashboardScreen> createState() => MemberDashboardScreenState();
}

class MemberDashboardScreenState extends State<MemberDashboardScreen> with SingleTickerProviderStateMixin {
  late final TabController _tabController;
  int? _selectedPersonId;
  MemberDashboard? _dashboard;
  AppChoices? _choices;
  List<PersonModel> _people = const [];
  bool _loading = true;
  String? _error;
  final Set<int> _revealedAadhaarIds = {};

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 5, vsync: this);
    _selectedPersonId = widget.initialPersonId;
    loadData();
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  void selectPerson(int personId) {
    setState(() => _selectedPersonId = personId);
    loadData();
  }

  Future<void> loadData() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.service.fetchDashboard(personId: _selectedPersonId),
        widget.service.fetchChoices(),
        widget.service.fetchPeople().catchError((_) => <PersonModel>[]),
      ]);
      if (!mounted) return;
      final dash = results[0] as MemberDashboard;
      final fetchedPeople = results[2] as List<PersonModel>;
      final mergedPeople = <int, PersonModel>{
        for (final p in fetchedPeople) p.id: p,
        dash.person.id: dash.person,
        for (final m in dash.managedMembers) m.id: m,
      };
      setState(() {
        _dashboard = dash;
        _choices = results[1] as AppChoices;
        _people = mergedPeople.values.toList();
        _loading = false;
      });

      final alerts = await widget.service.fetchAllExpiringAlerts();
      await widget.notificationService.scheduleExpiryAlerts(alerts);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  Future<void> _toggleRevealAadhaar(IdentyItem item) async {
    if (_revealedAadhaarIds.contains(item.id)) {
      setState(() => _revealedAadhaarIds.remove(item.id));
      return;
    }
    final label = item.idTypeDisplay.isNotEmpty ? item.idTypeDisplay : 'ID number';
    final ok = await widget.biometricService.authenticate(reason: 'Authenticate to reveal $label');
    if (ok && mounted) {
      setState(() => _revealedAadhaarIds.add(item.id));
    }
  }

  Future<void> _confirmDelete(String label, Future<void> Function() onDelete) async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Confirm Delete'),
        content: Text('Delete $label?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Delete')),
        ],
      ),
    );
    if (yes == true) {
      try {
        await onDelete();
        await loadData();
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
        }
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_error != null && _dashboard == null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: Colors.red)),
              const SizedBox(height: 12),
              FilledButton(onPressed: loadData, child: const Text('Retry')),
            ],
          ),
        ),
      );
    }

    final dash = _dashboard!;
    final person = dash.person;
    final choices = _choices!;

    return RefreshIndicator(
      onRefresh: loadData,
      child: Column(
        children: [
          if (dash.fromCache)
            Container(
              width: double.infinity,
              color: Colors.amber.shade100,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              child: const Row(
                children: [
                  Icon(Icons.cloud_off, size: 16),
                  SizedBox(width: 8),
                  Expanded(child: Text('Offline mode: showing cached records')),
                ],
              ),
            ),
          if (dash.pendingHandoversCount > 0 || dash.pendingConnectionsCount > 0)
            Container(
              width: double.infinity,
              color: Colors.indigo.shade50,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              child: Row(
                children: [
                  const Icon(Icons.hub_outlined, size: 18, color: Colors.indigo),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '${dash.pendingHandoversCount} handover(s), ${dash.pendingConnectionsCount} connection request(s) pending',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                    ),
                  ),
                  TextButton(
                    onPressed: () async {
                      final changed = await showFamilyNetworkSheet(
                        context,
                        service: widget.service,
                        choices: choices,
                        onOpenMember: selectPerson,
                      );
                      if (changed) await loadData();
                    },
                    child: const Text('Review'),
                  ),
                ],
              ),
            ),
          Padding(
            padding: const EdgeInsets.all(12),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        CircleAvatar(
                          radius: 26,
                          backgroundColor: person.isDeceased
                              ? Colors.blueGrey.shade200
                              : (person.gender == 'male'
                                  ? Colors.blue.shade100
                                  : (person.gender == 'female' ? Colors.pink.shade100 : null)),
                          foregroundColor: person.isDeceased
                              ? Colors.blueGrey.shade900
                              : (person.gender == 'male'
                                  ? Colors.blue.shade800
                                  : (person.gender == 'female' ? Colors.pink.shade800 : null)),
                          child: Text(
                            (person.name.isNotEmpty ? person.name[0] : 'M').toUpperCase(),
                            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold),
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Expanded(
                                    child: Text(
                                      () {
                                        final base = person.name.isNotEmpty ? person.name : 'Unnamed Member';
                                        final nameText = person.isDeceased ? 'Late $base' : base;
                                        return person.relationDisplay.isNotEmpty
                                            ? '$nameText (${person.relationDisplay})'
                                            : nameText;
                                      }(),
                                      style: Theme.of(context).textTheme.titleMedium,
                                    ),
                                  ),
                                  if (person.gender == 'male' || person.gender == 'female')
                                    Icon(
                                      person.gender == 'male' ? Icons.male : Icons.female,
                                      size: 18,
                                      color: person.gender == 'male' ? Colors.blue.shade700 : Colors.pink.shade700,
                                    ),
                                ],
                              ),
                              if (person.bloodGroup.isNotEmpty || person.isDeceased) ...[
                                const SizedBox(height: 4),
                                Wrap(
                                  spacing: 6,
                                  runSpacing: 4,
                                  children: [
                                    if (person.bloodGroup.isNotEmpty)
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                        decoration: BoxDecoration(
                                          color: Colors.red.shade50,
                                          borderRadius: BorderRadius.circular(999),
                                          border: Border.all(color: Colors.red.shade200),
                                        ),
                                        child: Text(
                                          'Blood: ${person.bloodGroup}',
                                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Colors.red.shade800),
                                        ),
                                      ),
                                    if (person.isDeceased)
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                        decoration: BoxDecoration(
                                          color: Colors.blueGrey.shade900,
                                          borderRadius: BorderRadius.circular(999),
                                        ),
                                        child: Text(
                                          person.dateOfDeath != null && person.dateOfDeath!.isNotEmpty
                                              ? 'Late / Deceased • ${person.dateOfDeath}'
                                              : 'Late / Deceased',
                                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Colors.white),
                                        ),
                                      ),
                                  ],
                                ),
                              ],
                              if (person.genderDisplay.isNotEmpty)
                                Text(
                                  'Gender: ${person.genderDisplay}${!dash.canEdit ? " • Read-only Shared" : ""}',
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                              if (person.spouseDisplay.isNotEmpty) Text('Spouse: ${person.spouseDisplay}'),
                              if (person.siblingNames.isNotEmpty)
                                Text('Siblings: ${person.siblingNames.join(", ")}'),
                              if (person.phone.isNotEmpty) Text('Phone: ${person.phone}'),
                              if (person.birthPlace.isNotEmpty) Text('Birth Place: ${person.birthPlace}'),
                              if (person.livingPlace.isNotEmpty) Text('Living Place: ${person.livingPlace}'),
                              if (person.fatherDisplay.isNotEmpty || person.motherDisplay.isNotEmpty)
                                Text(
                                  'Parents: ${person.fatherDisplay.isEmpty ? "-" : person.fatherDisplay} / ${person.motherDisplay.isEmpty ? "-" : person.motherDisplay}',
                                  style: Theme.of(context).textTheme.bodySmall,
                                ),
                            ],
                          ),
                        ),
                        if (dash.canEdit)
                          IconButton(
                            icon: const Icon(Icons.edit),
                            tooltip: 'Edit Profile',
                            onPressed: () async {
                              final ok = await showPersonFormSheet(
                                context,
                                service: widget.service,
                                choices: choices,
                                existing: person,
                                isOwnProfile: person.isOwnAccount,
                                people: _people,
                              );
                              if (ok) await loadData();
                            },
                          ),
                        if (dash.canEdit && !person.isOwnAccount && !person.isConnected)
                          IconButton(
                            icon: const Icon(Icons.key),
                            tooltip: 'Create Login for Member',
                            onPressed: () async {
                              final ok = await showCreateMemberLoginDialog(
                                context,
                                service: widget.service,
                                member: person,
                              );
                              if (ok) await loadData();
                            },
                          ),
                        if (dash.canEdit && !person.isOwnAccount && !person.isConnected)
                          IconButton(
                            icon: const Icon(Icons.swap_horiz),
                            tooltip: 'Hand Over to Login',
                            onPressed: () async {
                              final ok = await showHandoverCreateDialog(
                                context,
                                service: widget.service,
                                member: person,
                              );
                              if (ok) {
                                if (mounted) {
                                  setState(() => _selectedPersonId = null);
                                }
                                await loadData();
                              }
                            },
                          ),
                        IconButton(
                          icon: const Icon(Icons.archive_outlined),
                          tooltip: 'Export ZIP',
                          onPressed: () => openOrShareDocument(
                            context,
                            service: widget.service,
                            apiPath: '/api/people/${person.id}/export-zip/',
                            filename: 'family_digilocker_${person.id}.zip',
                            share: true,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        Expanded(
                          child: LinearProgressIndicator(
                            value: dash.checklistTotal > 0 ? dash.checklistDone / dash.checklistTotal : 0,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Text('${dash.checklistDone}/${dash.checklistTotal} docs'),
                      ],
                    ),
                    if (dash.expiringDocs.isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: Colors.red.shade50,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          'Expiry Alert: ${dash.expiringDocs.map((e) => "${e.label} (${e.expiryDate})").join(", ")}',
                          style: TextStyle(color: Colors.red.shade900, fontSize: 12),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
          TabBar(
            controller: _tabController,
            isScrollable: true,
            tabs: [
              Tab(text: 'IDs (${dash.identies.length})'),
              Tab(text: 'Jharsewa (${dash.jharsewa.length})'),
              Tab(text: 'Education (${dash.educations.length})'),
              Tab(text: 'Higher Edu (${dash.specials.length})'),
              Tab(text: 'Land (${dash.landRecords.length})'),
            ],
          ),
          Expanded(
            child: TabBarView(
              controller: _tabController,
              children: [
                _buildIdentiesTab(dash, choices, person.id),
                _buildJharsewaTab(dash, choices, person.id),
                _buildEducationTab(dash, choices, person.id),
                _buildSpecialTab(dash, choices, person.id),
                _buildLandTab(dash, choices, person.id),
              ],
            ),
          ),
        ],
      ),
    );
  }

  IconData _docIconForName(String? name) {
    final lower = (name ?? '').toLowerCase();
    if (lower.endsWith('.jpg') ||
        lower.endsWith('.jpeg') ||
        lower.endsWith('.png') ||
        lower.endsWith('.webp') ||
        lower.endsWith('.gif') ||
        lower.endsWith('.bmp')) {
      return Icons.image_outlined;
    }
    if (lower.endsWith('.pdf')) {
      return Icons.picture_as_pdf;
    }
    return Icons.description_outlined;
  }

  Widget _buildIdentiesTab(MemberDashboard dash, AppChoices choices, int personId) {
    return Stack(
      children: [
        ListView.builder(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 80),
          itemCount: dash.identies.length,
          itemBuilder: (_, i) {
            final item = dash.identies[i];
            final isMasked = item.maskedCertNo.isNotEmpty && item.maskedCertNo != item.certNo;
            final revealed = _revealedAadhaarIds.contains(item.id);
            final displayNo = isMasked && !revealed ? item.maskedCertNo : item.certNo;
            final docFilename = item.documentName ?? 'id_${item.id}';

            return Card(
              child: ListTile(
                title: Text(item.idTypeDisplay.isNotEmpty ? item.idTypeDisplay : item.idType),
                subtitle: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('No: $displayNo'),
                    if (item.expiryDate != null) Text('Expiry: ${item.expiryDate}'),
                    if (item.remark.isNotEmpty) Text('Note: ${item.remark}'),
                  ],
                ),
                trailing: Wrap(
                  spacing: 2,
                  children: [
                    if (isMasked)
                      IconButton(
                        icon: Icon(revealed ? Icons.visibility_off : Icons.visibility),
                        tooltip: revealed ? 'Hide ID number' : 'Reveal ID number',
                        onPressed: () => _toggleRevealAadhaar(item),
                      ),
                    if (item.documentUrl != null)
                      IconButton(
                        icon: Icon(_docIconForName(item.documentName)),
                        tooltip: 'View/Cache Doc',
                        onPressed: () => openOrShareDocument(
                          context,
                          service: widget.service,
                          apiPath: item.documentUrl!,
                          filename: docFilename,
                        ),
                      ),
                    PopupMenuButton<String>(
                      onSelected: (v) async {
                        if (v == 'edit') {
                          final ok = await showIdentyFormSheet(
                            context,
                            service: widget.service,
                            choices: choices,
                            personId: personId,
                            people: _people,
                            existing: item,
                          );
                          if (ok) await loadData();
                        } else if (v == 'move' && item.documentUrl != null) {
                          final ok = await showMoveDocumentSheet(
                            context,
                            service: widget.service,
                            choices: choices,
                            people: _people,
                            currentPersonId: personId,
                            sourceKind: 'identy',
                            sourceId: item.id,
                            sourceSlots: [
                              MoveSourceSlot(
                                field: 'idcard',
                                label: item.idTypeDisplay,
                                filename: item.documentName,
                              ),
                            ],
                            initialCertNo: item.certNo,
                            initialRemark: item.remark,
                          );
                          if (ok) await loadData();
                        } else if (v == 'share' && item.documentUrl != null) {
                          await openOrShareDocument(
                            context,
                            service: widget.service,
                            apiPath: item.documentUrl!,
                            filename: docFilename,
                            share: true,
                          );
                        } else if (v == 'delete') {
                          await _confirmDelete(item.idTypeDisplay, () => widget.service.deleteChildRecord('identies', item.id));
                        }
                      },
                      itemBuilder: (_) => [
                        if (dash.canEdit) const PopupMenuItem(value: 'edit', child: Text('Edit / Reassign')),
                        if (dash.canEdit && item.documentUrl != null)
                          const PopupMenuItem(value: 'move', child: Text('Move / Change Category')),
                        if (item.documentUrl != null) const PopupMenuItem(value: 'share', child: Text('Share Doc')),
                        if (dash.canEdit) const PopupMenuItem(value: 'delete', child: Text('Delete')),
                      ],
                    ),
                  ],
                ),
              ),
            );
          },
        ),
        if (dash.canEdit)
          Positioned(
            right: 16,
            bottom: 16,
            child: FloatingActionButton(
              heroTag: 'add_id',
              onPressed: () async {
                final ok = await showIdentyFormSheet(context, service: widget.service, choices: choices, personId: personId);
                if (ok) await loadData();
              },
              child: const Icon(Icons.add),
            ),
          ),
      ],
    );
  }

  Widget _buildJharsewaTab(MemberDashboard dash, AppChoices choices, int personId) {
    return Stack(
      children: [
        ListView.builder(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 80),
          itemCount: dash.jharsewa.length,
          itemBuilder: (_, i) {
            final item = dash.jharsewa[i];
            return Card(
              child: ListTile(
                title: Text(item.typeDisplay.isNotEmpty ? item.typeDisplay : item.type),
                subtitle: Text(
                  'Cert: ${item.certNo}\nIssued: ${item.dateOfIssue}${item.expiryDate != null ? " | Expiry: ${item.expiryDate}" : ""}',
                ),
                trailing: Wrap(
                  children: [
                    if (item.documentUrl != null)
                      IconButton(
                        icon: Icon(_docIconForName(item.documentName)),
                        onPressed: () => openOrShareDocument(
                          context,
                          service: widget.service,
                          apiPath: item.documentUrl!,
                          filename: item.documentName ?? 'jhar_${item.id}',
                        ),
                      ),
                    PopupMenuButton<String>(
                      onSelected: (v) async {
                        if (v == 'edit') {
                          final ok = await showJharsewaFormSheet(
                            context,
                            service: widget.service,
                            choices: choices,
                            personId: personId,
                            people: _people,
                            existing: item,
                          );
                          if (ok) await loadData();
                        } else if (v == 'move' && item.documentUrl != null) {
                          final ok = await showMoveDocumentSheet(
                            context,
                            service: widget.service,
                            choices: choices,
                            people: _people,
                            currentPersonId: personId,
                            sourceKind: 'jharsewa',
                            sourceId: item.id,
                            sourceSlots: [
                              MoveSourceSlot(
                                field: 'document',
                                label: item.typeDisplay,
                                filename: item.documentName,
                              ),
                            ],
                            initialCertNo: item.certNo,
                            initialTokenNo: item.tokenNo,
                            initialDateOfIssue: item.dateOfIssue,
                          );
                          if (ok) await loadData();
                        } else if (v == 'delete') {
                          await _confirmDelete(item.certNo, () => widget.service.deleteChildRecord('jharsewa', item.id));
                        }
                      },
                      itemBuilder: (_) => [
                        if (dash.canEdit) const PopupMenuItem(value: 'edit', child: Text('Edit / Reassign')),
                        if (dash.canEdit && item.documentUrl != null)
                          const PopupMenuItem(value: 'move', child: Text('Move / Change Category')),
                        if (dash.canEdit) const PopupMenuItem(value: 'delete', child: Text('Delete')),
                      ],
                    ),
                  ],
                ),
              ),
            );
          },
        ),
        if (dash.canEdit)
          Positioned(
            right: 16,
            bottom: 16,
            child: FloatingActionButton(
              heroTag: 'add_jhar',
              onPressed: () async {
                final ok = await showJharsewaFormSheet(context, service: widget.service, choices: choices, personId: personId);
                if (ok) await loadData();
              },
              child: const Icon(Icons.add),
            ),
          ),
      ],
    );
  }

  Widget _buildEducationTab(MemberDashboard dash, AppChoices choices, int personId) {
    return Stack(
      children: [
        ListView.builder(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 80),
          itemCount: dash.educations.length,
          itemBuilder: (_, i) {
            final item = dash.educations[i];
            return Card(
              child: ListTile(
                title: Text('${item.examPassedDisplay} (${item.boardDisplay})'),
                subtitle: Text('Roll: ${item.rollNo} | Score: ${item.scored} ${item.cgpaPercDisplay} | ${item.yearOfPass}'),
                trailing: PopupMenuButton<String>(
                  onSelected: (v) async {
                    final eduSlots = <MoveSourceSlot>[
                      if (item.marksheetUrl != null)
                        MoveSourceSlot(field: 'marksheet', label: 'Marksheet', filename: item.marksheetName),
                      if (item.passingUrl != null)
                        MoveSourceSlot(field: 'passing', label: 'Passing Certificate', filename: item.passingName),
                      if (item.admitUrl != null)
                        MoveSourceSlot(field: 'admit', label: 'Admit Card', filename: item.admitName),
                    ];
                    if (v == 'edit') {
                      final ok = await showEducationFormSheet(
                        context,
                        service: widget.service,
                        choices: choices,
                        personId: personId,
                        people: _people,
                        existing: item,
                      );
                      if (ok) await loadData();
                    } else if (v == 'move' && eduSlots.isNotEmpty) {
                      final ok = await showMoveDocumentSheet(
                        context,
                        service: widget.service,
                        choices: choices,
                        people: _people,
                        currentPersonId: personId,
                        sourceKind: 'education',
                        sourceId: item.id,
                        sourceSlots: eduSlots,
                        initialYearOfPass: item.yearOfPass,
                        initialRollNo: item.rollNo,
                        initialScored: item.scored,
                      );
                      if (ok) await loadData();
                    } else if (v == 'marksheet' && item.marksheetUrl != null) {
                      await openOrShareDocument(context, service: widget.service, apiPath: item.marksheetUrl!, filename: item.marksheetName ?? 'edu_marksheet_${item.id}');
                    } else if (v == 'passing' && item.passingUrl != null) {
                      await openOrShareDocument(context, service: widget.service, apiPath: item.passingUrl!, filename: item.passingName ?? 'edu_passing_${item.id}');
                    } else if (v == 'admit' && item.admitUrl != null) {
                      await openOrShareDocument(context, service: widget.service, apiPath: item.admitUrl!, filename: item.admitName ?? 'edu_admit_${item.id}');
                    } else if (v == 'delete') {
                      await _confirmDelete(item.examPassedDisplay, () => widget.service.deleteChildRecord('educations', item.id));
                    }
                  },
                  itemBuilder: (_) => [
                    if (item.marksheetUrl != null) const PopupMenuItem(value: 'marksheet', child: Text('View Marksheet')),
                    if (item.passingUrl != null) const PopupMenuItem(value: 'passing', child: Text('View Passing Cert')),
                    if (item.admitUrl != null) const PopupMenuItem(value: 'admit', child: Text('View Admit Card')),
                    if (dash.canEdit) const PopupMenuItem(value: 'edit', child: Text('Edit / Reassign')),
                    if (dash.canEdit && (item.marksheetUrl != null || item.passingUrl != null || item.admitUrl != null))
                      const PopupMenuItem(value: 'move', child: Text('Move / Change Category')),
                    if (dash.canEdit) const PopupMenuItem(value: 'delete', child: Text('Delete')),
                  ],
                ),
              ),
            );
          },
        ),
        if (dash.canEdit)
          Positioned(
            right: 16,
            bottom: 16,
            child: FloatingActionButton(
              heroTag: 'add_edu',
              onPressed: () async {
                final ok = await showEducationFormSheet(context, service: widget.service, choices: choices, personId: personId);
                if (ok) await loadData();
              },
              child: const Icon(Icons.add),
            ),
          ),
      ],
    );
  }

  Widget _buildSpecialTab(MemberDashboard dash, AppChoices choices, int personId) {
    return Stack(
      children: [
        ListView.builder(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 80),
          itemCount: dash.specials.length,
          itemBuilder: (_, i) {
            final item = dash.specials[i];
            final parts = <String>[
              'Score: ${item.scored} ${item.cgpaPercDisplay}',
              if (item.sgpa.isNotEmpty) item.sgpa,
              if (item.rollNo.isNotEmpty) 'Roll: ${item.rollNo}',
              if (item.regNo.isNotEmpty) 'Reg: ${item.regNo}',
              item.yearOfPass,
            ];
            return Card(
              child: ListTile(
                title: Text('${item.examPassedDisplay} — ${item.specialisation}'),
                subtitle: Text(parts.join(' | ')),
                trailing: PopupMenuButton<String>(
                  onSelected: (v) async {
                    final spSlots = <MoveSourceSlot>[
                      if (item.marksheetUrl != null)
                        MoveSourceSlot(field: 'marksheet', label: 'Marksheet', filename: item.marksheetName),
                      if (item.admitUrl != null)
                        MoveSourceSlot(field: 'admit', label: 'Admit Card', filename: item.admitName),
                    ];
                    if (v == 'edit') {
                      final ok = await showSpecialFormSheet(
                        context,
                        service: widget.service,
                        choices: choices,
                        personId: personId,
                        people: _people,
                        existing: item,
                      );
                      if (ok) await loadData();
                    } else if (v == 'move' && spSlots.isNotEmpty) {
                      final ok = await showMoveDocumentSheet(
                        context,
                        service: widget.service,
                        choices: choices,
                        people: _people,
                        currentPersonId: personId,
                        sourceKind: 'special',
                        sourceId: item.id,
                        sourceSlots: spSlots,
                        initialYearOfPass: item.yearOfPass,
                        initialScored: item.scored,
                        initialSpecialisation: item.specialisation,
                      );
                      if (ok) await loadData();
                    } else if (v == 'marksheet' && item.marksheetUrl != null) {
                      await openOrShareDocument(context, service: widget.service, apiPath: item.marksheetUrl!, filename: item.marksheetName ?? 'sp_marksheet_${item.id}');
                    } else if (v == 'admit' && item.admitUrl != null) {
                      await openOrShareDocument(context, service: widget.service, apiPath: item.admitUrl!, filename: item.admitName ?? 'sp_admit_${item.id}');
                    } else if (v == 'delete') {
                      await _confirmDelete(item.specialisation, () => widget.service.deleteChildRecord('specials', item.id));
                    }
                  },
                  itemBuilder: (_) => [
                    if (item.marksheetUrl != null) const PopupMenuItem(value: 'marksheet', child: Text('View Marksheet')),
                    if (item.admitUrl != null) const PopupMenuItem(value: 'admit', child: Text('View Admit Card')),
                    if (dash.canEdit) const PopupMenuItem(value: 'edit', child: Text('Edit / Reassign')),
                    if (dash.canEdit && (item.marksheetUrl != null || item.admitUrl != null))
                      const PopupMenuItem(value: 'move', child: Text('Move / Change Category')),
                    if (dash.canEdit) const PopupMenuItem(value: 'delete', child: Text('Delete')),
                  ],
                ),
              ),
            );
          },
        ),
        if (dash.canEdit)
          Positioned(
            right: 16,
            bottom: 16,
            child: FloatingActionButton(
              heroTag: 'add_sp',
              onPressed: () async {
                final ok = await showSpecialFormSheet(context, service: widget.service, choices: choices, personId: personId);
                if (ok) await loadData();
              },
              child: const Icon(Icons.add),
            ),
          ),
      ],
    );
  }

  Widget _buildLandTab(MemberDashboard dash, AppChoices choices, int personId) {
    return Stack(
      children: [
        ListView.builder(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 80),
          itemCount: dash.landRecords.length,
          itemBuilder: (_, i) {
            final item = dash.landRecords[i];
            final docFilename = item.documentName ?? 'land_${item.id}';
            final locParts = [item.district, item.anchal, item.mauza].where((s) => s.isNotEmpty).join(' / ');
            final plotParts = [
              if (item.khataNo.isNotEmpty) 'Khata: ${item.khataNo}',
              if (item.plotNo.isNotEmpty) 'Plot: ${item.plotNo}',
              if (item.area.isNotEmpty) item.area,
            ].join(' | ');
            final subtitleLines = <String>[
              if (locParts.isNotEmpty) locParts,
              if (plotParts.isNotEmpty) plotParts,
              if (item.recordedOwners.isNotEmpty) 'Raiyats: ${item.recordedOwners}',
              if (item.ownerSummary.isNotEmpty)
                item.ownerSummary.map((s) => '${s.holder}: ${s.plotCount} (${s.totalAcres} ac)').join(' | '),
              if (item.receiptOrRef.isNotEmpty) 'Ref: ${item.receiptOrRef}',
              if (item.recordDate != null && item.recordDate!.isNotEmpty) 'Date: ${item.recordDate}',
              if (item.remark.isNotEmpty) item.remark,
            ];
            return Card(
              child: ListTile(
                onTap: item.plots.isNotEmpty || item.relatedMapUrl != null
                    ? () => _showLandPlotsSheet(item, personId: personId)
                    : null,
                title: Text(item.docTypeDisplay.isNotEmpty ? item.docTypeDisplay : item.docType),
                subtitle: subtitleLines.isNotEmpty ? Text(subtitleLines.join('\n')) : null,
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    if (item.plots.isNotEmpty)
                      IconButton(
                        tooltip: 'Plot Breakdown',
                        icon: const Icon(Icons.table_chart_outlined),
                        onPressed: () => _showLandPlotsSheet(item, personId: personId),
                      ),
                    if (item.relatedMapUrl != null)
                      IconButton(
                        tooltip: 'Open Naksha (Map)',
                        icon: const Icon(Icons.map_outlined),
                        onPressed: () => openOrShareDocument(
                          context,
                          service: widget.service,
                          apiPath: item.relatedMapUrl!,
                          filename: item.relatedMapName ?? 'naksha_${item.id}.pdf',
                        ),
                      ),
                    if (item.documentUrl != null)
                      IconButton(
                        icon: Icon(_docIconForName(docFilename)),
                        onPressed: () => openOrShareDocument(
                          context,
                          service: widget.service,
                          apiPath: item.documentUrl!,
                          filename: docFilename,
                        ),
                      ),
                    PopupMenuButton<String>(
                      onSelected: (v) async {
                        if (v == 'edit') {
                          final ok = await showLandRecordFormSheet(
                            context,
                            service: widget.service,
                            choices: choices,
                            personId: personId,
                            people: _people,
                            existing: item,
                          );
                          if (ok) await loadData();
                        } else if (v == 'move' && item.documentUrl != null) {
                          final ok = await showMoveDocumentSheet(
                            context,
                            service: widget.service,
                            choices: choices,
                            people: _people,
                            currentPersonId: personId,
                            sourceKind: 'land',
                            sourceId: item.id,
                            sourceSlots: [
                              MoveSourceSlot(
                                field: 'document',
                                label: 'Land Document',
                                filename: item.documentName ?? docFilename,
                              ),
                            ],
                            initialCertNo: item.receiptOrRef,
                            initialRemark: item.remark,
                          );
                          if (ok) await loadData();
                        } else if (v == 'delete') {
                          await _confirmDelete(
                            item.docTypeDisplay.isNotEmpty ? item.docTypeDisplay : 'Land Record',
                            () => widget.service.deleteChildRecord('land-records', item.id),
                          );
                        }
                      },
                      itemBuilder: (_) => [
                        if (dash.canEdit) const PopupMenuItem(value: 'edit', child: Text('Edit / Reassign')),
                        if (dash.canEdit && item.documentUrl != null)
                          const PopupMenuItem(value: 'move', child: Text('Move / Change Category')),
                        if (dash.canEdit) const PopupMenuItem(value: 'delete', child: Text('Delete')),
                      ],
                    ),
                  ],
                ),
              ),
            );
          },
        ),
        if (dash.canEdit)
          Positioned(
            right: 16,
            bottom: 16,
            child: FloatingActionButton(
              heroTag: 'add_land',
              onPressed: () async {
                final ok = await showLandRecordFormSheet(
                  context,
                  service: widget.service,
                  choices: choices,
                  personId: personId,
                );
                if (ok) await loadData();
              },
              child: const Icon(Icons.add),
            ),
          ),
      ],
    );
  }

  Future<void> _showLandPlotsSheet(LandRecordItem item, {int? personId}) async {
    var selectedHolder = '';
    if (personId != null) {
      for (final s in item.ownerSummary) {
        if (s.personId == personId) {
          selectedHolder = s.holder;
          break;
        }
      }
    }
    var search = '';
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) {
          final filtered = item.plots.where((p) {
            if (selectedHolder.isNotEmpty && p.possessionHolder.toLowerCase() != selectedHolder.toLowerCase()) {
              return false;
            }
            if (search.isNotEmpty) {
              final q = search.toLowerCase();
              return p.plotNo.toLowerCase().contains(q) ||
                  p.landName.toLowerCase().contains(q) ||
                  p.landClass.toLowerCase().contains(q) ||
                  p.possessionHolder.toLowerCase().contains(q);
            }
            return true;
          }).toList();

          return DraggableScrollableSheet(
            expand: false,
            initialChildSize: 0.85,
            maxChildSize: 0.95,
            builder: (_, scrollCtrl) => Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${item.docTypeDisplay} (${item.plots.length} Plots)',
                          style: Theme.of(ctx).textTheme.titleMedium,
                        ),
                      ),
                      if (item.relatedMapUrl != null)
                        TextButton.icon(
                          onPressed: () => openOrShareDocument(
                            context,
                            service: widget.service,
                            apiPath: item.relatedMapUrl!,
                            filename: item.relatedMapName ?? 'naksha.pdf',
                          ),
                          icon: const Icon(Icons.map_outlined),
                          label: const Text('Naksha'),
                        ),
                    ],
                  ),
                  if (item.recordedOwners.isNotEmpty)
                    Text('Raiyats: ${item.recordedOwners}', style: Theme.of(ctx).textTheme.bodySmall),
                  const SizedBox(height: 8),
                  if (item.ownerSummary.isNotEmpty)
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Row(
                        children: [
                          Padding(
                            padding: const EdgeInsets.only(right: 6),
                            child: ChoiceChip(
                              label: Text('All (${item.plots.length})'),
                              selected: selectedHolder.isEmpty,
                              onSelected: (_) => setModalState(() => selectedHolder = ''),
                            ),
                          ),
                          ...item.ownerSummary.map(
                            (s) => Padding(
                              padding: const EdgeInsets.only(right: 6),
                              child: ChoiceChip(
                                label: Text('${s.holder}: ${s.plotCount} (${s.totalAcres} ac)'),
                                selected: selectedHolder == s.holder,
                                onSelected: (_) => setModalState(
                                  () => selectedHolder = selectedHolder == s.holder ? '' : s.holder,
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  const SizedBox(height: 8),
                  TextField(
                    decoration: const InputDecoration(
                      prefixIcon: Icon(Icons.search),
                      hintText: 'Search plot no, land name, owner...',
                      isDense: true,
                      border: OutlineInputBorder(),
                    ),
                    onChanged: (v) => setModalState(() => search = v.trim()),
                  ),
                  const SizedBox(height: 8),
                  Expanded(
                    child: ListView.builder(
                      controller: scrollCtrl,
                      itemCount: filtered.length,
                      itemBuilder: (_, idx) {
                        final p = filtered[idx];
                        return Card(
                          child: ListTile(
                            dense: true,
                            title: Text('Plot ${p.plotNo} — ${p.landName} (${p.areaText})'),
                            subtitle: Text(
                              [
                                p.landClass,
                                'Possession: ${p.possessionHolder}',
                                if (p.boundaries.isNotEmpty) p.boundaries,
                                if (p.notes.isNotEmpty) p.notes,
                              ].where((s) => s.isNotEmpty).join(' | '),
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
