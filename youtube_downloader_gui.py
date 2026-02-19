#!/usr/bin/env python3
"""
YouTube Downloader с графическим интерфейсом
Основано на quick_download.py
"""

import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import yt_dlp
from pathlib import Path
import json
import tempfile
import shutil


class YouTubeDownloaderGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Downloader")
        self.root.geometry("800x700")

        # Состояние приложения
        self.cookies_file_path = ""
        self.cookies_text = ""
        self.download_folder = str(Path.home() / "Downloads" / "YouTube")
        self.ffmpeg_path = ""

        # Настройки по умолчанию
        self.settings = {
            'video_url': '',
            'video_quality': '720p',
            'audio_only': False,
            'audio_bitrate': '192',
            'cookies_text': '',
            'use_delays': True,
            'rate_limit': 2000000
        }

        self.create_widgets()
        self.load_settings()

    def bind_text_shortcuts(self, widget):
        """Добавляем стандартные горячие клавиши для текстовых полей"""
        widget.bind('<Control-a>', lambda e: widget.select_range(0, tk.END))
        widget.bind('<Control-c>', lambda e: self.root.clipboard_clear() or self.root.clipboard_append(widget.selection_get()) if widget.selection_present() else None)
        widget.bind('<Control-v>', lambda e: widget.insert(widget.index(tk.INSERT), self.root.clipboard_get()))
        widget.bind('<Control-x>', lambda e: (self.root.clipboard_clear(), self.root.clipboard_append(widget.selection_get()), widget.delete("sel.first", "sel.last")) if widget.selection_present() else None)

    def create_widgets(self):
        # Создаем notebook для вкладок
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill='both', expand=True, padx=10, pady=10)

        # Вкладка основных настроек
        main_frame = ttk.Frame(notebook)
        notebook.add(main_frame, text="Основные настройки")
        self.create_main_tab(main_frame)

        # Вкладка cookies
        cookies_frame = ttk.Frame(notebook)
        notebook.add(cookies_frame, text="Cookies")
        self.create_cookies_tab(cookies_frame)

        # Вкладка дополнительных настроек
        advanced_frame = ttk.Frame(notebook)
        notebook.add(advanced_frame, text="Дополнительно")
        self.create_advanced_tab(advanced_frame)

        # Вкладка лога
        log_frame = ttk.Frame(notebook)
        notebook.add(log_frame, text="Лог")
        self.create_log_tab(log_frame)

        # Кнопки внизу
        self.create_buttons()

    def create_main_tab(self, parent):
        # URL видео
        url_frame = ttk.LabelFrame(parent, text="URL видео", padding="10")
        url_frame.pack(fill='x', pady=(0, 10))

        url_inner = ttk.Frame(url_frame)
        url_inner.pack(fill='x')

        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(url_inner, textvariable=self.url_var, font=('Consolas', 10))
        self.url_entry.pack(side='left', fill='x', expand=True)

        # Добавляем горячие клавиши для URL поля
        self.bind_text_shortcuts(self.url_entry)

        # Привязываем событие изменения URL для автоматической проверки
        self.url_var.trace('w', self.on_url_changed)

        # Кнопка вставки URL
        paste_url_btn = ttk.Button(url_inner, text="📋 Вставить", command=self.paste_url)
        paste_url_btn.pack(side='right', padx=(5, 0))

        # Метаданные видео
        self.meta_frame = ttk.LabelFrame(url_frame, text="Информация о видео", padding="5")
        self.meta_frame.pack(fill='x', pady=(10, 0))

        self.meta_text = tk.Text(self.meta_frame, height=4, font=('Segoe UI', 9),
                                state='disabled', wrap=tk.WORD, bg='#f0f0f0')
        self.meta_text.pack(fill='x')

        # Изначально скрываем блок метаданных
        self.meta_frame.pack_forget()

        # Папка загрузки
        folder_frame = ttk.LabelFrame(parent, text="Папка для загрузки", padding="10")
        folder_frame.pack(fill='x', pady=(0, 10))

        folder_inner = ttk.Frame(folder_frame)
        folder_inner.pack(fill='x')

        self.folder_var = tk.StringVar(value=self.download_folder)
        folder_entry = ttk.Entry(folder_inner, textvariable=self.folder_var, state='readonly')
        folder_entry.pack(side='left', fill='x', expand=True)

        folder_btn = ttk.Button(folder_inner, text="Выбрать", command=self.select_folder)
        folder_btn.pack(side='right', padx=(5, 0))

        # Настройки качества
        quality_frame = ttk.LabelFrame(parent, text="Качество и формат", padding="10")
        quality_frame.pack(fill='x', pady=(0, 10))

        # Режим скачивания
        mode_frame = ttk.Frame(quality_frame)
        mode_frame.pack(fill='x', pady=(0, 10))

        self.audio_only_var = tk.BooleanVar()
        audio_check = ttk.Checkbutton(mode_frame, text="Только аудио (MP3)",
                                     variable=self.audio_only_var, command=self.toggle_audio_mode)
        audio_check.pack(side='left')

        # Качество видео
        video_frame = ttk.Frame(quality_frame)
        video_frame.pack(fill='x', pady=(0, 5))

        ttk.Label(video_frame, text="Качество видео:").pack(side='left')

        self.quality_var = tk.StringVar(value='720p')
        self.quality_combo = ttk.Combobox(video_frame, textvariable=self.quality_var,
                                   values=['360p', '480p', '720p', '1080p', 'best'],
                                   state='readonly', width=10)
        self.quality_combo.pack(side='left', padx=(10, 0))

        # Качество аудио
        audio_frame = ttk.Frame(quality_frame)
        audio_frame.pack(fill='x')

        ttk.Label(audio_frame, text="Качество аудио (kbps):").pack(side='left')

        self.audio_bitrate_var = tk.StringVar(value='192')
        self.audio_bitrate_combo = ttk.Combobox(audio_frame, textvariable=self.audio_bitrate_var,
                                 values=['96', '128', '192', '256', '320'],
                                 state='readonly', width=10)
        self.audio_bitrate_combo.pack(side='left', padx=(10, 0))

    def on_url_changed(self, *args):
        """Обработчик изменения URL"""
        url = self.url_var.get().strip()

        # Скрываем метаданные если URL пустой или неверный
        if not url or not url.startswith(('http://', 'https://')):
            self.hide_metadata()
            return

        # Небольшая задержка перед проверкой (чтобы не спамить запросами)
        if hasattr(self, '_url_check_timer'):
            self.root.after_cancel(self._url_check_timer)

        self._url_check_timer = self.root.after(1000, lambda: self.check_url_metadata(url))

    def check_url_metadata(self, url):
        """Получение метаданных видео в фоновом потоке"""
        def metadata_thread():
            try:
                self.show_metadata_loading()

                # Быстрая проверка метаданных
                user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
                ydl_opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'socket_timeout': 10,
                    'http_headers': {
                        'User-Agent': user_agent,
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                        'Accept-Language': 'en-us,en;q=0.5',
                        'Referer': 'https://www.youtube.com/',
                    },
                    'format': 'best',  # Простой селектор для получения информации
                }

                # Добавляем cookies если есть
                cookies_file_path = self.get_cookies_file_path()
                if cookies_file_path:
                    ydl_opts['cookiefile'] = cookies_file_path

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)

                    title = info.get('title', 'Неизвестно')
                    duration = info.get('duration', 0)
                    uploader = info.get('uploader', 'Неизвестно')
                    view_count = info.get('view_count', 0)

                    # Форматируем длительность
                    if duration:
                        hours = duration // 3600
                        minutes = (duration % 3600) // 60
                        seconds = duration % 60
                        if hours:
                            duration_str = f"{hours}:{minutes:02d}:{seconds:02d}"
                        else:
                            duration_str = f"{minutes}:{seconds:02d}"
                    else:
                        duration_str = "Неизвестно"

                    metadata = f"📺 {title}\n👤 {uploader}\n⏱️ {duration_str}\n👁️ {view_count:,} просмотров"

                    # Парсим доступные форматы из уже полученной информации (не делаем второй запрос!)
                    self.root.after(0, lambda: self.show_metadata_loading_formats())
                    audio_formats, video_formats, video_only_formats = self.parse_formats_from_info(info)

                    # Обновляем выпадающие списки
                    if audio_formats or video_formats or video_only_formats:
                        self.root.after(0, lambda: self.update_quality_combos(audio_formats, video_formats, video_only_formats))

                    # Показываем информацию о форматах
                    if audio_formats or video_formats or video_only_formats:
                        self.root.after(0, lambda: self.show_format_info(audio_formats, video_formats, video_only_formats))

                    # Получаем thumbnail если есть
                    thumbnail_url = info.get('thumbnail')
                    if thumbnail_url:
                        self.root.after(0, lambda: self.show_metadata_with_thumbnail(metadata, thumbnail_url))
                    else:
                        self.root.after(0, lambda: self.show_metadata(metadata))

            except Exception as e:
                error_msg = "❌ Не удалось получить информацию о видео"
                if "Private video" in str(e):
                    error_msg += " (приватное видео)"
                elif "Video unavailable" in str(e):
                    error_msg += " (видео недоступно)"

                self.root.after(0, lambda: self.show_metadata(error_msg))

        threading.Thread(target=metadata_thread, daemon=True).start()

    def show_metadata_loading(self):
        """Показать индикатор загрузки метаданных"""
        self.meta_frame.pack(fill='x', pady=(10, 0))
        self.meta_text.config(state='normal')
        self.meta_text.delete(1.0, tk.END)
        self.meta_text.insert(1.0, "🔄 Получаю информацию о видео...")
        self.meta_text.config(state='disabled')

    def show_metadata_loading_formats(self):
        """Показать индикатор загрузки форматов"""
        self.meta_text.config(state='normal')
        current_text = self.meta_text.get(1.0, tk.END).strip()
        if not current_text.startswith("❌"):
            self.meta_text.insert(tk.END, "\n🔄 Получаю доступные форматы...")
        self.meta_text.config(state='disabled')

    def show_metadata(self, metadata):
        """Показать метаданные видео"""
        self.meta_frame.pack(fill='x', pady=(10, 0))
        self.meta_text.config(state='normal')
        self.meta_text.delete(1.0, tk.END)
        self.meta_text.insert(1.0, metadata)
        self.meta_text.config(state='disabled')

    def hide_metadata(self):
        """Скрыть блок метаданных"""
        self.meta_frame.pack_forget()

    def show_metadata_with_thumbnail(self, metadata, thumbnail_url):
        """Показать метаданные с миниатюрой"""
        try:
            import requests
            from PIL import Image, ImageTk
            import io

            # Загружаем изображение
            response = requests.get(thumbnail_url, timeout=5)
            img = Image.open(io.BytesIO(response.content))

            # Изменяем размер (макс 150x100)
            img.thumbnail((150, 100), Image.Resampling.LANCZOS)

            # Конвертируем для tkinter
            photo = ImageTk.PhotoImage(img)

            # Показываем метаданные с изображением
            self.show_metadata_with_image(metadata, photo)

        except Exception:
            # Если не удалось загрузить изображение, показываем без него
            self.show_metadata(metadata)

    def show_metadata_with_image(self, metadata, photo):
        """Показать метаданные с изображением"""
        self.meta_frame.pack(fill='x', pady=(10, 0))

        # Очищаем старое содержимое
        for widget in self.meta_frame.winfo_children():
            if widget != self.meta_text:
                widget.destroy()

        # Создаем контейнер для изображения и текста
        content_frame = ttk.Frame(self.meta_frame)
        content_frame.pack(fill='x')

        # Добавляем изображение слева
        img_label = ttk.Label(content_frame, image=photo)
        img_label.image = photo  # Сохраняем ссылку
        img_label.pack(side='left', padx=(0, 10))

        # Текст справа
        self.meta_text.config(state='normal', height=4)
        self.meta_text.delete(1.0, tk.END)
        self.meta_text.insert(1.0, metadata)
        self.meta_text.config(state='disabled')
        self.meta_text.pack(side='left', fill='both', expand=True)

    def paste_url(self):
        """Вставка URL из буфера обмена"""
        try:
            clipboard_content = self.root.clipboard_get().strip()
            if clipboard_content:
                self.url_var.set(clipboard_content)
                # Автоматически проверяем URL - метаданные загрузятся через on_url_changed
                if clipboard_content.startswith(('http://', 'https://')):
                    self.log(f"📋 URL вставлен: {clipboard_content[:50]}...")
                else:
                    messagebox.showwarning("Предупреждение", "Вставленный текст не похож на URL")
        except tk.TclError:
            messagebox.showwarning("Предупреждение", "Буфер обмена пуст")

    def create_cookies_tab(self, parent):
        # Файл cookies
        file_frame = ttk.LabelFrame(parent, text="Загрузка из файла", padding="10")
        file_frame.pack(fill='x', pady=(0, 10))

        file_inner = ttk.Frame(file_frame)
        file_inner.pack(fill='x', pady=(0, 5))

        self.cookies_file_var = tk.StringVar()
        cookies_entry = ttk.Entry(file_inner, textvariable=self.cookies_file_var, state='readonly')
        cookies_entry.pack(side='left', fill='x', expand=True)

        cookies_btn = ttk.Button(file_inner, text="Выбрать файл", command=self.select_cookies_file)
        cookies_btn.pack(side='right', padx=(5, 0))

        # Вставка текста cookies
        text_frame = ttk.LabelFrame(parent, text="Вставка текста cookies", padding="10")
        text_frame.pack(fill='both', expand=True, pady=(0, 10))

        # Поле для ввода cookies
        self.cookies_text_widget = scrolledtext.ScrolledText(
            text_frame,
            wrap=tk.WORD,
            font=('Consolas', 9),
            height=8
        )
        self.cookies_text_widget.pack(fill='both', expand=True, pady=(0, 10))

        # Добавляем стандартные горячие клавиши для cookies поля
        self.cookies_text_widget.bind('<Control-a>', lambda e: self.cookies_text_widget.tag_add("sel", "1.0", "end"))

        # Кнопки для работы с текстом
        text_buttons_frame = ttk.Frame(text_frame)
        text_buttons_frame.pack(fill='x')

        load_text_btn = ttk.Button(text_buttons_frame, text="📋 Вставить из буфера",
                                  command=self.paste_cookies_from_clipboard)
        load_text_btn.pack(side='left', padx=(0, 5))

        clear_text_btn = ttk.Button(text_buttons_frame, text="🗑️ Очистить",
                                   command=self.clear_cookies_text)
        clear_text_btn.pack(side='left', padx=(0, 5))

        validate_btn = ttk.Button(text_buttons_frame, text="✅ Проверить формат",
                                 command=self.validate_cookies_text)
        validate_btn.pack(side='left')

        # Статус cookies
        status_frame = ttk.Frame(parent)
        status_frame.pack(fill='x', pady=(0, 10))

        self.cookies_status_var = tk.StringVar(value="❌ Cookies не настроены")
        status_label = ttk.Label(status_frame, textvariable=self.cookies_status_var)
        status_label.pack(anchor='w')

        # Инструкция
        instruction_frame = ttk.LabelFrame(parent, text="Как получить cookies", padding="10")
        instruction_frame.pack(fill='x')

        instruction_text = """💡 СПОСОБ 1 - Расширение браузера:
1. Установите "Get cookies.txt LOCALLY" в Chrome/Firefox
2. Зайдите на YouTube и авторизуйтесь
3. Нажмите на расширение → скачайте cookies.txt
4. Загрузите файл кнопкой "Выбрать файл"

💡 СПОСОБ 2 - Ручная вставка:
1. Откройте DevTools (F12) на странице YouTube
2. Application → Storage → Cookies → https://www.youtube.com
3. Скопируйте все cookies в формате Netscape
4. Вставьте в текстовое поле выше (Ctrl+V работает!)

Формат: domain ⭾ flag ⭾ path ⭾ secure ⭾ expiration ⭾ name ⭾ value"""

        instruction_label = ttk.Label(instruction_frame, text=instruction_text, justify='left')
        instruction_label.pack(anchor='w')

    def create_advanced_tab(self, parent):
        # Задержки
        delays_frame = ttk.LabelFrame(parent, text="Защита от блокировки", padding="10")
        delays_frame.pack(fill='x', pady=(0, 10))

        self.delays_var = tk.BooleanVar(value=True)
        delays_check = ttk.Checkbutton(delays_frame, text="Использовать задержки между запросами",
                                     variable=self.delays_var)
        delays_check.pack(anchor='w')

        # Ограничение скорости
        rate_frame = ttk.LabelFrame(parent, text="Ограничение скорости", padding="10")
        rate_frame.pack(fill='x', pady=(0, 10))

        rate_inner = ttk.Frame(rate_frame)
        rate_inner.pack(fill='x')

        ttk.Label(rate_inner, text="Макс. скорость (байт/сек):").pack(side='left')

        self.rate_limit_var = tk.StringVar(value='2000000')
        rate_entry = ttk.Entry(rate_inner, textvariable=self.rate_limit_var, width=15)
        rate_entry.pack(side='left', padx=(10, 0))

        # Добавляем горячие клавиши для поля скорости
        self.bind_text_shortcuts(rate_entry)

        ttk.Label(rate_inner, text="(0 = без ограничений)").pack(side='left', padx=(5, 0))

    def create_log_tab(self, parent):
        # Консоль лога
        self.log_text = scrolledtext.ScrolledText(parent, wrap=tk.WORD, font=('Consolas', 9))
        self.log_text.pack(fill='both', expand=True, padx=10, pady=10)

        # Добавляем горячие клавиши для копирования
        self.log_text.bind('<Control-a>', lambda e: self.log_text.tag_add("sel", "1.0", "end"))
        self.log_text.bind('<Control-c>', lambda e: self.root.clipboard_clear() or self.root.clipboard_append(self.log_text.selection_get()) if self.log_text.tag_ranges("sel") else None)

        # Фрейм кнопок
        log_buttons_frame = ttk.Frame(parent)
        log_buttons_frame.pack(fill='x', padx=10, pady=(0, 10))

        # Кнопка очистки
        clear_btn = ttk.Button(log_buttons_frame, text="🗑️ Очистить лог", command=self.clear_log)
        clear_btn.pack(side='left')

        # Кнопка копирования всего лога
        copy_all_btn = ttk.Button(log_buttons_frame, text="📋 Копировать все", command=self.copy_all_log)
        copy_all_btn.pack(side='left', padx=(10, 0))

    def copy_all_log(self):
        """Копировать весь лог в буфер обмена"""
        log_content = self.log_text.get(1.0, tk.END)
        self.root.clipboard_clear()
        self.root.clipboard_append(log_content)
        messagebox.showinfo("Готово", "Весь лог скопирован в буфер обмена!")

    def create_buttons(self):
        # Фрейм для кнопок
        button_frame = ttk.Frame(self.root)
        button_frame.pack(fill='x', padx=10, pady=(0, 10))

        # Кнопки
        test_btn = ttk.Button(button_frame, text="🔍 Тест соединения", command=self.test_connection)
        test_btn.pack(side='left', padx=(0, 10))

        download_btn = ttk.Button(button_frame, text="💾 Скачать", command=self.download_video)
        download_btn.pack(side='left')

        # Кнопки настроек
        save_btn = ttk.Button(button_frame, text="💾 Сохранить настройки", command=self.save_settings)
        save_btn.pack(side='right', padx=(10, 0))

        load_btn = ttk.Button(button_frame, text="📁 Загрузить настройки", command=self.load_settings)
        load_btn.pack(side='right')

    def log(self, message):
        """Добавить сообщение в лог"""
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.root.update_idletasks()

    def log_safe(self, message):
        """Thread-safe версия логирования"""
        self.root.after(0, lambda: self.log(message))

    def clear_log(self):
        """Очистить лог"""
        self.log_text.delete(1.0, tk.END)

    def select_folder(self):
        """Выбор папки для загрузки"""
        folder = filedialog.askdirectory(initialdir=self.download_folder)
        if folder:
            self.download_folder = folder
            self.folder_var.set(folder)

    def select_cookies_file(self):
        """Выбор файла cookies"""
        file_path = filedialog.askopenfilename(
            title="Выберите файл cookies.txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialdir=os.getcwd()
        )
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    cookies_content = f.read()

                self.cookies_file_path = file_path
                self.cookies_file_var.set(file_path)

                # Загружаем содержимое в текстовое поле
                self.cookies_text_widget.delete(1.0, tk.END)
                self.cookies_text_widget.insert(1.0, cookies_content)

                self.update_cookies_status()
                messagebox.showinfo("Успех", "Файл cookies загружен!")

            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось прочитать файл:\n{e}")

    def paste_cookies_from_clipboard(self):
        """Вставка cookies из буфера обмена"""
        try:
            clipboard_content = self.root.clipboard_get()
            self.cookies_text_widget.delete(1.0, tk.END)
            self.cookies_text_widget.insert(1.0, clipboard_content)
            self.update_cookies_status()
            messagebox.showinfo("Успех", "Cookies вставлены из буфера!")
        except tk.TclError:
            messagebox.showwarning("Предупреждение", "Буфер обмена пуст")

    def clear_cookies_text(self):
        """Очистка текста cookies"""
        self.cookies_text_widget.delete(1.0, tk.END)
        self.cookies_file_path = ""
        self.cookies_file_var.set("")
        self.update_cookies_status()

    def validate_cookies_text(self):
        """Проверка формата cookies"""
        content = self.cookies_text_widget.get(1.0, tk.END).strip()

        if not content:
            messagebox.showwarning("Предупреждение", "Поле cookies пустое")
            return

        lines = content.split('\n')
        valid_lines = 0

        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue

            # Проверяем формат Netscape cookies
            parts = line.split('\t')
            if len(parts) >= 6:
                valid_lines += 1

        if valid_lines > 0:
            messagebox.showinfo("Успех", f"Найдено {valid_lines} валидных cookies")
            self.update_cookies_status()
        else:
            messagebox.showwarning("Предупреждение",
                                 "Неверный формат cookies.\n\n"
                                 "Ожидается формат Netscape:\n"
                                 "domain ⭾ flag ⭾ path ⭾ secure ⭾ expiration ⭾ name ⭾ value")

    def toggle_audio_mode(self):
        """Переключение режима аудио/видео"""
        pass

    def update_cookies_status(self):
        """Обновление статуса cookies"""
        content = self.cookies_text_widget.get(1.0, tk.END).strip()

        if content:
            # Быстрая проверка на наличие важных cookies
            if 'youtube.com' in content and ('SAPISID' in content or 'HSID' in content):
                self.cookies_status_var.set("✅ Cookies настроены (содержат YouTube данные)")
            else:
                self.cookies_status_var.set("⚠️ Cookies загружены (проверьте содержимое)")
        else:
            self.cookies_status_var.set("❌ Cookies не настроены")

    def get_cookies_file_path(self):
        """Создание временного файла cookies из текста"""
        content = self.cookies_text_widget.get(1.0, tk.END).strip()

        if not content:
            return None

        # Создаем временный файл cookies
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8')
        temp_file.write(content)
        temp_file.close()

        return temp_file.name

    def detect_ffmpeg_path(self):
        """Поиск ffmpeg на системе"""
        # 1) Явно сохранённый путь
        ffmpeg_path = getattr(self, 'ffmpeg_path', '') or ''
        if ffmpeg_path and os.path.isfile(ffmpeg_path):
            return ffmpeg_path

        # 2) В PATH
        p = shutil.which('ffmpeg') or shutil.which('ffmpeg.exe')
        if p and os.path.isfile(p):
            return p

        # 3) Типичные пути (Windows + локальная папка рядом с приложением)
        candidates = [
            r'C:\Program Files\ffmpeg\bin\ffmpeg.exe',
            r'C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe',
            r'C:\ffmpeg\bin\ffmpeg.exe',
            str(Path(__file__).parent / 'ffmpeg' / 'bin' / 'ffmpeg.exe'),
            str(Path(__file__).parent / 'ffmpeg.exe'),
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c

        return None

    def get_download_options(self):
        """Создание настроек для yt-dlp на основе GUI"""

        # Современный User-Agent для обхода блокировок
        user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

        ydl_opts = {
            'outtmpl': f'{self.download_folder}/%(title)s.%(ext)s',
            'retries': 3,
            'fragment_retries': 3,
            'socket_timeout': 30,

            # Заголовки для обхода блокировок YouTube
            'http_headers': {
                'User-Agent': user_agent,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-us,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate',
                'Accept-Charset': 'ISO-8859-1,utf-8;q=0.7,*;q=0.7',
                'Connection': 'keep-alive',
                'Referer': 'https://www.youtube.com/',
            },

            # ОТКЛЮЧАЕМ АВТОВЫБОР YT-DLP
            'format_sort_force': True,  # Принудительно использовать наш порядок
            'noplaylist': False,  # Разрешить плейлисты
            'ignoreerrors': False,       # НЕ игнорировать ошибки формата
            'no_warnings': False,        # Показывать предупреждения
            'allow_unplayable_formats': False,  # Не разрешать неиграемые форматы
            'prefer_free_formats': False,       # Не предпочитать бесплатные
            'prefer_ffmpeg': True,              # Использовать ffmpeg при наличии
            'merge_output_format': 'mp4',       # Итоговый контейнер при склейке
        }

        # Ограничение скорости
        try:
            rate_limit = int(self.rate_limit_var.get()) if self.rate_limit_var.get() != '0' else None
            ydl_opts['ratelimit'] = rate_limit
        except ValueError:
            pass

        # FFmpeg
        ffmpeg_path = self.detect_ffmpeg_path()
        if ffmpeg_path:
            # yt-dlp принимает путь к исполняемому файлу или к директории
            ydl_opts['ffmpeg_location'] = os.path.dirname(ffmpeg_path)
            self.log_safe(f"🧩 FFmpeg найден: {ffmpeg_path}")
        else:
            self.log_safe("⚠️ FFmpeg не найден в PATH. Установите его или поместите ffmpeg.exe рядом с программой.")

        # Cookies
        cookies_file_path = self.get_cookies_file_path()
        if cookies_file_path:
            ydl_opts['cookiefile'] = cookies_file_path
            self.log_safe("🍪 Использую cookies из настроек")
        else:
            self.log_safe("⚠️ ВНИМАНИЕ: Cookies НЕ настроены!")
            self.log_safe("   YouTube может заблокировать запрос.")

        # Задержки
        if self.delays_var.get():
            ydl_opts['sleep_interval'] = 1
            ydl_opts['sleep_interval_requests'] = 1
            self.log_safe("⏳ Задержки включены")

        # Формат видео/аудио - ОТЛАДКА ЧТЕНИЯ НАСТРОЕК!
        if self.audio_only_var.get():
            ydl_opts.update({
                'format': 'bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': self.audio_bitrate_var.get(),
                }],
            })
            self.log_safe(f"🎵 Выбран формат: только аудио MP3 {self.audio_bitrate_var.get()} kbps")
        else:
            quality = self.quality_var.get()

            if quality == "best":
                # Используем гибкий селектор с fallback:
                # 1. Лучшее видео + лучшее аудио (раздельные потоки, требует ffmpeg)
                # 2. Лучший объединенный формат (если раздельные недоступны)
                # 3. Любое доступное видео с аудио
                format_selector = "bestvideo+bestaudio/best/bv*+ba/b"
                self.log_safe("🎬 Выбран формат: лучшее качество (bestvideo+bestaudio/best/bv*+ba/b)")
            else:
                height = quality.replace("p", "")

                # Гибкий селектор с fallback:
                # 1. Попробуем найти формат с точной высотой или меньше (раздельные потоки)
                # 2. Если не найдено, попробуем объединенный формат с высотой <= запрошенной
                # 3. Если не найдено, попробуем ближайший доступный формат (больше или меньше)
                # 4. В крайнем случае - любой доступный формат
                format_selector = (
                    f"bv*[height<={height}]+ba/"  # Раздельные потоки с высотой <= запрошенной
                    f"b[height<={height}]/"       # Объединенный формат с высотой <= запрошенной
                    f"bv*[height>={height}]+ba/"  # Раздельные потоки с высотой >= запрошенной (ближайший)
                    f"b[height>={height}]/"        # Объединенный формат с высотой >= запрошенной
                    f"bv*+ba/b"                   # Любой доступный формат
                )
                self.log_safe(f"🎬 Формат (yt-dlp): {format_selector}")

            ydl_opts['format'] = format_selector

        # УБИРАЕМ НЕПРАВИЛЬНЫЙ ПОСТПРОЦЕССОР
        # yt-dlp автоматически склеивает при использовании "+" в формате

        return ydl_opts

    def parse_formats_from_info(self, info):
        """Парсинг форматов из уже полученной информации о видео"""
        try:
            formats = info.get('formats', [])
            if not formats:
                return None, None, None

            # Группируем форматы
            audio_formats = []
            video_formats = []
            video_only_formats = []

            for fmt in formats:
                format_id = fmt.get('format_id', '')
                ext = fmt.get('ext', 'unknown')
                height = fmt.get('height', 0)
                fps = fmt.get('fps', 0)
                abr = fmt.get('abr', 0)
                acodec = fmt.get('acodec', 'none')
                vcodec = fmt.get('vcodec', 'none')
                filesize = fmt.get('filesize', 0)

                format_info = {
                    'id': format_id,
                    'ext': ext,
                    'height': height,
                    'fps': fps,
                    'abr': abr,
                    'filesize': filesize,
                    'acodec': acodec,
                    'vcodec': vcodec
                }

                if acodec != 'none' and vcodec == 'none':
                    # Только аудио
                    audio_formats.append(format_info)
                elif vcodec != 'none' and acodec != 'none':
                    # Видео + аудио
                    video_formats.append(format_info)
                elif vcodec != 'none' and acodec == 'none':
                    # Только видео
                    video_only_formats.append(format_info)

            # Сортируем по качеству
            audio_formats.sort(key=lambda x: x['abr'], reverse=True)
            video_formats.sort(key=lambda x: x['height'], reverse=True)
            video_only_formats.sort(key=lambda x: x['height'], reverse=True)

            return audio_formats, video_formats, video_only_formats

        except Exception as e:
            self.log_safe(f"❌ Ошибка при парсинге форматов: {e}")
            return None, None, None

    def get_available_formats(self, url):
        """Получение доступных форматов для видео (если нужно сделать отдельный запрос)"""
        try:
            user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'socket_timeout': 15,
                'http_headers': {
                    'User-Agent': user_agent,
                    'Referer': 'https://www.youtube.com/',
                },
            }

            # Добавляем cookies если есть
            cookies_file_path = self.get_cookies_file_path()
            if cookies_file_path:
                ydl_opts['cookiefile'] = cookies_file_path

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                return self.parse_formats_from_info(info)

        except Exception as e:
            self.log_safe(f"❌ Ошибка при получении форматов: {e}")
            return None, None, None

    def update_quality_combos(self, audio_formats, video_formats, video_only_formats=None):
        """Обновление выпадающих списков качества на основе доступных форматов"""
        if video_only_formats is None:
            video_only_formats = []

        # Логируем получение форматов
        self.log_safe(f"🔄 Обновляю селекторы качества:")
        self.log_safe(f"   Аудио форматов: {len(audio_formats) if audio_formats else 0}")
        self.log_safe(f"   Видео+аудио форматов: {len(video_formats) if video_formats else 0}")
        self.log_safe(f"   Только видео форматов: {len(video_only_formats) if video_only_formats else 0}")

        try:
            # Обновляем список качеств аудио
            audio_qualities = []

            if audio_formats:
                for fmt in audio_formats[:10]:  # Берем первые 10
                    if fmt.get('abr') and fmt['abr'] > 0:
                        audio_qualities.append(str(int(fmt['abr'])))

                # Убираем дубликаты и сортируем
                audio_qualities = sorted(list(set(audio_qualities)), key=int, reverse=True)
                self.log_safe(f"   Найдены аудио качества: {audio_qualities}")

            # Всегда добавляем базовые значения + найденные
            default_audio = ['192', '256', '320', '128', '96']
            all_audio = list(set(audio_qualities + default_audio))
            all_audio = sorted(all_audio, key=int, reverse=True)

            self.audio_bitrate_combo['values'] = all_audio
            if self.audio_bitrate_var.get() not in all_audio:
                self.audio_bitrate_var.set(all_audio[0])

            self.log_safe(f"   Итоговые аудио качества в селекторе: {all_audio[:5]}...")

            # Обновляем список качеств видео
            # Учитываем как объединенные форматы (video+audio), так и раздельные (video-only)
            video_qualities = []

            # Добавляем высоты из объединенных форматов
            if video_formats:
                for fmt in video_formats[:15]:  # Берем первые 15
                    if fmt['height'] and fmt['height'] > 0:
                        video_qualities.append(fmt['height'])

            # Добавляем высоты из video-only форматов (их можно комбинировать с аудио)
            if video_only_formats:
                for fmt in video_only_formats[:15]:  # Берем первые 15
                    if fmt['height'] and fmt['height'] > 0:
                        video_qualities.append(fmt['height'])

            # Убираем дубликаты и сортируем
            video_qualities = sorted(list(set(video_qualities)), reverse=True)

            # Преобразуем в строки с "p"
            video_qualities = [f"{h}p" for h in video_qualities]

            self.log_safe(f"   Найдены видео качества: {video_qualities[:10]}")

            if video_qualities:
                # Добавляем "best" в начало
                video_qualities = ['best'] + video_qualities
                self.quality_combo['values'] = video_qualities
                self.log_safe(f"   Итоговые видео качества в селекторе: {video_qualities[:6]}...")

                # Если текущее значение не в списке, выбираем ближайшее доступное
                current_quality = self.quality_var.get()
                if current_quality not in video_qualities:
                    # Пытаемся найти ближайшее качество
                    if current_quality != 'best' and current_quality.endswith('p'):
                        try:
                            current_height = int(current_quality.replace('p', ''))
                            # Находим ближайшее доступное качество
                            closest = min(video_qualities[1:], key=lambda x: abs(int(x.replace('p', '')) - current_height))
                            self.quality_var.set(closest)
                            self.log_safe(f"   Текущее '{current_quality}' недоступно, выбрано ближайшее: '{closest}'")
                        except:
                            self.quality_var.set(video_qualities[0])
                            self.log_safe(f"   Выбрано по умолчанию: '{video_qualities[0]}'")
                    else:
                        self.quality_var.set(video_qualities[0])
                        self.log_safe(f"   Выбрано по умолчанию: '{video_qualities[0]}'")

        except Exception as e:
            self.log_safe(f"❌ Ошибка при обновлении списков качества: {e}")

    def show_format_info(self, audio_formats, video_formats, video_only_formats):
        """Показать информацию о доступных форматах в метаданных"""
        if not any([audio_formats, video_formats, video_only_formats]):
            return

        format_info = "📋 Доступные форматы:\n"

        if audio_formats:
            format_info += f"🎵 Аудио: {len(audio_formats)} форматов\n"
            for fmt in audio_formats[:3]:  # Показываем первые 3
                size_str = f" ({fmt['filesize']//1024//1024}MB)" if fmt['filesize'] else ""
                format_info += f"   • {fmt['ext']} {fmt['abr']}kbps{size_str}\n"

        if video_formats:
            format_info += f"🎬 Видео+Аудио: {len(video_formats)} форматов\n"
            for fmt in video_formats[:3]:  # Показываем первые 3
                size_str = f" ({fmt['filesize']//1024//1024}MB)" if fmt['filesize'] else ""
                format_info += f"   • {fmt['ext']} {fmt['height']}p{size_str}\n"

        if video_only_formats:
            format_info += f"📹 Только видео: {len(video_only_formats)} форматов\n"

        # Добавляем к существующим метаданным
        current_meta = self.meta_text.get(1.0, tk.END).strip()
        if current_meta and not current_meta.startswith("❌"):
            self.meta_text.config(state='normal')
            self.meta_text.insert(tk.END, f"\n\n{format_info}")
            self.meta_text.config(state='disabled')

    def test_connection(self):
        """Тестирование соединения"""
        url = self.url_var.get().strip()
        if not url:
            messagebox.showerror("Ошибка", "Введите URL видео")
            return

        if not url.startswith(('http://', 'https://')):
            messagebox.showerror("Ошибка", "Неверный URL")
            return

        self.clear_log()
        self.log("🔍 Тестирую соединение...")
        self.log("📝 Используется обновленная версия кода")
        self.log(f"📦 yt-dlp версия: {getattr(yt_dlp, '__version__', 'unknown')}")

        def test_thread():
            cookies_temp_file = None
            try:
                # Получаем базовые опции БЕЗ селектора формата для получения информации
                user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

                info_opts = {
                    'socket_timeout': 30,
                    'http_headers': {
                        'User-Agent': user_agent,
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                        'Accept-Language': 'en-us,en;q=0.5',
                        'Accept-Encoding': 'gzip, deflate',
                        'Accept-Charset': 'ISO-8859-1,utf-8;q=0.7,*;q=0.7',
                        'Connection': 'keep-alive',
                        'Referer': 'https://www.youtube.com/',
                    },
                    # ВАЖНО: не проверяем форматы при получении информации
                    'format': 'best',  # Используем простой селектор, чтобы yt-dlp не ругался
                    'quiet': True,
                    'no_warnings': True,
                }

                # Добавляем cookies если есть
                cookies_file_path = self.get_cookies_file_path()
                if cookies_file_path:
                    info_opts['cookiefile'] = cookies_file_path
                    cookies_temp_file = cookies_file_path

                # Добавляем задержки если включены
                if self.delays_var.get():
                    info_opts['sleep_interval'] = 1
                    info_opts['sleep_interval_requests'] = 1

                # Логируем опции для отладки
                self.log(f"🔧 Опции yt-dlp: {list(info_opts.keys())}")
                self.log("📝 Используем 'format': 'best' для получения списка форматов")

                with yt_dlp.YoutubeDL(info_opts) as ydl:
                    info = ydl.extract_info(url, download=False)

                    # Парсим форматы из полученной информации
                    audio_formats, video_formats, video_only_formats = self.parse_formats_from_info(info)

                    # Получаем уникальные высоты
                    heights = set()
                    if video_formats:
                        for fmt in video_formats:
                            if fmt['height']:
                                heights.add(fmt['height'])
                    if video_only_formats:
                        for fmt in video_only_formats:
                            if fmt['height']:
                                heights.add(fmt['height'])

                    heights = sorted(heights, reverse=True)

                    self.log("📋 Доступные качества видео:")
                    self.log(f"   Объединенные форматы (video+audio): {len(video_formats) if video_formats else 0}")
                    self.log(f"   Только видео (video-only): {len(video_only_formats) if video_only_formats else 0}")
                    self.log(f"   Только аудио (audio-only): {len(audio_formats) if audio_formats else 0}")
                    self.log(f"\n📊 Доступные высоты: {', '.join([f'{h}p' for h in heights[:10]])}")

                    # Показываем примеры форматов
                    self.log("\n📋 Примеры доступных форматов:")
                    all_video_formats = (video_formats or []) + (video_only_formats or [])
                    for fmt in all_video_formats[:10]:
                        height = fmt.get('height', 'N/A')
                        ext = fmt.get('ext', 'N/A')
                        vcodec = fmt.get('vcodec', 'N/A')[:15]
                        acodec = fmt.get('acodec', 'none')[:10]
                        fmt_id = fmt.get('id', 'N/A')
                        fmt_type = "video+audio" if acodec != 'none' else "video-only"
                        self.log(f"   {height}p {ext} ({fmt_type}) - ID: {fmt_id} | v:{vcodec} a:{acodec}")

                    title = info.get('title', 'Неизвестно')
                    duration = info.get('duration', 0)
                    uploader = info.get('uploader', 'Неизвестно')
                    view_count = info.get('view_count', 0)

                    self.log("✅ Соединение успешно!")
                    self.log(f"📺 Название: {title}")
                    self.log(f"👤 Автор: {uploader}")
                    self.log(f"⏱️ Длительность: {duration} сек")
                    self.log(f"👁️ Просмотры: {view_count:,}")

                    messagebox.showinfo("Успех", "Соединение успешно! Проверьте лог для деталей.")

            except Exception as e:
                import traceback
                error_msg = str(e)
                full_traceback = traceback.format_exc()
                self.log(f"❌ Ошибка: {error_msg}")
                self.log(f"\n📋 Полный traceback:\n{full_traceback}")

                if "403" in error_msg or "Forbidden" in error_msg:
                    self.log("\n🔒 Ошибка 403 Forbidden - YouTube заблокировал запрос")
                    self.log("\n💡 Возможные решения:")
                    self.log("   1. Обновите yt-dlp до последней версии:")
                    self.log("      pip install --upgrade yt-dlp")
                    self.log("   2. Настройте cookies во вкладке 'Cookies'")
                    self.log("      - Убедитесь, что cookies актуальны (не старше 1-2 дней)")
                    self.log("      - Получите новые cookies из браузера")
                    self.log("   3. Попробуйте позже (возможна временная блокировка IP)")
                    self.log("   4. Используйте VPN или прокси")
                elif "Sign in to confirm" in error_msg or "bot" in error_msg:
                    self.log("\n🤖 YouTube требует авторизацию")
                    self.log("💡 Решения:")
                    self.log("   1. Настройте cookies во вкладке Cookies")
                    self.log("   2. Обновите cookies (они могли устареть)")
                elif "Unable to download webpage" in error_msg:
                    self.log("\n🌐 Проблемы с соединением")
                    self.log("💡 Проверьте интернет-соединение")

                messagebox.showerror("Ошибка", f"Не удалось подключиться:\n{error_msg}")

            finally:
                # Удаляем временный файл cookies
                if cookies_temp_file and os.path.exists(cookies_temp_file):
                    try:
                        os.unlink(cookies_temp_file)
                    except:
                        pass

        threading.Thread(target=test_thread, daemon=True).start()

    def download_video(self):
        """Скачивание видео"""
        url = self.url_var.get().strip()
        if not url:
            messagebox.showerror("Ошибка", "Введите URL видео")
            return

        if not url.startswith(('http://', 'https://')):
            messagebox.showerror("Ошибка", "Неверный URL")
            return

        # Создаем папку
        os.makedirs(self.download_folder, exist_ok=True)

        # Переключаемся на вкладку лога и показываем статус
        self.switch_to_log_tab()
        self.clear_log()
        self.log("💾 Начинаю скачивание...")
        self.log(f"📦 yt-dlp версия: {getattr(yt_dlp, '__version__', 'unknown')}")

        if self.audio_only_var.get():
            self.log(f"🎵 Режим: только аудио MP3 ({self.audio_bitrate_var.get()} kbps)")
        else:
            self.log(f"🎬 Режим: видео {self.quality_var.get()}")

        self.log(f"📁 Папка: {self.download_folder}")

        # Показываем уведомление
        messagebox.showinfo("Скачивание начато",
                           "Скачивание началось!\nПрогресс отображается во вкладке 'Лог'")

        def download_thread():
            cookies_temp_file = None
            original_process_info = None
            try:
                # Сначала получаем список доступных форматов
                self.log("🔍 Получаю список доступных форматов...")

                # Создаем базовые опции для получения информации
                user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

                info_opts = {
                    'quiet': True,
                    'no_warnings': True,
                    'socket_timeout': 30,
                    'http_headers': {
                        'User-Agent': user_agent,
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                        'Accept-Language': 'en-us,en;q=0.5',
                        'Accept-Encoding': 'gzip, deflate',
                        'Accept-Charset': 'ISO-8859-1,utf-8;q=0.7,*;q=0.7',
                        'Connection': 'keep-alive',
                        'Referer': 'https://www.youtube.com/',
                    },
                    'format': 'best',  # Используем простой селектор для получения списка форматов
                }

                # Добавляем cookies если есть
                cookies_file_path = self.get_cookies_file_path()
                if cookies_file_path:
                    info_opts['cookiefile'] = cookies_file_path
                    cookies_temp_file = cookies_file_path

                # Добавляем задержки если включены
                if self.delays_var.get():
                    info_opts['sleep_interval'] = 1
                    info_opts['sleep_interval_requests'] = 1

                # Получаем информацию о видео и доступных форматах
                with yt_dlp.YoutubeDL(info_opts) as ydl:
                    info = ydl.extract_info(url, download=False)

                # Парсим форматы из полученной информации
                audio_formats, video_formats, video_only_formats = self.parse_formats_from_info(info)

                if not audio_formats and not video_formats and not video_only_formats:
                    raise Exception("Не удалось получить список доступных форматов")

                # Собираем все доступные высоты
                available_heights = set()
                if video_formats:
                    for fmt in video_formats:
                        if fmt['height']:
                            available_heights.add(fmt['height'])
                if video_only_formats:
                    for fmt in video_only_formats:
                        if fmt['height']:
                            available_heights.add(fmt['height'])

                available_heights = sorted(available_heights, reverse=True)
                self.log(f"📊 Доступные высоты: {', '.join([f'{h}p' for h in available_heights[:10]])}")

                # Теперь получаем опции для скачивания с правильным форматом
                ydl_opts = self.get_download_options()

                # Если выбрано конкретное качество, проверяем доступность
                if not self.audio_only_var.get():
                    quality = self.quality_var.get()
                    if quality != "best" and quality.endswith('p'):
                        requested_height = int(quality.replace('p', ''))

                        # Проверяем, есть ли формат с запрошенной высотой
                        if requested_height not in available_heights:
                            # Находим ближайшее доступное качество
                            closest_height = min(available_heights, key=lambda x: abs(x - requested_height))
                            self.log(f"⚠️ Формат {quality} недоступен. Использую ближайший доступный: {closest_height}p")

                            # Обновляем селектор формата на ближайшее доступное качество
                            format_selector = (
                                f"bv*[height<={closest_height}]+ba/"
                                f"b[height<={closest_height}]/"
                                f"bv*[height>={closest_height}]+ba/"
                                f"b[height>={closest_height}]/"
                                f"bv*+ba/b"
                            )
                            ydl_opts['format'] = format_selector
                            self.log(f"🎬 Обновленный формат: {format_selector}")

                # Улучшенный прогресс хук
                def progress_hook(d):
                    if d['status'] == 'downloading':
                        # ПОКАЗЫВАЕМ КАКОЙ ФОРМАТ СКАЧИВАЕТСЯ (только один раз)
                        if not hasattr(progress_hook, 'format_logged'):
                            info_dict = d.get('info_dict', {})
                            height = info_dict.get('height', 'N/A')
                            width = info_dict.get('width', 'N/A')
                            ext = info_dict.get('ext', 'N/A')
                            format_id = info_dict.get('format_id', 'N/A')
                            vcodec = info_dict.get('vcodec', 'N/A')
                            self.log(f"🎯 Скачивается: {height}p ({width}x{height}) {ext} (ID: {format_id}) Кодек: {vcodec}")
                            progress_hook.format_logged = True
                            progress_hook.last_percent = -1  # Для отслеживания изменения процента

                        # УЛУЧШЕННЫЙ ПРОГРЕСС - АКЦЕНТ НА ПРОЦЕНТЕ И ОБЪЕМЕ
                        if 'total_bytes' in d:
                            downloaded = d['downloaded_bytes']
                            total = d['total_bytes']
                            percent = (downloaded / total) * 100

                            # Логируем только при изменении процента на 1% или больше (не спамим)
                            if not hasattr(progress_hook, 'last_percent') or abs(percent - progress_hook.last_percent) >= 1.0:
                                progress_hook.last_percent = percent

                                # Размеры в удобном формате
                                total_mb = total / 1024 / 1024
                                downloaded_mb = downloaded / 1024 / 1024

                                # ETA (оставшееся время)
                                speed = d.get('speed', 0)
                                if speed and speed > 0:
                                    remaining_bytes = total - downloaded
                                    eta_seconds = remaining_bytes / speed
                                    if eta_seconds < 60:
                                        eta_str = f" | осталось ~{int(eta_seconds)}с"
                                    else:
                                        eta_str = f" | осталось ~{int(eta_seconds//60)}м {int(eta_seconds%60)}с"
                                else:
                                    eta_str = ""

                                # ГЛАВНАЯ ИНФОРМАЦИЯ: ПРОЦЕНТ И ОБЪЕМ
                                self.log(f"📥 {percent:.1f}% | {downloaded_mb:.1f} МБ из {total_mb:.1f} МБ{eta_str}")

                        elif 'downloaded_bytes' in d:
                            # Если общий размер неизвестен (редко)
                            downloaded_mb = d['downloaded_bytes'] / 1024 / 1024
                            self.log(f"📥 Загружено: {downloaded_mb:.1f} МБ (размер неизвестен)")

                    elif d['status'] == 'finished':
                        filename = os.path.basename(d['filename'])
                        # Показываем итоговый размер
                        if 'total_bytes' in d:
                            total_mb = d['total_bytes'] / 1024 / 1024
                            self.log(f"✅ Загрузка завершена: {filename} ({total_mb:.1f} МБ)")
                        else:
                            self.log(f"✅ Загрузка завершена: {filename}")

                ydl_opts['progress_hooks'] = [progress_hook]

                # Добавляем информационный хук
                def info_hook(info_dict):
                    if info_dict:
                        height = info_dict.get('height', 'N/A')
                        width = info_dict.get('width', 'N/A')
                        ext = info_dict.get('ext', 'N/A')
                        format_id = info_dict.get('format_id', 'N/A')
                        vcodec = info_dict.get('vcodec', 'N/A')
                        self.log(f"🎯 YT-DLP ВЫБРАЛ: {height}p ({width}x{height}) {ext} ID:{format_id} {vcodec}")

                ydl_opts['progress_hooks'] = [progress_hook]

                # Добавляем хук для отслеживания выбранного формата
                original_process_info = yt_dlp.YoutubeDL.process_info
                def patched_process_info(self_ydl, ie_result, *args, **kwargs):
                    # В новых версиях yt-dlp process_info может получать дополнительные аргументы
                    if isinstance(ie_result, dict) and ie_result.get('_type', 'video') == 'video':
                        info_hook(ie_result)
                    return original_process_info(self_ydl, ie_result, *args, **kwargs)

                yt_dlp.YoutubeDL.process_info = patched_process_info

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])

                self.log("🎉 Видео успешно скачано!")
                self.log(f"📁 Проверьте папку: {self.download_folder}")

                # Уведомление об успешном завершении
                self.root.after(0, lambda: messagebox.showinfo("Готово!", "Видео успешно скачано!"))

            except Exception as e:
                error_msg = str(e)
                self.log(f"❌ Ошибка при скачивании: {error_msg}")

                # Обработка ошибки "Requested format is not available"
                if "Requested format is not available" in error_msg or "format is not available" in error_msg:
                    self.log("\n⚠️ Запрошенный формат недоступен для этого видео")
                    self.log("\n💡 Возможные решения:")
                    self.log("   1. Выберите другое качество (например, 1080p, 720p)")
                    self.log("   2. Попробуйте режим 'Только аудио'")
                    self.log("   3. Проверьте доступные форматы через 'Тест соединения'")

                    self.root.after(0, lambda: messagebox.showerror(
                        "Формат недоступен",
                        "Запрошенный формат недоступен для этого видео.\n\n"
                        "Решения:\n"
                        "1. Выберите другое качество (1080p, 720p, 480p)\n"
                        "2. Попробуйте режим 'Только аудио'\n"
                        "3. Используйте 'Тест соединения' для просмотра доступных форматов\n\n"
                        f"Детали: {error_msg}"
                    ))
                # Детальная обработка ошибки 403
                elif "403" in error_msg or "Forbidden" in error_msg:
                    self.log("\n🔒 Ошибка 403 Forbidden - YouTube заблокировал запрос")
                    self.log("\n💡 Возможные решения:")
                    self.log("   1. Обновите yt-dlp до последней версии:")
                    self.log("      pip install --upgrade yt-dlp")
                    self.log("   2. Настройте cookies во вкладке 'Cookies'")
                    self.log("      - Убедитесь, что cookies актуальны (не старше 1-2 дней)")
                    self.log("      - Получите новые cookies из браузера")
                    self.log("   3. Попробуйте позже (возможна временная блокировка IP)")
                    self.log("   4. Используйте VPN или прокси")

                    self.root.after(0, lambda: messagebox.showerror(
                        "Ошибка 403 Forbidden",
                        "YouTube заблокировал запрос.\n\n"
                        "Решения:\n"
                        "1. Обновите yt-dlp: pip install --upgrade yt-dlp\n"
                        "2. Настройте актуальные cookies\n"
                        "3. Попробуйте позже\n"
                        "4. Используйте VPN/прокси\n\n"
                        f"Детали: {error_msg}"
                    ))
                else:
                    self.root.after(0, lambda: messagebox.showerror("Ошибка", f"Не удалось скачать:\n{error_msg}"))

            finally:
                # Восстанавливаем оригинальный метод yt-dlp после скачивания
                if original_process_info is not None:
                    yt_dlp.YoutubeDL.process_info = original_process_info

                # Удаляем временный файл cookies
                if cookies_temp_file and os.path.exists(cookies_temp_file):
                    try:
                        os.unlink(cookies_temp_file)
                    except:
                        pass

        threading.Thread(target=download_thread, daemon=True).start()

    def switch_to_log_tab(self):
        """Переключение на вкладку лога"""
        # Находим notebook и переключаем на вкладку "Лог"
        for widget in self.root.winfo_children():
            if isinstance(widget, ttk.Notebook):
                # Вкладка лога - последняя (индекс 3)
                widget.select(3)
                break

    def save_settings(self):
        """Сохранение настроек в файл"""
        cookies_content = self.cookies_text_widget.get(1.0, tk.END).strip()

        settings = {
            'video_url': self.url_var.get(),
            'video_quality': self.quality_var.get(),
            'audio_only': self.audio_only_var.get(),
            'audio_bitrate': self.audio_bitrate_var.get(),
            'download_folder': self.download_folder,
            'cookies_text': cookies_content,
            'use_delays': self.delays_var.get(),
            'rate_limit': self.rate_limit_var.get(),
            'ffmpeg_path': self.ffmpeg_path,
        }

        try:
            with open('downloader_settings.json', 'w', encoding='utf-8') as f:
                json.dump(settings, f, indent=2, ensure_ascii=False)
            messagebox.showinfo("Успех", "Настройки сохранены")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить настройки:\n{e}")

    def load_settings(self):
        """Загрузка настроек из файла"""
        try:
            if os.path.exists('downloader_settings.json'):
                with open('downloader_settings.json', 'r', encoding='utf-8') as f:
                    settings = json.load(f)

                self.url_var.set(settings.get('video_url', ''))
                self.quality_var.set(settings.get('video_quality', '720p'))
                self.audio_only_var.set(settings.get('audio_only', False))
                self.audio_bitrate_var.set(settings.get('audio_bitrate', '192'))
                self.download_folder = settings.get('download_folder', self.download_folder)
                self.folder_var.set(self.download_folder)
                self.delays_var.set(settings.get('use_delays', True))
                self.rate_limit_var.set(settings.get('rate_limit', '2000000'))
                self.ffmpeg_path = settings.get('ffmpeg_path', '')

                # Загружаем cookies text
                cookies_text = settings.get('cookies_text', '')
                if cookies_text:
                    self.cookies_text_widget.delete(1.0, tk.END)
                    self.cookies_text_widget.insert(1.0, cookies_text)

                self.update_cookies_status()
        except Exception as e:
            pass  # Игнорируем ошибки загрузки настроек


def main():
    root = tk.Tk()
    app = YouTubeDownloaderGUI(root)

    # Обработка закрытия окна
    def on_closing():
        app.save_settings()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()