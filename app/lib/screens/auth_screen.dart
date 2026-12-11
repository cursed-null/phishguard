import 'package:flutter/material.dart';

import '../models.dart';
import '../services/api_service.dart';
import '../services/local_store.dart';
import '../theme.dart';

/// Login / Signup screen — v2 Spatial Depth, matching Website v6.
/// Same account as Website v6 and Extension v3.2.
/// The password is sent to /auth/login or /auth/signup and is NEVER stored.
/// Logic is UNCHANGED from v1.
class AuthScreen extends StatefulWidget {
  final ApiService api;
  final LocalStore store;
  final ValueChanged<AuthResult> onAuth;
  const AuthScreen({
    super.key,
    required this.api,
    required this.store,
    required this.onAuth,
  });

  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> {
  bool _isSignup = false;
  String _plan = 'free';
  final _email = TextEditingController();
  final _password = TextEditingController();
  String? _error;
  bool _busy = false;

  Future<void> _submit() async {
    final email = _email.text.trim();
    final password = _password.text;
    if (email.isEmpty || password.isEmpty) {
      setState(() => _error = 'Enter your email and password.');
      return;
    }
    if (_isSignup && password.length < 6) {
      setState(() => _error = 'Password must be at least 6 characters.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final result = _isSignup
          ? await widget.api.signup(email, password, _plan)
          : await widget.api.login(email, password);
      widget.onAuth(result);
    } on ApiException catch (e) {
      setState(() {
        _error = e.kind == 'exists'
            ? 'That email is already registered. Switch to Log in.'
            : e.kind == 'wrong-password'
                ? 'Wrong email or password.'
                : e.message;
      });
    } catch (_) {
      setState(() => _error =
          'Could not reach the backend at ${widget.api.baseUrl}. Is Backend v3.1 running?');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Row(
          children: [
            ShieldBadge(size: 36),
            SizedBox(width: 10),
            Text('PhishGuard'),
          ],
        ),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Know before you click.',
              style: TextStyle(fontSize: 28, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            const Text(
              'Check any link before you open it. Safe, Suspicious or '
              'Phishing — with a clear score and reasons.',
              style: TextStyle(fontSize: 16, color: AppColors.muted),
            ),
            const SizedBox(height: 24),
            DepthCard(
              tilt: true,
              lift: 2,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SegmentedButton<bool>(
                    segments: const [
                      ButtonSegment(value: false, label: Text('Log in')),
                      ButtonSegment(value: true, label: Text('Sign up')),
                    ],
                    selected: {_isSignup},
                    onSelectionChanged: (s) =>
                        setState(() => _isSignup = s.first),
                  ),
                  const SizedBox(height: 20),
                  TextField(
                    controller: _email,
                    keyboardType: TextInputType.emailAddress,
                    decoration:
                        const InputDecoration(labelText: 'Email'),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _password,
                    obscureText: true,
                    decoration:
                        const InputDecoration(labelText: 'Password'),
                  ),
                  if (_isSignup) ...[
                    const SizedBox(height: 16),
                    const Text('Choose a plan (demo — no payment is taken)',
                        style: TextStyle(fontWeight: FontWeight.bold)),
                    RadioListTile<String>(
                      title: const Text('Free — 5 checks / month'),
                      value: 'free',
                      groupValue: _plan,
                      onChanged: (v) => setState(() => _plan = v!),
                    ),
                    RadioListTile<String>(
                      title: const Text('Pro — 100 checks / month'),
                      value: 'pro',
                      groupValue: _plan,
                      onChanged: (v) => setState(() => _plan = v!),
                    ),
                    RadioListTile<String>(
                      title: const Text('Premium — 1,000 checks / month'),
                      value: 'premium',
                      groupValue: _plan,
                      onChanged: (v) => setState(() => _plan = v!),
                    ),
                    const Text(
                      'The first 100 accounts are Early Bird and get double '
                      'limits: Free 10, Pro 200, Premium 2,000.',
                      style: TextStyle(color: AppColors.muted),
                    ),
                  ],
                  if (_error != null) ...[
                    const SizedBox(height: 12),
                    Text(_error!,
                        style: const TextStyle(color: AppColors.red)),
                  ],
                  const SizedBox(height: 20),
                  DepthButton(
                    onPressed: _busy ? null : _submit,
                    child: Text(_busy
                        ? 'Please wait…'
                        : _isSignup
                            ? 'Sign up'
                            : 'Log in'),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            Text(
              'Backend: ${widget.api.baseUrl}',
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.dim, fontSize: 12),
            ),
          ],
        ),
      ),
    );
  }
}
