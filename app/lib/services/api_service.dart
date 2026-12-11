import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models.dart';

/// Error kinds, mirroring Website v5 app.js predictUrl / login handling.
/// The UI switches on [ApiException.kind], never on raw HTTP text.
class ApiException implements Exception {
  final String kind;
  final String message;
  final int? status;
  ApiException(this.kind, this.message, [this.status]);

  @override
  String toString() => message;
}

/// One service for every Backend v3.1 call, same as the website:
///   POST /auth/signup {email, password, plan} -> {token, user}
///   POST /auth/login  {email, password}       -> {token, user}
///   GET  /auth/me     (Bearer)                -> {user}
///   POST /auth/plan   (Bearer) {plan}         -> {user}
///   POST /predict     (Bearer) {url, use_token} -> verdict + usage
///   GET  /health                               -> {model_loaded, ...}
///
/// Login token still required for /predict. use_token=true (Backend v3.1)
/// skips the 429 monthly-limit gate and is NOT counted; the response has
/// paid_with_token=true. Against Backend v3 (not v3.1) a token check still
/// counts and still gets 429 at the limit.
class ApiService {
  final String baseUrl;
  final http.Client _client;

  ApiService(this.baseUrl, [http.Client? client])
      : _client = client ?? http.Client();

  Map<String, String> _headers([String? token]) {
    final headers = <String, String>{'Content-Type': 'application/json'};
    if (token != null && token.isNotEmpty) {
      headers['Authorization'] = 'Bearer $token';
    }
    return headers;
  }

  String _detail(http.Response response, String fallback) {
    try {
      final data = jsonDecode(response.body);
      if (data is Map && data['detail'] is String) {
        return data['detail'] as String;
      }
    } catch (_) {}
    return fallback;
  }

  Future<AuthResult> signup(String email, String password, String plan) async {
    final response = await _post(
      '/auth/signup',
      {'email': email, 'password': password, 'plan': plan},
    );
    if (response.statusCode == 200 || response.statusCode == 201) {
      return AuthResult.fromJson(
          jsonDecode(response.body) as Map<String, dynamic>);
    }
    throw ApiException(
      response.statusCode == 409
          ? 'exists'
          : response.statusCode == 422
              ? 'invalid'
              : 'http',
      _detail(response, 'Could not sign up.'),
      response.statusCode,
    );
  }

  Future<AuthResult> login(String email, String password) async {
    final response = await _post(
      '/auth/login',
      {'email': email, 'password': password},
    );
    if (response.statusCode == 200) {
      return AuthResult.fromJson(
          jsonDecode(response.body) as Map<String, dynamic>);
    }
    throw ApiException(
      response.statusCode == 401 ? 'wrong-password' : 'http',
      response.statusCode == 401
          ? 'Wrong email or password.'
          : _detail(response, 'Could not log in.'),
      response.statusCode,
    );
  }

  Future<AppUser> fetchMe(String token) async {
    final response = await _client.get(
      Uri.parse('$baseUrl/auth/me'),
      headers: _headers(token),
    );
    if (response.statusCode == 200) {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      return AppUser.fromJson(data['user'] as Map<String, dynamic>);
    }
    throw ApiException(
      'unauthorized',
      _detail(response, 'Your session ended — please log in again.'),
      response.statusCode,
    );
  }

  Future<AppUser> changePlan(String token, String plan) async {
    final response = await _post(
      '/auth/plan',
      {'plan': plan},
      token: token,
    );
    if (response.statusCode == 200) {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      return AppUser.fromJson(data['user'] as Map<String, dynamic>);
    }
    throw ApiException(
      response.statusCode == 401 ? 'unauthorized' : 'http',
      _detail(response, 'Could not change plan.'),
      response.statusCode,
    );
  }

  Future<PredictResult> predictUrl(
    String url,
    String token, {
    bool useToken = false,
  }) async {
    if (token.isEmpty) {
      throw ApiException('no-token', 'Log in first to check URLs.');
    }
    http.Response response;
    try {
      response = await _post(
        '/predict',
        {'url': url, 'use_token': useToken},
        token: token,
      );
    } catch (_) {
      // No fake verdict when the backend cannot be reached.
      throw ApiException(
        'offline',
        'Backend is offline — could not reach $baseUrl',
      );
    }
    if (response.statusCode == 200) {
      return PredictResult.fromJson(
          jsonDecode(response.body) as Map<String, dynamic>);
    }
    final kind = response.statusCode == 401
        ? 'unauthorized'
        : response.statusCode == 429
            ? 'limit'
            : response.statusCode == 422
                ? 'invalid'
                : response.statusCode == 503
                    ? 'model'
                    : 'http';
    throw ApiException(
      kind,
      _detail(response, 'Backend returned HTTP ${response.statusCode}'),
      response.statusCode,
    );
  }

  Future<bool> checkHealth() async {
    try {
      final response = await _client
          .get(Uri.parse('$baseUrl/health'))
          .timeout(const Duration(seconds: 5));
      if (response.statusCode != 200) return false;
      final data = jsonDecode(response.body);
      return data is Map && data['model_loaded'] == true;
    } catch (_) {
      return false;
    }
  }

  Future<http.Response> _post(
    String path,
    Map<String, dynamic> body, {
    String? token,
  }) {
    return _client.post(
      Uri.parse('$baseUrl$path'),
      headers: _headers(token),
      body: jsonEncode(body),
    );
  }
}
