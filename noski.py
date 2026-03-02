import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import subprocess
import os
import json
import sys
import winreg
import threading
import time
import socket
import urllib.parse
import base64
from pathlib import Path
from datetime import datetime


import sys
import os
from pathlib import Path

def resource_path(relative_path):
    """Получить путь к ресурсу, работает и для exe, и для скрипта"""
    try:
        # Если запущено как exe
        base_path = sys._MEIPASS
    except AttributeError:
        # Если запущено как скрипт
        base_path = Path(__file__).parent
    return Path(base_path) / relative_path

class ProxyProfile:
    """Класс для хранения профиля прокси"""
    def __init__(self, name="", proxy_type="shadowsocks", server="", port="", 
                 password="", method="", local_port="1080", remark="",
                 socks5_user="", socks5_pass=""):
        self.name = name
        self.proxy_type = proxy_type
        self.server = server
        self.port = port
        self.password = password
        self.method = method
        self.local_port = local_port
        self.remark = remark
        self.socks5_user = socks5_user
        self.socks5_pass = socks5_pass
        self.ping = None
        self.id = str(time.time())
        
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'proxy_type': self.proxy_type,
            'server': self.server,
            'port': self.port,
            'password': self.password,
            'method': self.method,
            'local_port': self.local_port,
            'remark': self.remark,
            'socks5_user': self.socks5_user,
            'socks5_pass': self.socks5_pass,
            'ping': self.ping
        }
    
    @classmethod
    def from_dict(cls, data):
        profile = cls()
        profile.id = data.get('id', str(time.time()))
        profile.name = data.get('name', '')
        profile.proxy_type = data.get('proxy_type', 'shadowsocks')
        profile.server = data.get('server', '')
        profile.port = data.get('port', '')
        profile.password = data.get('password', '')
        profile.method = data.get('method', '')
        profile.local_port = data.get('local_port', '1080')
        profile.remark = data.get('remark', '')
        profile.socks5_user = data.get('socks5_user', '')
        profile.socks5_pass = data.get('socks5_pass', '')
        profile.ping = data.get('ping', None)
        return profile

class PingTester:
    """Класс для тестирования ping"""
    @staticmethod
    def test_ping(host, port, timeout=3):
        try:
            start = time.time()
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((host, int(port)))
            sock.close()
            if result == 0:
                return int((time.time() - start) * 1000)
            return None
        except:
            return None

class SSLinkParser:
    """Парсер ссылок Shadowsocks"""
    @staticmethod
    def parse_ss_link(link):
        try:
            if not link.startswith('ss://'):
                return None
            content = link[5:]
            if '#' in content:
                content, remark = content.split('#', 1)
                remark = urllib.parse.unquote(remark)
            else:
                remark = ''
            if '@' in content:
                auth, hostport = content.split('@', 1)
                if ':' in auth:
                    method, password = auth.split(':', 1)
                else:
                    method = 'aes-256-gcm'
                    password = auth
                if ':' in hostport:
                    server, port = hostport.split(':', 1)
                else:
                    server = hostport
                    port = '443'
                return {
                    'method': method,
                    'password': password,
                    'server': server,
                    'port': port,
                    'remark': remark
                }
        except:
            return None
        return None
    
    @staticmethod
    def parse_socks_link(link):
        try:
            if not link.startswith('socks5://'):
                return None
            content = link[9:]
            if '#' in content:
                content, remark = content.split('#', 1)
                remark = urllib.parse.unquote(remark)
            else:
                remark = ''
            if ':' in content:
                server, port = content.split(':', 1)
                return {
                    'server': server,
                    'port': port,
                    'remark': remark
                }
        except:
            pass
        return None

