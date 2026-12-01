@echo off
setlocal
cd /d "%~dp0backend"
echo European Supply Control Tower - Python-only dashboard
echo Ollama is optional. Before running, install Ollama and execute: ollama pull llama3.2
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo Python dependency installation failed. Check your Python installation.
  pause
  exit /b 1
)
echo Open http://localhost:8000 in your browser
python app.py
pause
