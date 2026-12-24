@echo off
rem Makes videos of fights: .\video --help
rem Runs clip.py in Docker. The build takes seconds when nothing changed.
setlocal
cd /d "%~dp0"
docker build -q -t microdrl . >nul || exit /b 1
docker run --rm --init -v "%cd%:/app" microdrl python clip.py %*
