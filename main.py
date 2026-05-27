import time
import traceback
import winsound
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, ElementClickInterceptedException

# ================= AYARLAR =================
NEREDEN = "ANKARA GAR"          # Kalkış istasyonunu tam yazın (Listede çıktığı gibi)
NEREYE = "Eskişehir" # Varış istasyonunu tam yazın
TARIH = "18.05.2026"          # Gidiş tarihi (GG.AA.YYYY formatında)
HEDEF_SEFER_SAATI = "10:50"     # İstenen seferin kalkış saati (Boş bırakılırsa ilk seferi seçer)
YENILEME_SURESI = 15          # Koltuk yoksa kaç saniyede bir sayfa yenilensin
CINSIYET = "KADIN"             # Cinsiyet seçimi: "ERKEK" veya "KADIN"
ARKA_PLAN = False              # True: tarayıcı arka planda (minimize) çalışır, bulunca görünür olur
# ===========================================

def setup_driver():
    options = webdriver.ChromeOptions()
    options.add_argument('--start-maximized')
    options.add_argument('--disable-notifications')
    # Bot tespitini zorlaştırmak için:
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    
    if ARKA_PLAN:
        options.add_argument('--window-size=1920,1080')
    
    driver = webdriver.Chrome(options=options)
    
    if ARKA_PLAN:
        driver.minimize_window()  # Arka planda çalış (minimize)
    
    return driver

def kapat_popup_varsa(driver, wait):
    try:
        time.sleep(2) # Modalin tam açılması için kısa bir bekleme
        close_btns = driver.find_elements(By.CSS_SELECTOR, ".modal-content .close, button[aria-label='Close']")
        kapatildi = False
        for btn in close_btns:
            if btn.is_displayed():
                try:
                    driver.execute_script("arguments[0].click();", btn)
                    kapatildi = True
                except Exception:
                    pass
        if kapatildi:
            print("Pop-up kapatıldı.", flush=True)
            time.sleep(1)
        else:
            print("Görünür pop-up bulunamadı, devam ediliyor.", flush=True)
    except Exception as e:
        print(f"Pop-up kapatılırken hata oluştu: {e}", flush=True)

def istasyon_sec(driver, wait, input_id, istasyon_adi):
    # İstasyon inputunu bul
    inp = wait.until(EC.presence_of_element_located((By.ID, input_id)))
    # JS ile tıklanabilir yap ve focusla (scrollIntoView kullanmıyoruz, sayfa kaymasın)
    driver.execute_script("arguments[0].focus(); arguments[0].click();", inp)
    time.sleep(0.5)
    
    try:
        inp.clear()
    except Exception:
        pass
    driver.execute_script("arguments[0].value = '';", inp)
        
    time.sleep(0.5)
    inp.send_keys(istasyon_adi)
    
    # Autocomplete dropdown'un gelmesini bekle (en fazla 6 saniye dinamik bekleme)
    dropdown_items = []
    for _ in range(30):
        items = driver.find_elements(By.CSS_SELECTOR, "span.textLocation, .dropdown-item, li")
        visible_items = [item for item in items if item.is_displayed() and item.text.strip()]
        if visible_items:
            dropdown_items = visible_items
            break
        time.sleep(0.2)
    
    clicked = False
    
    # Öncelikle girdiğimiz metinle eşleşen öğeyi bulmaya çalış
    for item in dropdown_items:
        try:
            if item.is_displayed() and istasyon_adi.lower()[:5] in item.text.lower():
                driver.execute_script("arguments[0].click();", item)
                clicked = True
                break
        except Exception:
            pass
            
    # Eğer eşleşen bulunamazsa, dropdown'daki ilk görünür "textLocation" nesnesine tıkla
    if not clicked:
        for item in dropdown_items:
            try:
                if item.is_displayed() and item.get_attribute("class") and "textLocation" in item.get_attribute("class"):
                    driver.execute_script("arguments[0].click();", item)
                    clicked = True
                    break
            except Exception:
                pass

    # Son çare enter tuşuna bas
    if not clicked:
        inp.send_keys(Keys.ENTER)
        
    time.sleep(1)

