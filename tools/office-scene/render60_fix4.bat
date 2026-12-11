@echo off
rem The flights and the build-up again for all five sites (frames 1-190 and 406-465), with three fixes: no black
rem "skeleton" where a ray crossed many not-yet-built faces; no banded stripes on the ground before the flash (the
rem particle contours stay); each site scatters out and gathers in as specks in the flights.
cd /d "%~dp0"
set B="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
echo fix4 started %date% %time% >> logs\render60c.log
for %%S in (toronto saultstemarie peterborough dryden sudbury) do (
  %B% -b --factory-startup -P make_office.py -- %%S %%S --view far --anim --fps 60 --size 2640x960 --spp 64 --gpu --first 1 --last 190 --out %%S\film60f > logs\%%S_f1.log 2>&1
  %B% -b --factory-startup -P make_office.py -- %%S %%S --view far --anim --fps 60 --size 2640x960 --spp 64 --gpu --first 406 --last 465 --out %%S\film60f > logs\%%S_f2.log 2>&1
  echo %%S fix4 done >> logs\render60c.log
)
echo fix4 all done >> logs\render60c.log
