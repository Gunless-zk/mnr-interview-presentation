@echo off
rem Garson's build-up again (frames 61-225), after the office's inside-out build-up was put in while it was rendering.
cd /d "%~dp0"
set B="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
echo fix started %date% %time% >> logs\render60c.log
%B% -b --factory-startup -P make_office.py -- sudbury sudbury --view far --anim --fps 60 --size 2640x960 --spp 64 --gpu --first 61 --last 225 --out sudbury\film60c_fix > logs\sudbury_fix.log 2>&1
echo fix done %date% %time% >> logs\render60c.log
