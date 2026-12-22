import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:webview_flutter/webview_flutter.dart';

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
  FamilyChartData? _chart;
  bool _loading = true;
  String? _error;

  bool _butterflyMode = true;
  bool _webViewSupported = false;
  bool _webAssetLoaded = false;
  WebViewController? _webController;
  String? _pendingChartPayload;

  int? _ancestryDepth = 2;
  int? _progenyDepth = 2;
  bool _showSiblings = true;
  String _searchQuery = '';

  String _selName = '';
  String _selKinship = '';
  String _selMeta = '';
  int? _selPersonId;
  bool _selCanViewDocs = false;

  @override
  void initState() {
    super.initState();
    _initWebView();
    _load();
  }

  void _initWebView() {
    try {
      final ctrl = WebViewController()
        ..setJavaScriptMode(JavaScriptMode.unrestricted)
        ..setBackgroundColor(const Color(0xFFF1F5F9))
        ..addJavaScriptChannel(
          'FamilyChartChannel',
          onMessageReceived: (JavaScriptMessage msg) {
            try {
              final data = jsonDecode(msg.message) as Map<String, dynamic>;
              if (!mounted) return;
              setState(() {
                final isDec = data['is_deceased'] == true;
                final rawName = (data['name'] ?? '').toString();
                _selName = isDec && rawName.isNotEmpty ? 'Late $rawName' : rawName;
                _selKinship = (data['kinship'] ?? '').toString();
                final parts = <String>[];
                final bg = (data['blood_group'] ?? '').toString();
                if (bg.isNotEmpty) parts.add('Blood: $bg');
                final bday = (data['birthday'] ?? '').toString();
                final deathYear = (data['death_year'] ?? '').toString();
                final dod = (data['date_of_death'] ?? '').toString();
                if (isDec) {
                  if (bday.isNotEmpty && deathYear.isNotEmpty) {
                    parts.add('$bday – $deathYear (Late)');
                  } else if (dod.isNotEmpty) {
                    parts.add('Late • Died $dod');
                  } else {
                    parts.add('Late / Deceased');
                  }
                } else if (bday.isNotEmpty) {
                  parts.add('Born: $bday');
                }
                final birthPlace = (data['birth_place'] ?? '').toString();
                if (birthPlace.isNotEmpty) parts.add('Birth: $birthPlace');
                final livingPlace = (data['living_place'] ?? '').toString();
                if (livingPlace.isNotEmpty) parts.add('Living: $livingPlace');
                _selMeta = parts.isNotEmpty ? parts.join(' • ') : 'Tap any card to center tree';
                _selPersonId = int.tryParse((data['id'] ?? '').toString());
                _selCanViewDocs = data['can_view_docs'] == true;
              });
            } catch (_) {}
          },
        )
        ..setNavigationDelegate(
          NavigationDelegate(
            onPageFinished: (_) {
              _webAssetLoaded = true;
              if (_pendingChartPayload != null) {
                _pushChartToWebView(_pendingChartPayload!);
              }
            },
          ),
        );
      ctrl.loadFlutterAsset('assets/family_chart/chart.html');
      _webController = ctrl;
      _webViewSupported = true;
    } catch (_) {
      _webViewSupported = false;
      _butterflyMode = false;
    }
  }

  Future<void> _pushChartToWebView(String jsonPayload) async {
    _pendingChartPayload = jsonPayload;
    final ctrl = _webController;
    if (ctrl == null || !_webAssetLoaded) return;
    final encodedArg = jsonEncode(jsonPayload);
    try {
      await ctrl.runJavaScript('window.renderFamilyChart($encodedArg);');
    } catch (_) {}
  }

  Future<String> _prepareChartPayloadWithAvatars(FamilyChartData chartData) async {
    final nodesRaw = (chartData.rawJson['nodes'] as List<dynamic>? ?? [])
        .map((e) => Map<String, dynamic>.from(e as Map))
        .toList();

    await Future.wait(
      nodesRaw.map((node) async {
        final photoUrl = (node['photo_url'] ?? '').toString();
        if (photoUrl.isEmpty || photoUrl.startsWith('data:')) return;
        try {
          final bytes = await widget.service.api.getBytes(photoUrl);
          if (bytes.isNotEmpty && bytes.length < 400000) {
            final b64 = base64Encode(bytes);
            final dataUri = 'data:image/jpeg;base64,$b64';
            node['photo_url'] = dataUri;
            final d = Map<String, dynamic>.from((node['data'] as Map?) ?? {});
            d['avatar'] = dataUri;
            node['data'] = d;
          }
        } catch (_) {}
      }),
    );

    final enriched = {
      ...chartData.rawJson,
      'nodes': nodesRaw,
    };
    return jsonEncode(enriched);
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.service.fetchFamilyTree(personId: _focusPersonId),
        widget.service.fetchFamilyTreeChart(personId: _focusPersonId).catchError(
              (_) => const FamilyChartData(mainId: '', nodes: []),
            ),
      ]);
      final tree = results[0] as FamilyTreeData;
      final chart = results[1] as FamilyChartData;
      if (!mounted) return;
      setState(() {
        _tree = tree;
        _chart = chart;
        _selPersonId = tree.person.id;
        _selName = tree.person.name.isNotEmpty ? tree.person.name : 'Member #${tree.person.id}';
        _selKinship = tree.person.relationDisplay.isNotEmpty ? tree.person.relationDisplay : 'Center';
        _selCanViewDocs = tree.person.canViewDocs;
        _loading = false;
      });
      if (_webViewSupported && chart.nodes.isNotEmpty) {
        final payloadJson = await _prepareChartPayloadWithAvatars(chart);
        if (mounted) {
          await _pushChartToWebView(payloadJson);
        }
      }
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
    final isDeceased = m.isDeceased;
    final borderColor = isFocus
        ? Colors.amber.shade700
        : (isDeceased
            ? Colors.blueGrey.shade700
            : (isMale ? Colors.blue.shade500 : (isFemale ? Colors.pink.shade400 : Colors.blueGrey.shade400)));
    final tintColor = isDeceased
        ? Colors.blueGrey.shade100
        : (isMale
            ? Colors.blue.shade50
            : (isFemale ? Colors.pink.shade50 : Colors.blueGrey.shade50));
    final accentColor = isDeceased
        ? Colors.blueGrey.shade800
        : (isMale
            ? Colors.blue.shade700
            : (isFemale ? Colors.pink.shade700 : Colors.blueGrey.shade700));
    final name = m.name.isNotEmpty ? m.name : 'Member #${m.id}';
    final displayTitle = isDeceased ? 'Late $name' : name;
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
            if (isDeceased || m.bloodGroup.isNotEmpty) ...[
              const SizedBox(height: 5),
              Wrap(
                alignment: WrapAlignment.center,
                spacing: 4,
                runSpacing: 4,
                children: [
                  if (isDeceased)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                      decoration: BoxDecoration(
                        color: Colors.blueGrey.shade900,
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: const Text(
                        'Late / Deceased',
                        style: TextStyle(color: Colors.white, fontSize: 9.5, fontWeight: FontWeight.w700),
                      ),
                    ),
                  if (m.bloodGroup.isNotEmpty)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                      decoration: BoxDecoration(
                        color: Colors.red.shade50,
                        borderRadius: BorderRadius.circular(999),
                        border: Border.all(color: Colors.red.shade200),
                      ),
                      child: Text(
                        m.bloodGroup,
                        style: TextStyle(color: Colors.red.shade800, fontSize: 9.5, fontWeight: FontWeight.w700),
                      ),
                    ),
                ],
              ),
            ],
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
              displayTitle,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
            ),
            if (isDeceased && (m.dateOfDeath != null && m.dateOfDeath!.isNotEmpty))
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text(
                  'Died: ${m.dateOfDeath}',
                  style: TextStyle(fontSize: 10, color: Colors.blueGrey.shade700),
                ),
              )
            else if (m.dob != null && m.dob!.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text(
                  isDeceased ? 'Born: ${m.dob} (Late)' : 'DOB: ${m.dob}',
                  style: TextStyle(fontSize: 10, color: Colors.blueGrey.shade600),
                ),
              ),
            if (m.livingPlace.isNotEmpty || m.birthPlace.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 2),
                child: Text(
                  m.livingPlace.isNotEmpty ? m.livingPlace : m.birthPlace,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 9.5, color: Colors.blueGrey.shade600),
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

  Widget _coupleGroupBox(String tag, Widget child) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white.withOpacity(0.75),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: Colors.blueGrey.shade300),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Text(
              tag.toUpperCase(),
              style: TextStyle(
                fontSize: 9.5,
                fontWeight: FontWeight.w700,
                letterSpacing: 0.7,
                color: Colors.blueGrey.shade700,
              ),
            ),
          ),
          child,
        ],
      ),
    );
  }

  Widget _branchRow(List<Widget> items) {
    if (items.isEmpty) return const SizedBox.shrink();
    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (var i = 0; i < items.length; i++)
          IntrinsicWidth(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                SizedBox(
                  height: 18,
                  width: double.infinity,
                  child: CustomPaint(
                    painter: _BranchItemConnectorPainter(
                      isFirst: i == 0,
                      isLast: i == items.length - 1,
                    ),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 7),
                  child: items[i],
                ),
              ],
            ),
          ),
      ],
    );
  }

  Widget _buildChildSubtree(ChildFamily cf) {
    final childCard = cf.spouse != null
        ? _coupleGroupBox(
            cf.children.isNotEmpty ? 'Parents' : 'Couple',
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                _personTreeNode(
                  cf.person,
                  roleLabel: cf.person.relationDisplay.isNotEmpty ? cf.person.relationDisplay : 'Child',
                ),
                _marriageBridge(),
                _personTreeNode(cf.spouse!, roleLabel: 'Spouse'),
              ],
            ),
          )
        : _personTreeNode(
            cf.person,
            roleLabel: cf.person.relationDisplay.isNotEmpty ? cf.person.relationDisplay : 'Child',
          );

    if (cf.children.isEmpty) return childCard;

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        childCard,
        _verticalStem(height: 18),
        _tierHeader('Children (${cf.children.length})'),
        _branchRow(
          cf.children
              .map(
                (gc) => _personTreeNode(
                  gc,
                  roleLabel: gc.relationDisplay.isNotEmpty ? gc.relationDisplay : 'Grandchild',
                ),
              )
              .toList(),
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
    final childFamilies = tree.childFamilies.isNotEmpty
        ? tree.childFamilies
        : tree.children.map((c) => ChildFamily(person: c)).toList();

    final focusCoupleWidget = tree.spouse != null
        ? _coupleGroupBox(
            childFamilies.isNotEmpty ? 'Parents & Selected' : 'Selected Couple',
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                _personTreeNode(p, isFocus: true),
                _marriageBridge(),
                _personTreeNode(tree.spouse!, roleLabel: 'Spouse'),
              ],
            ),
          )
        : _personTreeNode(p, isFocus: true);

    final focusSubtree = Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        focusCoupleWidget,
        _verticalStem(height: 18),
        _tierHeader(
          'Children of ${p.name.isNotEmpty ? p.name : "Member"}'
          '${tree.spouse != null && tree.spouse!.name.isNotEmpty ? " & ${tree.spouse!.name}" : ""} (${childFamilies.length})',
        ),
        if (childFamilies.isEmpty)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: Colors.blueGrey.shade200),
            ),
            child: Text(
              'No children linked yet',
              style: TextStyle(fontSize: 11.5, color: Colors.blueGrey.shade600),
            ),
          )
        else
          _branchRow(childFamilies.map(_buildChildSubtree).toList()),
      ],
    );

    final currentGenItems = <Widget>[
      focusSubtree,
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
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (_webViewSupported && (_chart?.nodes.isNotEmpty ?? false)) ...[
                ChoiceChip(
                  avatar: const Icon(Icons.account_tree, size: 16),
                  label: const Text('Butterfly Graph'),
                  selected: _butterflyMode,
                  onSelected: (_) => setState(() => _butterflyMode = true),
                ),
                ChoiceChip(
                  avatar: const Icon(Icons.view_agenda_outlined, size: 16),
                  label: const Text('Tier Cards'),
                  selected: !_butterflyMode,
                  onSelected: (_) => setState(() => _butterflyMode = false),
                ),
              ],
              Chip(
                avatar: Icon(Icons.male, size: 16, color: Colors.blue.shade700),
                label: const Text('Husband Side'),
                backgroundColor: Colors.blue.shade50,
              ),
              Chip(
                avatar: Icon(Icons.female, size: 16, color: Colors.pink.shade700),
                label: const Text('Wife Side'),
                backgroundColor: Colors.pink.shade50,
              ),
              Chip(
                avatar: Icon(Icons.south, size: 16, color: Colors.green.shade700),
                label: const Text('Descendants'),
                backgroundColor: Colors.green.shade50,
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
          if (_webViewSupported && _butterflyMode && (_chart?.nodes.isNotEmpty ?? false)) ...[
            if (_chart != null && _chart!.nodes.isNotEmpty) ...[
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      decoration: const InputDecoration(
                        isDense: true,
                        prefixIcon: Icon(Icons.search),
                        hintText: 'Search member to jump...',
                        border: OutlineInputBorder(),
                      ),
                      onChanged: (v) => setState(() => _searchQuery = v.trim().toLowerCase()),
                      onSubmitted: (v) {
                        final q = v.trim().toLowerCase();
                        if (q.isEmpty) return;
                        final match = _chart!.nodes.where((n) => n.name.toLowerCase().contains(q)).toList();
                        if (match.isNotEmpty) {
                          _webController?.runJavaScript('window.focusChartMember(${jsonEncode(match.first.id)});');
                        }
                      },
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton.outlined(
                    tooltip: 'Fit screen',
                    onPressed: () => _webController?.runJavaScript('window.fitChart();'),
                    icon: const Icon(Icons.fit_screen),
                  ),
                ],
              ),
              if (_searchQuery.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: _chart!.nodes
                        .where((n) => n.name.toLowerCase().contains(_searchQuery))
                        .take(8)
                        .map(
                          (n) => ActionChip(
                            label: Text(n.birthYear.isNotEmpty ? '${n.name} (${n.birthYear})' : n.name),
                            onPressed: () {
                              _webController?.runJavaScript('window.focusChartMember(${jsonEncode(n.id)});');
                              setState(() => _searchQuery = '');
                            },
                          ),
                        )
                        .toList(),
                  ),
                ),
              const SizedBox(height: 8),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    DropdownButton<int?>(
                      value: _ancestryDepth,
                      underline: const SizedBox.shrink(),
                      items: const [
                        DropdownMenuItem(value: 1, child: Text('Ancestors: 1')),
                        DropdownMenuItem(value: 2, child: Text('Ancestors: 2')),
                        DropdownMenuItem(value: 3, child: Text('Ancestors: 3')),
                        DropdownMenuItem(value: null, child: Text('Ancestors: All')),
                      ],
                      onChanged: (v) {
                        setState(() => _ancestryDepth = v);
                        _webController?.runJavaScript('window.setChartOptions($v, $_progenyDepth, $_showSiblings);');
                      },
                    ),
                    const SizedBox(width: 10),
                    DropdownButton<int?>(
                      value: _progenyDepth,
                      underline: const SizedBox.shrink(),
                      items: const [
                        DropdownMenuItem(value: 1, child: Text('Descendants: 1')),
                        DropdownMenuItem(value: 2, child: Text('Descendants: 2')),
                        DropdownMenuItem(value: 3, child: Text('Descendants: 3')),
                        DropdownMenuItem(value: null, child: Text('Descendants: All')),
                      ],
                      onChanged: (v) {
                        setState(() => _progenyDepth = v);
                        _webController?.runJavaScript('window.setChartOptions($_ancestryDepth, $v, $_showSiblings);');
                      },
                    ),
                    const SizedBox(width: 8),
                    FilterChip(
                      label: const Text('Both-Side Siblings'),
                      selected: _showSiblings,
                      onSelected: (v) {
                        setState(() => _showSiblings = v);
                        _webController?.runJavaScript('window.setChartOptions($_ancestryDepth, $_progenyDepth, $v);');
                      },
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 6),
            ],
            Container(
              height: 460,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: Colors.blueGrey.shade200),
              ),
              clipBehavior: Clip.antiAlias,
              child: _webController != null
                  ? WebViewWidget(controller: _webController!)
                  : const Center(child: CircularProgressIndicator()),
            ),
            const SizedBox(height: 8),
            Card(
              margin: EdgeInsets.zero,
              child: ListTile(
                dense: true,
                title: Text(
                  _selName.isNotEmpty ? _selName : (p.name.isNotEmpty ? p.name : 'Member'),
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                subtitle: Text(
                  [_selKinship, _selMeta].where((s) => s.isNotEmpty).join(' • '),
                ),
                trailing: (_selPersonId != null && _selCanViewDocs)
                    ? FilledButton.tonal(
                        onPressed: () => widget.onOpenMember(_selPersonId!),
                        child: const Text('Open Docs'),
                      )
                    : null,
              ),
            ),
          ] else ...[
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
              child: InteractiveViewer(
                minScale: 0.45,
                maxScale: 2.6,
                boundaryMargin: const EdgeInsets.all(40),
                child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (hasGrandparents) ...[
                    _tierHeader('Grandparents (Dadaji / Nanaji)'),
                    Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        if (pgf != null || pgm != null)
                          _coupleGroupBox(
                            'Paternal',
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                if (pgf != null) _personTreeNode(pgf, roleLabel: 'Paternal GF'),
                                if (pgf != null && pgm != null) _marriageBridge(),
                                if (pgm != null) _personTreeNode(pgm, roleLabel: 'Paternal GM'),
                              ],
                            ),
                          ),
                        if ((pgf != null || pgm != null) && (mgf != null || mgm != null))
                          const SizedBox(width: 20),
                        if (mgf != null || mgm != null)
                          _coupleGroupBox(
                            'Maternal',
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                if (mgf != null) _personTreeNode(mgf, roleLabel: 'Maternal GF'),
                                if (mgf != null && mgm != null) _marriageBridge(),
                                if (mgm != null) _personTreeNode(mgm, roleLabel: 'Maternal GM'),
                              ],
                            ),
                          ),
                      ],
                    ),
                    _verticalStem(),
                  ],
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          _coupleGroupBox(
                            'Parents (Maa - Baap)',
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
                              ],
                            ),
                          ),
                          _verticalStem(height: 18),
                        ],
                      ),
                      if (tree.spouseFatherPerson != null || tree.spouseMotherPerson != null) ...[
                        const SizedBox(width: 22),
                        Padding(
                          padding: const EdgeInsets.only(bottom: 18),
                          child: _coupleGroupBox(
                            "Spouse's Parents (In-Laws)",
                            Row(
                              mainAxisSize: MainAxisSize.min,
                              children: [
                                if (tree.spouseFatherPerson != null)
                                  _personTreeNode(tree.spouseFatherPerson!, roleLabel: 'Spouse Father'),
                                if (tree.spouseFatherPerson != null && tree.spouseMotherPerson != null)
                                  _marriageBridge(),
                                if (tree.spouseMotherPerson != null)
                                  _personTreeNode(tree.spouseMotherPerson!, roleLabel: 'Spouse Mother'),
                              ],
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                  _branchRow(currentGenItems),
                ],
              ),
            ),
          ),
        ),
      ],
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

class _BranchItemConnectorPainter extends CustomPainter {
  final bool isFirst;
  final bool isLast;

  _BranchItemConnectorPainter({required this.isFirst, required this.isLast});

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = Colors.blueGrey.shade300
      ..strokeWidth = 2
      ..style = PaintingStyle.stroke;

    final midX = size.width / 2;
    canvas.drawLine(Offset(midX, 0), Offset(midX, size.height), paint);
    if (!isFirst) {
      canvas.drawLine(Offset(0, 1), Offset(midX, 1), paint);
    }
    if (!isLast) {
      canvas.drawLine(Offset(midX, 1), Offset(size.width, 1), paint);
    }
  }

  @override
  bool shouldRepaint(covariant _BranchItemConnectorPainter oldDelegate) =>
      oldDelegate.isFirst != isFirst || oldDelegate.isLast != isLast;
}
