int _asInt(dynamic v, [int fallback = 0]) {
  if (v is int) return v;
  if (v is num) return v.toInt();
  return int.tryParse(v?.toString() ?? '') ?? fallback;
}

int? _asNullableInt(dynamic v) {
  if (v == null) return null;
  if (v is int) return v;
  if (v is num) return v.toInt();
  return int.tryParse(v.toString());
}

String _asStr(dynamic v, [String fallback = '']) => v == null ? fallback : v.toString();

String? _asNullableStr(dynamic v) {
  if (v == null) return null;
  final s = v.toString();
  return s.isEmpty ? null : s;
}

bool _asBool(dynamic v, [bool fallback = false]) {
  if (v is bool) return v;
  if (v is String) return v.toLowerCase() == 'true' || v == '1';
  if (v is num) return v != 0;
  return fallback;
}

class UserProfile {
  final int id;
  final String username;
  final String email;
  final bool isSuperuser;
  final int personId;
  final String personName;

  const UserProfile({
    required this.id,
    required this.username,
    required this.email,
    required this.isSuperuser,
    required this.personId,
    required this.personName,
  });

  factory UserProfile.fromJson(Map<String, dynamic> json) => UserProfile(
        id: _asInt(json['id']),
        username: _asStr(json['username']),
        email: _asStr(json['email']),
        isSuperuser: _asBool(json['is_superuser']),
        personId: _asInt(json['person_id']),
        personName: _asStr(json['person_name']),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'username': username,
        'email': email,
        'is_superuser': isSuperuser,
        'person_id': personId,
        'person_name': personName,
      };
}

class PersonModel {
  final int id;
  final String name;
  final String gender;
  final String genderDisplay;
  final String relation;
  final String relationDisplay;
  final int? spouseId;
  final String spouseDisplay;
  final List<int> siblings;
  final List<String> siblingNames;
  final int? fatherPersonId;
  final int? fatherId;
  final String fatherDisplay;
  final int? motherPersonId;
  final int? motherId;
  final String motherDisplay;
  final bool isParent;
  final String phone;
  final String? dob;
  final String birthPlace;
  final String livingPlace;
  final String bloodGroup;
  final String bloodGroupDisplay;
  final bool isDeceased;
  final String? dateOfDeath;
  final String vaccine;
  final String vaccineDisplay;
  final String? imageUrl;
  final bool isOwnAccount;
  final bool canEdit;
  final bool canDelete;
  final bool canViewDocs;
  final bool isConnected;
  final bool isImported;
  final int? importLinkId;
  final String connectedUsername;
  final int? connectionId;
  final String connectionRelation;
  final String connectionRelationDisplay;

  const PersonModel({
    required this.id,
    required this.name,
    this.gender = '',
    this.genderDisplay = '',
    this.relation = '',
    this.relationDisplay = '',
    this.spouseId,
    this.spouseDisplay = '',
    this.siblings = const [],
    this.siblingNames = const [],
    this.fatherPersonId,
    this.fatherId,
    required this.fatherDisplay,
    this.motherPersonId,
    this.motherId,
    required this.motherDisplay,
    this.isParent = false,
    required this.phone,
    this.dob,
    this.birthPlace = '',
    this.livingPlace = '',
    this.bloodGroup = '',
    this.bloodGroupDisplay = '',
    this.isDeceased = false,
    this.dateOfDeath,
    required this.vaccine,
    required this.vaccineDisplay,
    this.imageUrl,
    required this.isOwnAccount,
    this.canEdit = true,
    this.canDelete = true,
    this.canViewDocs = true,
    this.isConnected = false,
    this.isImported = false,
    this.importLinkId,
    this.connectedUsername = '',
    this.connectionId,
    this.connectionRelation = '',
    this.connectionRelationDisplay = '',
  });

  factory PersonModel.fromJson(Map<String, dynamic> json) => PersonModel(
        id: _asInt(json['id']),
        name: _asStr(json['name']),
        gender: _asStr(json['gender']),
        genderDisplay: _asStr(json['gender_display']),
        relation: _asStr(json['relation']),
        relationDisplay: _asStr(json['relation_display']),
        spouseId: _asNullableInt(json['spouse']),
        spouseDisplay: _asStr(json['spouse_display']),
        siblings: (json['siblings'] as List<dynamic>? ?? []).map(_asInt).toList(),
        siblingNames: (json['sibling_names'] as List<dynamic>? ?? []).map(_asStr).toList(),
        fatherPersonId: _asNullableInt(json['father_person']),
        fatherId: _asNullableInt(json['father']),
        fatherDisplay: _asStr(json['father_display']),
        motherPersonId: _asNullableInt(json['mother_person']),
        motherId: _asNullableInt(json['mother']),
        motherDisplay: _asStr(json['mother_display']),
        isParent: _asBool(json['is_parent']),
        phone: _asStr(json['phone']),
        dob: _asNullableStr(json['dob']),
        birthPlace: _asStr(json['birth_place']),
        livingPlace: _asStr(json['living_place']),
        bloodGroup: _asStr(json['blood_group']),
        bloodGroupDisplay: _asStr(json['blood_group_display']),
        isDeceased: _asBool(json['is_deceased']),
        dateOfDeath: _asNullableStr(json['date_of_death']),
        vaccine: _asStr(json['vaccine']),
        vaccineDisplay: _asStr(json['vaccine_display']),
        imageUrl: _asNullableStr(json['image_url']),
        isOwnAccount: _asBool(json['is_own_account']),
        canEdit: _asBool(json['can_edit'], true),
        canDelete: _asBool(json['can_delete'], true),
        canViewDocs: _asBool(json['can_view_docs'], true),
        isConnected: _asBool(json['is_connected']),
        isImported: _asBool(json['is_imported']),
        importLinkId: _asNullableInt(json['import_link_id']),
        connectedUsername: _asStr(json['connected_username']),
        connectionId: _asNullableInt(json['connection_id']),
        connectionRelation: _asStr(json['connection_relation']),
        connectionRelationDisplay: _asStr(json['connection_relation_display']),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'gender': gender,
        'gender_display': genderDisplay,
        'relation': relation,
        'relation_display': relationDisplay,
        'spouse': spouseId,
        'spouse_display': spouseDisplay,
        'siblings': siblings,
        'sibling_names': siblingNames,
        'father_person': fatherPersonId,
        'father': fatherId,
        'father_display': fatherDisplay,
        'mother_person': motherPersonId,
        'mother': motherId,
        'mother_display': motherDisplay,
        'is_parent': isParent,
        'phone': phone,
        'dob': dob,
        'birth_place': birthPlace,
        'living_place': livingPlace,
        'blood_group': bloodGroup,
        'blood_group_display': bloodGroupDisplay,
        'is_deceased': isDeceased,
        'date_of_death': dateOfDeath,
        'vaccine': vaccine,
        'vaccine_display': vaccineDisplay,
        'image_url': imageUrl,
        'is_own_account': isOwnAccount,
        'can_edit': canEdit,
        'can_delete': canDelete,
        'can_view_docs': canViewDocs,
        'is_connected': isConnected,
        'is_imported': isImported,
        'import_link_id': importLinkId,
        'connected_username': connectedUsername,
        'connection_id': connectionId,
        'connection_relation': connectionRelation,
        'connection_relation_display': connectionRelationDisplay,
      };
}

