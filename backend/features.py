"""PhishGuard backend v2 — ONE feature extractor.

Extracts the 11 v2 URL features (salvaged from the original project's
train_models_v2.py feature list) directly from a URL string, so the
features used at training time are *identical* to the features used
live in /predict. The original project re-extracted features from URLs
the same way (prepare_url_dataset_v2.py); the v2 extractor service
file was never read in the audit, so these formulas are written fresh
here and documented below.

The 11 v2 features (labels: 0 = phishing, 1 = legitimate):
    DomainLength, IsDomainIP, TLDLength, NoOfSubDomain,
    HasObfuscation, NoOfObfuscatedChar, ObfuscationRatio,
    NoOfDegitsInURL, NoOfEqualsInURL, NoOfQMarkInURL, IsHTTPS

NOTE on the spelling: "NoOfDegitsInURL" is a typo in the original
PhiUSIIL dataset ("Degits" not "Digits"). The name is kept on purpose
so the column name matches the dataset.

HTTPS FIX (the audit's main finding): most modern phishing uses
HTTPS, so IsHTTPS is a misleading feature — a model that learns
"HTTPS = safe" is wrong. IsHTTPS is still extracted (for reporting
and for the HTTPS-only test evaluation) but it is DELIBERATELY
EXCLUDED from MODEL_FEATURES. The production model uses the other
10 features only, so HTTPS alone can never count as safe.
"""

import ipaddress
import math
import re
from urllib.parse import urlparse

# All 11 v2 features, in the original order.
ALL_FEATURES = [
    "DomainLength",
    "IsDomainIP",
    "TLDLength",
    "NoOfSubDomain",
    "HasObfuscation",
    "NoOfObfuscatedChar",
    "ObfuscationRatio",
    "NoOfDegitsInURL",
    "NoOfEqualsInURL",
    "NoOfQMarkInURL",
    "IsHTTPS",
]

# Features actually fed to the model. IsHTTPS is excluded on purpose:
# HTTPS must not count as safe on its own (see module docstring).
MODEL_FEATURES = [f for f in ALL_FEATURES if f != "IsHTTPS"]

# Characters that count as URL obfuscation: percent-encoding and "@"
# (which hides the real host), plus non-ASCII / punycode hostnames.
_OBFUSCATED_CHARS = set("%@")


def _registrable_domain(hostname: str) -> str:
    """Return the registrable domain (last two labels) of a hostname.

    e.g. mail.google.com -> google.com, google.com.evil.com -> evil.com.
    Used for the trusted-domain check and for domain-grouped splits.
    """
    hostname = (hostname or "").lower().strip().rstrip(".")
    parts = [p for p in hostname.split(".") if p]
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return hostname


def extract_url_features(url: str) -> dict:
    """Extract the 11 v2 features from a URL string.

    Raises ValueError for an empty URL or one with no hostname.
    """
    url = str(url).strip()
    if not url:
        raise ValueError("URL cannot be empty.")
    if "://" not in url:
        url = "http://" + url

    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise ValueError("Invalid URL: hostname not found.")

    # --- domain / TLD -------------------------------------------------
    domain_parts = [p for p in hostname.split(".") if p]
    tld = domain_parts[-1] if len(domain_parts) > 1 else ""
    domain_length = len(hostname)

    try:
        ipaddress.ip_address(hostname)
        is_ip = 1
    except ValueError:
        is_ip = 0

    # Subdomains: labels beyond the registrable domain.
    no_subdomain = max(0, len(domain_parts) - 2)

    # --- obfuscation --------------------------------------------------
    # Percent-encoded bytes (%XX) and "@" (user-info trick) are the
    # classic obfuscation markers in the PhiUSIIL definitions.
    obfuscated_count = sum(1 for ch in url if ch in _OBFUSCATED_CHARS)
    # Punycode (xn--) hostnames are also obfuscated-looking.
    if hostname.startswith("xn--") or ".xn--" in hostname:
        obfuscated_count += 2
    has_obfuscation = 1 if obfuscated_count > 0 else 0
    obfuscation_ratio = obfuscated_count / len(url) if url else 0.0

    # --- counts --------------------------------------------------------
    digits = sum(ch.isdigit() for ch in url)
    equals = url.count("=")
    qmarks = url.count("?")

    return {
        "DomainLength": domain_length,
        "IsDomainIP": is_ip,
        "TLDLength": len(tld),
        "NoOfSubDomain": no_subdomain,
        "HasObfuscation": has_obfuscation,
        "NoOfObfuscatedChar": obfuscated_count,
        "ObfuscationRatio": round(obfuscation_ratio, 6),
        "NoOfDegitsInURL": digits,
        "NoOfEqualsInURL": equals,
        "NoOfQMarkInURL": qmarks,
        "IsHTTPS": 1 if parsed.scheme.lower() == "https" else 0,
    }


def model_feature_vector(url: str) -> list:
    """Return the 10 model features for a URL, in MODEL_FEATURES order."""
    feats = extract_url_features(url)
    return [feats[name] for name in MODEL_FEATURES]


def url_entropy(url: str) -> float:
    """Shannon entropy of the URL string (diagnostic only, not a model feature)."""
    if not url:
        return 0.0
    from collections import Counter

    counts = Counter(url)
    n = len(url)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())
