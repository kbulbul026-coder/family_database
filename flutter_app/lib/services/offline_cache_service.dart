import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

enum DocumentKind { image, pdf, zip, other }

class DetectedFileFormat {
  final DocumentKind kind;
  final String extension;
  final String mimeType;
  final String label;

  const DetectedFileFormat({
    required this.kind,
    required this.extension,
    required this.mimeType,
    required this.label,
  });

  bool get isImage => kind == DocumentKind.image;
  bool get isPdf => kind == DocumentKind.pdf;
}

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

  static bool _containsPdfHeader(Uint8List bytes) {
    final limit = bytes.length < 1024 ? bytes.length : 1024;
    if (limit < 5) return false;
    for (var i = 0; i <= limit - 5; i++) {
      if (bytes[i] == 0x25 &&
          bytes[i + 1] == 0x50 &&
          bytes[i + 2] == 0x44 &&
          bytes[i + 3] == 0x46 &&
          bytes[i + 4] == 0x2D) {
        return true;
      }
    }
    return false;
  }

  /// Detect the true document format from magic bytes first, then Content-Type, then filename.
  static DetectedFileFormat detectFormat(
    Uint8List bytes, {
    String? contentType,
    String? filename,
  }) {
    if (bytes.length >= 3 && bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.jpg',
        mimeType: 'image/jpeg',
        label: 'JPEG Photo',
      );
    }
    if (bytes.length >= 4 && bytes[0] == 0x89 && bytes[1] == 0x50 && bytes[2] == 0x4E && bytes[3] == 0x47) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.png',
        mimeType: 'image/png',
        label: 'PNG Image',
      );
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
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.webp',
        mimeType: 'image/webp',
        label: 'WebP Image',
      );
    }
    if (bytes.length >= 6 &&
        bytes[0] == 0x47 &&
        bytes[1] == 0x49 &&
        bytes[2] == 0x46 &&
        bytes[3] == 0x38 &&
        (bytes[4] == 0x37 || bytes[4] == 0x39) &&
        bytes[5] == 0x61) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.gif',
        mimeType: 'image/gif',
        label: 'GIF Image',
      );
    }
    if (bytes.length >= 2 && bytes[0] == 0x42 && bytes[1] == 0x4D) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.bmp',
        mimeType: 'image/bmp',
        label: 'BMP Image',
      );
    }
    if (_containsPdfHeader(bytes)) {
      return const DetectedFileFormat(
        kind: DocumentKind.pdf,
        extension: '.pdf',
        mimeType: 'application/pdf',
        label: 'PDF Document',
      );
    }
    if (bytes.length >= 4 && bytes[0] == 0x50 && bytes[1] == 0x4B && bytes[2] == 0x03 && bytes[3] == 0x04) {
      return const DetectedFileFormat(
        kind: DocumentKind.zip,
        extension: '.zip',
        mimeType: 'application/zip',
        label: 'ZIP Archive',
      );
    }

    final ct = (contentType ?? '').split(';').first.trim().toLowerCase();
    if (ct.contains('jpeg') || ct.contains('jpg')) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.jpg',
        mimeType: 'image/jpeg',
        label: 'JPEG Photo',
      );
    }
    if (ct.contains('png')) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.png',
        mimeType: 'image/png',
        label: 'PNG Image',
      );
    }
    if (ct.contains('webp')) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.webp',
        mimeType: 'image/webp',
        label: 'WebP Image',
      );
    }
    if (ct.contains('gif')) {
      return const DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.gif',
        mimeType: 'image/gif',
        label: 'GIF Image',
      );
    }
    if (ct.startsWith('image/')) {
      return DetectedFileFormat(
        kind: DocumentKind.image,
        extension: '.jpg',
        mimeType: ct,
        label: 'Image',
      );
    }
    if (ct.contains('pdf')) {
      return const DetectedFileFormat(
        kind: DocumentKind.pdf,
        extension: '.pdf',
        mimeType: 'application/pdf',
        label: 'PDF Document',
      );
    }
    if (ct.contains('zip')) {
      return const DetectedFileFormat(
        kind: DocumentKind.zip,
        extension: '.zip',
        mimeType: 'application/zip',
        label: 'ZIP Archive',
      );
    }

    final clean = (filename ?? '').toLowerCase();
    final dot = clean.lastIndexOf('.');
    if (dot != -1 && dot < clean.length - 1) {
      final ext = clean.substring(dot);
      switch (ext) {
        case '.jpg':
        case '.jpeg':
          return DetectedFileFormat(
            kind: DocumentKind.image,
            extension: ext,
            mimeType: 'image/jpeg',
            label: 'JPEG Photo',
          );
        case '.png':
          return const DetectedFileFormat(
            kind: DocumentKind.image,
            extension: '.png',
            mimeType: 'image/png',
            label: 'PNG Image',
          );
        case '.webp':
          return const DetectedFileFormat(
            kind: DocumentKind.image,
            extension: '.webp',
            mimeType: 'image/webp',
            label: 'WebP Image',
          );
        case '.gif':
          return const DetectedFileFormat(
            kind: DocumentKind.image,
            extension: '.gif',
            mimeType: 'image/gif',
            label: 'GIF Image',
          );
        case '.pdf':
          return const DetectedFileFormat(
            kind: DocumentKind.pdf,
            extension: '.pdf',
            mimeType: 'application/pdf',
            label: 'PDF Document',
          );
        case '.zip':
          return const DetectedFileFormat(
            kind: DocumentKind.zip,
            extension: '.zip',
            mimeType: 'application/zip',
            label: 'ZIP Archive',
          );
        default:
          return DetectedFileFormat(
            kind: DocumentKind.other,
            extension: ext,
            mimeType: 'application/octet-stream',
            label: 'File ($ext)',
          );
      }
    }
    return const DetectedFileFormat(
      kind: DocumentKind.other,
      extension: '.bin',
      mimeType: 'application/octet-stream',
      label: 'Unknown File',
    );
  }

  /// Detect the true file extension from magic bytes, Content-Type, or filename.
  static String detectExtension(
    Uint8List bytes, {
    String? contentType,
    String? filename,
  }) {
    return detectFormat(bytes, contentType: contentType, filename: filename).extension;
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
