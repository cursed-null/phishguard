"""PhishGuard backend v2 — ONE training pipeline.

Salvages the v2 methodology from the original project
(train_models_v2.py + split_dataset_v2.py + optimize_threshold_v2.py):
domain-grouped train / validation / test split, model selection by
validation phishing F1, threshold sweep, and a single evaluation on
the reserved test set.

Dataset: PhiUSIIL Phishing URL Dataset, UCI ID 967
(data/raw/PhiUSIIL_Phishing_URL_Dataset.csv, downloaded with
ucimlrepo fetch_ucirepo(id=967)). Labels: 0 = phishing, 1 = legitimate.
Features are RE-EXTRACTED from the URL strings with features.py, so
training features are identical to the live /predict features.

HTTPS fix: the model uses the 10 MODEL_FEATURES (the 11 v2 features
minus IsHTTPS). HTTPS alone must not count as safe.

Run:  python train_model.py
Output: models/phishing_model.joblib
        data/processed/phishguard_url_dataset_v2.csv
        reports/training_report.json
"""

import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from features import ALL_FEATURES, MODEL_FEATURES, extract_url_features

BASE_DIR = Path(__file__).resolve().parent
RAW_FILE = BASE_DIR / "data" / "raw" / "PhiUSIIL_Phishing_URL_Dataset.csv"
PROCESSED_FILE = BASE_DIR / "data" / "processed" / "phishguard_url_dataset_v2.csv"
MODEL_FILE = BASE_DIR / "models" / "phishing_model.joblib"
REPORT_FILE = BASE_DIR / "reports" / "training_report.json"

RANDOM_STATE = 42


def load_and_extract() -> pd.DataFrame:
    """Load the raw PhiUSIIL CSV and re-extract features from URLs.

    If the processed file already exists (a previous run extracted
    it), load that instead of re-extracting 235k URLs.
    """
    if PROCESSED_FILE.exists():
        print(f"Loading already-extracted dataset {PROCESSED_FILE} ...")
        df = pd.read_csv(PROCESSED_FILE)
        print(f"Rows: {len(df):,}")
        return df
    print(f"Loading {RAW_FILE} ...")
    df = pd.read_csv(RAW_FILE, usecols=["URL", "Domain", "label"])
    df = df.dropna(subset=["URL", "label"]).copy()
    df["label"] = pd.to_numeric(df["label"], errors="coerce")
    df = df.dropna(subset=["label"])
    df = df[df["label"].isin([0, 1])].copy()
    df = df.drop_duplicates(subset=["URL"]).copy()
    print(f"Rows after cleaning: {len(df):,}")
    print("Label distribution (0=phishing, 1=legitimate):")
    print(df["label"].value_counts().sort_index().to_dict())

    print("Extracting features from URLs (this takes a minute) ...")
    extracted = df["URL"].astype(str).map(extract_url_features)
    feat_df = pd.DataFrame(list(extracted))
    out = pd.concat(
        [df[["URL", "Domain", "label"]].reset_index(drop=True), feat_df],
        axis=1,
    )
    out.to_csv(PROCESSED_FILE, index=False)
    print(f"Saved extracted dataset to {PROCESSED_FILE} ({len(out):,} rows)")
    return out


def domain_grouped_splits(df: pd.DataFrame):
    """Domain-grouped train (64%) / validation (16%) / test (20%).

    No domain appears in more than one split, so test scores are not
    inflated by seeing the same domain in training.
    """
    groups = df["Domain"].fillna("").astype(str).str.strip().str.lower()
    empty = groups == ""
    groups = groups.copy()
    groups[empty] = df.loc[empty, "URL"].astype(str).str.lower()
    y = df["label"]

    dev_idx, test_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=RANDOM_STATE)
        .split(df, y, groups=groups)
    )
    dev = df.iloc[dev_idx]
    test = df.iloc[test_idx]
    dev_groups = groups.iloc[dev_idx]

    train_idx, val_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=RANDOM_STATE)
        .split(dev, dev["label"], groups=dev_groups)
    )
    train = dev.iloc[train_idx]
    val = dev.iloc[val_idx]

    for name, part in [("train", train), ("validation", val), ("test", test)]:
        print(f"{name}: {len(part):,} rows, "
              f"phishing={int((part['label'] == 0).sum()):,}, "
              f"legitimate={int((part['label'] == 1).sum()):,}")
    # Sanity: no domain overlap between splits.
    g = lambda d: set(d["Domain"].astype(str).str.lower())
    assert not (g(train) & g(val)), "train/validation domain overlap!"
    assert not (g(train) & g(test)), "train/test domain overlap!"
    assert not (g(val) & g(test)), "validation/test domain overlap!"
    print("Domain overlap check: 0 overlaps between splits.")
    return train, val, test


