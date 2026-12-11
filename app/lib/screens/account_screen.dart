import 'package:flutter/material.dart';

import '../config.dart';
import '../models.dart';
import '../services/api_service.dart';
import '../services/local_store.dart';
import '../theme.dart';

/// Account screen — v2 Spatial Depth, matching Website v6.
/// Same user as the website, same plan and usage.
/// Also the one place to change the backend address for a real phone
/// (same Wi-Fi, computer's LAN IP) or for the live Render URL later.
/// Logic is UNCHANGED from v1.
class AccountScreen extends StatefulWidget {
  final ApiService api;
  final LocalStore store;
  final AppUser user;
  final String token;
  final int tokenBalance;
  final String baseUrl;
  final VoidCallback onLogOut;
  final ValueChanged<AppUser> onUserUpdated;
  final ValueChanged<String> onBaseUrlChanged;

  const AccountScreen({
    super.key,
    required this.api,
    required this.store,
    required this.user,
    required this.token,
    required this.tokenBalance,
    required this.baseUrl,
    required this.onLogOut,
    required this.onUserUpdated,
    required this.onBaseUrlChanged,
  });

  @override
  State<AccountScreen> createState() => _AccountScreenState();
}

class _AccountScreenState extends State<AccountScreen> {
  late final TextEditingController _apiUrl;
  bool _saved = false;

  @override
  void initState() {
    super.initState();
    _apiUrl = TextEditingController(
        text: widget.store.apiUrlOverride ?? '');
  }

  String _planName(String plan) =>
      plan[0].toUpperCase() + plan.substring(1);

  @override
  Widget build(BuildContext context) {
    final user = widget.user;
    return Scaffold(
      appBar: AppBar(title: const Text('Account')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            DepthCard(
              tilt: true,
              lift: 2,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(user.email,
                      style: const TextStyle(
                          fontSize: 18, fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Chip(label: Text(_planName(user.plan))),
                      if (user.isEarlyBird) ...[
                        const SizedBox(width: 8),
                        const Chip(
                          label: Text('Early Bird ×2'),
                          backgroundColor: Color(0xFFDBEAFE),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: 12),
                  Text(
                    '${user.usedThisMonth} / ${user.monthlyLimit} used this month',
                    style: const TextStyle(fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 6),
                  LinearProgressIndicator(
                    value: user.monthlyLimit > 0
                        ? user.usedThisMonth / user.monthlyLimit
                        : 0,
                    minHeight: 8,
                    borderRadius: BorderRadius.circular(4),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    user.remainingThisMonth > 0
                        ? '${user.remainingThisMonth} checks left · resets ${user.resetsOn}'
                        : 'Monthly limit reached — use a token or upgrade.',
                    style: const TextStyle(color: AppColors.muted),
                  ),
                  const SizedBox(height: 8),
                  Text('Tokens: ${widget.tokenBalance}',
                      style: const TextStyle(color: AppColors.muted)),
                ],
              ),
            ),
            const SizedBox(height: 20),
            const Text('Change plan (demo — no payment is taken)',
                style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              children: ['free', 'pro', 'premium'].map((plan) {
                return ChoiceChip(
                  label: Text(_planName(plan)),
                  selected: user.plan == plan,
                  onSelected: (_) async {
                    try {
                      final updated =
                          await widget.api.changePlan(widget.token, plan);
                      widget.onUserUpdated(updated);
                    } catch (e) {
                      if (context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(content: Text('Could not change plan: $e')),
                        );
                      }
                    }
                  },
                );
              }).toList(),
            ),
            const SizedBox(height: 24),
            DepthCard(
              tilt: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text('Backend address',
                      style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 4),
                  const Text(
                    'Emulator: http://10.0.2.2:8000 · iOS simulator: '
                    'http://127.0.0.1:8000 · Real phone on the same Wi-Fi: '
                    'your computer\'s LAN IP, e.g. http://192.168.1.5:8000 · '
                    'Live later: your Render address. Leave empty for the default.',
                    style: TextStyle(color: AppColors.muted),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _apiUrl,
                    keyboardType: TextInputType.url,
                    decoration: InputDecoration(
                      labelText: 'Backend address (empty = default)',
                      hintText: AppConfig.defaultBaseUrl(),
                    ),
                  ),
                  const SizedBox(height: 8),
                  DepthButton(
                    onPressed: () {
                      widget.onBaseUrlChanged(_apiUrl.text);
                      setState(() => _saved = true);
                    },
                    child: const Text('Save backend address'),
                  ),
                  if (_saved)
                    const Padding(
                      padding: EdgeInsets.only(top: 8),
                      child: Text('Saved. Log in again if the app asks you to.',
                          style: TextStyle(color: AppColors.green)),
                    ),
                  const SizedBox(height: 8),
                  Text('Current backend: ${widget.baseUrl}',
                      style:
                          const TextStyle(color: AppColors.dim, fontSize: 12)),
                ],
              ),
            ),
            const SizedBox(height: 24),
            DepthButton(
              secondary: true,
              onPressed: widget.onLogOut,
              child: const Text('Log out'),
            ),
          ],
        ),
      ),
    );
  }
}
