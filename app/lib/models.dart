/// Models for the Backend v3.1 API responses.
/// Field names match the backend exactly (see Backend v3.1 app.py).

class AppUser {
  final String email;
  final String plan;
  final bool isEarlyBird;
  final int monthlyLimit;
  final int usedThisMonth;
  final int remainingThisMonth;
  final String resetsOn;
  final int signupOrder;

  AppUser({
    required this.email,
    required this.plan,
    required this.isEarlyBird,
    required this.monthlyLimit,
    required this.usedThisMonth,
    required this.remainingThisMonth,
    required this.resetsOn,
    required this.signupOrder,
  });

  factory AppUser.fromJson(Map<String, dynamic> json) {
    return AppUser(
      email: (json['email'] ?? '') as String,
      plan: (json['plan'] ?? 'free') as String,
      isEarlyBird: (json['is_early_bird'] ?? false) as bool,
      monthlyLimit: (json['monthly_limit'] ?? 5) as int,
      usedThisMonth: (json['used_this_month'] ?? 0) as int,
      remainingThisMonth: (json['remaining_this_month'] ?? 0) as int,
      resetsOn: (json['resets_on'] ?? '') as String,
      signupOrder: (json['signup_order'] ?? 0) as int,
    );
  }

  Map<String, dynamic> toJson() => {
        'email': email,
        'plan': plan,
        'is_early_bird': isEarlyBird,
        'monthly_limit': monthlyLimit,
        'used_this_month': usedThisMonth,
        'remaining_this_month': remainingThisMonth,
        'resets_on': resetsOn,
        'signup_order': signupOrder,
      };

  AppUser copyWith({int? usedThisMonth, int? remainingThisMonth, String? plan}) {
    return AppUser(
      email: email,
      plan: plan ?? this.plan,
      isEarlyBird: isEarlyBird,
      monthlyLimit: monthlyLimit,
      usedThisMonth: usedThisMonth ?? this.usedThisMonth,
      remainingThisMonth: remainingThisMonth ?? this.remainingThisMonth,
      resetsOn: resetsOn,
      signupOrder: signupOrder,
    );
  }
}

class AuthResult {
  final String token;
  final AppUser user;
  AuthResult({required this.token, required this.user});

  factory AuthResult.fromJson(Map<String, dynamic> json) {
    return AuthResult(
      token: (json['token'] ?? '') as String,
      user: AppUser.fromJson(json['user'] as Map<String, dynamic>),
    );
  }
}

class PredictResult {
  final String verdict;
  final double? probability;
  final List<String> indicators;
  final String decisionSource;
  final String modelVersion;
  final bool paidWithToken;
  final Map<String, dynamic>? usage;

  PredictResult({
    required this.verdict,
    required this.probability,
    required this.indicators,
    required this.decisionSource,
    required this.modelVersion,
    required this.paidWithToken,
    required this.usage,
  });

  factory PredictResult.fromJson(Map<String, dynamic> json) {
    double? probability;
    if (json['phishing_probability'] is num) {
      probability = (json['phishing_probability'] as num).toDouble();
    } else if (json['probability'] is num) {
      probability = (json['probability'] as num).toDouble();
    }
    final rawIndicators = json['indicators'];
    return PredictResult(
      verdict: (json['verdict'] ?? 'Unknown') as String,
      probability: probability,
      indicators: rawIndicators is List
          ? rawIndicators.map((e) => e.toString()).toList()
          : const ['No specific reasons returned.'],
      decisionSource: (json['decision_source'] ?? '—') as String,
      modelVersion: (json['model_version'] ?? '—') as String,
      paidWithToken: (json['paid_with_token'] ?? false) as bool,
      usage: json['usage'] as Map<String, dynamic>?,
    );
  }

  String get percentText =>
      probability == null ? '—' : '${(probability! * 100).round()}%';
}

class ScanHistoryEntry {
  final String url;
  final String verdict;
  final String percent;
  final String at;
  ScanHistoryEntry({
    required this.url,
    required this.verdict,
    required this.percent,
    required this.at,
  });

  Map<String, dynamic> toJson() =>
      {'url': url, 'verdict': verdict, 'percent': percent, 'at': at};

  factory ScanHistoryEntry.fromJson(Map<String, dynamic> json) {
    return ScanHistoryEntry(
      url: (json['url'] ?? '') as String,
      verdict: (json['verdict'] ?? '') as String,
      percent: (json['percent'] ?? '') as String,
      at: (json['at'] ?? '') as String,
    );
  }
}
