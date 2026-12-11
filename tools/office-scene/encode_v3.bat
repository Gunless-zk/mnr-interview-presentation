@echo off
rem The web files and the masters of the joined film (film60c_join3), with Blender's own FFmpeg.
cd /d "%~dp0"
set B="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
echo encode v3 started %date% %time% >> logs\render60c.log
%B% -b --factory-startup -P encode_blender.py -- film60c_join3 all h264,hevc > logs\encode_v3_a.log 2>&1
echo h264 hevc done %time% >> logs\render60c.log
set AV1_CRF=39
%B% -b --factory-startup -P encode_blender.py -- film60c_join3 all av1crf > logs\encode_v3_b.log 2>&1
copy /y film60c_join3\web\cover-loop-av1-crf.mp4 film60c_join3\web\cover-loop-av1-crf39.mp4 > nul
echo av1 crf39 done %time% >> logs\render60c.log
set AV1_CRF=42
%B% -b --factory-startup -P encode_blender.py -- film60c_join3 all av1crf > logs\encode_v3_c.log 2>&1
copy /y film60c_join3\web\cover-loop-av1-crf.mp4 film60c_join3\web\cover-loop-av1-crf42.mp4 > nul
echo av1 crf42 done %time% >> logs\render60c.log
%B% -b --factory-startup -P encode_blender.py -- film60c_join3 all master,prores > logs\encode_v3_d.log 2>&1
echo encode v3 all done %time% >> logs\render60c.log
