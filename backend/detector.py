"""PhishGuard backend v2 — detector.

One place for everything /predict needs after the model is loaded:
bundle loading, the Safe / Suspicious / Phishing verdict contract,
the trusted-domain override, the lookalike / brand check, and the
human-readable indicators (reasons).

Verdict contract (shared with the extension, website and app):
    Safe        probability < 0.35
    Suspicious  0.35 <= probability < 0.75
    Phishing    probability >= 0.75

Labels: the model is trained with 0 = phishing, 1 = legitimate
(the PhiUSIIL convention, kept everywhere — the original v2 HTTPS
candidate flipped this and that flip is NOT carried forward).
So phishing_probability = P(model class 0).
"""

import ipaddress
import re
from urllib.parse import urlparse

import joblib

from features import ALL_FEATURES, MODEL_FEATURES, extract_url_features, _registrable_domain

SAFE_THRESHOLD = 0.35
PHISHING_THRESHOLD = 0.75

# Exact-match trusted registrable domains. Only the registrable domain
# itself counts: mail.google.com is trusted, google.com.evil.com is not.
TRUSTED_DOMAINS = {
    "google.com", "youtube.com", "youtu.be", "wikipedia.org",
    "microsoft.com", "apple.com", "amazon.com", "paypal.com",
    "facebook.com", "instagram.com", "netflix.com", "linkedin.com",
    "github.com", "stackoverflow.com", "mozilla.org", "cloudflare.com",
    "x.com", "twitter.com", "whatsapp.com", "spotify.com",
}

# Brands checked for lookalike / typosquat / impersonation.
BRANDS = [
    ("google", "google.com"), ("paypal", "paypal.com"),
    ("microsoft", "microsoft.com"), ("apple", "apple.com"),
    ("amazon", "amazon.com"), ("facebook", "facebook.com"),
    ("instagram", "instagram.com"), ("netflix", "netflix.com"),
    ("youtube", "youtube.com"), ("wikipedia", "wikipedia.org"),
    ("whatsapp", "whatsapp.com"), ("linkedin", "linkedin.com"),
    ("chase", "chase.com"), ("spotify", "spotify.com"),
    ("adobe", "adobe.com"), ("dropbox", "dropbox.com"),
    ("binance", "binance.com"), ("coinbase", "coinbase.com"),
]

SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
    "buff.ly", "adf.ly", "bit.do", "mcaf.ee", "su.pr", "rebrand.ly",
    "cutt.ly", "shorte.st", "tiny.cc", "rb.gy", "s.id",
}

SUSPICIOUS_TLDS = {
    "xyz", "top", "click", "link", "buzz", "tk", "ml", "ga", "cf",
    "gq", "work", "live", "shop", "online", "site", "fun", "icu",
    "cyou", "rest", "zip", "mov", "sbs", "quest", "cam",
}

SUSPICIOUS_EXTENSIONS = {
    ".exe", ".scr", ".zip", ".rar", ".js", ".bat", ".cmd", ".apk",
    ".msi", ".dmg", ".iso", ".jar", ".vbs", ".ps1",
}

SUSPICIOUS_WORDS = {
    "login", "verify", "verification", "secure", "security", "update",
    "account", "suspended", "confirm", "unlock", "signin", "sign-in",
    "banking", "wallet", "password", "support", "helpdesk",
}


def verdict_for_probability(probability: float) -> str:
    """Map a 0-1 phishing probability to Safe / Suspicious / Phishing."""
    p = max(0.0, min(1.0, float(probability)))
    if p >= PHISHING_THRESHOLD:
        return "Phishing"
    if p >= SAFE_THRESHOLD:
        return "Suspicious"
    return "Safe"


def _levenshtein(a: str, b: str) -> int:
    """Classic edit distance (small strings only, used for typosquat)."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cur[j] = min(
                prev[j] + 1, cur[j - 1] + 1,
                prev[j - 1] + (0 if a[i - 1] == b[j - 1] else 1),
            )
        prev = cur
    return prev[lb]


def check_lookalike(hostname: str, url: str):
    """Check for brand lookalike / typosquat / impersonation.

    Returns (boost, indicator_or_None). boost is the minimum
    phishing probability the URL should get if a lookalike is found.
    """
    host = (hostname or "").lower()
    if not host:
        return 0.0, None
    registrable = _registrable_domain(host)
    domain_name = registrable.rsplit(".", 1)[0] if "." in registrable else registrable
    labels = host.split(".")

    # 1. Punycode (xn--) — a classic homograph trick.
    if "xn--" in host:
        return 0.85, "Domain uses punycode (xn--), a common homograph trick"

    # 2. A real brand as a subdomain of another domain: paypal.com.evil.com
    # Labels before the registrable domain (last two labels) are subdomains.
    subdomain_labels = labels[:-2] if len(labels) > 2 else []
    for brand, real in BRANDS:
        if brand in subdomain_labels and registrable != real:
            return 0.80, (
                f"Uses '{brand}' as a subdomain of {registrable} — "
                f"the real site is {real}"
            )

    # 3. Typosquat: registrable domain name — or any hyphen-separated
    # token of it — 1-2 edits from a brand. "goog1e-login" contains
    # the token "goog1e", one edit from "google".
    tokens = [t for t in re.split(r"[^a-z0-9]+", domain_name) if t]
    for brand, real in BRANDS:
        for token in tokens:
            if token == brand:
                continue
            if abs(len(token) - len(brand)) <= 2 and _levenshtein(token, brand) in (1, 2):
                return 0.80, (
                    f"Domain '{registrable}' looks like a misspelling of "
                    f"'{real}' (typosquat)"
                )

    # 4. Brand + extra word in the domain: paypal-secure-verify.xyz
    lowered = domain_name.replace("-", " ")
    for brand, real in BRANDS:
        if brand in domain_name and domain_name != brand:
            words = set(re.split(r"[^a-z0-9]+", domain_name))
            if brand in words and len(words) > 1:
                suspicious = words & SUSPICIOUS_WORDS
                if suspicious:
                    return 0.80, (
                        f"Domain combines '{brand}' with "
                        f"'{', '.join(sorted(suspicious))}' — brand impersonation"
                    )
                return 0.60, (
                    f"Domain contains the brand '{brand}' but is not {real}"
                )

    return 0.0, None


def is_trusted_host(url: str) -> bool:
    """True only if the URL's registrable domain is a trusted domain."""
    try:
        host = (urlparse(str(url)).hostname or "").lower()
    except Exception:
        return False
    return _registrable_domain(host) in TRUSTED_DOMAINS


