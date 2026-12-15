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
    final candidates = tree.accessiblePeople.where((m) => m.id != p.id && m.canEdit).toList();
    String? role;
    if (p.gender == 'female' || p.relation == 'mother' || p.relation == 'wife' || p.relation == 'daughter' || p.relation == 'sister') {
      role = 'mother';
    } else if (p.gender == 'male' || p.relation == 'father' || p.relation == 'husband' || p.relation == 'son' || p.relation == 'brother') {
      role = 'father';
    }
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
                  hint: const Text('Select Father or Mother'),
                  decoration: const InputDecoration(
                    labelText: 'Role as Parent *',
                    border: OutlineInputBorder(),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'father', child: Text('Father (Male)')),
                    DropdownMenuItem(value: 'mother', child: Text('Mother (Female)')),
                  ],
                  onChanged: saving ? null : (v) => setDlgState(() => role = v),
                ),
                const SizedBox(height: 12),
                const Text('Link Related Children:', style: TextStyle(fontWeight: FontWeight.w600)),
                const SizedBox(height: 4),
                if (candidates.isEmpty)
                  const Text('No other editable family members yet. Add members first to link as children.')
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
              onPressed: (saving || role == null)
                  ? null
                  : () async {
                      setDlgState(() => saving = true);
                      try {
                        await widget.service.convertPersonToParent(
                          p.id,
                          role: role!,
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

  void _focusOn(int id) {
    setState(() => _focusPersonId = id);
    _load();
  }

  Widget _tierHeader(String text) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Text(
        text.toUpperCase(),
        style: TextStyle(
          fontSize: 11,
          fontWeight: FontWeight.w700,
          letterSpacing: 0.9,
          color: Colors.blueGrey.shade600,
        ),
      ),
    );
  }

  Widget _marriageBridge() {
    return SizedBox(
      width: 34,
      child: Stack(
        alignment: Alignment.center,
        children: [
          Container(height: 2, color: Colors.blueGrey.shade300),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: Colors.pink.shade200),
            ),
            child: const Icon(Icons.favorite, size: 12, color: Colors.pink),
          ),
        ],
      ),
    );
  }

  Widget _verticalStem({double height = 22}) {
    return Container(width: 2, height: height, color: Colors.blueGrey.shade300);
  }

  Widget _personTreeNode(
    PersonModel m, {
    String? roleLabel,
    bool isFocus = false,
  }) {
    final isMale = m.gender == 'male';
    final isFemale = m.gender == 'female';
    final borderColor = isFocus
        ? Colors.amber.shade700
        : (isMale ? Colors.blue.shade500 : (isFemale ? Colors.pink.shade400 : Colors.blueGrey.shade400));
    final tintColor = isMale
        ? Colors.blue.shade50
        : (isFemale ? Colors.pink.shade50 : Colors.blueGrey.shade50);
    final accentColor = isMale
        ? Colors.blue.shade700
        : (isFemale ? Colors.pink.shade700 : Colors.blueGrey.shade700);
    final name = m.name.isNotEmpty ? m.name : 'Member #${m.id}';
    final role = (roleLabel != null && roleLabel.isNotEmpty)
        ? roleLabel
        : (m.connectionRelationDisplay.isNotEmpty ? m.connectionRelationDisplay : m.relationDisplay);

    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: isFocus ? null : () => _focusOn(m.id),
      child: Container(
        width: 162,
        padding: const EdgeInsets.all(10),
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [tintColor, Colors.white],
            stops: const [0.0, 0.55],
          ),
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: borderColor, width: isFocus ? 2.6 : 1.8),
          boxShadow: [
            BoxShadow(
              color: isFocus ? Colors.amber.withOpacity(0.28) : Colors.black.withOpacity(0.06),
              blurRadius: isFocus ? 10 : 6,
              offset: const Offset(0, 3),
            ),
          ],
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                  decoration: BoxDecoration(
                    color: accentColor,
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(
                        isMale ? Icons.male : (isFemale ? Icons.female : Icons.person),
                        size: 12,
                        color: Colors.white,
                      ),
                      const SizedBox(width: 2),
                      Text(
                        isMale ? 'Male' : (isFemale ? 'Female' : (m.genderDisplay.isNotEmpty ? m.genderDisplay : 'Member')),
                        style: const TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.w700),
                      ),
                    ],
                  ),
                ),
                if (role.isNotEmpty)
                  Flexible(
                    child: Container(
                      margin: const EdgeInsets.only(left: 4),
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(
                        color: Colors.blueGrey.shade100,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: Text(
                        role,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: Colors.blueGrey.shade900),
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            CircleAvatar(
              radius: 20,
              backgroundColor: tintColor,
              foregroundColor: accentColor,
              child: Text(
                name[0].toUpperCase(),
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 17),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              name,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
            ),
            if (m.dob != null && m.dob!.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text(
                  'DOB: ${m.dob}',
                  style: TextStyle(fontSize: 10, color: Colors.blueGrey.shade600),
                ),
              ),
            if (m.isConnected)
              Container(
                margin: const EdgeInsets.only(top: 4),
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: Colors.teal.shade50,
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: Colors.teal.shade200),
                ),
                child: Text(
                  '@${m.connectedUsername}',
                  style: TextStyle(fontSize: 9.5, fontWeight: FontWeight.w600, color: Colors.teal.shade800),
                ),
              ),
            const SizedBox(height: 6),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                if (!isFocus)
                  OutlinedButton(
                    style: OutlinedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                      minimumSize: Size.zero,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    onPressed: () => _focusOn(m.id),
                    child: const Text('Focus', style: TextStyle(fontSize: 11)),
                  ),
                if (!isFocus && m.canViewDocs) const SizedBox(width: 6),
                if (m.canViewDocs)
                  FilledButton.tonal(
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                      minimumSize: Size.zero,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    onPressed: () => widget.onOpenMember(m.id),
                    child: const Text('Docs', style: TextStyle(fontSize: 11)),
                  )
                else
                  Text(
                    'Tree Only',
                    style: TextStyle(fontSize: 10, color: Colors.blueGrey.shade500),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _placeholderTreeNode({
    required String role,
    required String title,
    required bool male,
    ParentRef? convertibleParent,
    String convertRelation = '',
  }) {
    final accent = male ? Colors.blue.shade600 : Colors.pink.shade500;
    return Container(
      width: 158,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Colors.white.withOpacity(0.85),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: accent.withOpacity(0.55), width: 1.4),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Icon(male ? Icons.male : Icons.female, size: 16, color: accent),
              Text(role, style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: accent)),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            title,
            textAlign: TextAlign.center,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(
              fontWeight: FontWeight.w600,
              fontSize: 12.5,
              color: convertibleParent != null ? Colors.black87 : Colors.blueGrey.shade500,
            ),
          ),
          if (convertibleParent != null) ...[
            const SizedBox(height: 6),
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                minimumSize: Size.zero,
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
              onPressed: () => _convertParentToPerson(convertibleParent, relation: convertRelation),
              icon: const Icon(Icons.person_add, size: 13),
              label: const Text('Convert', style: TextStyle(fontSize: 11)),
            ),
          ],
        ],
      ),
    );
  }

  Widget _branchRow(List<Widget> items) {
    if (items.isEmpty) return const SizedBox.shrink();
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (items.length > 1)
          SizedBox(
            height: 18,
            width: items.length * 172.0,
            child: CustomPaint(painter: _TreeBranchPainter(count: items.length)),
          )
        else
          _verticalStem(height: 16),
        Row(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (var i = 0; i < items.length; i++) ...[
              if (i > 0) const SizedBox(width: 14),
              items[i],
            ],
          ],
        ),
      ],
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
    final pgf = tree.grandparents['paternal_grandfather'];
    final pgm = tree.grandparents['paternal_grandmother'];
    final mgf = tree.grandparents['maternal_grandfather'];
    final mgm = tree.grandparents['maternal_grandmother'];
    final hasGrandparents = pgf != null || pgm != null || mgf != null || mgm != null;

    final currentGenItems = <Widget>[
      Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          _personTreeNode(p, isFocus: true),
          _marriageBridge(),
          if (tree.spouse != null)
            _personTreeNode(tree.spouse!, roleLabel: 'Spouse')
          else
            _placeholderTreeNode(
              role: 'Spouse',
              title: 'No spouse linked',
              male: p.gender == 'female',
            ),
        ],
      ),
      for (final sib in tree.siblings)
        _personTreeNode(sib, roleLabel: sib.relationDisplay.isNotEmpty ? sib.relationDisplay : 'Sibling'),
    ];

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          if (tree.accessiblePeople.isNotEmpty)
            DropdownButtonFormField<int>(
              value: tree.accessiblePeople.any((e) => e.id == p.id) ? p.id : tree.accessiblePeople.first.id,
              decoration: const InputDecoration(labelText: 'Focus Member', border: OutlineInputBorder()),
              items: tree.accessiblePeople
                  .map((m) => DropdownMenuItem<int>(
                        value: m.id,
                        child: Text(
                          '${m.name.isNotEmpty ? m.name : "Member #${m.id}"}'
                          '${m.genderDisplay.isNotEmpty ? " (${m.genderDisplay})" : ""}',
                        ),
                      ))
                  .toList(),
              onChanged: (id) {
                if (id != null) _focusOn(id);
              },
            ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              Chip(
                avatar: Icon(Icons.male, size: 16, color: Colors.blue.shade700),
                label: const Text('Male'),
                backgroundColor: Colors.blue.shade50,
              ),
              Chip(
                avatar: Icon(Icons.female, size: 16, color: Colors.pink.shade700),
                label: const Text('Female'),
                backgroundColor: Colors.pink.shade50,
              ),
              if (p.canEdit)
                ActionChip(
                  avatar: const Icon(Icons.escalator_warning, size: 16),
                  label: const Text('Convert to Parent / Link Children'),
                  onPressed: () => _showConvertPersonToParentDialog(tree),
                ),
            ],
          ),
          const SizedBox(height: 10),
          Container(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Colors.blueGrey.shade50, Colors.grey.shade100],
              ),
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: Colors.blueGrey.shade200),
            ),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (hasGrandparents) ...[
                    _tierHeader('Grandparents'),
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        if (pgf != null || pgm != null) ...[
                          if (pgf != null) _personTreeNode(pgf, roleLabel: 'Paternal GF'),
                          if (pgf != null && pgm != null) _marriageBridge(),
                          if (pgm != null) _personTreeNode(pgm, roleLabel: 'Paternal GM'),
                        ],
                        if ((pgf != null || pgm != null) && (mgf != null || mgm != null))
                          const SizedBox(width: 24),
                        if (mgf != null || mgm != null) ...[
                          if (mgf != null) _personTreeNode(mgf, roleLabel: 'Maternal GF'),
                          if (mgf != null && mgm != null) _marriageBridge(),
                          if (mgm != null) _personTreeNode(mgm, roleLabel: 'Maternal GM'),
                        ],
                      ],
                    ),
                    _verticalStem(),
                  ],
                  _tierHeader(
                    (tree.spouseFatherPerson != null || tree.spouseMotherPerson != null)
                        ? "Parents & Spouse's Parents"
                        : 'Parents',
                  ),
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (tree.fatherPerson != null)
                        _personTreeNode(tree.fatherPerson!, roleLabel: 'Father')
                      else
                        _placeholderTreeNode(
                          role: 'Father',
                          title: p.fatherDisplay.isNotEmpty ? p.fatherDisplay : 'Not set',
                          male: true,
                          convertibleParent: tree.fatherParent,
                          convertRelation: 'father',
                        ),
                      _marriageBridge(),
                      if (tree.motherPerson != null)
                        _personTreeNode(tree.motherPerson!, roleLabel: 'Mother')
                      else
                        _placeholderTreeNode(
                          role: 'Mother',
                          title: p.motherDisplay.isNotEmpty ? p.motherDisplay : 'Not set',
                          male: false,
                          convertibleParent: tree.motherParent,
                          convertRelation: 'mother',
                        ),
                      if (tree.spouseFatherPerson != null || tree.spouseMotherPerson != null) ...[
                        const SizedBox(width: 22),
                        if (tree.spouseFatherPerson != null)
                          _personTreeNode(tree.spouseFatherPerson!, roleLabel: 'Spouse Father'),
                        if (tree.spouseFatherPerson != null && tree.spouseMotherPerson != null)
                          _marriageBridge(),
                        if (tree.spouseMotherPerson != null)
                          _personTreeNode(tree.spouseMotherPerson!, roleLabel: 'Spouse Mother'),
                      ],
                    ],
                  ),
                  _verticalStem(),
                  _tierHeader('Selected Member, Spouse & Siblings'),
                  _branchRow(currentGenItems),
                  _verticalStem(),
                  _tierHeader('Children (${tree.children.length})'),
                  if (tree.children.isEmpty)
                    _placeholderTreeNode(
                      role: 'Children',
                      title: 'No children linked yet',
                      male: true,
                    )
                  else
                    _branchRow(
                      tree.children
                          .map((c) => _personTreeNode(
                                c,
                                roleLabel: c.relationDisplay.isNotEmpty ? c.relationDisplay : 'Child',
                              ))
                          .toList(),
                    ),
                ],
              ),
            ),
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

class _TreeBranchPainter extends CustomPainter {
  final int count;

  _TreeBranchPainter({required this.count});

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = Colors.blueGrey.shade300
      ..strokeWidth = 2
      ..style = PaintingStyle.stroke;

    final midY = size.height / 2;
    canvas.drawLine(Offset(size.width / 2, 0), Offset(size.width / 2, midY), paint);

    if (count > 1) {
      final firstX = size.width / (count * 2);
      final lastX = size.width - firstX;
      canvas.drawLine(Offset(firstX, midY), Offset(lastX, midY), paint);
      for (var i = 0; i < count; i++) {
        final x = firstX + (i * (lastX - firstX) / (count - 1));
        canvas.drawLine(Offset(x, midY), Offset(x, size.height), paint);
      }
    }
  }

  @override
  bool shouldRepaint(covariant _TreeBranchPainter oldDelegate) => oldDelegate.count != count;
}