def arama_yap(driver, wait):
    driver.get("https://ebilet.tcddtasimacilik.gov.tr/")
    kapat_popup_varsa(driver, wait)
    
    istasyon_sec(driver, wait, "fromTrainInput", NEREDEN)
    istasyon_sec(driver, wait, "toTrainInput", NEREYE)
    
    # Sayfayı en üste kaydır (istasyon seçimi sırasında kayma olmuş olabilir)
    driver.execute_script("window.scrollTo(0, 0);")
    time.sleep(0.5)
    
    # Tarih alanını doldur
    try:
        tarih_input = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input.calenderPurpleImg, input[id*='Tarih'], input[id*='Date']")))
        
        # Takvimi açmak için input'a (veya üstündeki div'e) tıklıyoruz
        try:
            parent_div = driver.find_element(By.CSS_SELECTOR, ".datePickerInput.departureDate")
            driver.execute_script("arguments[0].click();", parent_div)
        except:
            driver.execute_script("arguments[0].click();", tarih_input)
            
        time.sleep(1.5) # Takvimin açılması için bekleme
        
        # Tarih formatından gün, ay, yıl alıyoruz (GG.AA.YYYY formatı)
        tarih_parcalari = TARIH.split('.')
        gun = tarih_parcalari[0].lstrip('0')
        hedef_ay = int(tarih_parcalari[1])    # 1-12
        hedef_yil = int(tarih_parcalari[2])
        
        # Ay isimleri (Türkçe — TCDD takviminde görünen şekliyle)
        ay_isimleri = {
            1: "Oca", 2: "Şub", 3: "Mar", 4: "Nis",
            5: "May", 6: "Haz", 7: "Tem", 8: "Ağu",
            9: "Eyl", 10: "Eki", 11: "Kas", 12: "Ara"
        }
        
        # Takvimi doğru ay/yıla getir (en fazla 12 kez ileri/geri dene)
        for nav_attempt in range(12):
            try:
                # Takvimde gösterilen ay/yıl başlığını oku
                ay_baslik = driver.find_element(By.CSS_SELECTOR, ".daterangepicker .month").text.strip()
                print(f"Takvimde görünen ay: '{ay_baslik}'", flush=True)
                
                # Başlıktaki ay ve yıl bilgisini kontrol et
                takvim_dogru_ayda = False
                # Hem kısa hem uzun ay isimlerini kontrol et
                ay_kisa = ay_isimleri.get(hedef_ay, "")
                ay_uzun_map = {
                    1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan",
                    5: "Mayıs", 6: "Haziran", 7: "Temmuz", 8: "Ağustos",
                    9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"
                }
                ay_uzun = ay_uzun_map.get(hedef_ay, "")
                
                if str(hedef_yil) in ay_baslik and (ay_kisa in ay_baslik or ay_uzun in ay_baslik):
                    takvim_dogru_ayda = True
                    print(f"Takvim doğru ayda: {ay_baslik}", flush=True)
                    break
                else:
                    # İleri ok butonuna tıkla
                    try:
                        ileri_btn = driver.find_element(By.CSS_SELECTOR, ".daterangepicker .next, .daterangepicker .fa-chevron-right, .daterangepicker th.next")
                        driver.execute_script("arguments[0].click();", ileri_btn)
                        print(f"Takvim ileri alındı (hedef: {ay_uzun} {hedef_yil})", flush=True)
                        time.sleep(0.5)
                    except Exception as nav_err:
                        print(f"Takvim navigasyon hatası: {nav_err}", flush=True)
                        break
            except Exception:
                # Ay başlığı bulunamazsa navigasyonu atla
                print("Takvim ay başlığı bulunamadı, navigasyon atlanıyor.", flush=True)
                break
        
        # Takvimdeki aktif (bu aya ait ve devre dışı olmayan) günleri buluyoruz
        gun_hucreleri = driver.find_elements(By.CSS_SELECTOR, ".daterangepicker td:not(.off):not(.disabled)")
        
        clicked = False
        for hucre in gun_hucreleri:
            if hucre.text.strip() == gun:
                # Gün hücresine tıkla (scrollIntoView yok — sayfa kaymasın)
                driver.execute_script("arguments[0].click();", hucre)
                clicked = True
                break
        
        if not clicked:
            print(f"Uyarı: Takvimde {gun} günü bulunamadı, manuel yazma deneniyor...", flush=True)
            driver.execute_script("arguments[0].removeAttribute('readonly'); arguments[0].value = '';", tarih_input)
            tarih_input.send_keys(TARIH)
            tarih_input.send_keys(Keys.ENTER)
            
        time.sleep(1)
        
        # ===== TARİH DOĞRULAMA =====
        # Input alanındaki değeri oku ve hedef tarihle karşılaştır
        secilen_tarih = driver.execute_script("return arguments[0].value;", tarih_input).strip()
        print(f"Tarih doğrulama — Hedef: {TARIH} | Seçilen: {secilen_tarih}", flush=True)
        
        if secilen_tarih == TARIH:
            print(f"✅ Tarih doğru seçildi: {secilen_tarih}", flush=True)
        else:
            print(f"⚠️ Tarih uyuşmuyor! Hedef: {TARIH}, Seçilen: {secilen_tarih}. Düzeltiliyor...", flush=True)
            # JS ile doğrudan tarihi yaz ve change event tetikle
            driver.execute_script("""
                var input = arguments[0];
                var nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                    window.HTMLInputElement.prototype, 'value').set;
                nativeInputValueSetter.call(input, arguments[1]);
                input.dispatchEvent(new Event('input', { bubbles: true }));
                input.dispatchEvent(new Event('change', { bubbles: true }));
            """, tarih_input, TARIH)
            time.sleep(0.5)
            
            # Düzeltme sonrası tekrar kontrol
            secilen_tarih2 = driver.execute_script("return arguments[0].value;", tarih_input).strip()
            if secilen_tarih2 == TARIH:
                print(f"✅ Tarih düzeltildi: {secilen_tarih2}", flush=True)
            else:
                # Son çare: readonly kaldır, temizle, yaz
                print(f"⚠️ Hâlâ uyuşmuyor ({secilen_tarih2}), son çare deneniyor...", flush=True)
                driver.execute_script("arguments[0].removeAttribute('readonly'); arguments[0].value = '';", tarih_input)
                tarih_input.clear()
                tarih_input.send_keys(TARIH)
                tarih_input.send_keys(Keys.TAB)
                time.sleep(0.5)
                son_tarih = driver.execute_script("return arguments[0].value;", tarih_input).strip()
                print(f"Son kontrol — Seçilen: {son_tarih}", flush=True)
        # ===== TARİH DOĞRULAMA SONU =====
        
        time.sleep(1)
    except Exception as e:
        print(f"Tarih girilirken hata oluştu: {e}", flush=True)

    # Sayfayı en üste kaydır (tarih seçimi sırasında kayma olmuş olabilir)
    driver.execute_script("window.scrollTo(0, 0);")
    time.sleep(0.5)
    
    # Ara butonu
    try:
        # Seçimlerin oturması için biraz daha bekleyelim
        time.sleep(1)
        
        # Butonun yüklenmesini bekle
        ara_btn = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#searchSeferButton, .btnSeferSearch")))
        
        # Sayfayı butona kaydır ve JS ile tıkla (en güvenli yöntem)
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", ara_btn)
        time.sleep(0.5)
        
        # Tıklamadan önce sayfa durumunu kontrol et (isteğe bağlı)
        driver.execute_script("arguments[0].click();", ara_btn)
        print("Sefer arama butonuna tıklandı.", flush=True)
        
        # Sonuçların gelmesi için kısa bir bekleme
        time.sleep(2)
        
        # Eğer hala aynı sayfadaysak ve hata mesajı varsa yazdıralım
        try:
            error_msg = driver.find_element(By.CSS_SELECTOR, ".invalid-feedback, .alert, .toast-message").text
            if error_msg:
                print(f"Uyarı: Sitede bir hata mesajı görünüyor: {error_msg}", flush=True)
        except Exception:
            pass
            
    except Exception as e:
        print(f"Ara butonuna tıklanırken hata oluştu: {e}", flush=True)
    
    print("Sefer aranıyor...", flush=True)

