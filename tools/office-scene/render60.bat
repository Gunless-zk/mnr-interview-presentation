@echo off
rem The five offices' loops at 60 frames a second, one after another, for the deck's film (tools/office-scene).
rem Frames that are already rendered are kept: run this again and it picks up where it stopped.
cd /d "%~dp0"
if not exist logs mkdir logs
set B="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
for %%S in (saultstemarie sudbury dryden peterborough toronto) do (
  echo %%S started %date% %time% >> logs\render60.log
  %B% -b --factory-startup -P make_office.py -- %%S %%S --view far --anim --fps 60 --size 2640x960 --spp 64 --gpu --out %%S\film60b > logs\%%S.log 2>&1
  echo %%S finished %date% %time% >> logs\render60.log
)
echo all done %date% %time% >> logs\render60.log
