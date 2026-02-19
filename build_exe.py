#!/usr/bin/env python3
"""
Скрипт для сборки YouTube Downloader в exe файл
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

def install_pyinstaller():
    """Установка PyInstaller"""
    print("📦 Устанавливаю PyInstaller...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
        print("✅ PyInstaller установлен")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Ошибка установки PyInstaller: {e}")
        return False

def build_exe():
    """Сборка exe файла"""
    print("🔨 Собираю exe файл...")

    # Команда для PyInstaller
    cmd = [
        "pyinstaller",
        "--onefile",                    # Один exe файл
        "--windowed",                   # Без консоли
        "--name=YouTubeDownloader",     # Имя exe файла
        "--icon=icon.ico",              # Иконка (если есть)
        "--add-data=*.txt;.",          # Включить txt файлы
        "youtube_downloader_gui.py"
    ]

    # Убираем --icon если нет файла иконки
    if not os.path.exists("icon.ico"):
        cmd.remove("--icon=icon.ico")

    try:
        subprocess.check_call(cmd)
        print("✅ exe файл собран успешно!")

        # Копируем exe в текущую папку
        exe_path = Path("dist/YouTubeDownloader.exe")
        if exe_path.exists():
            shutil.copy2(exe_path, "YouTubeDownloader.exe")
            print("📁 exe файл скопирован в корневую папку")

        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Ошибка сборки: {e}")
        return False

def cleanup():
    """Очистка временных файлов"""
    print("🧹 Очищаю временные файлы...")

    folders_to_remove = ["build", "dist", "__pycache__"]
    files_to_remove = ["YouTubeDownloader.spec"]

    for folder in folders_to_remove:
        if os.path.exists(folder):
            shutil.rmtree(folder)
            print(f"🗑️ Удалена папка: {folder}")

    for file in files_to_remove:
        if os.path.exists(file):
            os.remove(file)
            print(f"🗑️ Удален файл: {file}")

def main():
    print("🎬 Сборка YouTube Downloader в exe файл")
    print("=" * 50)

    # Проверяем наличие основного файла
    if not os.path.exists("youtube_downloader_gui.py"):
        print("❌ Не найден файл youtube_downloader_gui.py")
        return

    # Устанавливаем PyInstaller
    if not install_pyinstaller():
        return

    # Собираем exe
    if build_exe():
        print("\n🎉 Готово!")
        print("📁 exe файл: YouTubeDownloader.exe")
        print("\n💡 Для запуска на другом компьютере также скопируйте:")
        print("   - ffmpeg.exe (для конвертации)")
        print("   - cookies.txt (если используете)")
    else:
        print("\n😞 Сборка не удалась")

    # Очищаем
    cleanup()

if __name__ == "__main__":
    main()
