"""
TCDD Bilet Otomasyonu - GUI Arayüzü
Tkinter tabanlı basit arayüz.
"""
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import threading
import time
import sys
import io
import queue
import json
import os


def tr_lower(text):
    """Turkish-aware lowercase conversion."""
    if not text:
        return ""
    rep = {"İ": "i", "I": "ı", "Ş": "ş", "Ğ": "ğ", "Ü": "ü", "Ö": "ö", "Ç": "ç"}
    for k, v in rep.items():
        text = text.replace(k, v)
    return text.lower()


class AutocompleteCombobox(ttk.Combobox):
    def set_completion_list(self, completion_list):
        self._completion_list = sorted(completion_list)
        self['values'] = self._completion_list
        self.bind('<KeyRelease>', self.handle_keyrelease)
        self.bind('<FocusOut>', self.handle_focusout)
        self.bind('<<ComboboxSelected>>', self.handle_select)

    def handle_keyrelease(self, event):
        if event.keysym in ('BackSpace', 'Left', 'Right', 'Up', 'Down', 'Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Caps_Lock', 'Escape', 'Return', 'Tab'):
            return
        
        value = self.get()
        if value == '':
            self['values'] = self._completion_list
        else:
            value_lower = tr_lower(value)
            data = []
            for item in self._completion_list:
                if value_lower in tr_lower(item):
                    data.append(item)
            self['values'] = data
            
            try:
                self.event_generate('<Down>')
            except:
                pass

    def handle_focusout(self, event):
        self.after(150, self.validate_value)

    def validate_value(self):
        try:
            focus = self.focus_get()
            if focus and ("popdown" in str(focus) or "listbox" in str(focus).lower()):
                return
            
            value = self.get().strip()
            if not value:
                return
                
            value_lower = tr_lower(value)
            match = None
            for item in self._completion_list:
                if tr_lower(item) == value_lower:
                    match = item
                    break
                    
            if match:
                self.set(match)
            else:
                self.set("")
        except:
            pass

    def handle_select(self, event):
        self['values'] = self._completion_list


class LogRedirector:
    """stdout'u hem konsola hem GUI'ye yönlendiren sınıf."""
    def __init__(self, log_queue, original_stdout):
        self.log_queue = log_queue
        self.original = original_stdout

    def write(self, text):
        if text.strip():
            self.log_queue.put(text)
        if self.original:
            self.original.write(text)

    def flush(self):
        if self.original:
            self.original.flush()


