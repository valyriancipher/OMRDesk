@echo off
echo Pushing OMRDesk to https://github.com/valyriancipher/OMRDesk.git ...
pushd "%~dp0"
if not exist ".git" git init -b main
git add .
git commit -m "Initial commit: OMRDesk always-on-top digital OMR sheet" 2>nul
git remote remove origin 2>nul
git remote add origin https://github.com/valyriancipher/OMRDesk.git
git push -u origin main --force
popd
echo.
echo Done! Open https://github.com/valyriancipher/OMRDesk/actions and click "Run workflow" to auto-build the .exe!
pause