def bilet_kontrol_et_ve_sec(driver, wait):
    try:
        # Seferlerin veya hata/uyarı mesajlarının yüklenmesini bekle
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".cardArea, .seferItem, .seferSira, tr.seferSira, .alert, .toast-message, .invalid-feedback, .popover-body")))
        
        # Sayfada hata/uyarı mesajı var mı kontrol et
        error_elements = driver.find_elements(By.CSS_SELECTOR, ".invalid-feedback, .alert, .toast-message, .popover-body")
        for err in error_elements:
            if err.is_displayed() and err.text.strip():
                print(f"⚠️ Sitede dogrulama veya sistem hatasi tespit edildi: {err.text.strip()}", flush=True)
                return False

        print("Sefer listesi yuklendi. Hedef sefer araniyor...", flush=True)
        
        found = False
        attempts = 0
        while not found and attempts < 15: # 15 kez aşağı kaydırma denemesi
            # Sayfadaki tüm satırları/kartları tara
            # TCDD'de seferler genellikle card-body veya cardArea içindedir
            elements = driver.find_elements(By.CSS_SELECTOR, ".cardArea, .card, .seferItem, .seferSira, tr.seferSira")
            
            for el in elements:
                try:
                    if HEDEF_SEFER_SAATI in el.text:
                        print(f"Hedef sefer ({HEDEF_SEFER_SAATI}) bulundu! Odaklanılıyor...", flush=True)
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
                        time.sleep(1)
                        # Karta tıkla (detayları açmak için)
                        driver.execute_script("arguments[0].click();", el)
                        found = True
                        break
                except:
                    continue
            
            if found:
                break
                
            # Bulunamadıysa aşağı kaydır
            print("Sefer henüz görünür değil, aşağı kaydırılıyor...", flush=True)
            driver.execute_script("window.scrollBy(0, 600);")
            time.sleep(1.5)
            attempts += 1
        
        if not found:
            print(f"{HEDEF_SEFER_SAATI} saatli sefer listede bulunamadı.", flush=True)
            return False

        # Ekonomi butonunu bul (Detaylar açıldıktan sonra görünür olur)
        # Detayları açmak için karta tıklıyoruz
        time.sleep(1)
        try:
            # Hedef sefer kartını bul
            target_card = driver.find_element(By.XPATH, f"//*[contains(text(), '{HEDEF_SEFER_SAATI}')]/ancestor::*[contains(@class, 'card')]")
            
            # Kartın içindeki ok işaretini (expansion trigger) bulmaya çalış
            # Vuetify'da bu genellikle v-icon mdi-chevron-down'dır
            try:
                arrow = target_card.find_element(By.CSS_SELECTOR, ".v-icon, i, [class*='chevron'], [class*='arrow']")
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", arrow)
                time.sleep(0.5)
                driver.execute_script("arguments[0].click();", arrow)
                print("Sefer detay okuna tıklandı.", flush=True)
            except:
                # Ok bulunamazsa fiyat veya koltuk simgesine tıkla
                trigger = target_card.find_element(By.XPATH, ".//*[contains(text(), '₺') or contains(text(), '🪑')]")
                driver.execute_script("arguments[0].click();", trigger)
                print("Sefer fiyat/koltuk alanına tıklandı.", flush=True)
        except Exception as e:
            print(f"Kart genişletilirken hata: {e}", flush=True)

        time.sleep(2.5) # Genişleme için yeterli süre
        try:
            # ===============================================================
            # EKONOMİ DOLU/BOŞ KONTROLÜ
            # Dolu: button.btnTicketType.disabled (class içinde "disabled" var)
            # Boş:  button.btnTicketType.active  (class içinde "active" var)
            # ===============================================================
            ekonomi_dolu = False
            try:
                ekonomi_btns = driver.find_elements(By.CSS_SELECTOR, "button.btnTicketType")
                for eb in ekonomi_btns:
                    btn_text = eb.text.strip().upper()
                    if "EKONOM" in btn_text:
                        btn_class = eb.get_attribute("class") or ""
                        if "disabled" in btn_class:
                            print(f"⚠️ EKONOMİ DOLU! (class: {btn_class})", flush=True)
                            ekonomi_dolu = True
                        elif "active" in btn_class:
                            print(f"✅ Ekonomi müsait! (class: {btn_class})", flush=True)
                        break
            except Exception as ek_err:
                print(f"Ekonomi kontrol hatası: {ek_err}", flush=True)
            
            if ekonomi_dolu:
                print(f"Ekonomi dolu. {YENILEME_SURESI} saniye sonra sayfa yenilenecek...", flush=True)
                return "EKONOMI_DOLU"
            # ===============================================================

            # Önce 'Seçin' var mı kontrol et
            try:
                btns = driver.find_elements(By.XPATH, "//button[contains(., 'Seçin')]")
                for b in btns:
                    if b.is_displayed():
                        driver.execute_script("arguments[0].click();", b)
                        print("Seçin butonuna tıklandı.", flush=True)
                        break
            except:
                pass
            
            time.sleep(3)

            # "Devam Et" butonunu sadece button veya a tag'lerinde ara
            devam_et = wait.until(EC.element_to_be_clickable((By.XPATH,
                "//button[normalize-space(.)='Devam Et' or contains(text(),'Devam')] | "
                "//a[normalize-space(.)='Devam Et' or contains(text(),'Devam')]"
            )))
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", devam_et)
            time.sleep(0.5)
            driver.execute_script("arguments[0].click();", devam_et)
            print("Devam et butonuna tıklandı.", flush=True)
            time.sleep(3)

            # Koltuk haritası sayfası yüklendi mi kontrol et (vagon sekmesi görünüyor mu?)
            # Eğer vagon sekmesi varsa direkt koltuk seçimine geç
            vagon_check = driver.find_elements(By.XPATH,
                "//*[contains(translate(text(), 'VAGON', 'vagon'), 'vagon')]")
            if vagon_check:
                print("Koltuk haritası sayfası açıldı, ekonomi seçimi atlanıyor.", flush=True)
                return True

            # Ekonomi / Pullman sınıf seçimi — sadece button veya div/span tıklanabilir elementlerde ara
            try:
                ekonomi_btn = wait.until(EC.element_to_be_clickable((By.XPATH,
                    "(//button[contains(translate(.,'EKONOMİPULLMAN','ekonomipullman'),'ekonomi') or "
                    "contains(translate(.,'EKONOMİPULLMAN','ekonomipullman'),'pullman')]"
                    " | //div[contains(@class,'seatType') or contains(@class,'seat-type') or contains(@class,'classBtn')]"
                    "[contains(translate(.,'EKONOMİPULLMAN','ekonomipullman'),'ekonomi') or "
                    "contains(translate(.,'EKONOMİPULLMAN','ekonomipullman'),'pullman')])[1]"
                )))
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", ekonomi_btn)
                time.sleep(0.5)
                btn_clean_text = ekonomi_btn.text.encode('ascii', 'ignore').decode('ascii')
                print(f"Sınıf seçiliyor: {btn_clean_text}", flush=True)
                driver.execute_script("arguments[0].click();", ekonomi_btn)
                time.sleep(2)
            except Exception as ek:
                print(f"Ekonomi butonu bulunamadı (atlanıyor): {str(ek)[:80]}", flush=True)

            # Son "Seçin" / "Devam Et" butonu
            try:
                son_btn = wait.until(EC.element_to_be_clickable((By.XPATH,
                    "//button[contains(normalize-space(.),'Seçin') or "
                    "contains(normalize-space(.),'Devam')]"
                )))
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", son_btn)
                time.sleep(0.5)
                driver.execute_script("arguments[0].click();", son_btn)
                print("Seçim onaylandı. Koltuk seçimine geçiliyor...", flush=True)
            except Exception as sb:
                print(f"Son buton bulunamadı: {str(sb)[:80]}", flush=True)

            return True

        except Exception as e:
            # Hata mesajındaki encoding sorununu önle
            safe_error = str(e).encode('ascii', 'ignore').decode('ascii')
            print(f"Sefer detayları açıldı ancak butonlar bulunamadı veya bir hata oluştu: {safe_error}", flush=True)
            try:
                driver.save_screenshot("hata_butonlar_bulunamadi.png")
            except:
                pass
            return False

    except TimeoutException:
        print(f"Seferler yüklenemedi (Zaman aşımı). {YENILEME_SURESI} saniye sonra tekrar denenecek...", flush=True)
        try:
            driver.save_screenshot("hata_sefer_yuklenemedi.png")
        except:
            pass
        return False