def phishing_metrics(y_true, y_pred, proba_phishing):
    """Metrics with phishing (label 0) as the positive class."""
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "phishing_precision": float(
            precision_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "phishing_recall": float(
            recall_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "phishing_f1": float(
            f1_score(y_true, y_pred, pos_label=0, zero_division=0)),
        "roc_auc": float(
            roc_auc_score((y_true == 0).astype(int), proba_phishing)),
        "confusion_matrix": confusion_matrix(
            y_true, y_pred, labels=[0, 1]).tolist(),
    }


def main():
    df = load_and_extract()
    train, val, test = domain_grouped_splits(df)

    X_train = train[MODEL_FEATURES]
    y_train = train["label"]
    X_val = val[MODEL_FEATURES]
    y_val = val["label"]
    X_test = test[MODEL_FEATURES]
    y_test = test["label"]

    candidates = {
        "RandomForest": RandomForestClassifier(
            n_estimators=300, class_weight="balanced",
            random_state=RANDOM_STATE, n_jobs=-1),
        "ExtraTrees": ExtraTreesClassifier(
            n_estimators=300, class_weight="balanced",
            random_state=RANDOM_STATE, n_jobs=-1),
        "LogisticRegression": LogisticRegression(
            max_iter=2000, class_weight="balanced",
            random_state=RANDOM_STATE),
    }

    validation_results = {}
    trained = {}
    print("\nTraining candidates (selection metric: validation phishing F1) ...")
    for name, clf in candidates.items():
        steps = [("imputer", SimpleImputer(strategy="median"))]
        if name == "LogisticRegression":
            steps.append(("scaler", StandardScaler()))
        steps.append(("classifier", clf))
        pipe = Pipeline(steps)
        pipe.fit(X_train, y_train)
        pred = pipe.predict(X_val)
        proba = pipe.predict_proba(X_val)[:, list(pipe.classes_).index(0)]
        validation_results[name] = phishing_metrics(y_val, pred, proba)
        trained[name] = pipe
        r = validation_results[name]
        print(f"  {name}: phishing F1={r['phishing_f1']:.4f} "
              f"precision={r['phishing_precision']:.4f} "
              f"recall={r['phishing_recall']:.4f} "
              f"accuracy={r['accuracy']:.4f}")

    best_name = max(validation_results,
                    key=lambda n: validation_results[n]["phishing_f1"])
    best_model = trained[best_name]
    print(f"\nSelected model: {best_name} "
          f"(validation phishing F1 "
          f"{validation_results[best_name]['phishing_f1']:.4f})")

    # Threshold sweep on validation (reported only — the production
    # verdict uses the fixed Safe <0.35 / Suspicious <0.75 / Phishing
    # >=0.75 tiers, not a single binary threshold).
    val_proba = best_model.predict_proba(X_val)[:, list(best_model.classes_).index(0)]
    sweep = {}
    for t in [round(0.10 + 0.05 * i, 2) for i in range(17)]:
        pred_binary = pd.Series((val_proba >= t).astype(int)).map(
            lambda v: 0 if v else 1)
        sweep[str(t)] = float(
            f1_score(y_val, pred_binary, pos_label=0, zero_division=0))
    best_threshold = max(sweep, key=sweep.get)
    print(f"Best binary threshold on validation: {best_threshold} "
          f"(phishing F1 {sweep[best_threshold]:.4f})")

    # ONE evaluation on the reserved test set.
    test_pred = best_model.predict(X_test)
    test_proba = best_model.predict_proba(X_test)[:, list(best_model.classes_).index(0)]
    test_results = phishing_metrics(y_test, test_pred, test_proba)
    print("\nFINAL RESERVED TEST RESULTS")
    print(f"  accuracy={test_results['accuracy']:.4f} "
          f"phishing precision={test_results['phishing_precision']:.4f} "
          f"recall={test_results['phishing_recall']:.4f} "
          f"F1={test_results['phishing_f1']:.4f} "
          f"ROC-AUC={test_results['roc_auc']:.4f}")
    print("  confusion matrix [[TP, FN], [FP, TN]] (rows=actual phishing, legitimate):")
    print(f"  {test_results['confusion_matrix']}")

    # HTTPS-only subset of the test set: the audit's key check.
    https_mask = test["IsHTTPS"] == 1
    https_results = phishing_metrics(
        y_test[https_mask], test_pred[https_mask], test_proba[https_mask])
    print(f"  HTTPS-only test subset ({int(https_mask.sum()):,} rows): "
          f"phishing F1={https_results['phishing_f1']:.4f} "
          f"precision={https_results['phishing_precision']:.4f} "
          f"recall={https_results['phishing_recall']:.4f}")

    bundle = {
        "model": best_model,
        "model_name": best_name,
        "model_version": "phishguard-backend-v2",
        "features": MODEL_FEATURES,
        "all_features": ALL_FEATURES,
        "threshold": 0.75,  # Phishing tier threshold (verdict contract)
        "safe_threshold": 0.35,
        "labels": {0: "phishing", 1: "legitimate"},
        "dataset": "PhiUSIIL Phishing URL Dataset (UCI ID 967)",
        "training_rows": int(len(train)),
        "validation_rows": int(len(val)),
        "test_rows": int(len(test)),
    }
    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_FILE)
    print(f"\nProduction model saved to {MODEL_FILE}")

    report = {
        "dataset": "PhiUSIIL Phishing URL Dataset (UCI ID 967)",
        "dataset_rows": int(len(df)),
        "label_counts": {
            "phishing_0": int((df["label"] == 0).sum()),
            "legitimate_1": int((df["label"] == 1).sum()),
        },
        "features": MODEL_FEATURES,
        "features_excluded": ["IsHTTPS (extracted but excluded — HTTPS must not count as safe)"],
        "split": "domain-grouped train 64% / validation 16% / test 20% (GroupShuffleSplit, random_state=42)",
        "selected_model": best_name,
        "selection_metric": "validation_phishing_f1",
        "validation_results": validation_results,
        "threshold_sweep_validation": sweep,
        "best_binary_threshold_validation": best_threshold,
        "verdict_thresholds": {"safe_below": 0.35, "phishing_at_or_above": 0.75},
        "test_results": test_results,
        "https_only_test_results": https_results,
        "test_classification_report": classification_report(
            y_test, test_pred, labels=[0, 1],
            target_names=["Phishing", "Legitimate"],
            output_dict=True, zero_division=0),
        "model_file": str(MODEL_FILE),
    }
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"Training report saved to {REPORT_FILE}")
    print("\nTRAINING COMPLETE")


if __name__ == "__main__":
    main()
