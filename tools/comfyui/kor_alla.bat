@echo off
rem Spelbilder till de massgenererade spelen. G?r att st?nga och starta om: f?rdiga bilder hoppas ?ver.
cd /d "%~dp0"
"C:\Users\Johannes\ComfyUI\ComfyUI_windows_portable\python_embeded\python.exe" -u comfy_bilder.py --alla %* >> "C:\Users\Johannes\Idle-Harlinge-bilder\kor.log" 2>&1
