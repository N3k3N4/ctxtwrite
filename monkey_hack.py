import tkinter as tk
from tkinter import messagebox
from pathlib import Path
import threading
import time
import mss
import numpy as np
from PIL import Image
import pytesseract
import re
import sys

# ─────────────────────────────
# CONFIGURATION
# ─────────────────────────────
CAPTURE_INTERVAL = 3  # secondes
MONITOR = {"top": 0, "left": 0, "width": 1280, "height": 720}  # capture zone
OUTPUT_DIR = Path.home() / "Images"
OUTPUT_DIR.mkdir(exist_ok=True)

# ─────────────────────────────
# UTILS
# ─────────────────────────────
textes_detectes: set[str] = set()
REGEX_VALID = re.compile(r"[a-zA-Z0-9]")

def ocr_grands_textes(image_pil, seuil_hauteur=30):
    """Renvoie les nouveaux textes grands non encore vus."""
    data = pytesseract.image_to_data(image_pil, output_type=pytesseract.Output.DICT, lang="eng")
    nouveaux = []
    for i in range(len(data["text"])):
        txt = data["text"][i].strip()
        conf = int(data["conf"][i])
        h = int(data["height"][i])
        if txt and txt not in textes_detectes and conf > 50 and h >= seuil_hauteur:
            if REGEX_VALID.search(txt):
                textes_detectes.add(txt)
                nouveaux.append(txt)
    return nouveaux

def redimensionner(image_pil, largeur_max=800):
    """Redimensionne l'image tout en conservant le ratio."""
    largeur, hauteur = image_pil.size
    if largeur > largeur_max:
        ratio = largeur_max / largeur
        nouvelle_hauteur = int(hauteur * ratio)
        return image_pil.resize((largeur_max, nouvelle_hauteur), Image.LANCZOS)
    return image_pil

# ─────────────────────────────
# THREAD DE CAPTURE
# ─────────────────────────────
class CaptureOCRThread(threading.Thread):
    def __init__(self, afficher_callback):
        super().__init__(daemon=True)
        self.afficher_callback = afficher_callback
        self.stop_event = threading.Event()

    def run(self):
        with mss.mss() as sct:
            while not self.stop_event.is_set():
                start = time.time()

                # Capture
                shot = sct.grab(MONITOR)
                img_np = np.array(shot)  # BGRA
                img_rgb = img_np[:, :, :3]  # BGR

                # Conversion en PIL et redimensionnement
                image_pil = Image.fromarray(img_rgb)
                image_pil = redimensionner(image_pil)

                # Enregistrer capture si besoin
                timestamp = int(time.time())
                img_path = OUTPUT_DIR / f"capture_{timestamp}.png"
                image_pil.save(img_path)

                # OCR
                nouveaux = ocr_grands_textes(image_pil)
                if nouveaux:
                    self.afficher_callback("\n".join(nouveaux) + "\n")

                # Supprimer image si inutile (optionnel)
                try:
                    img_path.unlink()
                except Exception:
                    pass

                # Pause entre les captures
                elapsed = time.time() - start
                if elapsed < CAPTURE_INTERVAL:
                    time.sleep(CAPTURE_INTERVAL - elapsed)

    def stop(self):
        self.stop_event.set()

# ─────────────────────────────
# INTERFACE UTILISATEUR
# ─────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("OCR Capture Automatique")
        self.geometry("500x300")
        self.resizable(False, False)

        self.zone_texte = tk.Text(self, height=10, wrap="word")
        self.zone_texte.pack(padx=10, pady=10, fill="both", expand=True)

        frame_btn = tk.Frame(self)
        frame_btn.pack(pady=(0, 10))

        self.btn_start = tk.Button(frame_btn, text="Lancer", width=15, command=self.lancer_capture)
        self.btn_start.pack(side="left", padx=10)

        self.btn_stop = tk.Button(frame_btn, text="Arrêter", width=15, state="disabled", command=self.arreter_capture)
        self.btn_stop.pack(side="left", padx=10)

        self.capture_thread: CaptureOCRThread | None = None
        self.protocol("WM_DELETE_WINDOW", self.fermer)

    def lancer_capture(self):
        if not self.capture_thread or not self.capture_thread.is_alive():
            self.capture_thread = CaptureOCRThread(self.ajouter_texte)
            self.capture_thread.start()
            self.zone_texte.insert(tk.END, "→ Capture automatique lancée...\n")
            self.btn_start.config(state="disabled")
            self.btn_stop.config(state="normal")

    def arreter_capture(self):
        if self.capture_thread:
            self.capture_thread.stop()
            self.capture_thread = None
            self.zone_texte.insert(tk.END, "→ Capture arrêtée.\n")
            self.btn_start.config(state="normal")
            self.btn_stop.config(state="disabled")

    def ajouter_texte(self, txt: str):
        self.after(0, lambda: self.zone_texte.insert(tk.END, txt))

    def fermer(self):
        if self.capture_thread:
            self.capture_thread.stop()
        self.destroy()
        sys.exit()

# ─────────────────────────────
if __name__ == "__main__":
    app = App()
    app.mainloop()
