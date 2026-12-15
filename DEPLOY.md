# Deploy MediScan AI Pro 17 on Streamlit Community Cloud

## 1. Upload the project to GitHub
1. Create/open a GitHub repository.
2. Extract this ZIP on your computer.
3. Upload the **contents** of the extracted folder to the repository root.
4. Confirm that `app.py`, `requirements.txt`, `packages.txt`, `runtime.txt`,
   `modules/`, `assets/`, `database/`, and `.streamlit/` are at the root.
   Do not upload the ZIP as a single file or put the project inside another
   nested folder.
5. Commit the files.

## 2. Create the Streamlit app
1. Open https://share.streamlit.io/ and choose **Create app**.
2. Select your GitHub repository and branch.
3. Set **Main file path** to `app.py`.
4. Select Python **3.12** (also specified in `runtime.txt`).
5. Deploy. `packages.txt` installs the system Tesseract OCR package;
   `requirements.txt` installs the Python packages.

## 3. Optional MediX API key
In the app's **Settings → Secrets**, add the key in TOML format:

    MEDIX_API_KEY = "your-real-api-key"

Optional Google Custom Search support:

    GOOGLE_SEARCH_API_KEY = "your-google-search-api-key"
    GOOGLE_SEARCH_CX = "your-search-engine-id"

Do not commit secrets to GitHub. The app can still run without these keys;
MediX's key-backed LLM features will be unavailable.

## 4. If deployment fails
- Open the app's **Manage app → Logs** and read the first Python traceback.
- Confirm `app.py` is at the repository root and the main file path is exactly
  `app.py`.
- Confirm `requirements.txt` and `packages.txt` are also at the repository root.
- After changing dependencies, use **Reboot** or redeploy the app.

## Important database limitation
This project currently stores accounts, reports, profiles and reminders in a
local SQLite file at `database/medical_history.db`. Streamlit Community Cloud's
local filesystem is not guaranteed to persist across rebuilds, restarts or
app replacement. Therefore this deployment is suitable for a demo/prototype,
but it is **not a reliable permanent patient-record store**. For real ongoing
use, migrate SQLite storage to a managed persistent database (for example,
PostgreSQL) and apply appropriate privacy/security controls before storing
medical information.
