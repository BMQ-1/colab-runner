@echo off
title Colab Runner Setup
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%USERPROFILE%\.gemini\config\plugins\colab-runner\scripts\colab-bridge.ps1" setup
echo.
pause
