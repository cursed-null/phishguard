import 'package:flutter/material.dart';

import 'config.dart';
import 'theme.dart';
import 'models.dart';
import 'screens/about_screen.dart';
import 'screens/account_screen.dart';
import 'screens/auth_screen.dart';
import 'screens/home_screen.dart';
import 'screens/pricing_screen.dart';
import 'screens/tokens_screen.dart';
import 'services/api_service.dart';
import 'services/local_store.dart';

/// PhishGuard Mobile App v2 — Flutter, Android + iPhone.
///
/// Linked to the SAME Backend v3.1 as Website v6 and Extension v3.2:
/// same account, same /predict API, same monthly limits, same tokens.
/// Spatial Depth theme (lib/theme.dart), matching Website v6 and
/// Extension v3.2 — light Bento + Minimal SaaS, 3D cards and buttons
/// with layered shadows, pointer tilt and press-down. No black / neon /
/// terminal / hacker look. Logic is unchanged from v1.
///
/// Publishing is postponed: this build is for local testing, demo and
/// portfolio only. No Play Store / App Store publishing in this version.
void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final store = await LocalStore.load();
  runApp(PhishGuardApp(store: store));
}

class PhishGuardApp extends StatefulWidget {
  final LocalStore store;
  const PhishGuardApp({super.key, required this.store});

  @override
  State<PhishGuardApp> createState() => _PhishGuardAppState();
}

class _PhishGuardAppState extends State<PhishGuardApp> {
  late ApiService _api;
  String? _token;
  AppUser? _user;
  int _tokenBalance = 0;
  int _tab = 0;
  bool _ready = false;

  @override
  void initState() {
    super.initState();
    _rebuildApi();
    _token = widget.store.token;
    _user = widget.store.savedUser;
    _tokenBalance = widget.store.tokenBalance;
    _refreshMe();
  }

  void _rebuildApi() {
    final baseUrl = AppConfig.resolveBaseUrl(widget.store.apiUrlOverride);
    _api = ApiService(baseUrl);
  }

  Future<void> _refreshMe() async {
    final token = _token;
    if (token == null || token.isEmpty) {
      setState(() => _ready = true);
      return;
    }
    try {
      final user = await _api.fetchMe(token);
      if (!mounted) return;
      setState(() {
        _user = user;
        _ready = true;
      });
    } catch (_) {
      // 401: session ended — clear it and show the login screen.
      await _logOut(silent: true);
      if (mounted) setState(() => _ready = true);
    }
  }

  Future<void> _onAuth(AuthResult result) async {
    await widget.store.saveAuth(result.token, result.user);
    setState(() {
      _token = result.token;
      _user = result.user;
      _tokenBalance = widget.store.tokenBalance;
      _tab = 0;
    });
  }

