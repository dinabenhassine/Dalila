@echo off
title Dalila - serveur
cd /d "%~dp0"
echo Activation de l environnement Python (.venv)...
call .venv\Scripts\activate.bat
echo Installation de edge-tts (voix en ligne gratuite)...
python -m pip install -q edge-tts==7.3.1
echo Ouverture de l interface dans 20 secondes : http://localhost:8000/app
start "" cmd /c "timeout /t 20 /nobreak >/dev/null & start http://localhost:8000/app"
python -m uvicorn app.main:app --port 8000
echo.
echo Le serveur s est arrete. Lisez le message ci-dessus.
pause
