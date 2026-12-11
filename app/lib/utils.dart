/// Pure helpers, mirroring Website v5 app.js exactly.
/// These have no Flutter dependency, so they are unit-tested in
/// test/logic_test.dart and in the /tmp mirror test.

const double safeThreshold = 0.35;
const double phishingThreshold = 0.75;
const int welcomeTokens = 5;
const int maxHistory = 10;

/// Monthly limits. Early Bird (first 100 users) doubles them.
const Map<String, int> planLimits = {
  'free': 5,
  'pro': 100,
  'premium': 1000,
};

int monthlyLimit(String plan, bool isEarlyBird) {
  final base = planLimits[plan] ?? planLimits['free']!;
  return isEarlyBird ? base * 2 : base;
}

/// Add https:// when the user pastes a bare domain. Returns null for
/// empty or unparseable input.
String? normalizeUrl(String input) {
  var text = input.trim();
  if (text.isEmpty) return null;
  if (!RegExp(r'^[a-zA-Z][a-zA-Z0-9+.-]*://').hasMatch(text)) {
    text = 'https://$text';
  }
  final uri = Uri.tryParse(text);
  if (uri == null || uri.host.isEmpty) return null;
  return uri.toString();
}

String verdictFor(double probability) {
  if (probability >= phishingThreshold) return 'Phishing';
  if (probability >= safeThreshold) return 'Suspicious';
  return 'Safe';
}

int tokenBalanceAfter(int balance, int spend) {
  final result = balance - spend;
  return result < 0 ? 0 : result;
}

/// Can the Check button stay enabled at the monthly limit?
/// Yes only when the user ticked "Pay with 1 token" AND has >= 1 token.
bool canCheckWithToken({
  required int used,
  required int limit,
  required bool useTokenChecked,
  required int tokenBalance,
}) {
  if (used < limit) return true;
  return useTokenChecked && tokenBalance >= 1;
}
