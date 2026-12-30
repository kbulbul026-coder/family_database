import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

import '../config/app_config.dart';
import '../models/family_models.dart';

class ApiException implements Exception {
  final int statusCode;
  final String message;

  ApiException(this.statusCode, this.message);

  @override
  String toString() => message;
}

class DownloadedPayload {
  final Uint8List bytes;
  final String? filename;
  final String? contentType;

  const DownloadedPayload({
    required this.bytes,
    this.filename,
    this.contentType,
  });
}

class ApiClient {
  static const _kBaseUrlKey = 'api_base_url';
  static const _kAccessTokenKey = 'jwt_access_token';
  static const _kRefreshTokenKey = 'jwt_refresh_token';
  static const _kUserJsonKey = 'auth_user_json';
  static const _requestTimeout = Duration(seconds: 45);
  static const _uploadTimeout = Duration(seconds: 120);

  final http.Client _http;
  final FlutterSecureStorage _secureStorage;

  String _baseUrl = AppConfig.defaultBaseUrl;
  String? _accessToken;
  String? _refreshToken;
  UserProfile? _currentUser;
  Future<bool>? _refreshInFlight;

  ApiClient({http.Client? httpClient, FlutterSecureStorage? secureStorage})
      : _http = httpClient ?? http.Client(),
        _secureStorage = secureStorage ?? const FlutterSecureStorage();

  String get baseUrl => _baseUrl;
  UserProfile? get currentUser => _currentUser;
  bool get isAuthenticated => _accessToken != null && _accessToken!.isNotEmpty;

  Future<void> init() async {
    final prefs = await SharedPreferences.getInstance();
    _baseUrl = AppConfig.normalizeBaseUrl(prefs.getString(_kBaseUrlKey) ?? AppConfig.defaultBaseUrl);
    try {
      _accessToken = await _secureStorage.read(key: _kAccessTokenKey);
      _refreshToken = await _secureStorage.read(key: _kRefreshTokenKey);
    } catch (_) {
      _accessToken = prefs.getString(_kAccessTokenKey);
      _refreshToken = prefs.getString(_kRefreshTokenKey);
    }
    final userRaw = prefs.getString(_kUserJsonKey);
    if (userRaw != null && userRaw.isNotEmpty) {
      try {
        _currentUser = UserProfile.fromJson(jsonDecode(userRaw) as Map<String, dynamic>);
      } catch (_) {
        _currentUser = null;
      }
    }
  }