  Future<void> _logOut({bool silent = false}) async {
    await widget.store.clearAuth();
    setState(() {
      _token = null;
      _user = null;
      _tab = 0;
    });
    if (!silent && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Logged out.')),
      );
    }
  }

  void _onUserUpdated(AppUser user) {
    setState(() => _user = user);
    widget.store.saveAuth(_token ?? '', user);
  }

  Future<void> _onBaseUrlChanged(String url) async {
    await widget.store.saveApiUrlOverride(url);
    _rebuildApi();
    setState(() {});
    await _refreshMe();
  }

  Future<void> _onTokenBalanceChanged() async {
    setState(() => _tokenBalance = widget.store.tokenBalance);
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'PhishGuard',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF2563EB),
          brightness: Brightness.light,
        ),
        scaffoldBackgroundColor: AppColors.bg,
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          foregroundColor: AppColors.text,
          elevation: 0,
          centerTitle: false,
          shadowColor: Color(0xFF0F172A),
        ),
        // v2 screens use DepthCard / DepthButton from theme.dart instead
        // of plain Card / ElevatedButton; this theme stays as a fallback.
        cardTheme: CardTheme(
          color: Colors.white,
          elevation: 2,
          shadowColor: const Color(0xFF0F172A),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(20),
          ),
        ),
        navigationBarTheme: NavigationBarThemeData(
          backgroundColor: Colors.white,
          elevation: 8,
          shadowColor: const Color(0xFF0F172A),
          indicatorColor: AppColors.blueSoft,
          labelTextStyle: WidgetStateProperty.all(
            const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
          ),
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
      home: !_ready
          ? const Scaffold(
              body: Center(child: CircularProgressIndicator()),
            )
          : _user == null || _token == null
              ? AuthScreen(
                  api: _api,
                  store: widget.store,
                  onAuth: _onAuth,
                )
              : _HomeShell(
                  api: _api,
                  store: widget.store,
                  user: _user!,
                  token: _token!,
                  tokenBalance: _tokenBalance,
                  tab: _tab,
                  onTab: (i) => setState(() => _tab = i),
                  onUserUpdated: _onUserUpdated,
                  onTokenBalanceChanged: _onTokenBalanceChanged,
                  onLogOut: () => _logOut(),
                  onSessionExpired: () => _logOut(silent: true),
                  onBaseUrlChanged: _onBaseUrlChanged,
                ),
    );
  }
}

class _HomeShell extends StatelessWidget {
  final ApiService api;
  final LocalStore store;
  final AppUser user;
  final String token;
  final int tokenBalance;
  final int tab;
  final ValueChanged<int> onTab;
  final ValueChanged<AppUser> onUserUpdated;
  final VoidCallback onTokenBalanceChanged;
  final VoidCallback onLogOut;
  final VoidCallback onSessionExpired;
  final ValueChanged<String> onBaseUrlChanged;

  const _HomeShell({
    required this.api,
    required this.store,
    required this.user,
    required this.token,
    required this.tokenBalance,
    required this.tab,
    required this.onTab,
    required this.onUserUpdated,
    required this.onTokenBalanceChanged,
    required this.onLogOut,
    required this.onSessionExpired,
    required this.onBaseUrlChanged,
  });

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      HomeScreen(
        api: api,
        store: store,
        user: user,
        token: token,
        tokenBalance: tokenBalance,
        onUserUpdated: onUserUpdated,
        onTokenBalanceChanged: onTokenBalanceChanged,
        onSessionExpired: onSessionExpired,
      ),
      TokensScreen(
        store: store,
        balance: tokenBalance,
        onBalanceChanged: onTokenBalanceChanged,
      ),
      PricingScreen(
        api: api,
        token: token,
        user: user,
        onUserUpdated: onUserUpdated,
      ),
      AccountScreen(
        api: api,
        store: store,
        user: user,
        token: token,
        tokenBalance: tokenBalance,
        baseUrl: api.baseUrl,
        onLogOut: onLogOut,
        onUserUpdated: onUserUpdated,
        onBaseUrlChanged: onBaseUrlChanged,
      ),
      const AboutScreen(),
    ];
    return Scaffold(
      body: pages[tab],
      bottomNavigationBar: NavigationBar(
        selectedIndex: tab,
        onDestinationSelected: onTab,
        destinations: const [
          NavigationDestination(
              icon: Icon(Icons.shield_outlined),
              selectedIcon: Icon(Icons.shield),
              label: 'Scan'),
          NavigationDestination(
              icon: Icon(Icons.token_outlined),
              selectedIcon: Icon(Icons.token),
              label: 'Tokens'),
          NavigationDestination(
              icon: Icon(Icons.workspace_premium_outlined),
              selectedIcon: Icon(Icons.workspace_premium),
              label: 'Pricing'),
          NavigationDestination(
              icon: Icon(Icons.person_outline),
              selectedIcon: Icon(Icons.person),
              label: 'Account'),
          NavigationDestination(
              icon: Icon(Icons.info_outline),
              selectedIcon: Icon(Icons.info),
              label: 'About'),
        ],
      ),
    );
  }
}
