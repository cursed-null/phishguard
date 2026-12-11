import 'package:flutter/material.dart';

import '../services/local_store.dart';
import '../theme.dart';

/// Tokens screen — v2 Spatial Depth, matching Website v6.
/// Tokens: 1 token = 1 extra scan. 5 welcome tokens.
/// Packs are demo only, no payment is taken, and the balance is stored
/// on this device only — the same honest limit as Website v6.
/// Logic is UNCHANGED from v1.
class TokensScreen extends StatelessWidget {
  final LocalStore store;
  final int balance;
  final VoidCallback onBalanceChanged;

  const TokensScreen({
    super.key,
    required this.store,
    required this.balance,
    required this.onBalanceChanged,
  });

  Future<void> _addPack(BuildContext context, int n) async {
    await store.addTokens(n, 'Token pack: +$n tokens (demo, no payment)');
    onBalanceChanged();
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
            content: Text(
                'Added $n tokens (demo — no payment was taken). Balance: ${store.tokenBalance}')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Tokens')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            DepthCard(
              tilt: true,
              lift: 2,
              child: Column(
                children: [
                  const Text('Your balance',
                      style: TextStyle(color: AppColors.muted)),
                  Text(
                    '$balance',
                    style: const TextStyle(
                        fontSize: 48,
                        fontWeight: FontWeight.bold,
                        color: AppColors.blueDark),
                  ),
                  const Text('tokens · 1 token = 1 extra scan'),
                  const SizedBox(height: 8),
                  const Text(
                    'Tick "Pay with 1 token" on Scan. A token check '
                    'skips the monthly limit (needs Backend v3.1) and '
                    'is not counted toward it. The token is spent only '
                    'after a successful check.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: AppColors.muted),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            const Text('Get more tokens (demo packs — no payment)',
                style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            ...[10, 50, 100].map((n) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: DepthButton(
                    onPressed: () => _addPack(context, n),
                    child: Text('Get $n tokens'),
                  ),
                )),
            const SizedBox(height: 20),
            const Text('Token history',
                style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            DepthCard(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Column(
                children: [
                  ...store.tokenHistory.map((e) => ListTile(
                        leading: Text(
                          (e['amount'] as int) > 0
                              ? '+${e['amount']}'
                              : '${e['amount']}',
                          style: const TextStyle(fontWeight: FontWeight.bold),
                        ),
                        title: Text((e['reason'] ?? '') as String),
                        dense: true,
                      )),
                  if (store.tokenHistory.isEmpty)
                    const Padding(
                      padding: EdgeInsets.all(12),
                      child: Text(
                          'No token activity yet. Your welcome bonus is 5 tokens.',
                          style: TextStyle(color: AppColors.muted)),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
