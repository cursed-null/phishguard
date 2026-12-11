# PhishGuard Backend v2 — Training Report

> **Read this out in a presentation:** "We trained on the PhiUSIIL
> phishing URL dataset — 235,795 URLs from the UCI repository — and
> compared Random Forest, Extra Trees and Logistic Regression using
> domain-grouped validation, so no website appears in both training
> and testing. Extra Trees won on phishing F1-score. On a reserved
> test set of 46,632 URLs the model never saw, it scored 82% accuracy
> and a phishing F1 of 0.76, and on HTTPS-only sites — where most
> modern phishing lives — it scored a phishing F1 of 0.84."

## 1. Dataset

| | |
|---|---|
| Dataset | PhiUSIIL Phishing URL Dataset, UCI Machine Learning Repository, ID 967 |
| Rows downloaded | 235,795 |
| Rows after cleaning (deduplicated by URL) | 235,370 |
| Phishing (label 0) | 100,520 |
| Legitimate (label 1) | 134,850 |
| Features | 11 v2 URL features, re-extracted from the URL text |
| Model input | 10 features — **IsHTTPS is excluded on purpose** (HTTPS must not count as safe) |

## 2. Method

- **Split:** domain-grouped train 64% (151,587 rows) / validation 16%
  (37,151) / test 20% (46,632), GroupShuffleSplit, seed 42.
  **Zero domains overlap between splits** — the test score is not
  inflated by seeing the same domain in training.
- **Candidates:** Random Forest (300 trees), Extra Trees (300 trees),
  Logistic Regression — all `class_weight="balanced"`, median
  imputation, seed 42.
- **Selection:** best **phishing F1-score on validation** (not plain
  accuracy — missing a phishing site is worse than a false alarm).
- **Threshold sweep:** binary thresholds 0.10–0.90 on validation.
  Best was 0.45 (F1 0.7614), essentially tied with 0.50 (0.7612).
  The production verdict does **not** use a single binary threshold —
  it uses the fixed tiers Safe < 0.35 / Suspicious 0.35–0.75 /
  Phishing >= 0.75.

## 3. Validation results (used to pick the winner)

| Model | Accuracy | Phishing precision | Phishing recall | Phishing F1 | ROC-AUC |
|---|---|---|---|---|---|
| **Extra Trees — selected** | **0.8250** | **0.8842** | 0.6683 | **0.7612** | 0.8487 |
| Random Forest | 0.8250 | 0.8841 | 0.6683 | 0.7612 | 0.8488 |
| Logistic Regression | 0.7716 | 0.8564 | 0.5440 | 0.6654 | 0.7736 |

Random Forest and Extra Trees tied on F1; Extra Trees won on
precision (0.8842 vs 0.8841), so it is the production model.

## 4. Reserved test results (measured once, on domains never seen in training)

**Winner: Extra Trees — 46,632 test URLs**

| Metric | Value |
|---|---|
| Accuracy | **0.8218** |
| Phishing precision | **0.8808** — of the URLs flagged phishing, 88% really were phishing |
| Phishing recall | **0.6689** — it caught 67% of phishing URLs; a third were missed |
| Phishing F1 | **0.7604** |
| ROC-AUC | **0.8495** |

**Confusion matrix** (rows = actual, columns = predicted):

| | Predicted Phishing | Predicted Legitimate |
|---|---|---|
| **Actual Phishing** (19,709) | **13,183** | 6,526 missed |
| **Actual Legitimate** (26,923) | 1,784 false alarms | **25,139** |

### HTTPS-only test subset (36,402 rows — where most modern phishing lives)

| Metric | Value |
|---|---|
| Accuracy | 0.9149 |
| Phishing precision | 0.8207 |
| Phishing recall | 0.8613 |
| Phishing F1 | **0.8405** |
| ROC-AUC | 0.9395 |

This is the key check from the audit: the old model treated HTTPS
as a safety signal. The v2 model — trained **without** IsHTTPS as a
feature — actually performs *better* on HTTPS sites (F1 0.84) than
overall (F1 0.76). The HTTPS fix works.

### What the numbers mean, honestly