class SimpleProxyManager:
    def __init__(self, root):
        
        self.root = root
        self.root.title("Proxy Manager")
        self.root.geometry("800x600")
        
        # Пути к файлам
        if getattr(sys, 'frozen', False):
            self.base_path = Path(sys.executable).parent
        else:
            self.base_path = Path(__file__).parent
            
        #self.ss_local_path = self.base_path / "sslocal.exe"
        self.ss_local_path = resource_path("sslocal.exe")
        self.config_file = self.base_path / "profiles.json"
        
        # Данные
        self.profiles = []
        self.current_profile = None
        self.proxy_process = None
        self.is_running = False
        self.ping_testing = False
        self.config_path = None
        
        # Лог в памяти до создания GUI
        self.startup_log = []
        
        # Создаем интерфейс
        self.create_widgets()
        
        # Загружаем профили
        self.load_profiles()
        
        # Обновляем список
        self.refresh_profile_list()
    
    def log(self, message, level="INFO"):
        """Добавление сообщения в лог"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] [{level}] {message}\n"
        
        # Пишем в файл
        try:
            log_file = self.base_path / "proxy_manager.log"
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(log_entry)
        except:
            pass
        
        # Если GUI готов - пишем туда
        if hasattr(self, 'log_text') and self.log_text:
            try:
                self.log_text.config(state=tk.NORMAL)
                self.log_text.insert(tk.END, log_entry)
                self.log_text.see(tk.END)
                self.log_text.config(state=tk.DISABLED)
            except:
                self.startup_log.append(log_entry)
        else:
            self.startup_log.append(log_entry)

    def resource_path(self, relative_path):
            """Получить путь к ресурсу, работает и для exe, и для скрипта"""
            try:
                # Если запущено как exe
                base_path = sys._MEIPASS
            except AttributeError:
                # Если запущено как скрипт
                base_path = self.base_path
            return Path(base_path) / relative_path
    
    def create_widgets(self):
        # Главный контейнер
        main_paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        left_frame = ttk.Frame(main_paned, width=330)  # Фиксированная ширина
        left_frame.pack_propagate(False)  # Запрещаем изменение размера
        main_paned.add(left_frame, weight=1)
                # Функция для получения пути к ресурсу (добавьте в начало класса или перед использованием)

        
        # Иконка для заголовка окна
        try:
            icon_path = self.resource_path("123.ico")
            if icon_path.exists():
                from PIL import Image, ImageTk
                img = Image.open(icon_path)
                if img.size != (32, 32):
                    img = img.resize((32, 32), Image.Resampling.LANCZOS)
                self.icon = ImageTk.PhotoImage(img)
                self.root.iconphoto(True, self.icon)
            else:
                self.log("⚠️ Файл 123.ico не найден")
        except Exception as e:
            self.log(f"❌ Ошибка загрузки иконки заголовка: {e}")
        
        #ttk.Label(left_frame, text="Профили", font=('Arial', 10, 'bold')).pack(anchor=tk.W, pady=(0, 5))
        # Фрейм для заголовка с иконкой
        title_frame = ttk.Frame(left_frame)
        title_frame.pack(fill=tk.X, pady=(0, 5))

        # Логотип рядом с "Профили"
        try:
            img_path = self.resource_path("socks_grey2.ico")
            if img_path.exists():
                from PIL import Image, ImageTk
                pil_img = Image.open(img_path)
                pil_img = pil_img.resize((32, 32), Image.Resampling.LANCZOS)
                self.logo_img = ImageTk.PhotoImage(pil_img)
                
                logo_label = ttk.Label(title_frame, image=self.logo_img)
                logo_label.pack(side=tk.LEFT, padx=(0, 10))
            else:
                self.log("⚠️ Файл socks_grey2.ico не найден")
        except Exception as e:
            self.log(f"❌ Ошибка загрузки логотипа: {e}")

        # Текст "Профили" справа от картинки
        ttk.Label(title_frame, text="Профили", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        # Кнопки
        btn_frame = ttk.Frame(left_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 5))
        
        ttk.Button(btn_frame, text="➕ Добавить", command=self.add_profile_dialog, width=13).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="❌ Удалить", command=self.delete_profile, width=12).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="📋 Импорт", command=self.import_url_dialog, width=12).pack(side=tk.LEFT, padx=2)
        
        # Список профилей
        list_frame = ttk.Frame(left_frame)
        list_frame.pack(fill=tk.BOTH, expand=True)
        
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.profile_listbox = tk.Listbox(list_frame, yscrollcommand=scrollbar.set, height=15)
        self.profile_listbox.pack(fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.profile_listbox.yview)
        
        self.profile_listbox.bind('<<ListboxSelect>>', self.on_profile_select)
        self.profile_listbox.bind('<Double-Button-1>', lambda e: self.connect_profile())
        
        # Кнопки управления
        control_frame = ttk.Frame(left_frame)
        control_frame.pack(fill=tk.X, pady=5)
        
        self.connect_btn = ttk.Button(control_frame, text="🔌 Подключиться", command=self.connect_profile, width=17)
        self.connect_btn.pack(side=tk.LEFT, padx=2)
        
        self.disconnect_btn = ttk.Button(control_frame, text="🔌 Отключиться", command=self.disconnect, 
                                         width=15, state=tk.DISABLED)
        self.disconnect_btn.pack(side=tk.LEFT, padx=2)
        
        self.test_ping_btn = ttk.Button(control_frame, text="📊 Тест ping", command=self.test_all_pings, width=12)
        self.test_ping_btn.pack(side=tk.LEFT, padx=2)
        
        # Статус
        self.status_label = ttk.Label(left_frame, text="Статус: Отключен", foreground="red")
        self.status_label.pack(anchor=tk.W, pady=2)
        
        # Правая панель
        right_frame = ttk.Frame(main_paned, width=470)  # Фиксированная ширина
        right_frame.pack_propagate(False)  # Запрещаем изменение размера
        main_paned.add(right_frame, weight=3)
        
        # Детали профиля
        ttk.Label(right_frame, text="Детали профиля", font=('Arial', 10, 'bold')).pack(anchor=tk.W)
        
        details_frame = ttk.LabelFrame(right_frame, padding=5)
        details_frame.pack(fill=tk.X, pady=(5, 10))
        
        self.details_text = tk.Text(details_frame, height=8, state=tk.DISABLED)
        self.details_text.pack(fill=tk.BOTH, expand=True)
        
        # Лог
        ttk.Label(right_frame, text="Лог", font=('Arial', 10, 'bold')).pack(anchor=tk.W, pady=(10, 0))
        
        log_frame = ttk.Frame(right_frame)
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        log_scrollbar = ttk.Scrollbar(log_frame)
        log_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=15, 
                                                   yscrollcommand=log_scrollbar.set,
                                                   state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        log_scrollbar.config(command=self.log_text.yview)
        
        # Выводим накопленные логи
        for msg in self.startup_log:
            self.log_text.config(state=tk.NORMAL)
            self.log_text.insert(tk.END, msg)
            self.log_text.see(tk.END)
            self.log_text.config(state=tk.DISABLED)
        self.startup_log = []
        
        self.log("Программа запущена")
    
    def load_profiles(self):
        """Загрузка профилей"""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.profiles = [ProxyProfile.from_dict(p) for p in data]
                self.log(f"Загружено {len(self.profiles)} профилей")
            except Exception as e:
                self.log(f"Ошибка загрузки: {e}")
    
    def save_profiles(self):
        """Сохранение профилей"""
        try:
            data = [p.to_dict() for p in self.profiles]
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            self.log("Профили сохранены")
        except Exception as e:
            self.log(f"Ошибка сохранения: {e}")
    
    def refresh_profile_list(self):
        """Обновление списка"""
        self.profile_listbox.delete(0, tk.END)
        for profile in self.profiles:
            ping_str = f" [{profile.ping}ms]" if profile.ping else ""
            self.profile_listbox.insert(tk.END, f"{profile.name} ({profile.proxy_type}){ping_str}")
    
    def on_profile_select(self, event):
        """Выбор профиля"""
        selection = self.profile_listbox.curselection()
        if selection:
            self.current_profile = self.profiles[selection[0]]
            self.show_profile_details()
    
    def show_profile_details(self):
        """Показ деталей профиля"""
        if not self.current_profile:
            return
        
        self.details_text.config(state=tk.NORMAL)
        self.details_text.delete(1.0, tk.END)
        
        details = [
            f"Имя: {self.current_profile.name}",
            f"Тип: {self.current_profile.proxy_type}",
            f"Сервер: {self.current_profile.server}:{self.current_profile.port}",
            f"Локальный порт: {self.current_profile.local_port}",
        ]
        
        if self.current_profile.proxy_type == "shadowsocks":
            details.append(f"Метод: {self.current_profile.method}")
            if self.current_profile.password:
                details.append(f"Пароль: {'*' * len(self.current_profile.password)}")
        else:  # socks5
            if self.current_profile.socks5_user:
                details.append(f"Пользователь: {self.current_profile.socks5_user}")
            if self.current_profile.socks5_pass:
                details.append(f"Пароль SOCKS5: {'*' * len(self.current_profile.socks5_pass)}")
        
        if self.current_profile.remark:
            details.append(f"Заметка: {self.current_profile.remark}")
        
        if self.current_profile.ping:
            details.append(f"Ping: {self.current_profile.ping}ms")
        
        self.details_text.insert(tk.END, "\n".join(details))
        self.details_text.config(state=tk.DISABLED)
    
   
    def add_profile_dialog(self):
        """Диалог добавления профиля"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Добавить профиль")
        dialog.geometry("500x400")
        dialog.transient(self.root)
        dialog.grab_set()
        
        frame = ttk.Frame(dialog, padding="10")
        frame.pack(fill=tk.BOTH, expand=True)
        
        # Контейнер с прокруткой
        canvas = tk.Canvas(frame)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # === ОБЩИЕ ПОЛЯ (всегда видны) ===
        row = 0
        
        ttk.Label(scrollable_frame, text="Имя профиля*:").grid(row=row, column=0, sticky=tk.W, pady=5)
        name_entry = ttk.Entry(scrollable_frame, width=35)
        name_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1
        
        ttk.Label(scrollable_frame, text="Тип прокси*:").grid(row=row, column=0, sticky=tk.W, pady=5)
        type_combo = ttk.Combobox(scrollable_frame, values=["shadowsocks", "socks5"], state="readonly", width=32)
        type_combo.set("shadowsocks")
        type_combo.grid(row=row, column=1, pady=5, padx=5)
        row += 1
        
        ttk.Label(scrollable_frame, text="Сервер*:").grid(row=row, column=0, sticky=tk.W, pady=5)
        server_entry = ttk.Entry(scrollable_frame, width=35)
        server_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1
        
        ttk.Label(scrollable_frame, text="Порт сервера*:").grid(row=row, column=0, sticky=tk.W, pady=5)
        port_entry = ttk.Entry(scrollable_frame, width=35)
        port_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1
        
        ttk.Label(scrollable_frame, text="Локальный порт:").grid(row=row, column=0, sticky=tk.W, pady=5)
        local_port_entry = ttk.Entry(scrollable_frame, width=35)
        local_port_entry.insert(0, "1080")
        local_port_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1
        
        # Разделитель
        ttk.Separator(scrollable_frame, orient='horizontal').grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=10)
        row += 1
        
        # === КОНТЕЙНЕРЫ ДЛЯ РАЗНЫХ ТИПОВ ===
        
        # Контейнер для Shadowsocks
        ss_frame = ttk.LabelFrame(scrollable_frame, text="Настройки Shadowsocks", padding=5)
        ss_frame.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Label(ss_frame, text="Метод шифрования:").grid(row=0, column=0, sticky=tk.W, pady=5)
        method_combo = ttk.Combobox(ss_frame, values=[
            'aes-128-gcm', 'aes-256-gcm', 'chacha20-ietf-poly1305',
            'aes-128-cfb', 'aes-256-cfb', 'rc4-md5',
            '2022-blake3-aes-128-gcm', '2022-blake3-aes-256-gcm',
            '2022-blake3-chacha20-poly1305'
        ], state="readonly", width=30)
        method_combo.set('2022-blake3-chacha20-poly1305')
        method_combo.grid(row=0, column=1, pady=5, padx=5)
        
        ttk.Label(ss_frame, text="Пароль:").grid(row=1, column=0, sticky=tk.W, pady=5)
        password_entry = ttk.Entry(ss_frame, width=30, show="*")
        password_entry.grid(row=1, column=1, pady=5, padx=5)
        
        # Контейнер для SOCKS5
        socks5_frame = ttk.LabelFrame(scrollable_frame, text="Настройки SOCKS5", padding=5)
        socks5_frame.grid(row=row, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Label(socks5_frame, text="Пользователь (если есть):").grid(row=0, column=0, sticky=tk.W, pady=5)
        socks5_user_entry = ttk.Entry(socks5_frame, width=30)
        socks5_user_entry.grid(row=0, column=1, pady=5, padx=5)
        
        ttk.Label(socks5_frame, text="Пароль (если есть):").grid(row=1, column=0, sticky=tk.W, pady=5)
        socks5_pass_entry = ttk.Entry(socks5_frame, width=30, show="*")
        socks5_pass_entry.grid(row=1, column=1, pady=5, padx=5)
        
        row += 1
        
        # Заметка (общее поле)
        ttk.Label(scrollable_frame, text="Заметка:").grid(row=row, column=0, sticky=tk.W, pady=5)
        remark_entry = ttk.Entry(scrollable_frame, width=35)
        remark_entry.grid(row=row, column=1, pady=5, padx=5)
        row += 1
        

        # Функция переключения видимости
        def switch_frame(proxy_type):
            if proxy_type == "shadowsocks":
                ss_frame.grid()
                socks5_frame.grid_remove()
            else:
                ss_frame.grid_remove()
                socks5_frame.grid()
            
            # Принудительно обновляем геометрию
            scrollable_frame.update_idletasks()
            canvas.configure(scrollregion=canvas.bbox("all"))
        
        # Привязываем событие
        type_combo.bind('<<ComboboxSelected>>', lambda e: switch_frame(type_combo.get()))
        
        # Устанавливаем начальное состояние
        switch_frame(type_combo.get())
        
        # Кнопки
        btn_frame = ttk.Frame(scrollable_frame)
        btn_frame.grid(row=row+1, column=0, columnspan=2, pady=20)
        
        def save():
            # Проверка обязательных полей
            if not name_entry.get().strip():
                messagebox.showerror("Ошибка", "Введите имя профиля")
                return
            if not server_entry.get().strip():
                messagebox.showerror("Ошибка", "Введите адрес сервера")
                return
            if not port_entry.get().strip():
                messagebox.showerror("Ошибка", "Введите порт сервера")
                return
            
            profile = ProxyProfile()
            profile.name = name_entry.get().strip()
            profile.proxy_type = type_combo.get()
            profile.server = server_entry.get().strip()
            profile.port = port_entry.get().strip()
            profile.local_port = local_port_entry.get().strip() or "1080"
            profile.remark = remark_entry.get().strip()
            
            if profile.proxy_type == "shadowsocks":
                profile.method = method_combo.get()
                profile.password = password_entry.get()
                profile.socks5_user = ""
                profile.socks5_pass = ""
            else:  # socks5
                profile.method = ""  # Пусто для SOCKS5
                profile.password = ""
                profile.socks5_user = socks5_user_entry.get().strip()
                profile.socks5_pass = socks5_pass_entry.get().strip()
            
            self.profiles.append(profile)
            self.save_profiles()
            self.refresh_profile_list()
            dialog.destroy()
            self.log(f"Добавлен профиль: {profile.name}")
        
        ttk.Button(btn_frame, text="Сохранить", command=save, width=15).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Отмена", command=dialog.destroy, width=15).pack(side=tk.LEFT, padx=5)

 
        
        def save():
            # Проверка обязательных полей
            if not name_entry.get().strip():
                messagebox.showerror("Ошибка", "Введите имя профиля")
                return
            if not server_entry.get().strip():
                messagebox.showerror("Ошибка", "Введите адрес сервера")
                return
            if not port_entry.get().strip():
                messagebox.showerror("Ошибка", "Введите порт сервера")
                return
            
            profile = ProxyProfile()
            profile.name = name_entry.get().strip()
            profile.proxy_type = type_combo.get()
            profile.server = server_entry.get().strip()
            profile.port = port_entry.get().strip()
            profile.local_port = local_port_entry.get().strip() or "1080"
            profile.remark = remark_entry.get().strip()
            
            if profile.proxy_type == "shadowsocks":
                profile.method = method_combo.get()
                profile.password = password_entry.get()
                profile.socks5_user = ""
                profile.socks5_pass = ""
            else:  # socks5
                profile.method = ""
                profile.password = ""
                profile.socks5_user = socks5_user_entry.get().strip()
                profile.socks5_pass = socks5_pass_entry.get().strip()
            
            self.profiles.append(profile)
            self.save_profiles()
            self.refresh_profile_list()
            dialog.destroy()
            self.log(f"Добавлен профиль: {profile.name}")
        
        ttk.Button(btn_frame, text="Сохранить", command=save, width=15).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Отмена", command=dialog.destroy, width=15).pack(side=tk.LEFT, padx=5)
        
        # Инициализация видимости полей
       
    def delete_profile(self):
        """Удаление профиля"""
        if not self.current_profile:
            messagebox.showwarning("Внимание", "Выберите профиль")
            return
        
        if messagebox.askyesno("Подтверждение", f"Удалить {self.current_profile.name}?"):
            self.profiles.remove(self.current_profile)
            self.current_profile = None
            self.save_profiles()
            self.refresh_profile_list()
            self.details_text.config(state=tk.NORMAL)
            self.details_text.delete(1.0, tk.END)
            self.details_text.config(state=tk.DISABLED)
            self.log("Профиль удален")
    
    def import_url_dialog(self):
        """Импорт по ссылке"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Импорт по ссылке")
        dialog.geometry("500x200")
        dialog.transient(self.root)
        dialog.grab_set()
        
        frame = ttk.Frame(dialog, padding="10")
        frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(frame, text="Введите ссылку:").pack(anchor=tk.W)
        
        url_text = tk.Text(frame, height=5)
        url_text.pack(fill=tk.BOTH, expand=True, pady=5)
        
        def import_url():
            url = url_text.get(1.0, tk.END).strip()
            if not url:
                return
            
            ss_data = SSLinkParser.parse_ss_link(url)
            if ss_data:
                profile = ProxyProfile()
                profile.name = ss_data.get('remark', 'Импорт')
                profile.proxy_type = 'shadowsocks'
                profile.server = ss_data['server']
                profile.port = ss_data['port']
                profile.password = ss_data['password']
                profile.method = ss_data['method']
                self.profiles.append(profile)
                self.save_profiles()
                self.refresh_profile_list()
                dialog.destroy()
                self.log(f"Импортирован SS профиль")
                return
            
            socks_data = SSLinkParser.parse_socks_link(url)
            if socks_data:
                profile = ProxyProfile()
                profile.name = socks_data.get('remark', 'Импорт SOCKS5')
                profile.proxy_type = 'socks5'
                profile.server = socks_data['server']
                profile.port = socks_data['port']
                self.profiles.append(profile)
                self.save_profiles()
                self.refresh_profile_list()
                dialog.destroy()
                self.log(f"Импортирован SOCKS5 профиль")
                return
            
            messagebox.showerror("Ошибка", "Не удалось распознать ссылку")
        
        ttk.Button(frame, text="Импортировать", command=import_url).pack(pady=10)
    
    def test_all_pings(self):
        """Тест ping"""
        if self.ping_testing:
            return
        
        self.ping_testing = True
        self.test_ping_btn.config(state=tk.DISABLED)
        self.log("Тестирование ping...")
        
        def test_thread():
            for profile in self.profiles:
                if not self.ping_testing:
                    break
                ping = PingTester.test_ping(profile.server, profile.port)
                profile.ping = ping
                self.root.after(0, self.update_ping_display, profile)
                time.sleep(0.5)
            self.root.after(0, self.finish_ping_test)
        
        threading.Thread(target=test_thread, daemon=True).start()
    
    def update_ping_display(self, profile):
        self.refresh_profile_list()
        if self.current_profile == profile:
            self.show_profile_details()
    
    def finish_ping_test(self):
        self.ping_testing = False
        self.test_ping_btn.config(state=tk.NORMAL)
        self.log("Тестирование ping завершено")
    
    def set_system_proxy(self, enable):
        """Настройка системного прокси"""
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE
            )
            
            if enable and self.current_profile:
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
                if self.current_profile.proxy_type == "shadowsocks":
                    proxy = f"127.0.0.1:{self.current_profile.local_port}"
                else:
                    proxy = f"{self.current_profile.server}:{self.current_profile.port}"
                winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, proxy)
                self.log(f"Прокси включен: {proxy}")
            else:
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
                self.log("Прокси отключен")
            
            winreg.CloseKey(key)
            
            import ctypes
            ctypes.windll.wininet.InternetSetOptionW(0, 39, 0, 0)
        except Exception as e:
            self.log(f"Ошибка настройки прокси: {e}")
    
    def connect_profile(self):
        """Подключение"""
        if not self.current_profile:
            messagebox.showwarning("Внимание", "Выберите профиль")
            return
        
        if self.is_running:
            self.log("Уже подключено")
            return
        
        profile = self.current_profile
        
        if profile.proxy_type == "shadowsocks":
            self.connect_shadowsocks(profile)
        else:
            if profile.socks5_user or profile.socks5_pass:
                self.connect_socks5_with_auth(profile)  # С авторизацией
            else:
                self.connect_socks5(profile)  # Без авторизации
    
    def connect_shadowsocks(self, profile):
        """Подключение Shadowsocks"""
        if not self.ss_local_path.exists():
            self.log("❌ sslocal.exe не найден!", "ERROR")
            messagebox.showerror("Ошибка", "sslocal.exe не найден!\nСкачайте shadowsocks-rust")
            return
        
        try:
            config = {
                "server": profile.server,
                "server_port": int(profile.port),
                "local_address": "127.0.0.1",
                "local_port": int(profile.local_port),
                "method": profile.method,
                "password": profile.password
            }
            
            self.config_path = self.base_path / f"temp_config_{profile.id}.json"
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2)
            
            self.log(f"Запуск: {self.ss_local_path.name}")
            
            self.proxy_process = subprocess.Popen(
                [str(self.ss_local_path), "-c", str(self.config_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            self.is_running = True
            threading.Thread(target=self.read_output, daemon=True).start()
            
            time.sleep(1)
            
            if self.proxy_process.poll() is not None:
                stdout, stderr = self.proxy_process.communicate()
                self.log(f"❌ Ошибка: {stderr or stdout}", "ERROR")
                self.is_running = False
                return
            
            self.set_system_proxy(True)
            
            self.connect_btn.config(state=tk.DISABLED)
            self.disconnect_btn.config(state=tk.NORMAL)
            self.status_label.config(text=f"Статус: Подключено", foreground="green")
            
            self.log(f"✅ Подключено к {profile.name}")
        except Exception as e:
            self.log(f"❌ Ошибка: {e}", "ERROR")

    def connect_socks5(self, profile):
        
        try:
            if not self.ss_local_path.exists():
                self.log("❌ sslocal.exe не найден!", "ERROR")
                return
            
            # Для SOCKS5 с авторизацией используем правильный формат
            if profile.socks5_user and profile.socks5_pass:
                # Вариант с авторизацией - используем URL формат
                config = {
                    "server": f"{profile.socks5_user}:{profile.socks5_pass}@{profile.server}",
                    "server_port": int(profile.port),
                    "local_address": "127.0.0.1",
                    "local_port": int(profile.local_port),
                    "method": "none"  # Для SOCKS5 метод не нужен
                }
            else:
                # Вариант без авторизации
                config = {
                    "server": profile.server,
                    "server_port": int(profile.port),
                    "local_address": "127.0.0.1",
                    "local_port": int(profile.local_port),
                    "method": "none"
                }
            
            # Убираем поле password если оно есть
            if 'password' in config:
                del config['password']
            
            self.config_path = self.base_path / f"socks5_config_{profile.id}.json"
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2)
            
            self.log(f"Запуск SOCKS5 клиента на порту {profile.local_port}")
            
            # Запускаем sslocal
            self.proxy_process = subprocess.Popen(
                [str(self.ss_local_path), "-c", str(self.config_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            self.is_running = True
            threading.Thread(target=self.read_output, daemon=True).start()
            
            time.sleep(1)
            
            if self.proxy_process.poll() is not None:
                stdout, stderr = self.proxy_process.communicate()
                self.log(f"❌ Ошибка: {stderr or stdout}", "ERROR")
                self.is_running = False
                return
            
            # Включаем системный прокси
            self.set_system_proxy(True)
            
            self.connect_btn.config(state=tk.DISABLED)
            self.disconnect_btn.config(state=tk.NORMAL)
            status_text = f"Статус: SOCKS5"
            if profile.socks5_user:
                status_text += f" ({profile.socks5_user})"
            self.status_label.config(text=status_text, foreground="green")
            
            self.log(f"✅ SOCKS5 подключен: {profile.server}:{profile.port}")
            
        except Exception as e:
            self.log(f"❌ Ошибка: {e}", "ERROR")
            self.is_running = False


    def connect_socks5_with_auth(self, profile):
        """Запускает локальный прокси, который подключается к удаленному с авторизацией"""
        try:
            # Проверяем наличие sslocal.exe
            if not self.ss_local_path.exists():
                self.log("❌ sslocal.exe не найден!", "ERROR")
                messagebox.showerror("Ошибка", "sslocal.exe не найден!\nСкачайте shadowsocks-rust")
                return
            
            # Создаем конфиг для sslocal
            config = {
                "locals": [{
                    "local_address": "127.0.0.1",
                    "local_port": int(profile.local_port),
                    "protocol": "socks"  # Локально - SOCKS без авторизации
                }],
                "server": profile.server,
                "server_port": int(profile.port),
                "method": "none",  # Для SOCKS5 метод не нужен
            }
            
            # Добавляем авторизацию если есть
            if profile.socks5_user and profile.socks5_pass:
                config["plugin"] = "socks5"
                config["plugin_opts"] = f"username={profile.socks5_user}"
                config["password"] = profile.socks5_pass
            elif profile.socks5_user:
                config["plugin"] = "socks5"
                config["plugin_opts"] = f"username={profile.socks5_user}"
            
            # Сохраняем конфиг
            self.config_path = self.base_path / f"socks5_auth_{profile.id}.json"
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2)
            
            self.log(f"Запуск SOCKS5 с авторизацией на порту {profile.local_port}")
            
            # Запускаем процесс
            self.proxy_process = subprocess.Popen(
                [str(self.ss_local_path), "-c", str(self.config_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            self.is_running = True
            threading.Thread(target=self.read_output, daemon=True).start()
            
            # Даем время на запуск
            time.sleep(1)
            
            # Проверяем, запустился ли процесс
            if self.proxy_process.poll() is not None:
                stdout, stderr = self.proxy_process.communicate()
                self.log(f"❌ Ошибка запуска: {stderr or stdout}", "ERROR")
                self.is_running = False
                return
            
            # Проверяем, слушает ли порт
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex(('127.0.0.1', int(profile.local_port)))
            sock.close()
            
            if result != 0:
                self.log(f"⚠️ Порт {profile.local_port} не открыт", "WARNING")
            else:
                self.log(f"✅ Порт {profile.local_port} открыт")
            
            # Включаем системный прокси на локальный порт
            self.set_system_proxy(True)
            
            # Обновляем UI
            self.connect_btn.config(state=tk.DISABLED)
            self.disconnect_btn.config(state=tk.NORMAL)
            self.status_label.config(text=f"Статус: SOCKS5 (авторизация)", foreground="green")
            
            self.log(f"✅ SOCKS5 с авторизацией работает на порту {profile.local_port}")
            self.log(f"   Сервер: {profile.server}:{profile.port}")
            if profile.socks5_user:
                self.log(f"   Пользователь: {profile.socks5_user}")
            
        except Exception as e:
            self.log(f"❌ Ошибка: {e}", "ERROR")
            import traceback
            self.log(traceback.format_exc())
            self.is_running = False
        
        # Браузер подключается к localhost:1080 (без пароля)
        # sslocal сам авторизуется на удаленном сервере
    def disconnect(self):
        """Отключение"""
        if self.proxy_process:
            self.proxy_process.terminate()
            self.proxy_process = None
        
        if self.config_path and self.config_path.exists():
            try:
                self.config_path.unlink()
            except:
                pass
            self.config_path = None
        
        self.is_running = False
        self.set_system_proxy(False)
        
        self.connect_btn.config(state=tk.NORMAL)
        self.disconnect_btn.config(state=tk.DISABLED)
        self.status_label.config(text="Статус: Отключен", foreground="red")
        
        self.log("🔌 Отключено")
    
    def read_output(self):
        """Чтение вывода"""
        while self.proxy_process and self.proxy_process.poll() is None:
            try:
                line = self.proxy_process.stdout.readline()
                if line and line.strip():
                    self.root.after(0, self.log, f"[ss-local] {line.strip()}")
            except:
                break
    
    def on_closing(self):
        """Закрытие окна"""
        if self.is_running:
            self.disconnect()
        self.save_profiles()
        self.root.destroy()

def main():
    root = tk.Tk()
    app = SimpleProxyManager(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()

if __name__ == "__main__":
    main()