def build_indicators(url: str, feats: dict) -> list:
    """Human-readable reasons, tied to the actual features that fired."""
    parsed = urlparse(str(url))
    hostname = (parsed.hostname or "").lower()
    indicators = []

    if feats.get("IsDomainIP"):
        indicators.append("Website uses an IP address instead of a domain name")
    if not feats.get("IsHTTPS"):
        indicators.append("Website does not use HTTPS")
    if feats.get("NoOfSubDomain", 0) >= 3:
        indicators.append("URL contains multiple subdomains")
    if feats.get("NoOfDegitsInURL", 0) >= 5:
        indicators.append("URL contains several numeric characters")
    if feats.get("HasObfuscation"):
        indicators.append("URL contains obfuscated characters (% encoding or @)")
    if "-" in hostname:
        indicators.append("Domain name contains hyphens")
    tld = hostname.rsplit(".", 1)[-1] if "." in hostname else ""
    if tld in SUSPICIOUS_TLDS:
        indicators.append(f"Domain uses a suspicious top-level domain (.{tld})")
    if hostname in SHORTENERS:
        indicators.append("URL is shortened — the real destination is hidden")
    path = (parsed.path or "").lower()
    last = path.rsplit("/", 1)[-1]
    ext = "." + last.rsplit(".", 1)[-1] if "." in last else ""
    if ext in SUSPICIOUS_EXTENSIONS:
        indicators.append(f"URL ends with a potentially risky file type ({ext})")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    if not indicators:
        indicators.append("No listed URL characteristics were detected")
    return indicators


class PhishGuardDetector:
    """Loads a model bundle and scores URLs."""

    def __init__(self, model_path):
        bundle = joblib.load(model_path)
        self.bundle = bundle
        self.model = bundle["model"]
        self.features = bundle.get("features", MODEL_FEATURES)
        self.threshold = bundle.get("threshold", PHISHING_THRESHOLD)
        self.model_name = bundle.get("model_name", "unknown")
        self.model_version = bundle.get("model_version", "phishguard-backend-v2")

    def model_probability(self, url: str):
        """Return (phishing_probability, features_dict) from the ML model."""
        feats = extract_url_features(url)
        import pandas as pd

        row = pd.DataFrame(
            [[feats[name] for name in self.features]], columns=self.features
        )
        classes = list(self.model.classes_)
        # Model trained with 0 = phishing, 1 = legitimate.
        phishing_idx = classes.index(0)
        proba = self.model.predict_proba(row)[0]
        return float(proba[phishing_idx]), feats

    def predict(self, url: str) -> dict:
        """Full prediction for one URL.

        Returns the shared verdict contract plus the v1 fields the
        extension already reads.
        """
        url = str(url).strip()
        if is_trusted_host(url):
            # Trusted override: exact registrable domain only.
            feats = extract_url_features(url)
            return {
                "url": url,
                "verdict": "Safe",
                "prediction": "Legitimate",
                "probability": 0.0,
                "phishing_probability": 0.0,
                "model_probability": 0.0,
                "model_phishing_probability": 0.0,
                "model_prediction": "Legitimate",
                "indicators": [
                    "Trusted domain — exact match on the approved list"
                ],
                "decision_source": "trusted_domain_rule",
                "model_version": self.model_version,
                "status": "ok",
            }

        prob, feats = self.model_probability(url)
        decision_source = "backend_model"

        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()

        # Lookalike / brand layer: the 10 lexical features cannot see
        # typosquats, so a strong lookalike raises the score.
        boost, lookalike_indicator = check_lookalike(hostname, url)
        if lookalike_indicator:
            prob = max(prob, boost)
            decision_source = "backend_model+lookalike"

        # Shortener: the model cannot see the destination.
        if hostname in SHORTENERS:
            prob = max(prob, 0.55)
            decision_source = "backend_model+lookalike"

        prob = max(0.0, min(1.0, prob))
        verdict = verdict_for_probability(prob)

        indicators = build_indicators(url, feats)
        if lookalike_indicator:
            indicators.insert(0, lookalike_indicator)
        # HTTPS is never proof of safety: say so on non-Safe verdicts.
        if verdict != "Safe" and feats.get("IsHTTPS"):
            indicators.append(
                "Website uses HTTPS — HTTPS alone does not mean it is safe"
            )
        if hostname in SHORTENERS and not any(
            "shortened" in i for i in indicators
        ):
            indicators.insert(0, "URL is shortened — the real destination is hidden")

        return {
            "url": url,
            "verdict": verdict,
            "prediction": "Phishing" if verdict == "Phishing" else "Legitimate",
            "probability": round(prob, 4),
            "phishing_probability": round(prob, 4),
            "model_probability": round(prob, 4),
            "model_phishing_probability": round(prob, 4),
            "model_prediction": "Phishing" if prob >= 0.5 else "Legitimate",
            "indicators": indicators,
            "decision_source": decision_source,
            "model_version": self.model_version,
            "status": "ok",
        }
