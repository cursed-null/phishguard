# PhishGuard Backend v3 — data folder

This folder is intentionally empty in the delivered v3 package.

- `/predict` only needs `models/phishing_model.joblib` (included),
  so the backend runs without any dataset files.
- To **retrain** the model (`python train_model.py`), copy the
  dataset files from Backend v2 into this folder:
    - `data/raw/PhiUSIIL_Phishing_URL_Dataset.csv` (54 MB)
    - `data/processed/phishguard_url_dataset_v2.csv` (20 MB)
  They were left out of v3 to keep the download small; the model
  file itself is already included.
