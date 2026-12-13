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

  String _apiPrefix(String apiPath) => '${apiPath.replaceAll(RegExp(r'[^a-zA-Z0-9._-]'), '_')}__';

  /// Detect the true file extension from magic bytes, Content-Type, or filename.
  static String detectExtension(
    Uint8List bytes, {
    String? contentType,
    String? filename,
  }) {
    if (bytes.length >= 3 && bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF) {
      return '.jpg';
    }
    if (bytes.length >= 4 && bytes[0] == 0x89 && bytes[1] == 0x50 && bytes[2] == 0x4E && bytes[3] == 0x47) {
      return '.png';
    }
    if (bytes.length >= 12 &&
        bytes[0] == 0x52 &&
        bytes[1] == 0x49 &&
        bytes[2] == 0x46 &&
        bytes[3] == 0x46 &&
        bytes[8] == 0x57 &&
        bytes[9] == 0x45 &&
        bytes[10] == 0x42 &&
        bytes[11] == 0x50) {
      return '.webp';
    }
    if (bytes.length >= 4 && bytes[0] == 0x25 && bytes[1] == 0x50 && bytes[2] == 0x44 && bytes[3] == 0x46) {
      return '.pdf';
    }
    if (bytes.length >= 4 && bytes[0] == 0x50 && bytes[1] == 0x4B && bytes[2] == 0x03 && bytes[3] == 0x04) {
      return '.zip';
    }

    final ct = (contentType ?? '').toLowerCase();
    if (ct.contains('jpeg') || ct.contains('jpg')) return '.jpg';
    if (ct.contains('png')) return '.png';
    if (ct.contains('webp')) return '.webp';
    if (ct.contains('pdf')) return '.pdf';
    if (ct.contains('zip')) return '.zip';

    final clean = (filename ?? '').toLowerCase();
    final dot = clean.lastIndexOf('.');
    if (dot != -1 && dot < clean.length - 1) {
      return clean.substring(dot);
    }
    return '.pdf';
  }

  String _resolveSafeFilename(String filename, String detectedExt) {
    final clean = filename.replaceAll(RegExp(r'[^a-zA-Z0-9._-]'), '_');
    final dot = clean.lastIndexOf('.');
    final stem = dot > 0 ? clean.substring(0, dot) : clean;
    return '$stem$detectedExt';
  }

  Future<File> saveDocumentBytes(
    String apiPath,
    String filename,
    Uint8List bytes, {
    String? contentType,
  }) async {
    final dir = await _docsDir();
    final prefix = _apiPrefix(apiPath);
    final ext = detectExtension(bytes, contentType: contentType, filename: filename);
    final safeName = _resolveSafeFilename(filename, ext);

    // Clean any stale cached files for the same API path (e.g. old .pdf for a .jpg)
    await for (final entity in dir.list()) {
      if (entity is File && entity.path.split('/').last.startsWith(prefix)) {
        try {
          await entity.delete();
        } catch (_) {}
      }
    }

    final file = File('${dir.path}/$prefix$safeName');
    await file.writeAsBytes(bytes, flush: true);
    return file;
  }

  Future<File?> getCachedDocument(String apiPath, String filename) async {
    try {
      final dir = await _docsDir();
      final prefix = _apiPrefix(apiPath);
      await for (final entity in dir.list()) {
        if (entity is File && entity.path.split('/').last.startsWith(prefix)) {
          return entity;
        }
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
