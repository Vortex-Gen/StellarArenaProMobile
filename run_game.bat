@echo off
title Stellar Arena: Neo-Overdrive Pro
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo [ERROR] Make sure Python, pygame, and pillow are installed:
    echo pip install -r requirements.txt
    pause
)