class ChecklistItem {
  final String label;
  final bool done;

  const ChecklistItem({required this.label, required this.done});

  factory ChecklistItem.fromJson(Map<String, dynamic> json) => ChecklistItem(
        label: _asStr(json['label']),
        done: _asBool(json['done']),
      );

  Map<String, dynamic> toJson() => {'label': label, 'done': done};
}

class ExpiringAlert {
  final String kind;
  final int id;
  final int? personId;
  final String personName;
  final String label;
  final String expiryDate;
  final bool expired;
  final bool expiringSoon;

  const ExpiringAlert({
    required this.kind,
    required this.id,
    this.personId,
    required this.personName,
    required this.label,
    required this.expiryDate,
    required this.expired,
    required this.expiringSoon,
  });

  factory ExpiringAlert.fromJson(Map<String, dynamic> json) => ExpiringAlert(
        kind: _asStr(json['kind']),
        id: _asInt(json['id']),
        personId: _asNullableInt(json['person_id']),
        personName: _asStr(json['person_name']),
        label: _asStr(json['label']),
        expiryDate: _asStr(json['expiry_date']),
        expired: _asBool(json['expired']),
        expiringSoon: _asBool(json['expiring_soon'], true),
      );

  Map<String, dynamic> toJson() => {
        'kind': kind,
        'id': id,
        'person_id': personId,
        'person_name': personName,
        'label': label,
        'expiry_date': expiryDate,
        'expired': expired,
        'expiring_soon': expiringSoon,
      };
}

class IdentyItem {
  final int id;
  final int personId;
  final String idType;
  final String idTypeDisplay;
  final String certNo;
  final String maskedCertNo;
  final String? expiryDate;
  final String remark;
  final String? documentUrl;
  final String? documentName;

  const IdentyItem({
    required this.id,
    required this.personId,
    required this.idType,
    required this.idTypeDisplay,
    required this.certNo,
    required this.maskedCertNo,
    this.expiryDate,
    required this.remark,
    this.documentUrl,
    this.documentName,
  });

  factory IdentyItem.fromJson(Map<String, dynamic> json) => IdentyItem(
        id: _asInt(json['id']),
        personId: _asInt(json['person']),
        idType: _asStr(json['id_type']),
        idTypeDisplay: _asStr(json['id_type_display']),
        certNo: _asStr(json['cert_no']),
        maskedCertNo: _asStr(json['masked_cert_no']),
        expiryDate: _asNullableStr(json['expiry_date']),
        remark: _asStr(json['remark']),
        documentUrl: _asNullableStr(json['document_url']),
        documentName: _asNullableStr(json['document_name']),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'person': personId,
        'id_type': idType,
        'id_type_display': idTypeDisplay,
        'cert_no': certNo,
        'masked_cert_no': maskedCertNo,
        'expiry_date': expiryDate,
        'remark': remark,
        'document_url': documentUrl,
        'document_name': documentName,
      };
}

class JharsewaItem {
  final int id;
  final int personId;
  final String dateOfIssue;
  final String? expiryDate;
  final String type;
  final String typeDisplay;
  final String certNo;
  final String tokenNo;
  final String? documentUrl;
  final String? documentName;

  const JharsewaItem({
    required this.id,
    required this.personId,
    required this.dateOfIssue,
    this.expiryDate,
    required this.type,
    required this.typeDisplay,
    required this.certNo,
    required this.tokenNo,
    this.documentUrl,
    this.documentName,
  });

