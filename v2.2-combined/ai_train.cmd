@echo off
rem Train the PRISM v2.2 AI on the collected v2.2 runs (Windows, needs the prism-env Python with PyTorch).
rem Order: in Ubuntu  bash run.sh ai_collect  ->  bash collect.sh  ->  here  ai_train.cmd  ->  in Ubuntu  bash run.sh ai_eval
rem Uses every orchestrated single-cell run in v2.2-combined\runs except the evaluation seeds 21-28.
rem The preliminary model trained on v1/v1.1 stays in models\ai_v0_preliminary.
setlocal
set PY=%USERPROFILE%\.virtualenvs\prism-env\Scripts\python.exe
cd /d "%~dp0..\v2-multi-cell\PRISM_v2\orchestrator" || exit /b 1
"%PY%" -X utf8 -m prism_ai.train --roots "%~dp0runs" --val-seeds 6,7,8,107,108 --exclude-seeds 21-28 --out models\ai || exit /b 1
"%PY%" -X utf8 test_ai.py || exit /b 1
"%PY%" combined_campaign.py --plan ai_eval --dry-run --out "%~dp0runs" | findstr /B /C:"ai_eval refused" /C:"  " /C:"plan"
echo.
echo Trained: see v2-multi-cell\PRISM_v2\orchestrator\models\ai\train_log.txt
echo If no "ai_eval refused" line is shown above, start the evaluation in Ubuntu:  bash run.sh ai_eval