  Future<void> setBaseUrl(String rawUrl) async {
    _baseUrl = AppConfig.normalizeBaseUrl(rawUrl);
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kBaseUrlKey, _baseUrl);
  }

  Future<void> _saveSession({
    required String access,
    required String refresh,
    required UserProfile user,
  }) async {
    _accessToken = access;
    _refreshToken = refresh;
    _currentUser = user;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kUserJsonKey, jsonEncode(user.toJson()));
    try {
      await _secureStorage.write(key: _kAccessTokenKey, value: access);
      await _secureStorage.write(key: _kRefreshTokenKey, value: refresh);
    } catch (_) {
      await prefs.setString(_kAccessTokenKey, access);
      await prefs.setString(_kRefreshTokenKey, refresh);
    }
  }

  Future<void> updateCachedUser(UserProfile user) async {
    _currentUser = user;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kUserJsonKey, jsonEncode(user.toJson()));
  }

  Future<void> clearSession() async {
    _accessToken = null;
    _refreshToken = null;
    _currentUser = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_kUserJsonKey);
    await prefs.remove(_kAccessTokenKey);
    await prefs.remove(_kRefreshTokenKey);
    try {
      await _secureStorage.delete(key: _kAccessTokenKey);
      await _secureStorage.delete(key: _kRefreshTokenKey);
    } catch (_) {}
  }

  Uri _uri(String path) => Uri.parse('$_baseUrl$path');

  Map<String, String> _headers({bool jsonBody = true}) {
    final headers = <String, String>{};
    if (jsonBody) headers['Content-Type'] = 'application/json';
    if (_accessToken != null && _accessToken!.isNotEmpty) {
      headers['Authorization'] = 'Bearer $_accessToken';
    }
    return headers;
  }

  Future<UserProfile> login(String username, String password) async {
    final res = await _http
        .post(
          _uri('/api/auth/login/'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'username': username, 'password': password}),
        )
        .timeout(_requestTimeout);
    final payload = _decodeJson(res);
    if (res.statusCode != 200) {
      throw ApiException(res.statusCode, _extractError(payload, 'Login failed.'));
    }
    final user = UserProfile.fromJson(payload['user'] as Map<String, dynamic>);
    await _saveSession(
      access: payload['access'] as String,
      refresh: payload['refresh'] as String,
      user: user,
    );
    return user;
  }

  Future<UserProfile> register({
    required String username,
    required String email,
    required String password,
    String name = '',
    String fatherName = '',
    String motherName = '',
  }) async {
    final res = await _http
        .post(
          _uri('/api/auth/register/'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'username': username,
            'email': email,
            'password': password,
            'name': name,
            'father_name': fatherName,
            'mother_name': motherName,
          }),
        )
        .timeout(_requestTimeout);
    final payload = _decodeJson(res);
    if (res.statusCode != 201) {
      throw ApiException(res.statusCode, _extractError(payload, 'Registration failed.'));
    }
    final user = UserProfile.fromJson(payload['user'] as Map<String, dynamic>);
    await _saveSession(
      access: payload['access'] as String,
      refresh: payload['refresh'] as String,
      user: user,
    );
    return user;
  }

  Future<bool> _refreshAccessToken() {
    final existing = _refreshInFlight;
    if (existing != null) return existing;
    final future = _performTokenRefresh();
    _refreshInFlight = future;
    future.whenComplete(() {
      if (identical(_refreshInFlight, future)) {
        _refreshInFlight = null;
      }
    });
    return future;
  }

  Future<bool> _performTokenRefresh() async {
    final token = _refreshToken;
    if (token == null || token.isEmpty) return false;
    final http.Response res;
    try {
      res = await _http
          .post(
            _uri('/api/auth/refresh/'),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({'refresh': token}),
          )
          .timeout(_requestTimeout);
    } catch (_) {
      return false;
    }
    if (res.statusCode == 401 || res.statusCode == 403) {
      await clearSession();
      return false;
    }
    if (res.statusCode != 200) return false;
    final data = _decodeJson(res);
    final newAccess = data['access'] as String?;
    final newRefresh = data['refresh'] as String? ?? token;
    if (newAccess == null || newAccess.isEmpty) return false;
    _accessToken = newAccess;
    _refreshToken = newRefresh;
    try {
      await _secureStorage.write(key: _kAccessTokenKey, value: newAccess);
      await _secureStorage.write(key: _kRefreshTokenKey, value: newRefresh);
    } catch (_) {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_kAccessTokenKey, newAccess);
      await prefs.setString(_kRefreshTokenKey, newRefresh);
    }
    return true;
  }

  Future<dynamic> requestJson(
    String method,
    String path, {
    Map<String, dynamic>? body,
  }) async {
    Future<http.Response> send() {
      final uri = _uri(path);
      final headers = _headers();
      switch (method) {
        case 'GET':
          return _http.get(uri, headers: headers).timeout(_requestTimeout);
        case 'POST':
          return _http
              .post(uri, headers: headers, body: jsonEncode(body ?? {}))
              .timeout(_requestTimeout);
        case 'PATCH':
          return _http
              .patch(uri, headers: headers, body: jsonEncode(body ?? {}))
              .timeout(_requestTimeout);
        case 'DELETE':
          return _http.delete(uri, headers: headers).timeout(_requestTimeout);
        default:
          throw UnsupportedError('Unsupported method $method');
      }
    }

    var res = await send();
    if (res.statusCode == 401 && await _refreshAccessToken()) {
      res = await send();
    }
    if (res.statusCode == 204 || res.body.isEmpty) {
      if (res.statusCode >= 200 && res.statusCode < 300) return {};
      throw ApiException(res.statusCode, 'Request failed (${res.statusCode}).');
    }
    final decoded = _decodeAnyJson(res);
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw ApiException(res.statusCode, _extractError(decoded, 'Request failed (${res.statusCode}).'));
    }
    return decoded;
  }

  Future<Map<String, dynamic>> sendMultipart(
    String method,
    String path, {
    required Map<String, String> fields,
    Map<String, File> files = const {},
  }) async {
    Future<http.StreamedResponse> send() async {
      final req = http.MultipartRequest(method, _uri(path));
      if (_accessToken != null && _accessToken!.isNotEmpty) {
        req.headers['Authorization'] = 'Bearer $_accessToken';
      }
      req.fields.addAll(fields);
      for (final entry in files.entries) {
        req.files.add(await http.MultipartFile.fromPath(entry.key, entry.value.path));
      }
      return req.send().timeout(_uploadTimeout);
    }

    var streamed = await send();
    if (streamed.statusCode == 401 && await _refreshAccessToken()) {
      streamed = await send();
    }
    final res = await http.Response.fromStream(streamed).timeout(_uploadTimeout);
    final decoded = _decodeJson(res);
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw ApiException(res.statusCode, _extractError(decoded, 'Upload failed (${res.statusCode}).'));
    }
    return decoded;
  }

  Future<DownloadedPayload> downloadFile(String path) async {
    var res = await _http.get(_uri(path), headers: _headers(jsonBody: false)).timeout(_uploadTimeout);
    if (res.statusCode == 401 && await _refreshAccessToken()) {
      res = await _http.get(_uri(path), headers: _headers(jsonBody: false)).timeout(_uploadTimeout);
    }
    if (res.statusCode < 200 || res.statusCode >= 300) {
      throw ApiException(res.statusCode, 'Download failed (${res.statusCode}).');
    }
    String? filename;
    final cd = res.headers['content-disposition'];
    if (cd != null) {
      final match = RegExp(r'filename="([^"]+)"').firstMatch(cd) ??
          RegExp(r'filename=([^;\s]+)').firstMatch(cd);
      if (match != null) {
        filename = match.group(1)?.trim();
      }
    }
    return DownloadedPayload(
      bytes: res.bodyBytes,
      filename: filename,
      contentType: res.headers['content-type'],
    );
  }

  Future<Uint8List> getBytes(String path) async {
    final payload = await downloadFile(path);
    return payload.bytes;
  }

  Map<String, dynamic> _decodeJson(http.Response res) {
    final any = _decodeAnyJson(res);
    return any is Map<String, dynamic> ? any : {'detail': res.body};
  }

  dynamic _decodeAnyJson(http.Response res) {
    try {
      return jsonDecode(utf8.decode(res.bodyBytes));
    } catch (_) {
      return {'detail': res.body};
    }
  }

  String _extractError(dynamic payload, String fallback) {
    if (payload is Map<String, dynamic>) {
      if (payload['detail'] != null) return payload['detail'].toString();
      for (final entry in payload.entries) {
        final v = entry.value;
        if (v is List && v.isNotEmpty) return '${entry.key}: ${v.first}';
        if (v != null) return '${entry.key}: $v';
      }
    }
    return fallback;
  }
}