  factory JharsewaItem.fromJson(Map<String, dynamic> json) => JharsewaItem(
        id: _asInt(json['id']),
        personId: _asInt(json['person']),
        dateOfIssue: _asStr(json['date_of_issue']),
        expiryDate: _asNullableStr(json['expiry_date']),
        type: _asStr(json['type']),
        typeDisplay: _asStr(json['type_display']),
        certNo: _asStr(json['cert_no']),
        tokenNo: _asStr(json['token_no']),
        documentUrl: _asNullableStr(json['document_url']),
        documentName: _asNullableStr(json['document_name']),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'person': personId,
        'date_of_issue': dateOfIssue,
        'expiry_date': expiryDate,
        'type': type,
        'type_display': typeDisplay,
        'cert_no': certNo,
        'token_no': tokenNo,
        'document_url': documentUrl,
        'document_name': documentName,
      };
}

class LandOwnerShare {
  final String holder;
  final int plotCount;
  final double totalDecimals;
  final String totalAcres;
  final int? personId;

  const LandOwnerShare({
    required this.holder,
    required this.plotCount,
    required this.totalDecimals,
    required this.totalAcres,
    this.personId,
  });

  factory LandOwnerShare.fromJson(Map<String, dynamic> json) => LandOwnerShare(
        holder: _asStr(json['holder']),
        plotCount: _asInt(json['plot_count']),
        totalDecimals: double.tryParse(_asStr(json['total_decimals'])) ?? 0.0,
        totalAcres: _asStr(json['total_acres'], '0.00'),
        personId: json['person_id'] == null ? null : _asInt(json['person_id']),
      );

  Map<String, dynamic> toJson() => {
        'holder': holder,
        'plot_count': plotCount,
        'total_decimals': totalDecimals,
        'total_acres': totalAcres,
        'person_id': personId,
      };
}

class LandPlotItem {
  final int id;
  final String plotNo;
  final String landName;
  final String landClass;
  final String areaText;
  final String possessionHolder;
  final int? possessionPersonId;
  final String boundaries;
  final String notes;
  final int? pageNo;

  const LandPlotItem({
    required this.id,
    required this.plotNo,
    required this.landName,
    required this.landClass,
    required this.areaText,
    required this.possessionHolder,
    this.possessionPersonId,
    required this.boundaries,
    required this.notes,
    this.pageNo,
  });

  factory LandPlotItem.fromJson(Map<String, dynamic> json) => LandPlotItem(
        id: _asInt(json['id']),
        plotNo: _asStr(json['plot_no']),
        landName: _asStr(json['land_name']),
        landClass: _asStr(json['land_class']),
        areaText: _asStr(json['area_text']),
        possessionHolder: _asStr(json['possession_holder']),
        possessionPersonId: json['possession_person'] == null ? null : _asInt(json['possession_person']),
        boundaries: _asStr(json['boundaries']),
        notes: _asStr(json['notes']),
        pageNo: json['page_no'] == null ? null : _asInt(json['page_no']),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'plot_no': plotNo,
        'land_name': landName,
        'land_class': landClass,
        'area_text': areaText,
        'possession_holder': possessionHolder,
        'possession_person': possessionPersonId,
        'boundaries': boundaries,
        'notes': notes,
        'page_no': pageNo,
      };
}

class LandRecordItem {
  final int id;
  final int personId;
  final List<int> coOwners;
  final List<String> coOwnerNames;
  final String recordedOwners;
  final int? relatedMapId;
  final String? relatedMapUrl;
  final String? relatedMapName;
  final String docType;
  final String docTypeDisplay;
  final String district;
  final String anchal;
  final String mauza;
  final String khataNo;
  final String plotNo;
  final String area;
  final String receiptOrRef;
  final String? recordDate;
  final String remark;
  final String? documentUrl;
  final String? documentName;
  final List<LandOwnerShare> ownerSummary;
  final List<LandPlotItem> plots;

  const LandRecordItem({
    required this.id,
    required this.personId,
    this.coOwners = const [],
    this.coOwnerNames = const [],
    this.recordedOwners = '',
    this.relatedMapId,
    this.relatedMapUrl,
    this.relatedMapName,
    required this.docType,
    required this.docTypeDisplay,
    required this.district,
    required this.anchal,
    required this.mauza,
    required this.khataNo,
    required this.plotNo,
    required this.area,
    required this.receiptOrRef,
    this.recordDate,
    required this.remark,
    this.documentUrl,
    this.documentName,
    this.ownerSummary = const [],
    this.plots = const [],
  });

  factory LandRecordItem.fromJson(Map<String, dynamic> json) => LandRecordItem(
        id: _asInt(json['id']),
        personId: _asInt(json['person']),
        coOwners: (json['co_owners'] as List<dynamic>? ?? []).map(_asInt).toList(),
        coOwnerNames: (json['co_owner_names'] as List<dynamic>? ?? []).map(_asStr).toList(),
        recordedOwners: _asStr(json['recorded_owners']),
        relatedMapId: json['related_map'] == null ? null : _asInt(json['related_map']),
        relatedMapUrl: _asNullableStr(json['related_map_url']),
        relatedMapName: _asNullableStr(json['related_map_name']),
        docType: _asStr(json['doc_type']),
        docTypeDisplay: _asStr(json['doc_type_display']),
        district: _asStr(json['district']),
        anchal: _asStr(json['anchal']),
        mauza: _asStr(json['mauza']),
        khataNo: _asStr(json['khata_no']),
        plotNo: _asStr(json['plot_no']),
        area: _asStr(json['area']),
        receiptOrRef: _asStr(json['receipt_or_ref']),
        recordDate: _asNullableStr(json['record_date']),
        remark: _asStr(json['remark']),
        documentUrl: _asNullableStr(json['document_url']),
        documentName: _asNullableStr(json['document_name']),
        ownerSummary: (json['owner_summary'] as List<dynamic>? ?? [])
            .map((e) => LandOwnerShare.fromJson(e as Map<String, dynamic>))
            .toList(),
        plots: (json['plots'] as List<dynamic>? ?? [])
            .map((e) => LandPlotItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'person': personId,
        'co_owners': coOwners,
        'co_owner_names': coOwnerNames,
        'recorded_owners': recordedOwners,
        'related_map': relatedMapId,
        'related_map_url': relatedMapUrl,
        'related_map_name': relatedMapName,
        'doc_type': docType,
        'doc_type_display': docTypeDisplay,
        'district': district,
        'anchal': anchal,
        'mauza': mauza,
        'khata_no': khataNo,
        'plot_no': plotNo,
        'area': area,
        'receipt_or_ref': receiptOrRef,
        'record_date': recordDate,
        'remark': remark,
        'document_url': documentUrl,
        'document_name': documentName,
        'owner_summary': ownerSummary.map((e) => e.toJson()).toList(),
        'plots': plots.map((e) => e.toJson()).toList(),
      };
}

class EducationItem {
  final int id;
  final int personId;
  final String yearOfPass;
  final String board;
  final String boardDisplay;
  final String examPassed;
  final String examPassedDisplay;
  final String rollNo;
  final String cgpaPerc;
  final String cgpaPercDisplay;
  final String scored;
  final String? admitUrl;
  final String? admitName;
  final String? marksheetUrl;
  final String? marksheetName;
  final String? passingUrl;
  final String? passingName;