def vagon_ve_koltuk_sec(driver, wait):
    """Tüm vagonları tarayarak boş ekonomi koltuğu arar,
    bulduğunda tıklar ve cinsiyet seçimini yapar."""
    print("Vagon ve koltuk seçimi bekleniyor...", flush=True)
    import re
    from selenium.webdriver.common.action_chains import ActionChains
    try:
        time.sleep(5)

        # Tüm vagon butonlarını bul
        vagon_butonlari = driver.find_elements(
            By.CSS_SELECTOR, "button.btn.btnWagon, button.btnWagon, .btnWagon")
        print(f"btnWagon ile bulunan vagon sayısı: {len(vagon_butonlari)}", flush=True)
        for i, vb in enumerate(vagon_butonlari):
            try:
                safe_txt = vb.text.strip().encode('ascii', 'ignore').decode('ascii')
                print(f"  [{i}] '{safe_txt[:60]}'", flush=True)
            except:
                pass

        # Kafeterya olmayan ve en az 1 boş koltuğu olan vagonları bul
        # NOT: Business koltuklar img alt filtresiyle zaten atlanıyor
        vagon_indexleri = driver.execute_script("""
            var btns = document.querySelectorAll(
                'button.btn.btnWagon, button.btnWagon, .btnWagon');
            var result = [];
            for (var i = 0; i < btns.length; i++) {
                var btn = btns[i];
                var btnTxt = (btn.innerText || btn.textContent || '').toLowerCase();
                
                // Kafeterya atla
                if (btnTxt.indexOf('kafeterya') !== -1) continue;
                
                // En az 1 boş koltuk olmalı (sayı + "bo" kalıbı)
                var match = btnTxt.match(/(\\d+)\\s*bo/);
                if (!match) continue;  // Boş koltuk bilgisi yoksa atla
                if (parseInt(match[1]) === 0) continue;  // 0 boş koltuk, atla
                
                result.push(i);
            }
            return result;
        """)

        print(f"Taranacak vagon indexleri: {vagon_indexleri}", flush=True)

        koltuk_secildi = False

        # ----------------------------------------------------------------
        # TÜM VAGONLARI TARA — boş ekonomi koltuğu bulana kadar
        # ----------------------------------------------------------------
        for v_idx in (vagon_indexleri or []):
            vagon_butonlari2 = driver.find_elements(
                By.CSS_SELECTOR, "button.btn.btnWagon, button.btnWagon, .btnWagon")
            if v_idx >= len(vagon_butonlari2):
                continue
            
            vb = vagon_butonlari2[v_idx]
            safe_txt = vb.text.strip().encode('ascii', 'ignore').decode('ascii')
            print(f"\nVagon [{v_idx}] deneniyor: {safe_txt[:60]}", flush=True)
            
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", vb)
            time.sleep(0.3)
            driver.execute_script("arguments[0].click();", vb)
            time.sleep(3)

            # Bu vagonda boş ekonomi koltuğu ara
            hedef_koltuk = driver.execute_script("""
            let seats = document.querySelectorAll('div.seatMapClick:not(.notSaleable)');
            for (let seat of seats) {
                let seatId = seat.id || '';
                if (!seatId.startsWith('wagonTooltip')) continue;
                if (seat.offsetWidth <= 0 || seat.offsetHeight <= 0) continue;
                
                let img = seat.querySelector('img');
                if (!img) continue;
                let altText = (img.alt || '').toUpperCase();
                if (!altText.includes('EKONOM')) continue;
                
                let imgSrc = img.src || '';
                if (imgSrc.includes('CXBIWXMAAAsTAAA')) continue;
                
                return seat;
            }
            return null;
            """)

            if hedef_koltuk:
                try:
                    koltuk_no = driver.execute_script("""
                        let sn = arguments[0].querySelector('.seatNumber');
                        return sn ? sn.innerText.trim() : arguments[0].innerText.trim();
                    """, hedef_koltuk)
                    print(f"Boş EKONOMİ koltuğu bulundu: [{koltuk_no}] — Tıklanıyor...", flush=True)
                    
                    driver.execute_script("arguments[0].scrollIntoView({block:'center', inline:'center'});", hedef_koltuk)
                    time.sleep(0.5)
                    
                    actions = ActionChains(driver)
                    actions.move_to_element(hedef_koltuk).pause(0.3).click().perform()
                    time.sleep(1)
                    
                    # Cinsiyet popup kontrolü
                    popup_acildi = driver.execute_script("""
                        let genderImgs = document.querySelectorAll('button.popoverBtn img[src*="gender-"]');
                        for (let img of genderImgs) {
                            if (img.offsetWidth > 0 && img.offsetHeight > 0) return true;
                        }
                        return false;
                    """)
                    
                    if popup_acildi:
                        print("Cinsiyet popup'ı açıldı ✅", flush=True)
                        koltuk_secildi = True
                    else:
                        print("Popup açılmadı, JS ile tekrar tıklanıyor...", flush=True)
                        driver.execute_script("arguments[0].click();", hedef_koltuk)
                        time.sleep(2)
                        koltuk_secildi = True
                    
                    break  # Koltuk bulundu, vagon döngüsünden çık
                    
                except Exception as e:
                    print(f"Koltuk tıklama hatası: {e}", flush=True)
                    continue  # Sonraki vagonu dene
            else:
                print(f"Vagon [{v_idx}] — boş ekonomi koltuğu yok, sonraki vagona geçiliyor...", flush=True)

        # Hiçbir vagonda boş ekonomi koltuğu bulunamadıysa
        if not koltuk_secildi:
            print("⚠️ Hiçbir vagonda boş ekonomi koltuğu bulunamadı! Sefer listesine geri dönülüyor...", flush=True)
            driver.back()
            time.sleep(2)
            return "KOLTUK_YOK"


        # ----------------------------------------------------------------
        # 3) CİNSİYET SEÇİMİ
        # ----------------------------------------------------------------
        print(f"Cinsiyet seçimi başlıyor: {CINSIYET}", flush=True)

        try:
            time.sleep(2)  # Popover animasyonu için bekleme
            
            # TCDD popover cinsiyet butonları:
            #   Erkek: button.popoverBtn > img[src*="gender-man"]
            #   Kadın: button.popoverBtn > img[src*="gender-women"]
            if CINSIYET.upper() == "ERKEK":
                css = "button.popoverBtn img[src*='gender-man']"
            else:
                css = "button.popoverBtn img[src*='gender-women']"
            
            # Önce img elementini bul, sonra parent button'a tıkla
            cinsiyet_img = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, css)))
            cinsiyet_btn = cinsiyet_img.find_element(By.XPATH, "./..")  # parent button
            
            # DOĞRUDAN JS CLICK — scrollIntoView veya ActionChains kullanmıyoruz
            # çünkü popover, fare hareketiyle veya sayfa kaydırmayla kapanıyor!
            driver.execute_script("arguments[0].click();", cinsiyet_btn)
            
            print("Cinsiyet seçildi ✅", flush=True)
            return True

        except Exception as e:
            print(f"Cinsiyet CSS ile bulunamadı, JS ile deneniyor... ({e})", flush=True)
            
            # Fallback: JS ile doğrudan tıkla
            try:
                if CINSIYET.upper() == "ERKEK":
                    src_keyword = "gender-man"
                else:
                    src_keyword = "gender-women"
                    
                result = driver.execute_script(f"""
                    let imgs = document.querySelectorAll('button.popoverBtn img');
                    for (let img of imgs) {{
                        if (img.src && img.src.includes('{src_keyword}') && img.offsetWidth > 0) {{
                            let btn = img.closest('button');
                            if (btn) {{
                                btn.click();
                                return 'OK';
                            }}
                        }}
                    }}
                    return 'FAIL';
                """)
                
                if result == "OK":
                    print("Cinsiyet seçildi ✅ (JS ile)", flush=True)
                    return True
                else:
                    print("Cinsiyet butonları bulunamadı! ❌", flush=True)
            except Exception as e2:
                print(f"Alternatif yöntem de başarısız oldu ❌: {e2}", flush=True)
                
            return False


    except Exception as e:
        safe_error = str(e).encode('ascii', 'ignore').decode('ascii')
        print(f"Vagon/Koltuk se\u00e7imi hatas\u0131: {safe_error}", flush=True)
        try:
            driver.save_screenshot("hata_koltuk_secimi.png")
        except:
            pass
        return False


