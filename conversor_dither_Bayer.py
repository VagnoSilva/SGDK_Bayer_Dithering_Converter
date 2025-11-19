#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
converte16_bayer_fixed.py
Converte imagens para paleta 16 entradas (1 transparente + 15 cores) com
ordered Bayer dithering (4x4 ou 8x8) no espaço 9-bit (RGB 3-3-3).

Uso:
    python converte16_bayer_fixed.py
"""

import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
import numpy as np
from collections import Counter
import os

# -------- PALETA MEGA DRIVE (512 cores 3-3-3 bits) --------
palette_hex = [
    "000000", "002400", "004800", "006c00", "009000", "00b400", "00d800", "00ff00",
    "240000", "242400", "244800", "246c00", "249000", "24b400", "24d800", "24ff00",
    "480000", "482400", "484800", "486c00", "489000", "48b400", "48d800", "48ff00",
    "6c0000", "6c2400", "6c4800", "6c6c00", "6c9000", "6cb400", "6cd800", "6cff00",
    "900000", "902400", "904800", "906c00", "909000", "90b400", "90d800", "90ff00",
    "b40000", "b42400", "b44800", "b46c00", "b49000", "b4b400", "b4d800", "b4ff00",
    "d80000", "d82400", "d84800", "d86c00", "d89000", "d8b400", "d8d800", "d8ff00",
    "ff0000", "ff2400", "ff4800", "ff6c00", "ff9000", "ffb400", "ffd800", "ffff00",
    "000024", "002424", "004824", "006c24", "009024", "00b424", "00d824", "00ff24",
    "240024", "242424", "244824", "246c24", "249024", "24b424", "24d824", "24ff24",
    "480024", "482424", "484824", "486c24", "489024", "48b424", "48d824", "48ff24",
    "6c0024", "6c2424", "6c4824", "6c6c24", "6c9024", "6cb424", "6cd824", "6cff24",
    "900024", "902424", "904824", "906c24", "909024", "90b424", "90d824", "90ff24",
    "b40024", "b42424", "b44824", "b46c24", "b49024", "b4b424", "b4d824", "b4ff24",
    "d80024", "d82424", "d84824", "d86c24", "d89024", "d8b424", "d8d824", "d8ff24",
    "ff0024", "ff2424", "ff4824", "ff6c24", "ff9024", "ffb424", "ffd824", "ffff24",
    "000048", "002448", "004848", "006c48", "009048", "00b448", "00d848", "00ff48",
    "240048", "242448", "244848", "246c48", "249048", "24b448", "24d848", "24ff48",
    "480048", "482448", "484848", "486c48", "489048", "48b448", "48d848", "48ff48",
    "6c0048", "6c2448", "6c4848", "6c6c48", "6c9048", "6cb448", "6cd848", "6cff48",
    "900048", "902448", "904848", "906c48", "909048", "90b448", "90d848", "90ff48",
    "b40048", "b42448", "b44848", "b46c48", "b49048", "b4b448", "b4d848", "b4ff48",
    "d80048", "d82448", "d84848", "d86c48", "d89048", "d8b448", "d8d848", "d8ff48",
    "ff0048", "ff2448", "ff4848", "ff6c48", "ff9048", "ffb448", "ffd848", "ffff48",
    "00006c", "00246c", "00486c", "006c6c", "00906c", "00b46c", "00d86c", "00ff6c",
    "24006c", "24246c", "24486c", "246c6c", "24906c", "24b46c", "24d86c", "24ff6c",
    "48006c", "48246c", "48486c", "486c6c", "48906c", "48b46c", "48d86c", "48ff6c",
    "6c006c", "6c246c", "6c486c", "6c6c6c", "6c906c", "6cb46c", "6cd86c", "6cff6c",
    "90006c", "90246c", "90486c", "906c6c", "90906c", "90b46c", "90d86c", "90ff6c",
    "b4006c", "b4246c", "b4486c", "b46c6c", "b4906c", "b4b46c", "b4d86c", "b4ff6c",
    "d8006c", "d8246c", "d8486c", "d86c6c", "d8906c", "d8b46c", "d8d86c", "d8ff6c",
    "ff006c", "ff246c", "ff486c", "ff6c6c", "ff906c", "ffb46c", "ffd86c", "ffff6c",
    "000090", "002490", "004890", "006c90", "009090", "00b490", "00d890", "00ff90",
    "240090", "242490", "244890", "246c90", "249090", "24b490", "24d890", "24ff90",
    "480090", "482490", "484890", "486c90", "489090", "48b490", "48d890", "48ff90",
    "6c0090", "6c2490", "6c4890", "6c6c90", "6c9090", "6cb490", "6cd890", "6cff90",
    "900090", "902490", "904890", "906c90", "909090", "90b490", "90d890", "90ff90",
    "b40090", "b42490", "b44890", "b46c90", "b49090", "b4b490", "b4d890", "b4ff90",
    "d80090", "d82490", "d84890", "d86c90", "d89090", "d8b490", "d8d890", "d8ff90",
    "ff0090", "ff2490", "ff4890", "ff6c90", "ff9090", "ffb490", "ffd890", "ffff90",
    "0000b4", "0024b4", "0048b4", "006cb4", "0090b4", "00b4b4", "00d8b4", "00ffb4",
    "2400b4", "2424b4", "2448b4", "246cb4", "2490b4", "24b4b4", "24d8b4", "24ffb4",
    "4800b4", "4824b4", "4848b4", "486cb4", "4890b4", "48b4b4", "48d8b4", "48ffb4",
    "6c00b4", "6c24b4", "6c48b4", "6c6cb4", "6c90b4", "6cb4b4", "6cd8b4", "6cffb4",
    "9000b4", "9024b4", "9048b4", "906cb4", "9090b4", "90b4b4", "90d8b4", "90ffb4",
    "b400b4", "b424b4", "b448b4", "b46cb4", "b490b4", "b4b4b4", "b4d8b4", "b4ffb4",
    "d800b4", "d824b4", "d848b4", "d86cb4", "d890b4", "d8b4b4", "d8d8b4", "d8ffb4",
    "ff00b4", "ff24b4", "ff48b4", "ff6cb4", "ff90b4", "ffb4b4", "ffd8b4", "ffffb4",
    "0000d8", "0024d8", "0048d8", "006cd8", "0090d8", "00b4d8", "00d8d8", "00ffd8",
    "2400d8", "2424d8", "2448d8", "246cd8", "2490d8", "24b4d8", "24d8d8", "24ffd8",
    "4800d8", "4824d8", "4848d8", "486cd8", "4890d8", "48b4d8", "48d8d8", "48ffd8",
    "6c00d8", "6c24d8", "6c48d8", "6c6cd8", "6c90d8", "6cb4d8", "6cd8d8", "6cffd8",
    "9000d8", "9024d8", "9048d8", "906cd8", "9090d8", "90b4d8", "90d8d8", "90ffd8",
    "b400d8", "b424d8", "b448d8", "b46cd8", "b490d8", "b4b4d8", "b4d8d8", "b4ffd8",
    "d800d8", "d824d8", "d848d8", "d86cd8", "d890d8", "d8b4d8", "d8d8d8", "d8ffd8",
    "ff00d8", "ff24d8", "ff48d8", "ff6cd8", "ff90d8", "ffb4d8", "ffd8d8", "ffffd8",
    "0000ff", "0024ff", "0048ff", "006cff", "0090ff", "00b4ff", "00d8ff", "00ffff",
    "2400ff", "2424ff", "2448ff", "246cff", "2490ff", "24b4ff", "24d8ff", "24ffff",
    "4800ff", "4824ff", "4848ff", "486cff", "4890ff", "48b4ff", "48d8ff", "48ffff",
    "6c00ff", "6c24ff", "6c48ff", "6c6cff", "6c90ff", "6cb4ff", "6cd8ff", "6cffff",
    "9000ff", "9024ff", "9048ff", "906cff", "9090ff", "90b4ff", "90d8ff", "90ffff",
    "b400ff", "b424ff", "b448ff", "b46cff", "b490ff", "b4b4ff", "b4d8ff", "b4ffff",
    "d800ff", "d824ff", "d848ff", "d86cff", "d890ff", "d8b4ff", "d8d8ff", "d8ffff",
    "ff00ff", "ff24ff", "ff48ff", "ff6cff", "ff90ff", "ffb4ff", "ffd8ff", "ffffff"
]

# Converte lista hex para array de níveis 0..7 por canal
MD_PALETTE_3BIT = []
for hx in palette_hex:
    r = int(hx[0:2], 16)
    g = int(hx[2:4], 16)
    b = int(hx[4:6], 16)
    MD_PALETTE_3BIT.append((
        round(r/255*7),
        round(g/255*7),
        round(b/255*7)
    ))
MD_PALETTE_3BIT = np.array(MD_PALETTE_3BIT, dtype=np.int16)




# -------------------------
# Bayer matrices
# -------------------------
BAYER_4x4 = np.array([
    [0,  8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5]
], dtype=np.float32) / 16.0  # normalized 0..1

BAYER_8x8 = np.array([
    [ 0,48,12,60, 3,51,15,63],
    [32,16,44,28,35,19,47,31],
    [ 8,56, 4,52,11,59, 7,55],
    [40,24,36,20,43,27,39,23],
    [ 2,50,14,62, 1,49,13,61],
    [34,18,46,30,33,17,45,29],
    [10,58, 6,54, 9,57, 5,53],
    [42,26,38,22,41,25,37,21]
], dtype=np.float32) / 64.0  # normalized 0..1

# -------------------------
# Helpers
# -------------------------
def to_3bit_level_array(arr):
    """Map arr (0..255) -> levels 0..7 (int)"""
    return np.clip(np.round((arr.astype(np.float32) / 255.0) * 7.0).astype(int), 0, 7)

def from_3bit_to_255(levels):
    """Map levels 0..7 -> 0..255"""
    return np.round((levels.astype(np.float32) / 7.0) * 255.0).astype(np.uint8)

def apply_ordered_bayer_9bit(img_rgb, matrix, strength=1.0):
    """
    img_rgb: PIL RGB image (0..255)
    matrix: Bayer matrix normalized 0..1
    strength: multiplier for threshold effect (float, 0..~3)
    Returns PIL RGB image where each channel is quantized to 3-bit (0..7 -> scaled to 0..255)
    with ordered dithering applied.
    """
    arr = np.array(img_rgb).astype(np.float32) / 255.0  # 0..1
    h, w, _ = arr.shape
    mh, mw = matrix.shape

    # apply threshold per-pixel per-channel
    # formula: value*8 + (matrix-0.5)*strength  => floor -> level 0..7
    out_levels = np.zeros((h, w, 3), dtype=np.int32)
    for y in range(h):
        my = y % mh
        for x in range(w):
            mx = x % mw
            threshold = (matrix[my, mx] - 0.5) * strength  # centered at 0
            v = arr[y, x] * 8.0 + threshold
            lv = np.floor(v).astype(int)
            lv = np.clip(lv, 0, 7)
            out_levels[y, x] = lv
    out_rgb = from_3bit_to_255(out_levels)
    return Image.fromarray(out_rgb, mode="RGB")

def build_top15_palette_from_dithered(img_rgb):
    """
    Obtém as 15 cores mais frequentes da imagem ditherizada,
    e retorna EXATAMENTE as cores RGB da tabela palette_hex do Mega Drive
    (sem conversão 0..7*36).
    """
    arr = np.array(img_rgb, dtype=np.uint8)
    levels = to_3bit_level_array(arr)  # 0..7
    flat = levels.reshape(-1, 3)
    tuples = [tuple(p) for p in flat]
    from collections import Counter
    freq = Counter(tuples)

    # pega 30 mais frequentes como candidatos
    candidates = [k for k,_ in freq.most_common(30)]
    selected = []
    selected_indices = []

    for (r,g,b) in candidates:
        dif = MD_PALETTE_3BIT - np.array([r,g,b], dtype=np.int16)
        dist = np.sum(dif*dif, axis=1)
        idx = int(np.argmin(dist))          # índice DENTRO DA palette_hex
        if idx not in selected_indices:
            selected_indices.append(idx)
        if len(selected_indices) >= 15:
            break

    while len(selected_indices) < 15:
        selected_indices.append(0)          # fallback

    # converte diretamente do hex oficial do Mega Drive
    final_palette = []
    for idx in selected_indices:
        hexval = palette_hex[idx]
        r = int(hexval[0:2], 16)
        g = int(hexval[2:4], 16)
        b = int(hexval[4:6], 16)
        final_palette.append((r, g, b))

    return final_palette



def create_palette_list_256(palette15):
    """
    Retorna lista de 256*3 ints para putpalette:
    index 0 = transparent color = black (0,0,0)
    indices 1..15 = palette15
    resto zeros
    """
    pal = [0,0,0]  # index 0 -> black (transparent)
    for (r,g,b) in palette15:
        pal.extend([r,g,b])
    pal += [0] * (256*3 - len(pal))
    return pal

def quantize_dithered_to_palette(dithered_rgb, palette_list):
    """
    Quantiza a imagem DITHERED (RGB) para a paleta final (P-mode) sem
    aplicar mais dithering (dither=NONE). Retorna PIL Image em modo 'P'.
    """
    pal_img = Image.new("P", (16,16))
    pal_img.putpalette(palette_list)
    # quantize dithered image to palette (no additional dithering)
    quant = dithered_rgb.quantize(palette=pal_img, dither=Image.NONE)
    data = np.array(quant, dtype=np.uint8)
    # garantir que índice 0 não seja usado (reserva para transparência)
    data[data == 0] = 1
    final = Image.fromarray(data, mode="P")
    final.putpalette(palette_list)
    final.info["transparency"] = 0
    return final

# -------------------------
# GUI
# -------------------------
class ConverterUI:
    def __init__(self, root):
        self.root = root
        root.title("converte16_bayer_fixed — 1 trans + 15 cores (9-bit -> 4-bit)")

        self.input_im = None
        self.output_path = None
        self.dithered_img = None
        self.final_img = None

        frm = tk.Frame(root)
        frm.pack(padx=8, pady=8, fill="x")

        tk.Button(frm, text="Abrir imagem...", command=self.open_image).grid(row=0, column=0, sticky="w")
        self.lbl_file = tk.Label(frm, text="Nenhuma imagem selecionada")
        self.lbl_file.grid(row=0, column=1, sticky="w", padx=8)

        # Dither type
        tk.Label(frm, text="Tipo de Bayer:").grid(row=1, column=0, sticky="w", pady=(6,0))
        self.dither_var = tk.StringVar(value="4")
        tk.Radiobutton(frm, text="Bayer 4×4 (pixel-art)", variable=self.dither_var, value="4").grid(row=2, column=0, sticky="w")
        tk.Radiobutton(frm, text="Bayer 8×8 (suave)", variable=self.dither_var, value="8").grid(row=2, column=1, sticky="w")

        # Strength
        tk.Label(frm, text="Força do dithering (0.0 - 3.0):").grid(row=3, column=0, sticky="w", pady=(6,0))
        self.str_var = tk.DoubleVar(value=1.0)
        tk.Scale(frm, variable=self.str_var, from_=0.0, to=3.0, resolution=0.1, orient=tk.HORIZONTAL, length=220).grid(row=4, column=0, columnspan=2, sticky="w")

        tk.Label(frm, text="Quantidade de cores (1 a 15):").grid(row=5, column=0, sticky="w", pady=(6,0))
        self.num_colors = tk.IntVar(value=15)
        tk.Spinbox(frm, from_=1, to=15, textvariable=self.num_colors, width=5).grid(row=5, column=1, sticky="w")

        # alpha mapping sempre habilitado
        self.map_alpha_var = True  # sem interface, sempre aplicado

        tk.Button(frm, text="Salvar como...", command=self.choose_save).grid(row=6, column=0, sticky="w", pady=(8,0))
        self.lbl_save = tk.Label(frm, text="Destino não definido")
        self.lbl_save.grid(row=6, column=1, sticky="w", padx=8)

        tk.Button(frm, text="Converter", bg="#4CAF50", fg="white", command=self.run_conversion).grid(row=7, column=0, columnspan=2, pady=(10,0), sticky="ew")

        self.canvas = tk.Canvas(root, width=400, height=300, bg="#222")
        self.canvas.pack(padx=8, pady=8)
        self.tk_preview = None

    def open_image(self):
        p = filedialog.askopenfilename(filetypes=[("Imagens", "*.png;*.jpg;*.bmp;*.jpeg;*.gif"), ("Todos", "*.*")])
        if not p:
            return
        try:
            im = Image.open(p).convert("RGBA")
            self.input_im = im
            self.lbl_file.config(text=os.path.basename(p))
            self.show_preview(im)
        except Exception as e:
            messagebox.showerror("Erro", f"Não foi possível abrir a imagem:\n{e}")

    def choose_save(self):
        p = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG indexado", "*.png")])
        if not p:
            return
        self.output_path = p
        self.lbl_save.config(text=os.path.basename(p))

    def show_preview(self, pil_img):
        # show scaled preview centered
        w,h = pil_img.size
        maxw, maxh = 400, 300
        scale = min(maxw/w, maxh/h, 1.0)
        nw, nh = int(w*scale), int(h*scale)
        preview = pil_img.convert("RGBA").resize((nw, nh), Image.NEAREST)
        self.tk_preview = ImageTk.PhotoImage(preview)
        self.canvas.delete("all")
        self.canvas.create_image(maxw//2, maxh//2, image=self.tk_preview, anchor="center")

    def run_conversion(self):
        if self.input_im is None:
            messagebox.showwarning("Aviso", "Abra uma imagem primeiro.")
            return
        if not self.output_path:
            messagebox.showwarning("Aviso", "Escolha onde salvar o PNG indexado.")
            return

        try:
            strength = float(self.str_var.get())
            matrix = BAYER_4x4 if self.dither_var.get() == "4" else BAYER_8x8

            # Step 1: prepare RGB (drop alpha for dithering)
            src_rgba = self.input_im.copy()
            src_rgb = src_rgba.convert("RGB")

            # Step 2: apply ordered bayer dithering in 9-bit space
            dithered_rgb = apply_ordered_bayer_9bit(src_rgb, matrix, strength=strength)
            self.dithered_img = dithered_rgb  # keep for preview if needed

            # Step 3: build top15 palette from the dithered image
            top15 = build_top15_palette_from_dithered(dithered_rgb)  # list of 15 (r,g,b)

            # Step 4: create palette list (index0 = black transparent)
            requested = int(self.num_colors.get())
            requested = max(1, min(requested, 15))  # segurança

            topN = top15[:requested]  # pegamos só a quantidade desejada
            pal_list = create_palette_list_256(topN)

            # Step 5: quantize the DITHERED image to the final palette (so pattern remains)
            final_p = quantize_dithered_to_palette(dithered_rgb, pal_list)

            # Step 6: if user wants alpha->index0, apply it now (overwrites those pixels)
            if self.map_alpha_var:
                if src_rgba.mode == "RGBA":
                    alpha = np.array(src_rgba.split()[-1])
                    data = np.array(final_p, dtype=np.uint8)
                    data[alpha < 128] = 0
                    final_p = Image.fromarray(data, mode="P")
                    final_p.putpalette(pal_list)
                    final_p.info["transparency"] = 0

            # Save final image (PNG indexed)
            final_p.save(self.output_path, optimize=True)
            self.final_img = final_p

            messagebox.showinfo("Concluído", f"Imagem salva:\n{self.output_path}")
            # preview final (convert to RGBA for preview)
            try:
                preview = Image.open(self.output_path).convert("RGBA")
                self.show_preview(preview)
            except Exception:
                pass

        except Exception as e:
            messagebox.showerror("Erro durante conversão", str(e))

def main():
    root = tk.Tk()
    ConverterUI(root)
    root.mainloop()

if __name__ == "__main__":
    main()