  const EducationItem({
    required this.id,
    required this.personId,
    required this.yearOfPass,
    required this.board,
    required this.boardDisplay,
    required this.examPassed,
    required this.examPassedDisplay,
    required this.rollNo,
    required this.cgpaPerc,
    required this.cgpaPercDisplay,
    required this.scored,
    this.admitUrl,
    this.admitName,
    this.marksheetUrl,
    this.marksheetName,
    this.passingUrl,
    this.passingName,
  });

  factory EducationItem.fromJson(Map<String, dynamic> json) => EducationItem(
        id: _asInt(json['id']),
        personId: _asInt(json['person']),
        yearOfPass: _asStr(json['year_of_pass']),
        board: _asStr(json['board']),
        boardDisplay: _asStr(json['board_display']),
        examPassed: _asStr(json['exam_passed']),
        examPassedDisplay: _asStr(json['exam_passed_display']),
        rollNo: _asStr(json['roll_no']),
        cgpaPerc: _asStr(json['cgpa_perc']),
        cgpaPercDisplay: _asStr(json['cgpa_perc_display']),
        scored: _asStr(json['scored']),
        admitUrl: _asNullableStr(json['admit_url']),
        admitName: _asNullableStr(json['admit_name']),
        marksheetUrl: _asNullableStr(json['marksheet_url']),
        marksheetName: _asNullableStr(json['marksheet_name']),
        passingUrl: _asNullableStr(json['passing_url']),
        passingName: _asNullableStr(json['passing_name']),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'person': personId,
        'year_of_pass': yearOfPass,
        'board': board,
        'board_display': boardDisplay,
        'exam_passed': examPassed,
        'exam_passed_display': examPassedDisplay,
        'roll_no': rollNo,
        'cgpa_perc': cgpaPerc,
        'cgpa_perc_display': cgpaPercDisplay,
        'scored': scored,
        'admit_url': admitUrl,
        'admit_name': admitName,
        'marksheet_url': marksheetUrl,
        'marksheet_name': marksheetName,
        'passing_url': passingUrl,
        'passing_name': passingName,
      };
}

class SpecialItem {
  final int id;
  final int personId;
  final String yearOfPass;
  final String examPassed;
  final String examPassedDisplay;
  final String specialisation;
  final String rollNo;
  final String regNo;
  final String sgpa;
  final String cgpaPerc;
  final String cgpaPercDisplay;
  final String scored;
  final String? admitUrl;
  final String? admitName;
  final String? marksheetUrl;
  final String? marksheetName;

  const SpecialItem({
    required this.id,
    required this.personId,
    required this.yearOfPass,
    required this.examPassed,
    required this.examPassedDisplay,
    required this.specialisation,
    this.rollNo = '',
    this.regNo = '',
    this.sgpa = '',
    required this.cgpaPerc,
    required this.cgpaPercDisplay,
    required this.scored,
    this.admitUrl,
    this.admitName,
    this.marksheetUrl,
    this.marksheetName,
  });

  factory SpecialItem.fromJson(Map<String, dynamic> json) => SpecialItem(
        id: _asInt(json['id']),
        personId: _asInt(json['person']),
        yearOfPass: _asStr(json['year_of_pass']),
        examPassed: _asStr(json['exam_passed']),
        examPassedDisplay: _asStr(json['exam_passed_display']),
        specialisation: _asStr(json['specialisation']),
        rollNo: _asStr(json['roll_no']),
        regNo: _asStr(json['reg_no']),
        sgpa: _asStr(json['sgpa']),
        cgpaPerc: _asStr(json['cgpa_perc']),
        cgpaPercDisplay: _asStr(json['cgpa_perc_display']),
        scored: _asStr(json['scored']),
        admitUrl: _asNullableStr(json['admit_url']),
        admitName: _asNullableStr(json['admit_name']),
        marksheetUrl: _asNullableStr(json['marksheet_url']),
        marksheetName: _asNullableStr(json['marksheet_name']),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'person': personId,
        'year_of_pass': yearOfPass,
        'exam_passed': examPassed,
        'exam_passed_display': examPassedDisplay,
        'specialisation': specialisation,
        'roll_no': rollNo,
        'reg_no': regNo,
        'sgpa': sgpa,
        'cgpa_perc': cgpaPerc,
        'cgpa_perc_display': cgpaPercDisplay,
        'scored': scored,
        'admit_url': admitUrl,
        'admit_name': admitName,
        'marksheet_url': marksheetUrl,
        'marksheet_name': marksheetName,
      };
}

class MemberDashboard {
  final PersonModel person;
  final bool canEdit;
  final int pendingHandoversCount;
  final int pendingConnectionsCount;
  final List<ChecklistItem> checklist;
  final int checklistDone;
  final int checklistTotal;
  final List<ExpiringAlert> expiringDocs;
  final List<PersonModel> managedMembers;
  final List<IdentyItem> identies;
  final List<JharsewaItem> jharsewa;
  final List<EducationItem> educations;
  final List<SpecialItem> specials;
  final List<LandRecordItem> landRecords;
  final bool fromCache;

