import 'dart:io';

/// Single place for the backend address.
///
/// Priority:
///   1. A URL the user types in Account > Backend address (saved on device).
///   2. `--dart-define=PHISHGUARD_API_URL=https://...` at build/run time.
///   3. The platform default below.
///
/// Platform defaults — why they differ:
///   * Android emulator: 10.0.2.2 is the emulator's alias for the host
///     computer's localhost. 127.0.0.1 inside the emulator is the
///     emulator itself, NOT your computer, so the backend would not be found.
///   * iOS simulator: it shares the Mac's network, so 127.0.0.1 works.
///   * A real phone: neither works. The phone and the computer must be on
///     the same Wi-Fi, and you must use the computer's LAN IP, e.g.
///     http://192.168.1.5:8000 — set it in Account > Backend address.
///   * Live (later, publishing is postponed): the Render address, e.g.
///     https://phishguard-backend.onrender.com — set it the same way.
class AppConfig {
  static const String _dartDefineUrl = String.fromEnvironment(
    'PHISHGUARD_API_URL',
    defaultValue: '',
  );

  static String defaultBaseUrl() {
    if (_dartDefineUrl.isNotEmpty) return _dartDefineUrl;
    if (Platform.isAndroid) return 'http://10.0.2.2:8000';
    // iOS simulator, macOS, Windows, web fallback.
    return 'http://127.0.0.1:8000';
  }

  /// Resolved at runtime: saved override wins, then the default above.
  static String resolveBaseUrl(String? savedOverride) {
    final override = (savedOverride ?? '').trim();
    if (override.isNotEmpty) return override;
    return defaultBaseUrl();
  }
}
