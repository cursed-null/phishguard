import 'package:flutter/material.dart';

import '../models.dart';
import '../services/api_service.dart';
import '../theme.dart';

/// Pricing screen — v2 Spatial Depth, matching Website v6.
/// Same plans as the website. Plan change is a demo switch; no payment
/// is taken in this version. Logic is UNCHANGED from v1.
class PricingScreen extends StatelessWidget {
  final ApiService api;
  final String token;
  final AppUser user;
  final ValueChanged<AppUser> onUserUpdated;

  const PricingScreen({
    super.key,
    required this.api,
    required this.token,
    required this.user,
    required this.onUserUpdated,
  });

  Widget _planCard(
    BuildContext context, {
    required String plan,
    required String price,
    required String checks,
    required List<String> features,
    bool popular = false,
  }) {
    final isCurrent = user.plan == plan;
    return DepthCard(
      tilt: true,
      lift: popular ? 3 : 1,
      borderColor: popular ? AppColors.blue : AppColors.border,
      borderWidth: popular ? 2 : 1,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(
                plan[0].toUpperCase() + plan.substring(1),
                style: const TextStyle(
                    fontSize: 20, fontWeight: FontWeight.bold),
              ),
              if (popular) ...[
                const SizedBox(width: 8),
                const Chip(
                  label: Text('Most Popular'),
                  backgroundColor: Color(0xFF2563EB),
                  labelStyle: TextStyle(color: Colors.white),
                ),
              ],
              if (isCurrent) ...[
                const SizedBox(width: 8),
                const Chip(label: Text('Current plan')),
              ],
            ],
          ),
          const SizedBox(height: 4),
          Text(price, style: const TextStyle(fontSize: 16)),
          Text(checks, style: const TextStyle(color: AppColors.muted)),
          if (user.isEarlyBird)
            Text(
              'Early Bird ×2: ${plan == 'free' ? '10' : plan == 'pro' ? '200' : '2,000'} checks / month',
              style: const TextStyle(color: AppColors.muted),
            ),
          const SizedBox(height: 12),
          ...features.map((f) => Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Text('• $f'),
              )),
          const SizedBox(height: 16),
          DepthButton(
            onPressed: isCurrent
                ? null
                : () async {
                    try {
                      final updated =
                          await api.changePlan(token, plan);
                      onUserUpdated(updated);
                      if (context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                              content: Text(
                                  'Plan changed to $plan (demo switch — no payment was taken).')),
                        );
                      }
                    } catch (e) {
                      if (context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(content: Text('Could not change plan: $e')),
                        );
                      }
                    }
                  },
            child: Text(isCurrent ? 'Current plan' : 'Choose $plan'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Pricing')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          children: [
            _planCard(
              context,
              plan: 'free',
              price: 'Free',
              checks: '5 checks / month',
              features: const [
                'Safe / Suspicious / Phishing verdicts',
                'Score and reasons for every check',
                'Tokens: 1 token = 1 extra scan',
              ],
            ),
            const SizedBox(height: 12),
            _planCard(
              context,
              plan: 'pro',
              price: 'Pro',
              checks: '100 checks / month',
              features: const [
                'Everything in Free',
                'More monthly checks',
                'Scan history on the app',
              ],
              popular: true,
            ),
            const SizedBox(height: 12),
            _planCard(
              context,
              plan: 'premium',
              price: 'Premium',
              checks: '1,000 checks / month',
              features: const [
                'Everything in Pro',
                'Highest monthly limit',
                'For heavy users and small teams',
              ],
            ),
            const SizedBox(height: 12),
            const Text(
              'Prices are demo only in this version — no payment is taken.',
              style: TextStyle(color: AppColors.muted),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }
}