  const MemberDashboard({
    required this.person,
    this.canEdit = true,
    this.pendingHandoversCount = 0,
    this.pendingConnectionsCount = 0,
    required this.checklist,
    required this.checklistDone,
    required this.checklistTotal,
    required this.expiringDocs,
    required this.managedMembers,
    required this.identies,
    required this.jharsewa,
    required this.educations,
    required this.specials,
    this.landRecords = const [],
    this.fromCache = false,
  });

  factory MemberDashboard.fromJson(Map<String, dynamic> json, {bool fromCache = false}) => MemberDashboard(
        person: PersonModel.fromJson(json['person'] as Map<String, dynamic>),
        canEdit: _asBool(json['can_edit'], true),
        pendingHandoversCount: _asInt(json['pending_handovers_count']),
        pendingConnectionsCount: _asInt(json['pending_connections_count']),
        checklist: (json['checklist'] as List<dynamic>? ?? [])
            .map((e) => ChecklistItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        checklistDone: _asInt(json['checklist_done']),
        checklistTotal: _asInt(json['checklist_total']),
        expiringDocs: (json['expiring_docs'] as List<dynamic>? ?? [])
            .map((e) => ExpiringAlert.fromJson(e as Map<String, dynamic>))
            .toList(),
        managedMembers: (json['managed_members'] as List<dynamic>? ?? [])
            .map((e) => PersonModel.fromJson(e as Map<String, dynamic>))
            .toList(),
        identies: (json['identies'] as List<dynamic>? ?? [])
            .map((e) => IdentyItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        jharsewa: (json['jharsewa'] as List<dynamic>? ?? [])
            .map((e) => JharsewaItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        educations: (json['educations'] as List<dynamic>? ?? [])
            .map((e) => EducationItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        specials: (json['specials'] as List<dynamic>? ?? [])
            .map((e) => SpecialItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        landRecords: (json['land_records'] as List<dynamic>? ?? [])
            .map((e) => LandRecordItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        fromCache: fromCache,
      );

  Map<String, dynamic> toJson() => {
        'person': person.toJson(),
        'can_edit': canEdit,
        'pending_handovers_count': pendingHandoversCount,
        'pending_connections_count': pendingConnectionsCount,
        'checklist': checklist.map((e) => e.toJson()).toList(),
        'checklist_done': checklistDone,
        'checklist_total': checklistTotal,
        'expiring_docs': expiringDocs.map((e) => e.toJson()).toList(),
        'managed_members': managedMembers.map((e) => e.toJson()).toList(),
        'identies': identies.map((e) => e.toJson()).toList(),
        'jharsewa': jharsewa.map((e) => e.toJson()).toList(),
        'educations': educations.map((e) => e.toJson()).toList(),
        'specials': specials.map((e) => e.toJson()).toList(),
        'land_records': landRecords.map((e) => e.toJson()).toList(),
      };
}

class ParentRef {
  final int id;
  final String name;

  const ParentRef({required this.id, required this.name});

  factory ParentRef.fromJson(Map<String, dynamic> json) => ParentRef(
        id: _asInt(json['id']),
        name: _asStr(json['name']),
      );
}

class ChildFamily {
  final PersonModel person;
  final PersonModel? spouse;
  final List<PersonModel> children;

  const ChildFamily({
    required this.person,
    this.spouse,
    this.children = const [],
  });

  factory ChildFamily.fromJson(Map<String, dynamic> json) => ChildFamily(
        person: PersonModel.fromJson(json['person'] as Map<String, dynamic>),
        spouse: json['spouse'] is Map<String, dynamic>
            ? PersonModel.fromJson(json['spouse'] as Map<String, dynamic>)
            : null,
        children: (json['children'] as List<dynamic>? ?? [])
            .map((e) => PersonModel.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class FamilyTreeData {
  final PersonModel person;
  final PersonModel? spouse;
  final PersonModel? fatherPerson;
  final PersonModel? motherPerson;
  final PersonModel? spouseFatherPerson;
  final PersonModel? spouseMotherPerson;
  final ParentRef? fatherParent;
  final ParentRef? motherParent;
  final Map<String, PersonModel?> grandparents;
  final bool isParent;
  final List<ParentRef> unlinkedParents;
  final List<PersonModel> siblings;
  final List<PersonModel> children;
  final List<ChildFamily> childFamilies;
  final List<PersonModel> accessiblePeople;

  const FamilyTreeData({
    required this.person,
    this.spouse,
    this.fatherPerson,
    this.motherPerson,
    this.spouseFatherPerson,
    this.spouseMotherPerson,
    this.fatherParent,
    this.motherParent,
    this.grandparents = const {},
    this.isParent = false,
    this.unlinkedParents = const [],
    required this.siblings,
    required this.children,
    this.childFamilies = const [],
    required this.accessiblePeople,
  });

  factory FamilyTreeData.fromJson(Map<String, dynamic> json) {
    final gpRaw = json['grandparents'];
    final gp = <String, PersonModel?>{};
    if (gpRaw is Map<String, dynamic>) {
      gpRaw.forEach((key, value) {
        gp[key] = value is Map<String, dynamic> ? PersonModel.fromJson(value) : null;
      });
    }
    final children = (json['children'] as List<dynamic>? ?? [])
        .map((e) => PersonModel.fromJson(e as Map<String, dynamic>))
        .toList();
    final rawChildFamilies = json['child_families'] as List<dynamic>?;
    final childFamilies = rawChildFamilies != null
        ? rawChildFamilies.map((e) => ChildFamily.fromJson(e as Map<String, dynamic>)).toList()
        : children.map((c) => ChildFamily(person: c)).toList();

    return FamilyTreeData(
      person: PersonModel.fromJson(json['person'] as Map<String, dynamic>),
      spouse: json['spouse'] is Map<String, dynamic>
          ? PersonModel.fromJson(json['spouse'] as Map<String, dynamic>)
          : null,
      fatherPerson: json['father_person'] is Map<String, dynamic>
          ? PersonModel.fromJson(json['father_person'] as Map<String, dynamic>)
          : null,
      motherPerson: json['mother_person'] is Map<String, dynamic>
          ? PersonModel.fromJson(json['mother_person'] as Map<String, dynamic>)
          : null,
      spouseFatherPerson: json['spouse_father_person'] is Map<String, dynamic>
          ? PersonModel.fromJson(json['spouse_father_person'] as Map<String, dynamic>)
          : null,
      spouseMotherPerson: json['spouse_mother_person'] is Map<String, dynamic>
          ? PersonModel.fromJson(json['spouse_mother_person'] as Map<String, dynamic>)
          : null,
      fatherParent: json['father_parent'] is Map<String, dynamic>
          ? ParentRef.fromJson(json['father_parent'] as Map<String, dynamic>)
          : null,
      motherParent: json['mother_parent'] is Map<String, dynamic>
          ? ParentRef.fromJson(json['mother_parent'] as Map<String, dynamic>)
          : null,
      grandparents: gp,
      isParent: _asBool(json['is_parent']),
      unlinkedParents: (json['unlinked_parents'] as List<dynamic>? ?? [])
          .map((e) => ParentRef.fromJson(e as Map<String, dynamic>))
          .toList(),
      siblings: (json['siblings'] as List<dynamic>? ?? [])
          .map((e) => PersonModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      children: children,
      childFamilies: childFamilies,
      accessiblePeople: (json['accessible_people'] as List<dynamic>? ?? [])
          .map((e) => PersonModel.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class FamilyChartNode {
  final String id;
  final String name;
  final String gender;
  final String? fid;
  final String? mid;
  final List<String> pids;
  final String photoUrl;
  final String birthYear;
  final String dob;
  final String birthPlace;
  final String livingPlace;
  final String bloodGroup;
  final bool isDeceased;
  final String dateOfDeath;
  final String deathYear;
  final String relation;
  final String relationDisplay;
  final String side;
  final bool isVirtualParent;
  final int? parentRecordId;
  final bool canViewDocs;
  final bool canEdit;
  final String connectedUsername;
  final Map<String, dynamic> rawJson;

  const FamilyChartNode({
    required this.id,
    required this.name,
    required this.gender,
    this.fid,
    this.mid,
    this.pids = const [],
    this.photoUrl = '',
    this.birthYear = '',
    this.dob = '',
    this.birthPlace = '',
    this.livingPlace = '',
    this.bloodGroup = '',
    this.isDeceased = false,
    this.dateOfDeath = '',
    this.deathYear = '',
    this.relation = '',
    this.relationDisplay = '',
    this.side = 'extended',
    this.isVirtualParent = false,
    this.parentRecordId,
    this.canViewDocs = false,
    this.canEdit = false,
    this.connectedUsername = '',
    this.rawJson = const {},
  });

  int? get numericPersonId => isVirtualParent ? null : int.tryParse(id);

  factory FamilyChartNode.fromJson(Map<String, dynamic> json) => FamilyChartNode(
        id: _asStr(json['id']),
        name: _asStr(json['name']),
        gender: _asStr(json['gender']),
        fid: _asNullableStr(json['fid']),
        mid: _asNullableStr(json['mid']),
        pids: (json['pids'] as List<dynamic>? ?? []).map((e) => e.toString()).toList(),
        photoUrl: _asStr(json['photo_url']),
        birthYear: _asStr(json['birth_year']),
        dob: _asStr(json['dob']),
        birthPlace: _asStr(json['birth_place']),
        livingPlace: _asStr(json['living_place']),
        bloodGroup: _asStr(json['blood_group']),
        isDeceased: _asBool(json['is_deceased']),
        dateOfDeath: _asStr(json['date_of_death']),
        deathYear: _asStr(json['death_year']),
        relation: _asStr(json['relation']),
        relationDisplay: _asStr(json['relation_display']),
        side: _asStr(json['side'], 'extended'),
        isVirtualParent: _asBool(json['is_virtual_parent']),
        parentRecordId: _asNullableInt(json['parent_record_id']),
        canViewDocs: _asBool(json['can_view_docs']),
        canEdit: _asBool(json['can_edit']),
        connectedUsername: _asStr(json['connected_username']),
        rawJson: Map<String, dynamic>.from(json),
      );
}

class FamilyChartData {
  final String mainId;
  final String? spouseId;
  final List<FamilyChartNode> nodes;
  final Map<String, dynamic> rawJson;

  const FamilyChartData({
    required this.mainId,
    this.spouseId,
    required this.nodes,
    this.rawJson = const {},
  });

  factory FamilyChartData.fromJson(Map<String, dynamic> json) => FamilyChartData(
        mainId: _asStr(json['main_id']),
        spouseId: _asNullableStr(json['spouse_id']),
        nodes: (json['nodes'] as List<dynamic>? ?? [])
            .map((e) => FamilyChartNode.fromJson(e as Map<String, dynamic>))
            .toList(),
        rawJson: Map<String, dynamic>.from(json),
      );
}

class ActivityLogItem {
  final int id;
  final String username;
  final String personName;
  final String action;
  final String detail;
  final String createdAt;

  const ActivityLogItem({
    required this.id,
    required this.username,
    required this.personName,
    required this.action,
    required this.detail,
    required this.createdAt,
  });

  factory ActivityLogItem.fromJson(Map<String, dynamic> json) => ActivityLogItem(
        id: _asInt(json['id']),
        username: _asStr(json['username']),
        personName: _asStr(json['person_name']),
        action: _asStr(json['action']),
        detail: _asStr(json['detail']),
        createdAt: _asStr(json['created_at']),
      );
}

class ChoiceOption {
  final String value;
  final String label;
  final String group;

  const ChoiceOption({required this.value, required this.label, this.group = ''});

  factory ChoiceOption.fromJson(Map<String, dynamic> json) => ChoiceOption(
        value: _asStr(json['value']),
        label: _asStr(json['label']),
        group: _asStr(json['group']),
      );

  Map<String, dynamic> toJson() => {'value': value, 'label': label, 'group': group};
}

class AppChoices {
  final List<ChoiceOption> idTypes;
  final List<ChoiceOption> jharsewaTypes;
  final List<ChoiceOption> landDocTypes;
  final List<ChoiceOption> exams;
  final List<ChoiceOption> boards;
  final List<ChoiceOption> scoreTypes;
  final List<ChoiceOption> degreeChoices;
  final List<ChoiceOption> vaccineChoices;
  final List<ChoiceOption> relationChoices;
  final List<ChoiceOption> genderChoices;
  final List<ChoiceOption> bloodGroupChoices;

  const AppChoices({
    required this.idTypes,
    required this.jharsewaTypes,
    this.landDocTypes = const [],
    required this.exams,
    required this.boards,
    required this.scoreTypes,
    required this.degreeChoices,
    required this.vaccineChoices,
    this.relationChoices = const [],
    this.genderChoices = const [],
    this.bloodGroupChoices = const [],
  });

  factory AppChoices.fromJson(Map<String, dynamic> json) {
    List<ChoiceOption> parseList(String key) => (json[key] as List<dynamic>? ?? [])
        .map((e) => ChoiceOption.fromJson(e as Map<String, dynamic>))
        .toList();
    return AppChoices(
      idTypes: parseList('id_types'),
      jharsewaTypes: parseList('jharsewa_types'),
      landDocTypes: parseList('land_doc_types'),
      exams: parseList('exams'),
      boards: parseList('boards'),
      scoreTypes: parseList('score_types'),
      degreeChoices: parseList('degree_choices'),
      vaccineChoices: parseList('vaccine_choices'),
      relationChoices: parseList('relation_choices'),
      genderChoices: parseList('gender_choices'),
      bloodGroupChoices: parseList('blood_group_choices'),
    );
  }

  Map<String, dynamic> toJson() => {
        'id_types': idTypes.map((e) => e.toJson()).toList(),
        'jharsewa_types': jharsewaTypes.map((e) => e.toJson()).toList(),
        'land_doc_types': landDocTypes.map((e) => e.toJson()).toList(),
        'exams': exams.map((e) => e.toJson()).toList(),
        'boards': boards.map((e) => e.toJson()).toList(),
        'score_types': scoreTypes.map((e) => e.toJson()).toList(),
        'degree_choices': degreeChoices.map((e) => e.toJson()).toList(),
        'vaccine_choices': vaccineChoices.map((e) => e.toJson()).toList(),
        'relation_choices': relationChoices.map((e) => e.toJson()).toList(),
        'gender_choices': genderChoices.map((e) => e.toJson()).toList(),
        'blood_group_choices': bloodGroupChoices.map((e) => e.toJson()).toList(),
      };
}

class ProfileHandoverItem {
  final int id;
  final String sourcePersonName;
  final String sourceRelation;
  final String fromUsername;
  final String fromPersonName;
  final String targetUsername;
  final String claimCode;
  final bool keepConnected;
  final String suggestedRelation;
  final String status;
  final String statusDisplay;
  final String createdAt;

  const ProfileHandoverItem({
    required this.id,
    required this.sourcePersonName,
    this.sourceRelation = '',
    this.fromUsername = '',
    this.fromPersonName = '',
    this.targetUsername = '',
    required this.claimCode,
    this.keepConnected = true,
    this.suggestedRelation = '',
    required this.status,
    this.statusDisplay = '',
    this.createdAt = '',
  });

  factory ProfileHandoverItem.fromJson(Map<String, dynamic> json) => ProfileHandoverItem(
        id: _asInt(json['id']),
        sourcePersonName: _asStr(json['source_person_name']),
        sourceRelation: _asStr(json['source_relation']),
        fromUsername: _asStr(json['from_username']),
        fromPersonName: _asStr(json['from_person_name']),
        targetUsername: _asStr(json['target_username']),
        claimCode: _asStr(json['claim_code']),
        keepConnected: _asBool(json['keep_connected'], true),
        suggestedRelation: _asStr(json['suggested_relation']),
        status: _asStr(json['status']),
        statusDisplay: _asStr(json['status_display']),
        createdAt: _asStr(json['created_at']),
      );
}

class HandoversSummary {
  final List<ProfileHandoverItem> incoming;
  final List<ProfileHandoverItem> outgoing;

  const HandoversSummary({this.incoming = const [], this.outgoing = const []});

  factory HandoversSummary.fromJson(Map<String, dynamic> json) => HandoversSummary(
        incoming: (json['incoming'] as List<dynamic>? ?? [])
            .map((e) => ProfileHandoverItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        outgoing: (json['outgoing'] as List<dynamic>? ?? [])
            .map((e) => ProfileHandoverItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class FamilyConnectionItem {
  final int id;
  final String otherUsername;
  final int? otherPersonId;
  final String otherPersonName;
  final String otherGender;
  final String fromRelation;
  final String myRelation;
  final String myRelationDisplay;
  final bool iShareDocs;
  final bool theyShareDocs;
  final bool iShareTree;
  final bool theyShareTree;
  final bool iAllowEdit;
  final bool theyAllowEdit;
  final String suggestedRelation;
  final String status;

  const FamilyConnectionItem({
    required this.id,
    required this.otherUsername,
    this.otherPersonId,
    required this.otherPersonName,
    this.otherGender = '',
    this.fromRelation = '',
    this.myRelation = '',
    this.myRelationDisplay = '',
    this.iShareDocs = false,
    this.theyShareDocs = false,
    this.iShareTree = true,
    this.theyShareTree = true,
    this.iAllowEdit = false,
    this.theyAllowEdit = false,
    this.suggestedRelation = '',
    required this.status,
  });

  factory FamilyConnectionItem.fromJson(Map<String, dynamic> json) => FamilyConnectionItem(
        id: _asInt(json['id']),
        otherUsername: _asStr(json['other_username']),
        otherPersonId: _asNullableInt(json['other_person_id']),
        otherPersonName: _asStr(json['other_person_name']),
        otherGender: _asStr(json['other_gender']),
        fromRelation: _asStr(json['from_relation']),
        myRelation: _asStr(json['my_relation']),
        myRelationDisplay: _asStr(json['my_relation_display']),
        iShareDocs: _asBool(json['i_share_docs']),
        theyShareDocs: _asBool(json['they_share_docs']),
        iShareTree: _asBool(json['i_share_tree'], true),
        theyShareTree: _asBool(json['they_share_tree'], true),
        iAllowEdit: _asBool(json['i_allow_edit']),
        theyAllowEdit: _asBool(json['they_allow_edit']),
        suggestedRelation: _asStr(json['suggested_relation']),
        status: _asStr(json['status']),
      );
}

class ImportedMemberLinkItem {
  final int id;
  final int personId;
  final String personName;
  final String personGender;
  final String ownerUsername;
  final String relation;
  final String relationDisplay;

  const ImportedMemberLinkItem({
    required this.id,
    required this.personId,
    required this.personName,
    this.personGender = '',
    this.ownerUsername = '',
    this.relation = '',
    this.relationDisplay = '',
  });

  factory ImportedMemberLinkItem.fromJson(Map<String, dynamic> json) => ImportedMemberLinkItem(
        id: _asInt(json['id']),
        personId: _asInt(json['person']),
        personName: _asStr(json['person_name']),
        personGender: _asStr(json['person_gender']),
        ownerUsername: _asStr(json['owner_username']),
        relation: _asStr(json['relation']),
        relationDisplay: _asStr(json['relation_display']),
      );
}

class AvailableImportMember {
  final int id;
  final String name;
  final String gender;
  final String ownerUsername;
  final String theirRelationDisplay;

  const AvailableImportMember({
    required this.id,
    required this.name,
    this.gender = '',
    this.ownerUsername = '',
    this.theirRelationDisplay = '',
  });

  factory AvailableImportMember.fromJson(Map<String, dynamic> json) => AvailableImportMember(
        id: _asInt(json['id']),
        name: _asStr(json['name']),
        gender: _asStr(json['gender']),
        ownerUsername: _asStr(json['owner_username']),
        theirRelationDisplay: _asStr(json['their_relation_display']),
      );
}

class ImportedMembersSummary {
  final List<ImportedMemberLinkItem> imported;
  final List<AvailableImportMember> availableToImport;

  const ImportedMembersSummary({
    this.imported = const [],
    this.availableToImport = const [],
  });

  factory ImportedMembersSummary.fromJson(Map<String, dynamic> json) => ImportedMembersSummary(
        imported: (json['imported'] as List<dynamic>? ?? [])
            .map((e) => ImportedMemberLinkItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        availableToImport: (json['available_to_import'] as List<dynamic>? ?? [])
            .map((e) => AvailableImportMember.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class ConnectionsSummary {
  final List<FamilyConnectionItem> accepted;
  final List<FamilyConnectionItem> incomingPending;
  final List<FamilyConnectionItem> outgoingPending;

  const ConnectionsSummary({
    this.accepted = const [],
    this.incomingPending = const [],
    this.outgoingPending = const [],
  });

  factory ConnectionsSummary.fromJson(Map<String, dynamic> json) => ConnectionsSummary(
        accepted: (json['accepted'] as List<dynamic>? ?? [])
            .map((e) => FamilyConnectionItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        incomingPending: (json['incoming_pending'] as List<dynamic>? ?? [])
            .map((e) => FamilyConnectionItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        outgoingPending: (json['outgoing_pending'] as List<dynamic>? ?? [])
            .map((e) => FamilyConnectionItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}
