import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

class OfflineCacheService {
  static const _prefix = 'offline_cache_v1_';

  Future<void> saveJson(String key, Map<String, dynamic> data) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('$_prefix$key', jsonEncode(data));
  }

  Future<Map<String, dynamic>?> readJson(String key) async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString('$_prefix$key');
    if (raw == null || raw.isEmpty) return null;
    try {
      return jsonDecode(raw) as Map<String, dynamic>;
    } catch (_) {
      return null;
    }
  }

  Future<void> saveListJson(String key, List<dynamic> items) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('$_prefix$key', jsonEncode(items));
  }

  Future<List<dynamic>?> readListJson(String key) async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString('$_prefix$key');
    if (raw == null || raw.isEmpty) return null;
    try {
      return jsonDecode(raw) as List<dynamic>;
    } catch (_) {
      return null;
    }
  }

  Future<Directory> _docsDir() async {
    final base = await getApplicationDocumentsDirectory();
    final dir = Directory('${base.path}/offline_docs');
    if (!await dir.exists()) {
      await dir.create(recursive: true);
    }
    return dir;
  }

  String _safeFileKey(String apiPath, String filename) {
    final cleanKey = apiPath.replaceAll(RegExp(r'[^a-zA-Z0-9._-]'), '_');
    final cleanName = filename.replaceAll(RegExp(r'[^a-zA-Z0-9._-]'), '_');
    return '${cleanKey}_$cleanName';
  }

  Future<File> saveDocumentBytes(String apiPath, String filename, Uint8List bytes) async {
    final dir = await _docsDir();
    final file = File('${dir.path}/${_safeFileKey(apiPath, filename)}');
    await file.writeAsBytes(bytes, flush: true);
    return file;
  }

  Future<File?> getCachedDocument(String apiPath, String filename) async {
    try {
      final dir = await _docsDir();
      final file = File('${dir.path}/${_safeFileKey(apiPath, filename)}');
      if (await file.exists()) {
        return file;
      }
    } catch (_) {
      return null;
    }
    return null;
  }

  Future<void> clearAll() async {
    final prefs = await SharedPreferences.getInstance();
    final keys = prefs.getKeys().where((k) => k.startsWith(_prefix)).toList();
    for (final key in keys) {
      await prefs.remove(key);
    }
    try {
      final dir = await _docsDir();
      if (await dir.exists()) {
        await dir.delete(recursive: true);
      }
    } catch (_) {}
  }
}
