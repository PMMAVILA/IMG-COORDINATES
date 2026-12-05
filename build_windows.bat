@echo off
rem Genera dist\IMG_COORDINATES.exe (ejecutar en Windows con Python 3.10+)
python -m pip install -r requirements.txt pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --name IMG_COORDINATES --add-data "img_coordinates\fonts;img_coordinates\fonts" --add-data "img_coordinates\assets;img_coordinates\assets" main.py
