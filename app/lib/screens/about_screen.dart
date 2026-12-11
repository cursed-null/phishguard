import 'package:flutter/material.dart';

import '../theme.dart';

/// About / Details screen — v2 Spatial Depth, matching Website v6.
/// What PhishGuard is, how it works, and its honest limits.
/// Defence only. Text and numbers are UNCHANGED from v1 — only the
/// cards are now 3D bento tiles.
class AboutScreen extends StatelessWidget {
  const AboutScreen({super.key});

  Widget _section(String title, String body) {
    return DepthCard(
      tilt: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title,
              style:
                  const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          Text(body, style: const TextStyle(fontSize: 16)),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('About PhishGuard')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Row(
              children: [
                ShieldBadge(size: 48),
                SizedBox(width: 12),
                Expanded(
                  child: Text(
                    'A defensive phishing detector.',
                    style:
                        TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            const Text(
              'PhishGuard checks a link before you open it and tells you '
              'whether it looks Safe, Suspicious or Phishing — with a score '
              'and real reasons, not just a yes / no.',
              style: TextStyle(fontSize: 16),
            ),
            const SizedBox(height: 16),
            _section(
              'How it works',
              '• 11 URL features are extracted from the link.\n'
              '• An ExtraTrees machine-learning model, trained on the '
              'PhiUSIIL Phishing URL Dataset (UCI 967, 235,370 URLs), '
              'scores it.\n'
              '• Safe is under 0.35, Suspicious is 0.35 to 0.75, '
              'Phishing is 0.75 and up.\n'
              '• HTTPS alone is never treated as Safe — the model was '
              'trained without IsHTTPS as a feature.',
            ),
            const SizedBox(height: 12),
            _section(
              'Measured results',
              'On a reserved test set of 46,632 URLs with domains never '
              'seen in training:\n'
              '• Accuracy: 0.8218\n'
              '• Phishing precision: 0.8808\n'
              '• Phishing recall: 0.6689\n'
              '• Phishing F1: 0.7604\n'
              '• ROC-AUC: 0.8495\n'
              '• HTTPS-only subset F1: 0.8405',
            ),
            const SizedBox(height: 12),
            _section(
              'Honest limits',
              '• Recall is about 0.67, so about a third of phishing URLs '
              'are missed by the model alone — that is why the extension '
              'also has a lookalike / brand layer.\n'
              '• Probabilities are raw model votes, not calibrated.\n'
              '• Token balance is stored on this device only; no real '
              'payment is taken in this version.\n'
              '• Your URL is checked, never stored. No page contents or '
              'passwords ever leave your device.',
            ),
            const SizedBox(height: 12),
            _section(
              'Defence only',
              'PhishGuard is built for defence only. It does not create '
              'phishing sites, and it must never be used to test a real '
              'person or a real website. Test only with fake URLs, the '
              'PhiUSIIL test set, or public phishing feeds sent to the '
              'checker.',
            ),
            const SizedBox(height: 16),
            const Text(
              'Same system, three ways in: this app, the PhishGuard website, '
              'and the Chrome extension — all on the same Backend v3.1 API, '
              'with the same account, limits and tokens.',
              style: TextStyle(color: AppColors.muted),
            ),
          ],
        ),
      ),
    );
  }
}
