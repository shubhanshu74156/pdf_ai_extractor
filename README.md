# FastAPI starter

Quick steps to run locally (PowerShell on Windows):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

The app will be available at http://127.0.0.1:8000/ and the OpenAPI docs at http://127.0.0.1:8000/docs

Upload endpoint:

- `POST /upload-pdf` - form field `file` expects a PDF. Stores extracted text to SQLite `data.db`.

Example curl (PowerShell / Windows):

```powershell
curl -F "file=@C:\path\to\file.pdf" http://127.0.0.1:8000/upload-pdf
```

Frontend:

- A minimal static frontend is included under the `frontend/` folder and will be served at `http://127.0.0.1:8000/static/index.html` when the server is running.
- It provides a simple uploader and document viewer that calls the backend endpoints.