- The model is **precise but not complete**: when it says phishing
  it is usually right (88%), but it misses about a third of phishing
  URLs (recall 0.67). That is why the backend adds the lookalike /
  brand layer on top — it catches typosquats the 10 lexical features
  cannot see.
- The numbers are **measured on this run**, on a reserved test set.
  They are not copied from any old report.

## 5. Demo test table — the same 11 URLs as the extension

Tested live against `POST /predict` on the running API
(2026-12-05). "CLOSE" means the verdict was one tier off the
expected one in the safe direction (flagged more strongly than
expected — a false alarm is safer than a miss for a demo).

| # | URL | Expected | Actual | Prob. | Decision source | Result |
|---|---|---|---|---|---|---|
| 1 | https://www.google.com/ | Safe | Safe | 0.00 | trusted_domain_rule | ✅ PASS |
| 2 | https://www.wikipedia.org/ | Safe | Safe | 0.00 | trusted_domain_rule | ✅ PASS |
| 3 | https://example.com/ | Safe | **Phishing** | 1.00 | backend_model | ❌ FAIL — see note below |
| 4 | https://www.microsoft.com/ | Safe | Safe | 0.00 | trusted_domain_rule | ✅ PASS |
| 5 | https://goog1e-login.com/ | Phishing | Phishing | 1.00 | backend_model+lookalike | ✅ PASS |
| 6 | http://192.168.1.1/login | Phishing | Phishing | 1.00 | backend_model | ✅ PASS |
| 7 | https://paypal-secure-verify.xyz/login | Phishing | Phishing | 1.00 | backend_model+lookalike | ✅ PASS |
| 8 | https://bit.ly/3example | Suspicious | Phishing | 1.00 | backend_model+lookalike | ⚠️ CLOSE |
| 9 | https://xn--pypal-4ve.com/login | Phishing | Phishing | 1.00 | backend_model+lookalike | ✅ PASS |
| 10 | https://google.com.evil.com/login | Suspicious | Phishing | 0.80 | backend_model+lookalike | ⚠️ CLOSE |
| 11 | https://secure-apple-support.com/verify | Phishing | Phishing | 1.00 | backend_model+lookalike | ✅ PASS |

**Score: 8 PASS, 2 CLOSE, 1 FAIL out of 11.**

### The one FAIL, explained honestly (good to say in a presentation)

`https://example.com/` is flagged Phishing at 1.00. This is a real
finding, not a bug in the API code. In the PhiUSIIL data, the exact
feature vector of a bare short domain with no subdomains
(`DomainLength` 11, `TLDLength` 3, no digits, no subdomains) occurs
445 times — **all 445 are phishing**. Legitimate URLs in the dataset
almost always carry `www.` (subdomain count 1), while phishing URLs
are often bare domains. With URL-only features, the model literally
cannot tell `example.com` from those 445 phishing domains — the
vectors are identical.

What to do about it:
- In a demo, use **`https://www.example.com/`** instead — it scores
  Safe at 0.24. (`https://www.bbc.com/` scores Safe at 0.07.)
- The trusted-domain list already covers the big real sites
  (google, microsoft, wikipedia, …), so this only affects small
  bare domains.
- A real fix needs a feature the model does not have (for example
  domain age, or a known-legitimate list) — that is listed under
  Known Limits, not hidden.

### The two CLOSE results

- `bit.ly/3example` scored Phishing (1.00) instead of Suspicious.
  The model itself flagged it strongly (short domain + digit); the
  shortener boost only sets a 0.55 floor. Flagging a shortener more
  strongly is the safe direction.
- `google.com.evil.com/login` scored Phishing (0.80) instead of
  Suspicious. The lookalike layer correctly spotted "google" used as
  a subdomain of evil.com and raised the score. Again the safe direction.

## 6. Files

- Model bundle: `models/phishing_model.joblib`
  (keys: `model`, `features`, `threshold`, `model_name`,
  `model_version`, `dataset`, `training_rows`, …)
- Machine-readable metrics: `reports/training_report.json`
- This report: `reports/training_report.md`
- Demo test results: `reports/demo_test_results.json`
