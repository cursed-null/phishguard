import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models.dart';
import '../services/api_service.dart';
import '../services/local_store.dart';
import '../theme.dart';
import '../utils.dart';

/// Home / Scan screen — v2 Spatial Depth, matching Website v6.
/// Bento layout: the checker is the big tile, usage and tokens are
/// small tiles, the result card pops in 3D. Logic is UNCHANGED from
/// v1 — same normalizeUrl, same /predict call, same token spend rule
/// (only after a successful check), same history, same error kinds.
///
/// Share-to-check: this build does NOT yet receive a shared link from
/// another app (no receive_sharing_intent wiring — see COMPLETE_SETUP.md).
/// Use "Paste from clipboard" instead: copy a link in Chrome / WhatsApp,
/// open the app, tap Paste. That is the honest status of this version.
class HomeScreen extends StatefulWidget {
  final ApiService api;
  final LocalStore store;
  final AppUser user;
  final String token;
  final int tokenBalance;
  final ValueChanged<AppUser> onUserUpdated;
  final VoidCallback onTokenBalanceChanged;
  final VoidCallback onSessionExpired;

  const HomeScreen({
    super.key,
    required this.api,
    required this.store,
    required this.user,
    required this.token,
    required this.tokenBalance,
    required this.onUserUpdated,
    required this.onTokenBalanceChanged,
    required this.onSessionExpired,
  });

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _url = TextEditingController();
  bool _useToken = false;
  bool _busy = false;
  String? _error;
  PredictResult? _result;
  String? _resultUrl;

  bool get _atLimit =>
      widget.user.usedThisMonth >= widget.user.monthlyLimit;

  bool get _canCheck =>
      !_atLimit || (_useToken && widget.tokenBalance >= 1);

  Color _verdictColor(String verdict) => AppColors.verdictColor(verdict);

  Future<void> _pasteFromClipboard() async {
    final data = await Clipboard.getData(Clipboard.kTextPlain);
    final text = data?.text?.trim() ?? '';
    if (text.isNotEmpty) {
      setState(() => _url.text = text);
    }
  }

