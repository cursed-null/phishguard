import 'dart:convert';

import 'package:shared_preferences/shared_preferences.dart';

import '../models.dart';
import '../utils.dart';

/// Local storage, mirroring Website v5 localStorage keys.
///
/// NOTE ON SECURITY: this build stores the login token in
/// SharedPreferences, the same place the website keeps it in
/// localStorage. That is fine for local testing and a portfolio demo.
/// For a real published app, store the token in
/// flutter_secure_storage (encrypted keystore / keychain) instead —
/// swap only this file; the rest of the app talks to LocalStore, not
/// to SharedPreferences directly. The password is NEVER stored here.
///
/// Keys mirror the website so the behaviour matches:
///   phishguard_token, phishguard_tokens, phishguard_token_history,
///   phishguard_history, phishguard_api_url (app-only override).
class LocalStore {
  static const _tokenKey = 'phishguard_token';
  static const _userKey = 'phishguard_user';
  static const _tokensKey = 'phishguard_tokens';
  static const _tokenHistoryKey = 'phishguard_token_history';
  static const _historyKey = 'phishguard_history';
  static const _apiUrlKey = 'phishguard_api_url';

  final SharedPreferences _prefs;
  LocalStore(this._prefs);

  static Future<LocalStore> load() async {
    return LocalStore(await SharedPreferences.getInstance());
  }

  // --- Auth ---
  String? get token => _prefs.getString(_tokenKey);
  Future<void> saveAuth(String token, AppUser user) async {
    await _prefs.setString(_tokenKey, token);
    await _prefs.setString(_userKey, jsonEncode(user.toJson()));
  }

  Future<void> clearAuth() async {
    await _prefs.remove(_tokenKey);
    await _prefs.remove(_userKey);
  }

  AppUser? get savedUser {
    final raw = _prefs.getString(_userKey);
    if (raw == null) return null;
    try {
      return AppUser.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } catch (_) {
      return null;
    }
  }

  // --- Backend address override (Account screen) ---
  String? get apiUrlOverride => _prefs.getString(_apiUrlKey);
  Future<void> saveApiUrlOverride(String url) async {
    if (url.trim().isEmpty) {
      await _prefs.remove(_apiUrlKey);
    } else {
      await _prefs.setString(_apiUrlKey, url.trim());
    }
  }

  // --- Tokens: 1 token = 1 extra scan, 5 welcome, demo packs, no payment.
  // Balance is on-device only, same honest limit as Website v5.
  int get tokenBalance {
    if (!_prefs.containsKey(_tokensKey)) {
      // Welcome bonus is granted lazily, exactly like the website.
      return welcomeTokens;
    }
    return _prefs.getInt(_tokensKey) ?? 0;
  }

  Future<int> setTokenBalance(int value) async {
    final safe = value < 0 ? 0 : value;
    await _prefs.setInt(_tokensKey, safe);
    return safe;
  }

  Future<int> addTokens(int n, String reason) async {
    final balance = await setTokenBalance(tokenBalance + n);
    await _logTokenEvent(n, reason);
    return balance;
  }

  /// Spend 1 token. Returns false when the balance is 0.
  /// Call ONLY after a successful check, never before.
  Future<bool> spendToken(String reason) async {
    if (tokenBalance < 1) return false;
    await setTokenBalance(tokenBalance - 1);
    await _logTokenEvent(-1, reason);
    return true;
  }

  Future<void> _logTokenEvent(int amount, String reason) async {
    final list = tokenHistory;
    list.insert(0, {
      'amount': amount,
      'reason': reason,
      'at': DateTime.now().toIso8601String(),
    });
    await _prefs.setString(
        _tokenHistoryKey, jsonEncode(list.take(50).toList()));
  }

  List<Map<String, dynamic>> get tokenHistory {
    final raw = _prefs.getString(_tokenHistoryKey);
    if (raw == null) return [];
    try {
      final decoded = jsonDecode(raw);
      if (decoded is List) {
        return decoded
            .map((e) => Map<String, dynamic>.from(e as Map))
            .toList();
      }
    } catch (_) {}
    return [];
  }

  // --- Scan history: local only, last 10 checks ---
  List<ScanHistoryEntry> get history {
    final raw = _prefs.getString(_historyKey);
    if (raw == null) return [];
    try {
      final decoded = jsonDecode(raw);
      if (decoded is List) {
        return decoded
            .map((e) => ScanHistoryEntry.fromJson(
                Map<String, dynamic>.from(e as Map)))
            .toList();
      }
    } catch (_) {}
    return [];
  }

  Future<void> addHistory(ScanHistoryEntry entry) async {
    final list = history;
    list.insert(0, entry);
    await _prefs.setString(_historyKey,
        jsonEncode(list.take(maxHistory).map((e) => e.toJson()).toList()));
  }
}