def main():
    driver = setup_driver()
    wait = WebDriverWait(driver, 30)
    
    while True:
        try:
            arama_yap(driver, wait)
            
            while True:
                basarili = bilet_kontrol_et_ve_sec(driver, wait)
                
                if basarili == "EKONOMI_DOLU":
                    # Ekonomi dolu — sadece sayfayı yenile, anasayfaya gitme
                    print("2 saniye bekleniyor (sayfa yenilenecek)...", flush=True)
                    time.sleep(2)
                    driver.refresh()
                    time.sleep(3)  # Sayfanın yüklenmesini bekle
                    continue  # İç döngüde kal, tekrar kontrol et
                elif basarili:
                    koltuk_sonuc = vagon_ve_koltuk_sec(driver, wait)
                    if koltuk_sonuc == "KOLTUK_YOK":
                        # Hiçbir vagonda boş ekonomi koltuğu yok — sefer listesine geri dönüldü
                        print("2 saniye bekleniyor (sefer listesi yenilenecek)...", flush=True)
                        time.sleep(2)
                        driver.refresh()
                        time.sleep(3)
                        continue  # İç döngüde kal, tekrar kontrol et
                    elif koltuk_sonuc:
                        print("\n🎉 İşlem başarıyla tamamlandı! 🎉", flush=True)
                        # Tarayıcıyı görünür yap
                        try:
                            driver.maximize_window()
                        except:
                            pass
                        
                        while True:
                            time.sleep(60)
                    else:
                        print("Sefer seçildi ancak uygun koltuk bulunamadı. Yeniden deneniyor...", flush=True)
                        break  # İç döngüden çık, dış döngüde arama_yap tekrar çalışsın
                else:
                    break  # İç döngüden çık, dış döngüde arama_yap tekrar çalışsın
            
            # Eğer başarısız olduysa veya koltuk bulunamadıysa bekle ve en baştan (arama dahil) başla
            print(f"{YENILEME_SURESI} saniye bekleniyor...", flush=True)
            time.sleep(YENILEME_SURESI)
            driver.get("https://ebilet.tcddtasimacilik.gov.tr/") # Formu temizlemek için ana sayfaya dön
            
        except Exception as e:
            print(f"Bir hata oluştu: {e}. Yeniden başlatılıyor...", flush=True)
            time.sleep(YENILEME_SURESI)
            try:
                driver.get("https://ebilet.tcddtasimacilik.gov.tr/")
            except:
                pass

if __name__ == "__main__":
    main()
