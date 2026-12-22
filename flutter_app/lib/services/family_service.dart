import 'dart:io';

import '../models/family_models.dart';
import 'api_client.dart';
import 'offline_cache_service.dart';

class FamilyService {
  final ApiClient api;
  final OfflineCacheService cache;

  FamilyService(this.api, this.cache);

  Future<UserProfile> fetchMe() async {
    final data = await api.requestJson('GET', '/api/auth/me/') as Map<String, dynamic>;
    final user = UserProfile.fromJson(data['user'] as Map<String, dynamic>);
    await api.updateCachedUser(user);
    return user;
  }

  Future<void> updateProfile({
    required Map<String, String> fields,
    File? imageFile,
    List<int>? siblings,
  }) async {
    if (imageFile != null) {
      await api.sendMultipart('PATCH', '/api/auth/me/', fields: fields, files: {'image': imageFile});
      if (siblings != null) {
        await api.requestJson('PATCH', '/api/auth/me/', body: {'siblings': siblings});
      }
    } else {
      final body = <String, dynamic>{...fields, if (siblings != null) 'siblings': siblings};
      await api.requestJson('PATCH', '/api/auth/me/', body: body);
    }
  }

  Future<AppChoices> fetchChoices() async {
    try {
      final data = await api.requestJson('GET', '/api/choices/') as Map<String, dynamic>;
      await cache.saveJson('choices', data);
      return AppChoices.fromJson(data);
    } catch (e) {
      final cached = await cache.readJson('choices');
      if (cached != null) return AppChoices.fromJson(cached);
      rethrow;
    }
  }

  Future<MemberDashboard> fetchDashboard({int? personId}) async {
    final key = 'dashboard_${personId ?? "me"}';
    final path = personId == null ? '/api/dashboard/' : '/api/people/$personId/dashboard/';
    try {
      final data = await api.requestJson('GET', path) as Map<String, dynamic>;
      await cache.saveJson(key, data);
      return MemberDashboard.fromJson(data);
    } catch (e) {
      final cached = await cache.readJson(key);
      if (cached != null) {
        return MemberDashboard.fromJson(cached, fromCache: true);
      }
      rethrow;
    }
  }

  Future<List<PersonModel>> fetchPeople({String query = '', String filter = ''}) async {
    final params = <String>[];
    if (query.trim().isNotEmpty) params.add('q=${Uri.encodeQueryComponent(query.trim())}');
    if (filter.trim().isNotEmpty) params.add('filter=${Uri.encodeQueryComponent(filter.trim())}');
    final qs = params.isEmpty ? '' : '?${params.join('&')}';
    try {
      final raw = await api.requestJson('GET', '/api/people/$qs') as List<dynamic>;
      if (qs.isEmpty) {
        await cache.saveListJson('people_all', raw);
      }
      return raw.map((e) => PersonModel.fromJson(e as Map<String, dynamic>)).toList();
    } catch (e) {
      if (qs.isEmpty) {
        final cached = await cache.readListJson('people_all');
        if (cached != null) {
          return cached.map((e) => PersonModel.fromJson(e as Map<String, dynamic>)).toList();
        }
      }
      rethrow;
    }
  }

  Future<void> saveFamilyMember({
    int? personId,
    required Map<String, String> fields,
    File? imageFile,
    List<int>? siblings,
  }) async {
    final path = personId == null ? '/api/people/' : '/api/people/$personId/';
    final method = personId == null ? 'POST' : 'PATCH';
    if (imageFile != null) {
      final res = await api.sendMultipart(method, path, fields: fields, files: {'image': imageFile});
      if (siblings != null) {
        final targetId = personId ?? res['id'];
        if (targetId != null) {
          await api.requestJson('PATCH', '/api/people/$targetId/', body: {'siblings': siblings});
        }
      }
    } else {
      final body = <String, dynamic>{...fields, if (siblings != null) 'siblings': siblings};
      await api.requestJson(method, path, body: body);
    }
  }

  Future<void> deleteFamilyMember(int personId) async {
    await api.requestJson('DELETE', '/api/people/$personId/');
  }

  Future<void> saveChildRecord({
    required String resource,
    int? recordId,
    required Map<String, String> fields,
    Map<String, File> files = const {},
  }) async {
    final path = recordId == null ? '/api/$resource/' : '/api/$resource/$recordId/';
    final method = recordId == null ? 'POST' : 'PATCH';
    if (files.isNotEmpty) {
      await api.sendMultipart(method, path, fields: fields, files: files);
    } else {
      await api.requestJson(method, path, body: fields);
    }
  }

  Future<void> deleteChildRecord(String resource, int recordId) async {
    await api.requestJson('DELETE', '/api/$resource/$recordId/');
  }