class TCDDGui:
    def __init__(self, root):
        self.root = root
        self.root.title("TCDD Bilet Otomasyonu")
        self.root.geometry("720x680")
        self.root.resizable(False, False)
        self.root.configure(bg="#1a1a2e")

        self.is_running = False
        self.driver = None
        self.drivers = []
        self.thread = None
        self.log_queue = queue.Queue()
        self.stop_event = threading.Event()

        self.stations = self._load_stations()

        self._setup_styles()
        self._build_ui()
        self._poll_log_queue()

    def _load_stations(self):
        stations = []
        possible_paths = [
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "stations.json"),
            os.path.join(os.path.abspath("."), "stations.json"),
        ]
        if hasattr(sys, '_MEIPASS'):
            possible_paths.append(os.path.join(sys._MEIPASS, "stations.json"))
            
        for path in possible_paths:
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        stations = list(data.keys())
                        break
                except Exception as e:
                    print(f"Error loading {path}: {e}")
                    
        if not stations:
            stations = ["ANKARA GAR", "Eskişehir", "İstanbul(Söğütlüçeşme)", "Konya", "İzmit YHT"]
        return stations

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        # Frame
        style.configure("Card.TFrame", background="#16213e")
        style.configure("Main.TFrame", background="#1a1a2e")

        # Labels
        style.configure("Title.TLabel",
                         background="#1a1a2e",
                         foreground="#e94560",
                         font=("Segoe UI", 18, "bold"))
        style.configure("Header.TLabel",
                         background="#16213e",
                         foreground="#0f3460",
                         font=("Segoe UI", 11, "bold"))
        style.configure("Field.TLabel",
                         background="#16213e",
                         foreground="#a8b2d1",
                         font=("Segoe UI", 10))
        style.configure("Status.TLabel",
                         background="#1a1a2e",
                         foreground="#53d769",
                         font=("Segoe UI", 11, "bold"))

        # Entry
        style.configure("Custom.TEntry",
                         fieldbackground="#0f3460",
                         foreground="white",
                         insertcolor="white",
                         font=("Segoe UI", 10))

        # Combobox
        style.configure("Custom.TCombobox",
                         fieldbackground="#0f3460",
                         foreground="white",
                         font=("Segoe UI", 10))

        # Checkbutton
        style.configure("Custom.TCheckbutton",
                         background="#16213e",
                         foreground="#a8b2d1",
                         font=("Segoe UI", 10))

        # Buttons
        style.configure("Start.TButton",
                         background="#53d769",
                         foreground="white",
                         font=("Segoe UI", 12, "bold"),
                         padding=(20, 10))
        style.map("Start.TButton",
                   background=[("active", "#3bba52"), ("disabled", "#555")])

        style.configure("Stop.TButton",
                         background="#e94560",
                         foreground="white",
                         font=("Segoe UI", 12, "bold"),
                         padding=(20, 10))
        style.map("Stop.TButton",
                   background=[("active", "#c0392b"), ("disabled", "#555")])

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, style="Main.TFrame")
        main_frame.pack(fill="both", expand=True, padx=15, pady=10)

        # Başlık
        ttk.Label(main_frame, text="🚆 TCDD Bilet Otomasyonu",
                  style="Title.TLabel").pack(pady=(5, 15))

        # Ayarlar kartı
        settings_frame = ttk.Frame(main_frame, style="Card.TFrame")
        settings_frame.pack(fill="x", padx=5, pady=(0, 10))

        header_label = ttk.Label(settings_frame, text="⚙️ AYARLAR",
                                  style="Header.TLabel")
        header_label.configure(foreground="#e94560")
        header_label.pack(anchor="w", padx=15, pady=(10, 5))

        # Ayar alanları grid
        fields_frame = ttk.Frame(settings_frame, style="Card.TFrame")
        fields_frame.pack(fill="x", padx=15, pady=(0, 15))

        # Sol kolon
        left = ttk.Frame(fields_frame, style="Card.TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))

        # Nereden
        ttk.Label(left, text="Nereden:", style="Field.TLabel").pack(anchor="w", pady=(5, 0))
        self.nereden_var = tk.StringVar(value="")
        self.nereden_combo = AutocompleteCombobox(left, textvariable=self.nereden_var, style="Custom.TCombobox", width=28)
        self.nereden_combo.pack(fill="x", pady=(2, 5))
        self.nereden_combo.set_completion_list(self.stations)

        # Nereye
        ttk.Label(left, text="Nereye:", style="Field.TLabel").pack(anchor="w", pady=(5, 0))
        self.nereye_var = tk.StringVar(value="")
        self.nereye_combo = AutocompleteCombobox(left, textvariable=self.nereye_var, style="Custom.TCombobox", width=28)
        self.nereye_combo.pack(fill="x", pady=(2, 5))
        self.nereye_combo.set_completion_list(self.stations)

        # Tarih
        ttk.Label(left, text="Tarih (GG.AA.YYYY):", style="Field.TLabel").pack(anchor="w", pady=(5, 0))
        self.tarih_var = tk.StringVar(value="18.05.2026")
        e3 = ttk.Entry(left, textvariable=self.tarih_var, style="Custom.TEntry", width=30)
        e3.pack(fill="x", pady=(2, 5))

        # Sağ kolon
        right = ttk.Frame(fields_frame, style="Card.TFrame")
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))

        # Hedef Sefer Saati
        ttk.Label(right, text="Hedef Sefer Saati:", style="Field.TLabel").pack(anchor="w", pady=(5, 0))
        self.saat_var = tk.StringVar(value="10:50")
        e4 = ttk.Entry(right, textvariable=self.saat_var, style="Custom.TEntry", width=30)
        e4.pack(fill="x", pady=(2, 5))

        # Cinsiyet
        ttk.Label(right, text="Cinsiyet:", style="Field.TLabel").pack(anchor="w", pady=(5, 0))
        self.cinsiyet_var = tk.StringVar(value="KADIN")
        cinsiyet_combo = ttk.Combobox(right, textvariable=self.cinsiyet_var,
                                       values=["ERKEK", "KADIN"],
                                       state="readonly",
                                       style="Custom.TCombobox", width=28)
        cinsiyet_combo.pack(fill="x", pady=(2, 5))

        # Butonlar
        btn_frame = ttk.Frame(main_frame, style="Main.TFrame")
        btn_frame.pack(fill="x", padx=5, pady=(0, 10))

        self.start_btn = tk.Button(btn_frame, text="▶  BAŞLAT",
                                    bg="#53d769", fg="white",
                                    activebackground="#3bba52",
                                    font=("Segoe UI", 12, "bold"),
                                    relief="flat", cursor="hand2",
                                    command=self.start_automation,
                                    width=15, height=1)
        self.start_btn.pack(side="left", padx=(0, 10))

        self.stop_btn = tk.Button(btn_frame, text="⏹  DURDUR",
                                   bg="#e94560", fg="white",
                                   activebackground="#c0392b",
                                   font=("Segoe UI", 12, "bold"),
                                   relief="flat", cursor="hand2",
                                   command=self.stop_automation,
                                   state="disabled",
                                   width=15, height=1)
        self.stop_btn.pack(side="left")

        # Durum Göstergesi
        status_bar = ttk.Frame(main_frame, style="Main.TFrame")
        status_bar.pack(fill="x", padx=5, pady=(0, 5))

        ttk.Label(status_bar, text="Durum:", style="Field.TLabel",
                  background="#1a1a2e").pack(side="left")
        self.status_var = tk.StringVar(value="⏸ Hazır — Parametreleri girin ve Başlat'a basın")
        self.status_label = ttk.Label(status_bar, textvariable=self.status_var,
                                       style="Status.TLabel")
        self.status_label.pack(side="left", padx=(8, 0))

        # Log alanı
        log_frame = ttk.Frame(main_frame, style="Card.TFrame")
        log_frame.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        log_header = ttk.Label(log_frame, text="📋 LOG",
                                style="Header.TLabel")
        log_header.configure(foreground="#e94560")
        log_header.pack(anchor="w", padx=10, pady=(8, 3))

        self.log_text = scrolledtext.ScrolledText(
            log_frame, wrap="word", height=12,
            bg="#0f3460", fg="#a8b2d1",
            font=("Consolas", 9),
            insertbackground="white",
            relief="flat",
            state="disabled"
        )
        self.log_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _poll_log_queue(self):
        """Kuyruktan log mesajlarını alıp GUI'ye yazar."""
        while not self.log_queue.empty():
            try:
                msg = self.log_queue.get_nowait()
                self._append_log(msg)
            except queue.Empty:
                break
        self.root.after(200, self._poll_log_queue)

    def _append_log(self, text):
        self.log_text.configure(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.insert("end", f"[{timestamp}] {text}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_status(self, text, color="#53d769"):
        """Thread-safe durum güncelleme."""
        def _update():
            self.status_var.set(text)
            self.status_label.configure(foreground=color)
        self.root.after(0, _update)

    def start_automation(self):
        # Validasyon
        if not self.nereden_var.get().strip():
            messagebox.showwarning("Uyarı", "Kalkış istasyonu boş olamaz!")
            return
        if not self.nereye_var.get().strip():
            messagebox.showwarning("Uyarı", "Varış istasyonu boş olamaz!")
            return
        if not self.tarih_var.get().strip():
            messagebox.showwarning("Uyarı", "Tarih boş olamaz!")
            return

        self.is_running = True
        self.stop_event.clear()
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._set_status("🔄 Otomasyon başlatılıyor...", "#f39c12")
        self._append_log("Otomasyon başlatılıyor...")

        # Ayarları main.py modülüne aktar
        self.thread = threading.Thread(target=self._run_automation, daemon=True)
        self.thread.start()

    def stop_automation(self):
        self.stop_event.set()
        self.is_running = False
        self._set_status("⏹ Durduruluyor...", "#e94560")
        self._append_log("Durdurma sinyali gönderildi...")

        # Tarayıcıyı kapatmıyoruz, sadece referansı temizliyoruz
        if self.driver:
            self.driver = None

        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self._set_status("⏸ Durduruldu", "#e94560")

    def on_close(self):
        """Kullanıcı uygulamayı kapattığında çalışır; tüm kaynakları temizler."""
        self.stop_event.set()
        self.is_running = False
        if hasattr(self, 'drivers'):
            for d in self.drivers:
                try:
                    d.quit()
                except:
                    pass
        self.root.destroy()

    def _run_automation(self):
        """Ana otomasyon döngüsü (ayrı thread'de çalışır)."""
        import main as tcdd

        # Ayarları modüle yaz
        tcdd.NEREDEN = self.nereden_var.get().strip()
        tcdd.NEREYE = self.nereye_var.get().strip()
        tcdd.TARIH = self.tarih_var.get().strip()
        tcdd.HEDEF_SEFER_SAATI = self.saat_var.get().strip()
        tcdd.CINSIYET = self.cinsiyet_var.get().strip()

        # stdout'u yönlendir
        original_stdout = sys.stdout
        sys.stdout = LogRedirector(self.log_queue, original_stdout)

        try:
            self._set_status("🌐 Tarayıcı açılıyor...", "#f39c12")
            self.driver = tcdd.setup_driver()
            self.drivers.append(self.driver)
            wait = tcdd.WebDriverWait(self.driver, 30)

            while not self.stop_event.is_set():
                try:
                    self._set_status("🔍 Sefer aranıyor...", "#3498db")
                    tcdd.arama_yap(self.driver, wait)

                    if self.stop_event.is_set():
                        break

                    while not self.stop_event.is_set():
                        self._set_status("🎫 Bilet kontrol ediliyor...", "#3498db")
                        basarili = tcdd.bilet_kontrol_et_ve_sec(self.driver, wait)

                        if self.stop_event.is_set():
                            break

                        if basarili == "EKONOMI_DOLU":
                            self._set_status("❌ Ekonomi dolu — Yenileniyor...", "#e94560")
                            time.sleep(2)
                            if self.stop_event.is_set():
                                break
                            self.driver.refresh()
                            time.sleep(3)
                            continue
                        elif basarili:
                            self._set_status("💺 Koltuk aranıyor...", "#f39c12")
                            koltuk_sonuc = tcdd.vagon_ve_koltuk_sec(self.driver, wait)

                            if self.stop_event.is_set():
                                break

                            if koltuk_sonuc == "KOLTUK_YOK":
                                self._set_status("❌ Boş koltuk yok — Yenileniyor...", "#e94560")
                                time.sleep(2)
                                if self.stop_event.is_set():
                                    break
                                self.driver.refresh()
                                time.sleep(3)
                                continue
                            elif koltuk_sonuc:
                                self._set_status("🎉 BAŞARILI! Koltuk seçildi!", "#53d769")
                                self._append_log("🎉 İŞLEM BAŞARILI — Koltuk seçildi!")
                                try:
                                    self.driver.maximize_window()
                                except:
                                    pass
                                # Bildirim sesi
                                import winsound
                                while not self.stop_event.is_set():
                                    for _ in range(3):
                                        if self.stop_event.is_set():
                                            break
                                        winsound.Beep(1000, 500)
                                        time.sleep(0.3)
                                    time.sleep(2)
                                return
                            else:
                                self._set_status("⚠️ Koltuk bulunamadı — Yeniden deneniyor...", "#f39c12")
                                break
                        else:
                            break

                    if self.stop_event.is_set():
                        break

                    self._set_status(f"⏳ {tcdd.YENILEME_SURESI}s bekleniyor...", "#95a5a6")
                    # Bekleme sırasında stop kontrolü
                    for _ in range(tcdd.YENILEME_SURESI * 2):
                        if self.stop_event.is_set():
                            break
                        time.sleep(0.5)

                    if self.stop_event.is_set():
                        break

                    self.driver.get("https://ebilet.tcddtasimacilik.gov.tr/")

                except Exception as e:
                    if self.stop_event.is_set():
                        break
                    self._set_status(f"⚠️ Hata — Yeniden deneniyor...", "#e94560")
                    safe_err = str(e).encode('ascii', 'ignore').decode('ascii')
                    self._append_log(f"Hata: {safe_err}")
                    time.sleep(tcdd.YENILEME_SURESI)
                    try:
                        self.driver.get("https://ebilet.tcddtasimacilik.gov.tr/")
                    except:
                        pass

        except Exception as e:
            safe_err = str(e).encode('ascii', 'ignore').decode('ascii')
            self._set_status(f"💥 Kritik hata!", "#e94560")
            self._append_log(f"Kritik hata: {safe_err}")
        finally:
            sys.stdout = original_stdout
            if self.driver:
                # Durdurulsa da başarılı olsa da tarayıcıyı açık bırak
                self.driver = None

            def _finalize():
                self.start_btn.configure(state="normal")
                self.stop_btn.configure(state="disabled")
                if self.stop_event.is_set():
                    self._set_status("⏸ Durduruldu", "#e94560")
            self.root.after(0, _finalize)


def main():
    root = tk.Tk()
    app = TCDDGui(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
