@echo off
echo =========================================================
echo   AI-Powered RAG Document Intelligence Platform (CogniRAG)
echo =========================================================
echo.

echo [1/2] Launching Backend Server on http://localhost:8000...
start "CogniRAG Backend (FastAPI)" cmd /k "cd /d %~dp0backend && call venv\Scripts\activate && uvicorn app.main:app --host 0.0.0.0 --port 8000"

timeout /t 3 /nobreak >nul

echo [2/2] Launching Frontend Development Server on http://localhost:5173...
start "CogniRAG Frontend (Vite + React)" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo =========================================================
echo Both servers are launching!
echo - Web App: http://localhost:5173
echo - API Docs: http://localhost:8000/docs
echo - Health:   http://localhost:8000/health
echo =========================================================
echo.
pause