  Future<Map<String, dynamic>> moveDocument({
    required String sourceKind,
    required int sourceId,
    required String sourceField,
    required int targetPersonId,
    required String targetKind,
    required String targetField,
    int? targetRecordId,
    bool deleteSource = false,
    Map<String, String> metadata = const {},
  }) async {
    final body = <String, dynamic>{
      'target_person': targetPersonId,
      'target_kind': targetKind,
      'target_field': targetField,
      'delete_source': deleteSource,
      'metadata': metadata,
    };
    if (targetRecordId != null) {
      body['target_record_id'] = targetRecordId;
    }
    final res = await api.requestJson(
      'POST',
      '/api/documents/$sourceKind/$sourceId/$sourceField/move/',
      body: body,
    );
    return res as Map<String, dynamic>;
  }

  Future<FamilyTreeData> fetchFamilyTree({int? personId}) async {
    final key = 'family_tree_${personId ?? "me"}';
    final path = personId == null ? '/api/family-tree/' : '/api/people/$personId/family-tree/';
    try {
      final data = await api.requestJson('GET', path) as Map<String, dynamic>;
      await cache.saveJson(key, data);
      return FamilyTreeData.fromJson(data);
    } catch (e) {
      final cached = await cache.readJson(key);
      if (cached != null) return FamilyTreeData.fromJson(cached);
      rethrow;
    }
  }

  Future<FamilyChartData> fetchFamilyTreeChart({int? personId}) async {
    final key = 'family_tree_chart_${personId ?? "me"}';
    final path = personId == null ? '/api/family-tree/chart/' : '/api/people/$personId/family-tree/chart/';
    try {
      final data = await api.requestJson('GET', path) as Map<String, dynamic>;
      await cache.saveJson(key, data);
      return FamilyChartData.fromJson(data);
    } catch (e) {
      final cached = await cache.readJson(key);
      if (cached != null) return FamilyChartData.fromJson(cached);
      rethrow;
    }
  }

  Future<PersonModel> convertParentToPerson(int parentId, {String relation = ''}) async {
    final data = await api.requestJson(
      'POST',
      '/api/parents/$parentId/convert/',
      body: {
        if (relation.isNotEmpty) 'relation': relation,
      },
    ) as Map<String, dynamic>;
    return PersonModel.fromJson(data['person'] as Map<String, dynamic>);
  }

  Future<void> convertPersonToParent(
    int personId, {
    String role = 'father',
    List<int> childIds = const [],
  }) async {
    await api.requestJson(
      'POST',
      '/api/people/$personId/convert-to-parent/',
      body: {
        'role': role,
        'child_ids': childIds,
      },
    );
  }

  Future<List<ExpiringAlert>> fetchAllExpiringAlerts() async {
    try {
      final data = await api.requestJson('GET', '/api/alerts/expiring/?days=30') as Map<String, dynamic>;
      await cache.saveJson('expiring_alerts', data);
      return (data['alerts'] as List<dynamic>? ?? [])
          .map((e) => ExpiringAlert.fromJson(e as Map<String, dynamic>))
          .toList();
    } catch (e) {
      final cached = await cache.readJson('expiring_alerts');
      if (cached != null) {
        return (cached['alerts'] as List<dynamic>? ?? [])
            .map((e) => ExpiringAlert.fromJson(e as Map<String, dynamic>))
            .toList();
      }
      return [];
    }
  }

  Future<List<ActivityLogItem>> fetchActivityLog() async {
    try {
      final data = await api.requestJson('GET', '/api/activity/') as Map<String, dynamic>;
      await cache.saveJson('activity_log', data);
      return (data['logs'] as List<dynamic>? ?? [])
          .map((e) => ActivityLogItem.fromJson(e as Map<String, dynamic>))
          .toList();
    } catch (e) {
      final cached = await cache.readJson('activity_log');
      if (cached != null) {
        return (cached['logs'] as List<dynamic>? ?? [])
            .map((e) => ActivityLogItem.fromJson(e as Map<String, dynamic>))
            .toList();
      }
      rethrow;
    }
  }

  Future<File> downloadAndCacheFile(String apiPath, String fallbackName) async {
    try {
      final payload = await api.downloadFile('$apiPath?download=1');
      final effectiveName = (payload.filename != null && payload.filename!.isNotEmpty)
          ? payload.filename!
          : fallbackName;
      return await cache.saveDocumentBytes(
        apiPath,
        effectiveName,
        payload.bytes,
        contentType: payload.contentType,
      );
    } catch (e) {
      final existing = await cache.getCachedDocument(apiPath, fallbackName);
      if (existing != null) return existing;
      rethrow;
    }
  }

  Future<HandoversSummary> fetchHandovers() async {
    final data = await api.requestJson('GET', '/api/handovers/') as Map<String, dynamic>;
    return HandoversSummary.fromJson(data);
  }

