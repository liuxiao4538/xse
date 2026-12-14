@echo off
chcp 65001 >nul
title XSA - 通用存档编辑器
cd /d "%~dp0"
python main.py
pause
