@echo off
cd /d %~dp0
.venv\Scripts\python.exe -m src.extract.fetch_data >> collector.log 2>&1