  Future<ProfileHandoverItem> createHandover({
    required int personId,
    String targetUsername = '',
    bool keepConnected = true,
  }) async {
    final data = await api.requestJson(
      'POST',
      '/api/handovers/',
      body: {
        'person_id': personId,
        'target_username': targetUsername.trim(),
        'keep_connected': keepConnected,
      },
    ) as Map<String, dynamic>;
    return ProfileHandoverItem.fromJson(data);
  }

  Future<void> acceptHandover(
    int handoverId, {
    String addSenderAsRelation = '',
    bool shareDocsWithSender = false,
  }) async {
    await api.requestJson(
      'POST',
      '/api/handovers/$handoverId/accept/',
      body: {
        'add_sender_as_relation': addSenderAsRelation,
        'share_docs_with_sender': shareDocsWithSender,
      },
    );
  }

  Future<void> claimHandoverCode(
    String claimCode, {
    String addSenderAsRelation = '',
    bool shareDocsWithSender = false,
  }) async {
    await api.requestJson(
      'POST',
      '/api/handovers/claim/',
      body: {
        'claim_code': claimCode.trim(),
        'add_sender_as_relation': addSenderAsRelation,
        'share_docs_with_sender': shareDocsWithSender,
      },
    );
  }

  Future<void> declineHandover(int handoverId) async {
    await api.requestJson('POST', '/api/handovers/$handoverId/decline/');
  }

  Future<void> cancelHandover(int handoverId) async {
    await api.requestJson('POST', '/api/handovers/$handoverId/cancel/');
  }

  Future<ConnectionsSummary> fetchConnections() async {
    final data = await api.requestJson('GET', '/api/connections/') as Map<String, dynamic>;
    return ConnectionsSummary.fromJson(data);
  }

  Future<void> requestConnection({
    required String username,
    String relation = '',
    bool shareDocs = false,
    bool shareTree = true,
    bool allowEdit = false,
  }) async {
    await api.requestJson(
      'POST',
      '/api/connections/',
      body: {
        'username': username.trim(),
        'relation': relation,
        'share_docs': shareDocs,
        'share_tree': shareTree,
        'allow_edit': allowEdit,
      },
    );
  }

  Future<void> respondConnection(
    int connectionId, {
    required String action,
    String relation = '',
    bool shareDocs = false,
    bool shareTree = true,
    bool allowEdit = false,
  }) async {
    await api.requestJson(
      'POST',
      '/api/connections/$connectionId/respond/',
      body: {
        'action': action,
        'relation': relation,
        'share_docs': shareDocs,
        'share_tree': shareTree,
        'allow_edit': allowEdit,
      },
    );
  }

  Future<void> updateConnection(
    int connectionId, {
    bool? shareDocs,
    bool? shareTree,
    bool? allowEdit,
    String? relation,
  }) async {
    final body = <String, dynamic>{};
    if (shareDocs != null) body['share_docs'] = shareDocs;
    if (shareTree != null) body['share_tree'] = shareTree;
    if (allowEdit != null) body['allow_edit'] = allowEdit;
    if (relation != null) body['relation'] = relation;
    await api.requestJson('PATCH', '/api/connections/$connectionId/', body: body);
  }

  Future<void> removeConnection(int connectionId) async {
    await api.requestJson('DELETE', '/api/connections/$connectionId/');
  }

  Future<UserProfile> createMemberLogin({
    required int personId,
    required String username,
    required String password,
    String email = '',
    bool keepConnected = true,
    bool allowEditByCreator = true,
    bool shareDocsWithCreator = true,
    bool shareMyDocs = false,
    bool allowMemberEditMe = false,
  }) async {
    final data = await api.requestJson(
      'POST',
      '/api/people/$personId/create-login/',
      body: {
        'username': username.trim(),
        'password': password,
        'email': email.trim(),
        'keep_connected': keepConnected,
        'allow_edit_by_creator': allowEditByCreator,
        'share_docs_with_creator': shareDocsWithCreator,
        'share_my_docs': shareMyDocs,
        'allow_member_edit_me': allowMemberEditMe,
      },
    ) as Map<String, dynamic>;
    return UserProfile.fromJson(data['user'] as Map<String, dynamic>);
  }

  Future<ImportedMembersSummary> fetchImportedMembers() async {
    final data = await api.requestJson('GET', '/api/imported-members/') as Map<String, dynamic>;
    return ImportedMembersSummary.fromJson(data);
  }

  Future<void> importConnectedMember(int personId, {String relation = ''}) async {
    await api.requestJson(
      'POST',
      '/api/imported-members/',
      body: {
        'person_id': personId,
        'relation': relation,
      },
    );
  }

  Future<void> removeImportedMember(int linkId) async {
    await api.requestJson('DELETE', '/api/imported-members/$linkId/');
  }
}
