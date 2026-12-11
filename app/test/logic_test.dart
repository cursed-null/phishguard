import 'package:flutter_test/flutter_test.dart';
import 'package:phishguard/utils.dart';

/// Pure-logic tests for PhishGuard App v2 (logic unchanged from v1).
/// These mirror Website v5 app.js exactly. Run with:
///   flutter test
/// They need the Flutter SDK — they were NOT run in this workspace
/// (no Flutter/Dart SDK here). The same checks were run as a Node
/// mirror test in /tmp; see COMPLETE_SETUP.md §7.
void main() {
  group('normalizeUrl', () {
    test('adds https:// to a bare domain', () {
      expect(normalizeUrl('www.google.com'), 'https://www.google.com/');
    });
    test('keeps a full URL', () {
      expect(normalizeUrl('https://www.google.com/'),
          'https://www.google.com/');
    });
    test('empty input returns null', () {
      expect(normalizeUrl('   '), isNull);
    });
    test('trims whitespace', () {
      expect(normalizeUrl('  https://example.com  '),
          'https://example.com');
    });
  });

  group('verdictFor', () {
    test('0.10 is Safe', () => expect(verdictFor(0.10), 'Safe'));
    test('0.34 is Safe', () => expect(verdictFor(0.34), 'Safe'));
    test('0.35 is Suspicious', () => expect(verdictFor(0.35), 'Suspicious'));
    test('0.74 is Suspicious', () => expect(verdictFor(0.74), 'Suspicious'));
    test('0.75 is Phishing', () => expect(verdictFor(0.75), 'Phishing'));
    test('0.99 is Phishing', () => expect(verdictFor(0.99), 'Phishing'));
  });

  group('monthlyLimit', () {
    test('Free is 5, Early Bird 10', () {
      expect(monthlyLimit('free', false), 5);
      expect(monthlyLimit('free', true), 10);
    });
    test('Pro is 100, Early Bird 200', () {
      expect(monthlyLimit('pro', false), 100);
      expect(monthlyLimit('pro', true), 200);
    });
    test('Premium is 1000, Early Bird 2000', () {
      expect(monthlyLimit('premium', false), 1000);
      expect(monthlyLimit('premium', true), 2000);
    });
  });

  group('tokens', () {
    test('welcome bonus is 5', () => expect(welcomeTokens, 5));
    test('spending 1 from 5 leaves 4', () {
      expect(tokenBalanceAfter(5, 1), 4);
    });
    test('balance never goes below 0', () {
      expect(tokenBalanceAfter(0, 1), 0);
    });
  });

  group('canCheckWithToken', () {
    test('under the limit, Check is enabled', () {
      expect(
          canCheckWithToken(
              used: 3,
              limit: 10,
              useTokenChecked: false,
              tokenBalance: 0),
          isTrue);
    });
    test('at the limit without a token, Check is disabled', () {
      expect(
          canCheckWithToken(
              used: 10,
              limit: 10,
              useTokenChecked: false,
              tokenBalance: 5),
          isFalse);
    });
    test('at the limit with a token ticked and balance >= 1, enabled', () {
      expect(
          canCheckWithToken(
              used: 10,
              limit: 10,
              useTokenChecked: true,
              tokenBalance: 1),
          isTrue);
    });
    test('at the limit with a token ticked but 0 balance, disabled', () {
      expect(
          canCheckWithToken(
              used: 10,
              limit: 10,
              useTokenChecked: true,
              tokenBalance: 0),
          isFalse);
    });
  });
}