  Future<void> _runCheck([String? raw]) async {
    final input = raw ?? _url.text;
    final url = normalizeUrl(input);
    if (url == null) {
      setState(() => _error = 'Please paste a valid URL, for example '
          'https://www.google.com/');
      return;
    }
    if (_useToken && widget.tokenBalance < 1) {
      setState(() => _error =
          'You have 0 tokens. Get a pack on the Tokens tab, or untick '
          '"Pay with 1 token".');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
      _result = null;
    });
    try {
      final data = await widget.api.predictUrl(
        url,
        widget.token,
        useToken: _useToken,
      );
      // Spend the token ONLY after a successful check — never before.
      if (_useToken) {
        await widget.store.spendToken('Scan paid with 1 token: $url');
        widget.onTokenBalanceChanged();
      }
      await widget.store.addHistory(ScanHistoryEntry(
        url: url,
        verdict: data.verdict,
        percent: data.percentText,
        at: DateTime.now().toIso8601String(),
      ));
      if (data.usage != null) {
        widget.onUserUpdated(widget.user.copyWith(
          usedThisMonth: (data.usage!['used'] ?? 0) as int,
          remainingThisMonth: (data.usage!['remaining'] ?? 0) as int,
        ));
      }
      if (mounted) {
        setState(() {
          _result = data;
          _resultUrl = url;
        });
      }
    } on ApiException catch (e) {
      if (e.kind == 'unauthorized' || e.kind == 'no-token') {
        widget.onSessionExpired();
        return;
      }
      setState(() {
        _error = e.kind == 'offline'
            ? 'Backend offline. Start Backend v3.1 first — no verdict is shown when the backend is offline.'
            : e.kind == 'limit'
                ? 'Monthly limit reached. Tick "Pay with 1 token" to keep checking with a Token (needs Backend v3.1), or upgrade your plan.'
                : e.kind == 'invalid'
                    ? 'That URL was rejected by the backend. Check the spelling and try again.'
                    : e.message;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.user;
    return Scaffold(
      appBar: AppBar(
        title: const Row(
          children: [
            ShieldBadge(size: 36),
            SizedBox(width: 10),
            Text('PhishGuard'),
          ],
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 16),
            child: Chip(
              label: Text('${widget.tokenBalance} tokens'),
              avatar: const Icon(Icons.token, size: 18),
            ),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Know before you click.',
              style: TextStyle(fontSize: 26, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            const Text(
              'Check any link before you open it. Safe, Suspicious or '
              'Phishing — with a score and reasons.',
              style: TextStyle(color: AppColors.muted),
            ),
            const SizedBox(height: 16),
            // Bento row: usage tile + tokens tile.
            Row(
              children: [
                Expanded(
                  child: DepthCard(
                    tilt: true,
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${user.usedThisMonth} / ${user.monthlyLimit}',
                          style: const TextStyle(
                              fontSize: 22, fontWeight: FontWeight.bold),
                        ),
                        Text(
                          'used this month'
                          '${user.isEarlyBird ? ' · Early Bird ×2' : ''}',
                          style: const TextStyle(color: AppColors.muted),
                        ),
                        const SizedBox(height: 8),
                        LinearProgressIndicator(
                          value: user.monthlyLimit > 0
                              ? user.usedThisMonth / user.monthlyLimit
                              : 0,
                          minHeight: 8,
                          borderRadius: BorderRadius.circular(4),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          '${user.remainingThisMonth} left · resets ${user.resetsOn}',
                          style: const TextStyle(
                              color: AppColors.muted, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: DepthCard(
                    tilt: true,
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '${widget.tokenBalance}',
                          style: const TextStyle(
                              fontSize: 22,
                              fontWeight: FontWeight.bold,
                              color: AppColors.blueDark),
                        ),
                        const Text('tokens',
                            style: TextStyle(color: AppColors.muted)),
                        const SizedBox(height: 8),
                        const Text(
                          '1 token = 1 extra scan',
                          style: TextStyle(
                              color: AppColors.muted, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            // The big bento tile: the checker itself.
            DepthCard(
              tilt: true,
              lift: 2,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  TextField(
                    controller: _url,
                    keyboardType: TextInputType.url,
                    decoration: const InputDecoration(
                      labelText: 'Paste a link to check',
                      hintText: 'https://www.example.com/',
                      prefixIcon: Icon(Icons.link),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      TextButton.icon(
                        onPressed: _pasteFromClipboard,
                        icon: const Icon(Icons.content_paste),
                        label: const Text('Paste from clipboard'),
                      ),
                      const Spacer(),
                      TextButton(
                        onPressed: () => setState(() {
                          _url.clear();
                          _result = null;
                          _error = null;
                        }),
                        child: const Text('Clear'),
                      ),
                    ],
                  ),
                  CheckboxListTile(
                    value: _useToken,
                    onChanged: widget.tokenBalance < 1
                        ? null
                        : (v) => setState(() => _useToken = v ?? false),
                    title: Text(
                      'Pay with 1 token instead of a monthly check '
                      '(you have ${widget.tokenBalance} tokens)',
                    ),
                    controlAffinity: ListTileControlAffinity.leading,
                    contentPadding: EdgeInsets.zero,
                  ),
                  const SizedBox(height: 4),
                  DepthButton(
                    onPressed:
                        (!_busy && _canCheck) ? () => _runCheck() : null,
                    child: Text(_busy
                        ? 'Checking…'
                        : _atLimit && !_canCheck
                            ? 'Monthly limit reached'
                            : 'Check this link'),
                  ),
                  if (_atLimit && !_canCheck)
                    const Padding(
                      padding: EdgeInsets.only(top: 8),
                      child: Text(
                        'Monthly limit reached — tick "Pay with 1 token" above, '
                        'or upgrade your plan.',
                        style: TextStyle(color: AppColors.muted),
                      ),
                    ),
                ],
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 16),
              Text(_error!, style: const TextStyle(color: AppColors.red)),
            ],
            if (_result != null) ...[
              const SizedBox(height: 20),
              PopIn(
                child: _ResultCard(result: _result!, url: _resultUrl ?? ''),
              ),
            ],
            const SizedBox(height: 20),
            const Text('Try one:',
                style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _demoChip('google.com — Safe', 'https://www.google.com/'),
                _demoChip('bit.ly — Suspicious', 'https://bit.ly/3example'),
                _demoChip(
                    'goog1e-login.com — Phishing', 'https://goog1e-login.com/'),
              ],
            ),
            const SizedBox(height: 24),
            const Text('Recent checks',
                style: TextStyle(fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            DepthCard(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Column(
                children: [
                  ...widget.store.history.map((e) => ListTile(
                        leading: Icon(Icons.circle,
                            size: 12, color: _verdictColor(e.verdict)),
                        title: Text(e.url,
                            maxLines: 1, overflow: TextOverflow.ellipsis),
                        subtitle: Text('${e.verdict} · ${e.percent}'),
                        dense: true,
                      )),
                  if (widget.store.history.isEmpty)
                    const Padding(
                      padding: EdgeInsets.all(12),
                      child: Text('No checks yet.',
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

  Widget _demoChip(String label, String url) {
    return DepthButton(
      secondary: true,
      onPressed: () {
        _url.text = url;
        _runCheck(url);
      },
      child: Text(label, style: const TextStyle(fontSize: 14)),
    );
  }
}

class _ResultCard extends StatelessWidget {
  final PredictResult result;
  final String url;
  const _ResultCard({required this.result, required this.url});

  Color _color() => AppColors.verdictColor(result.verdict);
  Color _softColor() => AppColors.verdictSoft(result.verdict);

  @override
  Widget build(BuildContext context) {
    return DepthCard(
      tilt: true,
      lift: 4,
      color: _softColor(),
      borderColor: AppColors.verdictBg(result.verdict),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.verified_user, color: _color(), size: 32),
              const SizedBox(width: 12),
              Text(
                result.verdict,
                style: TextStyle(
                  fontSize: 26,
                  fontWeight: FontWeight.bold,
                  color: _color(),
                ),
              ),
              const Spacer(),
              Text(
                result.percentText,
                style: TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.bold,
                  color: _color(),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(url, style: const TextStyle(color: AppColors.muted)),
          const SizedBox(height: 12),
          ...result.indicators.map((i) => Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Text('• $i'),
              )),
          const SizedBox(height: 12),
          Text(
            'Source: ${result.decisionSource} · Model: ${result.modelVersion}'
            '${result.paidWithToken ? ' · Paid with 1 token.' : ''}',
            style: const TextStyle(color: AppColors.muted, fontSize: 12),
          ),
        ],
      ),
    );
  }
}
