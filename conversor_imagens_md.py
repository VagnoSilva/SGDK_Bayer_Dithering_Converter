#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
conversor_imagens_md.py
Conversor de Imagens para Mega Drive (varias paletas combinadas).

Baseado no conversor_dither_Bayer.py (Vagno): mesma tabela de cores do
Mega Drive (9 bits, RGB 3-3-3) e o mesmo dithering Bayer 4x4 / 8x8.

O que ele faz a mais:
  * Usa de 1 a 4 paletas combinadas. Cada bloco 8x8 (tile) escolhe a paleta
    que melhor representa as cores dele, como o VDP exige.
  * O indice 0 de cada paleta e a cor de fundo (preto por padrao). No Mega
    Drive esse indice mostra a cor de fundo da tela, entao o preto nao gasta
    nenhuma das cores da paleta.
  * Voce escolhe quantas cores cada paleta usa (1 a 15, sem contar o fundo).
  * Dithering Bayer aplicado bloco a bloco, dentro da paleta escolhida.
  * Recorta ou encaixa a imagem no tamanho desejado (padrao 160x224).
  * Converte um arquivo ou uma pasta inteira de uma vez.
  * Conta-gotas: ate 16 cores prioritarias que a conversao tenta manter.
  * Gera uma previa lado a lado (original | convertida | mapa de paletas).

Formato do PNG gerado (compativel com o rescomp do SGDK):
  PNG indexado de 8 bits. Paleta N ocupa os indices N*16 .. N*16+15.
  Todo pixel de um tile fica dentro dos 16 indices da paleta daquele tile,
  entao paleta_do_tile = indice >> 4 e cor_no_tile = indice & 15.

Uso:
    python conversor_imagens_md.py            (abre a janela)
    python conversor_imagens_md.py ENTRADA SAIDA [opcoes]   (linha de comando)
    python conversor_imagens_md.py --help

Requer: Python 3, Pillow, numpy e PySide6 (pip install pillow numpy pyside6).
"""

import os
import sys
import argparse

import numpy as np
from PIL import Image

# ---------------------------------------------------------------------------
# Cores do Mega Drive
# ---------------------------------------------------------------------------
# Niveis de cada canal (0..7): a tabela palette_hex do script original
# (00, 24, 48, 6C, 90, B4, D8, FF).
NIVEIS = {
    "linear": np.array([0x00, 0x24, 0x48, 0x6C, 0x90, 0xB4, 0xD8, 0xFF], dtype=np.float32),
}

# Peso de cada canal na distancia entre cores (o olho ve mais o verde).
PESO = np.array([2.0, 4.0, 3.0], dtype=np.float32) / 9.0

BAYER = {
    4: np.array([
        [0, 8, 2, 10],
        [12, 4, 14, 6],
        [3, 11, 1, 9],
        [15, 7, 13, 5]], dtype=np.float32) / 16.0,
    8: np.array([
        [0, 48, 12, 60, 3, 51, 15, 63],
        [32, 16, 44, 28, 35, 19, 47, 31],
        [8, 56, 4, 52, 11, 59, 7, 55],
        [40, 24, 36, 20, 43, 27, 39, 23],
        [2, 50, 14, 62, 1, 49, 13, 61],
        [34, 18, 46, 30, 33, 17, 45, 29],
        [10, 58, 6, 54, 9, 57, 5, 53],
        [42, 26, 38, 22, 41, 25, 37, 21]], dtype=np.float32) / 64.0,
}

EXTENSOES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")


class Opcoes:
    """Parametros da conversao (os mesmos da janela e da linha de comando)."""

    def __init__(self, largura=160, altura=224, ajuste="cortar", paletas=3,
                 cores=15, bayer=4, forca=1.0, niveis="linear",
                 fundo=(0, 0, 0), iteracoes=8, prioridade=()):
        self.largura = int(largura)
        self.altura = int(altura)
        self.ajuste = ajuste          # "cortar", "encaixar" ou "esticar"
        self.paletas = int(paletas)   # 1..4
        self.cores = int(cores)       # 1..15 por paleta (sem contar o fundo)
        self.bayer = int(bayer)       # 0 (sem dithering), 4 ou 8
        self.forca = float(forca)     # 0.0 .. 3.0
        self.niveis = niveis          # "linear" (tabela original)
        self.fundo = tuple(int(c) for c in fundo)
        self.iteracoes = int(iteracoes)
        # cores prioritarias (conta-gotas), ate 16 tuplas (r, g, b)
        self.prioridade = [tuple(int(c) for c in cor) for cor in prioridade][:16]

    def validar(self):
        if self.largura % 8 or self.altura % 8 or self.largura <= 0 or self.altura <= 0:
            raise ValueError("Largura e altura precisam ser multiplos de 8.")
        if not 1 <= self.paletas <= 4:
            raise ValueError("O numero de paletas vai de 1 a 4.")
        if not 1 <= self.cores <= 15:
            raise ValueError("As cores por paleta vao de 1 a 15.")
        if self.bayer not in (0, 4, 8):
            raise ValueError("Bayer precisa ser 0, 4 ou 8.")
        if self.ajuste not in ("cortar", "encaixar", "esticar"):
            raise ValueError("Ajuste precisa ser cortar, encaixar ou esticar.")
        if self.niveis not in NIVEIS:
            raise ValueError("Niveis precisa ser linear.")


# ---------------------------------------------------------------------------
# Funcoes de cor
# ---------------------------------------------------------------------------
def nivel_mais_proximo(rgb, niveis):
    """rgb (...,3) 0..255 -> indice de nivel 0..7 por canal."""
    d = np.abs(rgb[..., None] - niveis)
    return np.argmin(d, axis=-1)


def encaixar_na_grade(rgb, niveis):
    """Arredonda cores para as 512 cores do Mega Drive."""
    return niveis[nivel_mais_proximo(np.asarray(rgb, dtype=np.float32), niveis)]


def distancia2(a, b):
    """a (N,3), b (K,3) -> (N,K) distancia ao quadrado com peso."""
    d = a[:, None, :] - b[None, :, :]
    return (d * d * PESO).sum(-1)


# Uma cor prioritaria entra na paleta de um grupo de tiles quando pelo menos
# esta fracao dos pixels do grupo fica perto dela.
PRIORIDADE_LIMIAR = 40.0 ** 2     # distancia (com peso) considerada "perto"
PRIORIDADE_MIN = 4                # pixels perto da cor para ela entrar


def escolher_prioritarias(pixels, k, prioridade):
    """Devolve as cores prioritarias (ja na grade) relevantes para 'pixels'."""
    if prioridade is None or len(prioridade) == 0 or len(pixels) == 0:
        return np.zeros((0, 3), dtype=np.float32)
    d = distancia2(pixels, prioridade)
    perto = d < PRIORIDADE_LIMIAR
    # cada pixel conta para a cor prioritaria mais proxima dele
    mais_prox = np.argmin(d, axis=1)
    conta = np.array([(perto[:, i] & (mais_prox == i)).sum() for i in range(len(prioridade))])
    minimo = PRIORIDADE_MIN
    ordem = [i for i in np.argsort(-conta, kind="stable") if conta[i] >= minimo]
    return prioridade[ordem[:k]]


def montar_paleta(pixels, k, niveis, fundo, prioridade=None):
    """
    Escolhe ate k cores do Mega Drive para representar 'pixels' (N,3).
    A cor de fundo nao entra (ela ja e o indice 0 de graca).
    'prioridade' (M,3): cores do conta-gotas; as que aparecem nesses pixels
    entram primeiro e ficam fixas, o k-means escolhe o resto.
    Devolve array (m,3) com m <= k.
    """
    if len(pixels) == 0:
        return np.zeros((0, 3), dtype=np.float32)
    nv = nivel_mais_proximo(pixels, niveis)
    codigo = nv[:, 0] * 64 + nv[:, 1] * 8 + nv[:, 2]
    contagem = np.bincount(codigo, minlength=512).astype(np.float64)
    fn = nivel_mais_proximo(np.array(fundo, dtype=np.float32), niveis)
    contagem[fn[0] * 64 + fn[1] * 8 + fn[2]] = 0
    usados = np.nonzero(contagem)[0]
    if len(usados) == 0:
        return np.zeros((0, 3), dtype=np.float32)
    cores = np.stack([niveis[usados // 64], niveis[(usados // 8) % 8], niveis[usados % 8]], axis=1)
    peso = contagem[usados]
    ordem = np.argsort(-peso, kind="stable")
    cores, peso = cores[ordem], peso[ordem]
    fixas = escolher_prioritarias(pixels, k, prioridade)
    nf = len(fixas)
    if nf:
        # tira as cores fixas da lista de candidatas
        livre = ~np.array([any(np.array_equal(c, f) for f in fixas) for c in cores])
        cores, peso = cores[livre], peso[livre]
        if nf >= k or len(cores) == 0:
            return fixas[:k]
        if len(cores) <= k - nf:
            return np.concatenate([fixas, cores]).astype(np.float32)
    elif len(cores) <= k:
        return cores

    # k-means com pesos, inicio deterministico (cor mais frequente e depois
    # as mais distantes, ponderadas pela frequencia).
    if nf:
        centros = list(fixas)
        dmin = distancia2(cores, fixas).min(1)
    else:
        centros = [cores[0]]
        dmin = distancia2(cores, cores[:1])[:, 0]
    while len(centros) < k:
        i = int(np.argmax(dmin * peso))
        centros.append(cores[i])
        dmin = np.minimum(dmin, distancia2(cores, cores[i:i + 1])[:, 0])
    centros = np.array(centros, dtype=np.float32)
    for _ in range(20):
        grupo = np.argmin(distancia2(cores, centros), axis=1)
        novos = centros.copy()
        for j in range(nf, k):        # as fixas nao se movem
            m = grupo == j
            if m.any():
                novos[j] = (cores[m] * peso[m, None]).sum(0) / peso[m].sum()
        if np.allclose(novos, centros, atol=0.5):
            break
        centros = novos

    # Volta para a grade do Mega Drive, sem repetir e sem a cor de fundo.
    centros = encaixar_na_grade(centros, niveis)
    fundo_g = encaixar_na_grade(np.array(fundo, dtype=np.float32), niveis)
    centros[:nf] = fixas
    final = []
    for c in list(centros) + list(cores):
        if len(final) >= k:
            break
        if np.array_equal(c, fundo_g) or any(np.array_equal(c, f) for f in final):
            continue
        final.append(c)
    return np.array(final, dtype=np.float32)


def paleta16(cores, fundo_g):
    """Monta paleta de 16 entradas: [fundo, cores..., completa com fundo]."""
    p = np.tile(fundo_g, (16, 1)).astype(np.float32)
    if len(cores):
        p[1:1 + len(cores)] = cores
    return p


# ---------------------------------------------------------------------------
# Conversao
# ---------------------------------------------------------------------------
def preparar_imagem(img, op):
    """Recorta, encaixa ou estica a imagem para largura x altura (RGBA)."""
    img = img.convert("RGBA")
    W, H = op.largura, op.altura
    w, h = img.size
    if op.ajuste == "esticar":
        return img.resize((W, H), Image.LANCZOS)
    if op.ajuste == "cortar":
        esc = max(W / w, H / h)
        nw, nh = max(W, round(w * esc)), max(H, round(h * esc))
        img = img.resize((nw, nh), Image.LANCZOS)
        x, y = (nw - W) // 2, (nh - H) // 2
        return img.crop((x, y, x + W, y + H))
    # encaixar: mantem a imagem inteira e preenche o resto com a cor de fundo
    esc = min(W / w, H / h)
    nw, nh = max(1, round(w * esc)), max(1, round(h * esc))
    img = img.resize((nw, nh), Image.LANCZOS)
    fundo = Image.new("RGBA", (W, H), op.fundo + (255,))
    fundo.paste(img, ((W - nw) // 2, (H - nh) // 2), img)
    return fundo


def converter(img, op):
    """
    Converte uma imagem PIL. Devolve um dicionario com:
      'png'      : Image modo P pronta para salvar
      'origem'   : Image RGB ja no tamanho final (para a previa)
      'rgb'      : Image RGB do resultado
      'mapa'     : array (tiles_y, tiles_x) com a paleta de cada tile
      'paletas'  : lista de arrays (16,3)
    """
    op.validar()
    niveis = NIVEIS[op.niveis]
    fundo_g = encaixar_na_grade(np.array(op.fundo, dtype=np.float32), niveis)
    prior = None
    if op.prioridade:
        prior = []
        for c in encaixar_na_grade(np.array(op.prioridade, dtype=np.float32), niveis):
            if not np.array_equal(c, fundo_g) and not any(np.array_equal(c, q) for q in prior):
                prior.append(c)
        prior = np.array(prior, dtype=np.float32).reshape(-1, 3)

    src = preparar_imagem(img, op)
    arr = np.asarray(src, dtype=np.float32)
    rgb, alfa = arr[..., :3], arr[..., 3]
    H, W = op.altura, op.largura
    ty, tx = H // 8, W // 8
    T = ty * tx

    # (T, 64, 3) com os pixels de cada tile
    tiles = rgb.reshape(ty, 8, tx, 8, 3).transpose(0, 2, 1, 3, 4).reshape(T, 64, 3)
    opaco = (alfa.reshape(ty, 8, tx, 8).transpose(0, 2, 1, 3).reshape(T, 64)) >= 128

    P = op.paletas
    # Inicio: agrupa os tiles pela cor media (k-means simples).
    media = np.array([t[m].mean(0) if m.any() else fundo_g for t, m in zip(tiles, opaco)],
                     dtype=np.float32)
    centros = [media.mean(0)]
    dmin = distancia2(media, np.array(centros))[:, 0]
    while len(centros) < P:
        i = int(np.argmax(dmin))
        centros.append(media[i])
        dmin = np.minimum(dmin, distancia2(media, media[i:i + 1])[:, 0])
    centros = np.array(centros, dtype=np.float32)
    for _ in range(10):
        grupo = np.argmin(distancia2(media, centros), axis=1)
        for j in range(P):
            if (grupo == j).any():
                centros[j] = media[grupo == j].mean(0)

    # Refinamento: monta a paleta de cada grupo e reatribui cada tile a
    # paleta que da o menor erro. Repete ate estabilizar.
    paletas = None
    for _ in range(max(1, op.iteracoes)):
        paletas = []
        for j in range(P):
            m = grupo == j
            px = tiles[m][opaco[m]] if m.any() else np.zeros((0, 3), np.float32)
            paletas.append(paleta16(montar_paleta(px, op.cores, niveis, op.fundo, prior), fundo_g))
        erro = np.zeros((T, P), dtype=np.float64)
        todos = tiles.reshape(-1, 3)
        for j, pal in enumerate(paletas):
            e = distancia2(todos, pal).min(1).reshape(T, 64)
            erro[:, j] = (e * opaco).sum(1)
        novo = np.argmin(erro, axis=1)
        # grupo vazio: usa o tile com maior erro para recomecar a paleta
        for j in range(P):
            if not (novo == j).any():
                pior = int(np.argmax(erro[np.arange(T), novo]))
                novo[pior] = j
        if np.array_equal(novo, grupo):
            break
        grupo = novo
    else:
        paletas = []
        for j in range(P):
            m = grupo == j
            px = tiles[m][opaco[m]] if m.any() else np.zeros((0, 3), np.float32)
            paletas.append(paleta16(montar_paleta(px, op.cores, niveis, op.fundo, prior), fundo_g))

    # Dithering Bayer dentro da paleta de cada tile. Como o tile tem 8x8 e a
    # matriz 4x4 ou 8x8, o padrao e o mesmo em todo tile.
    if op.bayer and op.forca > 0:
        mat = BAYER[op.bayer]
        rep = 8 // op.bayer
        desloc = (np.tile(mat, (rep, rep)) - 0.5).reshape(64, 1) * op.forca * (255.0 / 7.0)
    else:
        desloc = np.zeros((64, 1), dtype=np.float32)

    indices = np.zeros((T, 64), dtype=np.uint8)
    for j, pal in enumerate(paletas):
        m = grupo == j
        if not m.any():
            continue
        alvo = (tiles[m] + desloc[None]).reshape(-1, 3)
        idx = np.argmin(distancia2(alvo, pal), axis=1).reshape(-1, 64)
        idx[~opaco[m]] = 0
        indices[m] = (idx + j * 16).astype(np.uint8)

    img_idx = indices.reshape(ty, tx, 8, 8).transpose(0, 2, 1, 3).reshape(H, W)
    pal_flat = np.concatenate(paletas).astype(np.uint8)

    png = Image.fromarray(img_idx, mode="P")
    png.putpalette(pal_flat.flatten().tolist())
    rgb_final = Image.fromarray(pal_flat[img_idx], mode="RGB")

    return {
        "png": png,
        "origem": src.convert("RGB"),
        "rgb": rgb_final,
        "mapa": grupo.reshape(ty, tx),
        "paletas": paletas,
    }


def verificar(png, n_paletas):
    """Confere se cada tile usa so uma paleta. Devolve lista de problemas."""
    a = np.asarray(png)
    H, W = a.shape
    probs = []
    for y in range(0, H, 8):
        for x in range(0, W, 8):
            t = a[y:y + 8, x:x + 8] >> 4
            if t.min() != t.max():
                probs.append((x // 8, y // 8))
            if t.max() >= n_paletas:
                probs.append((x // 8, y // 8))
    return probs


CORES_MAPA = [(255, 80, 80), (80, 200, 80), (80, 140, 255), (240, 200, 40)]


def gerar_previa(res, escala=2):
    """Imagem lado a lado: original | convertida | mapa de paletas + paletas."""
    org, conv = res["origem"], res["rgb"]
    W, H = org.size
    mapa = np.array(conv, dtype=np.float32)
    grupo = res["mapa"]
    cor = np.array(CORES_MAPA, dtype=np.float32)[grupo]
    cor = np.repeat(np.repeat(cor, 8, axis=0), 8, axis=1)
    mapa = (mapa * 0.45 + cor * 0.55).astype(np.uint8)
    mapa[::8, :, :] = 0
    mapa[:, ::8, :] = 0
    mapa = Image.fromarray(mapa, "RGB")

    margem = 8
    faixa = 12 * len(res["paletas"]) + 4
    larg = (W * 3 + margem * 2) * escala
    alt = (H + margem) * escala + faixa * escala
    prev = Image.new("RGB", (larg // escala, alt // escala), (40, 40, 40))
    for i, im in enumerate((org, conv, mapa)):
        prev.paste(im, (i * (W + margem), 0))
    # amostras das paletas
    y0 = H + margem
    for j, pal in enumerate(res["paletas"]):
        for i, c in enumerate(pal.astype(np.uint8)):
            x = i * 12
            prev.paste(Image.new("RGB", (10, 10), tuple(int(v) for v in c)), (x, y0 + j * 12))
        prev.paste(Image.new("RGB", (6, 10), CORES_MAPA[j]), (16 * 12 + 4, y0 + j * 12))
    return prev.resize((prev.width * escala, prev.height * escala), Image.NEAREST)


def listar_imagens(pasta):
    return sorted(os.path.join(pasta, f) for f in os.listdir(pasta)
                  if f.lower().endswith(EXTENSOES) and not f.startswith("."))


def converter_arquivo(caminho, pasta_saida, op, salvar_previa=True):
    """Converte um arquivo e salva <nome>.png na pasta de saida."""
    nome = os.path.splitext(os.path.basename(caminho))[0]
    with Image.open(caminho) as im:
        res = converter(im, op)
    os.makedirs(pasta_saida, exist_ok=True)
    destino = os.path.join(pasta_saida, nome + ".png")
    res["png"].save(destino, optimize=True)
    if salvar_previa:
        pasta_prev = os.path.join(pasta_saida, "_previas")
        os.makedirs(pasta_prev, exist_ok=True)
        gerar_previa(res).save(os.path.join(pasta_prev, nome + "_previa.png"))
    probs = verificar(res["png"], op.paletas)
    if probs:
        raise RuntimeError(f"{nome}: {len(probs)} tiles com mais de uma paleta")
    return destino, res


# ---------------------------------------------------------------------------
# Linha de comando
# ---------------------------------------------------------------------------
def principal_cli(argv):
    ap = argparse.ArgumentParser(description="Conversor de Imagens para Mega Drive (varias paletas)." )
    ap.add_argument("entrada", help="arquivo de imagem ou pasta com imagens")
    ap.add_argument("saida", help="pasta de saida (ex.: covers)")
    ap.add_argument("--largura", type=int, default=160)
    ap.add_argument("--altura", type=int, default=224)
    ap.add_argument("--ajuste", choices=["cortar", "encaixar", "esticar"], default="cortar")
    ap.add_argument("--paletas", type=int, default=3, help="1 a 4 paletas combinadas")
    ap.add_argument("--cores", type=int, default=15, help="cores por paleta, 1 a 15 (sem o fundo)")
    ap.add_argument("--bayer", type=int, choices=[0, 4, 8], default=4)
    ap.add_argument("--forca", type=float, default=1.0)
    ap.add_argument("--prioridade", default="",
                    help="cores prioritarias em hex separadas por virgula (ate 16), ex.: FF0000,00FF00")
    ap.add_argument("--fundo", default="000000", help="cor de fundo em hex (indice 0)")
    ap.add_argument("--sem-previa", action="store_true")
    a = ap.parse_args(argv)
    fundo = tuple(int(a.fundo[i:i + 2], 16) for i in (0, 2, 4))
    prior = [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in a.prioridade.split(",") if h.strip()]
    op = Opcoes(a.largura, a.altura, a.ajuste, a.paletas, a.cores, a.bayer, a.forca, "linear", fundo,
                prioridade=prior)
    arquivos = listar_imagens(a.entrada) if os.path.isdir(a.entrada) else [a.entrada]
    for f in arquivos:
        destino, _ = converter_arquivo(f, a.saida, op, not a.sem_previa)
        print("ok:", destino)


# ---------------------------------------------------------------------------
# Janela
# ---------------------------------------------------------------------------
def principal_janela():
    from PySide6.QtCore import Qt, QRectF, QSettings, QPointF
    from PySide6.QtGui import QImage, QPainter, QColor, QCursor
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
        QPushButton, QLabel, QRadioButton, QButtonGroup, QSpinBox, QDoubleSpinBox,
        QSlider, QCheckBox, QFileDialog, QMessageBox, QColorDialog, QSizePolicy)

    NOME = "Conversor de Imagens para Mega Drive"
    NIV = NIVEIS["linear"]

    def para_qimage(im):
        im = im.convert("RGB")
        dados = im.tobytes()
        return QImage(dados, im.width, im.height, im.width * 3, QImage.Format_RGB888).copy()

    def encurtar(p, n=90):
        return p if len(p) <= n else "..." + p[-(n - 3):]

    def hexcor(c):
        return "#%02x%02x%02x" % tuple(c)

    # ------------------------------------------------------------------
    # Area da previa: desenha, conta-gotas, zoom com a rodinha, arrastar
    # ------------------------------------------------------------------
    class Previa(QWidget):
        def __init__(self, janela):
            super().__init__()
            self.janela = janela
            self.img = None          # QImage da previa (escala 1)
            self.tam = (0, 0)        # tamanho da imagem original (W, H)
            self.vista = None        # zoom: (escala, x0, y0) ou None
            self.geo = None          # (escala, x0, y0) usado no ultimo desenho
            self.arraste = None
            self.setMinimumSize(400, 250)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            self.setMouseTracking(True)

        def definir(self, pil_img, tam):
            self.img = para_qimage(pil_img)
            self.tam = tam
            self.update()

        def escala_ajustada(self):
            if self.img is None:
                return 1.0
            esc = min((self.width() - 10) / self.img.width(), (self.height() - 10) / self.img.height())
            return max(1, int(esc)) if esc >= 1 else esc

        def calc_geo(self):
            if self.vista is not None:
                return self.vista
            esc = self.escala_ajustada()
            x0 = self.width() // 2 - int(self.img.width() * esc) // 2
            y0 = self.height() // 2 - int(self.img.height() * esc) // 2
            return (esc, x0, y0)

        def paintEvent(self, ev):
            p = QPainter(self)
            p.fillRect(self.rect(), QColor("#222222"))
            if self.img is None:
                p.setPen(QColor("#888888"))
                p.drawText(self.rect(), Qt.AlignCenter, "Escolha uma imagem e clique em Pre-visualizar")
                return
            esc, x0, y0 = self.geo = self.calc_geo()
            iw, ih = self.img.width(), self.img.height()
            # desenha so o pedaco visivel (zoom alto continua leve)
            l = max(0, int((0 - x0) // esc))
            t = max(0, int((0 - y0) // esc))
            r = min(iw, int(-(-(self.width() - x0) // esc)))
            b = min(ih, int(-(-(self.height() - y0) // esc)))
            if r <= l or b <= t:
                return
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            alvo = QRectF(x0 + l * esc, y0 + t * esc, (r - l) * esc, (b - t) * esc)
            p.drawImage(alvo, self.img, QRectF(l, t, r - l, b - t))

        def pixel(self, pos):
            if self.geo is None:
                return None
            esc, x0, y0 = self.geo
            return int((pos.x() - x0) // esc), int((pos.y() - y0) // esc)

        def mousePressEvent(self, ev):
            if ev.button() == Qt.RightButton:
                self.arraste = ev.position()
                return
            if ev.button() != Qt.LeftButton or not self.janela.modo_gotas or self.img is None:
                return
            px = self.pixel(ev.position())
            W, H = self.tam
            x, y = px
            # so vale clicar na imagem original ou na convertida
            if not (0 <= y < H and 0 <= x < 2 * W + 8) or W <= x < W + 8:
                return
            c = self.img.pixelColor(x, y)
            self.janela.adicionar_prioridade((c.red(), c.green(), c.blue()))

        def mouseMoveEvent(self, ev):
            if self.arraste is not None and self.vista is not None and self.janela.modo_gotas:
                d = ev.position() - self.arraste
                self.arraste = ev.position()
                esc, x0, y0 = self.vista
                self.vista = (esc, x0 + d.x(), y0 + d.y())
                self.update()

        def mouseReleaseEvent(self, ev):
            if ev.button() == Qt.RightButton:
                self.arraste = None

        def wheelEvent(self, ev):
            if not self.janela.modo_gotas or self.img is None:
                return
            esc, x0, y0 = self.calc_geo()
            minimo = self.escala_ajustada()
            novo = esc * (1.25 if ev.angleDelta().y() > 0 else 0.8)
            novo = max(minimo, min(novo, 40.0))
            if abs(novo - minimo) < 1e-6:
                self.vista = None
            else:
                pos = ev.position()   # mantem parado o ponto sob o mouse
                px, py = (pos.x() - x0) / esc, (pos.y() - y0) / esc
                self.vista = (novo, pos.x() - px * novo, pos.y() - py * novo)
            self.update()
            self.janela.status.setText(
                f"Conta-gotas: zoom {novo / minimo:.1f}x (rodinha = zoom, botao direito arrasta). "
                f"{len(self.janela.prioridade)}/16 cores.")

        def resizeEvent(self, ev):
            self.update()

    # ------------------------------------------------------------------
    class Janela(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(NOME)
            self.cfg = QSettings("Vagno", "ConversorImagensMD")
            self.entrada = None
            self.saida = None
            self.fundo = (0, 0, 0)
            self.prioridade = []
            self.modo_gotas = False
            self.ultimo = None

            central = QWidget()
            self.setCentralWidget(central)
            v = QVBoxLayout(central)
            v.setContentsMargins(8, 8, 8, 8)

            self.previa = Previa(self)
            v.addWidget(self.previa, 1)

            # botoes
            h = QHBoxLayout()
            b_prev = QPushButton("Pre-visualizar")
            b_prev.clicked.connect(self.pre_visualizar)
            b_conv = QPushButton("Converter")
            b_conv.setStyleSheet("QPushButton{background:#4CAF50;color:white;padding:4px}")
            b_conv.clicked.connect(self.converter)
            for b in (b_prev, b_conv):
                b.setMinimumWidth(290)
                h.addWidget(b)
            h.addStretch(1)
            v.addLayout(h)

            h = QHBoxLayout()
            self.status = QLabel("")
            h.addWidget(self.status)
            self.chk_previa = QCheckBox("Salvar previa lado a lado em _previas")
            h.addSpacing(16)
            h.addWidget(self.chk_previa)
            h.addStretch(1)
            v.addLayout(h)

            baixo = QHBoxLayout()
            v.addLayout(baixo)
            esq = QGridLayout()
            dir_ = QGridLayout()
            baixo.addLayout(esq, 1)
            baixo.addSpacing(16)
            baixo.addLayout(dir_)

            def negrito(t):
                l = QLabel(t)
                l.setStyleSheet("font-weight:bold")
                return l

            # ---- coluna esquerda ----
            self.rb_arquivo = QRadioButton("Um arquivo")
            self.rb_pasta = QRadioButton("Pasta inteira")
            g = QButtonGroup(self)
            g.addButton(self.rb_arquivo)
            g.addButton(self.rb_pasta)
            esq.addWidget(negrito("Entrada:"), 0, 0)
            esq.addWidget(self.rb_arquivo, 0, 1)
            esq.addWidget(self.rb_pasta, 0, 2)
            b = QPushButton("Escolher entrada...")
            b.clicked.connect(self.escolher_entrada)
            esq.addWidget(b, 1, 0)
            self.lbl_ent = QLabel("Nada selecionado")
            esq.addWidget(self.lbl_ent, 1, 1, 1, 6)
            b = QPushButton("Pasta de saida...")
            b.clicked.connect(self.escolher_saida)
            esq.addWidget(b, 2, 0)
            self.lbl_sai = QLabel("Nao definida (ex.: a pasta covers)")
            esq.addWidget(self.lbl_sai, 2, 1, 1, 6)

            esq.addWidget(negrito("Cores:"), 3, 0)
            cl = QHBoxLayout()
            cl.addWidget(QLabel("Paletas combinadas (1 a 4):"))
            self.sp_paletas = QSpinBox()
            self.sp_paletas.setRange(1, 4)
            cl.addWidget(self.sp_paletas)
            self.lbl_total = QLabel("")
            cl.addWidget(self.lbl_total)
            cl.addSpacing(12)
            cl.addWidget(QLabel("Cores por paleta (1 a 15):"))
            self.sp_cores = QSpinBox()
            self.sp_cores.setRange(1, 15)
            cl.addWidget(self.sp_cores)
            cl.addSpacing(12)
            cl.addWidget(QLabel("Cor de fundo (indice 0):"))
            self.btn_fundo = QPushButton()
            self.btn_fundo.setFixedSize(36, 24)
            self.btn_fundo.clicked.connect(self.escolher_fundo)
            cl.addWidget(self.btn_fundo)
            cl.addStretch(1)
            esq.addLayout(cl, 4, 0, 1, 7)
            self.sp_paletas.valueChanged.connect(self.atualiza_total)
            self.sp_cores.valueChanged.connect(self.atualiza_total)

            pl = QHBoxLayout()
            pl.addWidget(QLabel("Cores prioritarias:"))
            self.btn_gotas = QPushButton("Conta-gotas")
            self.btn_gotas.setCheckable(True)
            self.btn_gotas.setStyleSheet("QPushButton:checked{background:#ffd54f}")
            self.btn_gotas.clicked.connect(self.alternar_gotas)
            pl.addWidget(self.btn_gotas)
            self.amostras = []
            for i in range(16):
                a_ = QPushButton()
                a_.setFixedSize(20, 20)
                a_.clicked.connect(lambda _=False, i=i: self.remover_prioridade(i))
                pl.addWidget(a_)
                self.amostras.append(a_)
            b = QPushButton("Limpar")
            b.clicked.connect(self.limpar_prioridade)
            pl.addWidget(b)
            pl.addStretch(1)
            esq.addLayout(pl, 5, 0, 1, 7)

            # ---- coluna direita ----
            dir_.addWidget(negrito("Tamanho (multiplos de 8):"), 0, 0, 1, 3)
            self.sp_larg = QSpinBox()
            self.sp_larg.setRange(8, 320)
            self.sp_larg.setSingleStep(8)
            self.sp_alt = QSpinBox()
            self.sp_alt.setRange(8, 224)
            self.sp_alt.setSingleStep(8)
            dir_.addWidget(self.sp_larg, 1, 0)
            dir_.addWidget(QLabel("x"), 1, 1, Qt.AlignCenter)
            dir_.addWidget(self.sp_alt, 1, 2)
            aj = QVBoxLayout()
            self.rb_ajuste = {}
            g = QButtonGroup(self)
            for chave, texto in (("esticar", "Esticar"), ("encaixar", "Encaixar (bordas)"),
                                 ("cortar", "Cortar para preencher")):
                rb = QRadioButton(texto)
                g.addButton(rb)
                aj.addWidget(rb)
                self.rb_ajuste[chave] = rb
            dir_.addLayout(aj, 0, 3, 3, 1)

            dt = QHBoxLayout()
            dt.addWidget(negrito("Dithering:"))
            self.rb_bayer = {}
            g = QButtonGroup(self)
            for chave, texto in ((0, "Nenhum"), (4, "Bayer 4x4 (pixel-art)"), (8, "Bayer 8x8 (suave)")):
                rb = QRadioButton(texto)
                g.addButton(rb)
                dt.addWidget(rb)
                self.rb_bayer[chave] = rb
            dt.addStretch(1)
            dir_.addLayout(dt, 3, 0, 1, 4)

            fz = QHBoxLayout()
            fz.addWidget(QLabel("Forca (0.0 - 3.0):"))
            self.sl_forca = QSlider(Qt.Horizontal)
            self.sl_forca.setRange(0, 30)
            self.sl_forca.setFixedWidth(220)
            self.lbl_forca = QLabel("1.0")
            self.sl_forca.valueChanged.connect(lambda v: self.lbl_forca.setText(f"{v / 10:.1f}"))
            fz.addWidget(self.sl_forca)
            fz.addWidget(self.lbl_forca)
            fz.addStretch(1)
            dir_.addLayout(fz, 4, 0, 1, 4)

            self.carregar_config()

        # ---------------- configuracoes salvas ----------------
        def carregar_config(self):
            c = self.cfg

            def val(k, padrao, tipo):
                v = c.value(k, padrao)
                try:
                    if tipo is bool:
                        return v if isinstance(v, bool) else str(v).lower() == "true"
                    return tipo(v)
                except (TypeError, ValueError):
                    return padrao

            (self.rb_pasta if val("modo", "arquivo", str) == "pasta" else self.rb_arquivo).setChecked(True)
            ent, sai = val("entrada", "", str), val("saida", "", str)
            if ent and os.path.exists(ent):
                self.entrada = ent
                self.lbl_ent.setText(encurtar(ent))
            if sai and os.path.isdir(sai):
                self.saida = sai
                self.lbl_sai.setText(encurtar(sai))
            self.sp_larg.setValue(val("largura", 160, int))
            self.sp_alt.setValue(val("altura", 224, int))
            self.rb_ajuste.get(val("ajuste", "cortar", str), self.rb_ajuste["cortar"]).setChecked(True)
            self.sp_paletas.setValue(val("paletas", 3, int))
            self.sp_cores.setValue(val("cores", 15, int))
            f = val("fundo", "000000", str)
            try:
                self.fundo = tuple(int(f[i:i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                self.fundo = (0, 0, 0)
            self.rb_bayer.get(val("bayer", 4, int), self.rb_bayer[4]).setChecked(True)
            self.sl_forca.setValue(int(round(val("forca", 1.0, float) * 10)))
            self.chk_previa.setChecked(val("previa", True, bool))
            pr = val("prioridade", "", str)
            self.prioridade = []
            for h_ in pr.split(","):
                if len(h_.strip()) == 6:
                    self.prioridade.append(tuple(int(h_[i:i + 2], 16) for i in (0, 2, 4)))
            self.prioridade = self.prioridade[:16]
            geo = c.value("geometria")
            if geo is not None:
                self.restoreGeometry(geo)
            else:
                tela = QApplication.primaryScreen().availableGeometry()
                lw, lh = min(1260, tela.width() - 20), min(930, tela.height() - 40)
                self.resize(lw, lh)
                self.move(tela.x() + (tela.width() - lw) // 2, tela.y())
            self.btn_fundo.setStyleSheet(f"background:{hexcor(self.fundo)}")
            self.atualiza_total()
            self.atualiza_amostras()

        def salvar_config(self):
            c = self.cfg
            c.setValue("modo", "pasta" if self.rb_pasta.isChecked() else "arquivo")
            c.setValue("entrada", self.entrada or "")
            c.setValue("saida", self.saida or "")
            c.setValue("largura", self.sp_larg.value())
            c.setValue("altura", self.sp_alt.value())
            c.setValue("ajuste", self.ajuste())
            c.setValue("paletas", self.sp_paletas.value())
            c.setValue("cores", self.sp_cores.value())
            c.setValue("fundo", "%02X%02X%02X" % self.fundo)
            c.setValue("bayer", self.bayer())
            c.setValue("forca", self.sl_forca.value() / 10)
            c.remove("aprimorado")
            c.setValue("previa", self.chk_previa.isChecked())
            c.setValue("prioridade", ",".join("%02X%02X%02X" % p for p in self.prioridade))
            c.setValue("geometria", self.saveGeometry())

        def closeEvent(self, ev):
            self.salvar_config()
            super().closeEvent(ev)

        # ---------------- opcoes ----------------
        def ajuste(self):
            return next(k for k, rb in self.rb_ajuste.items() if rb.isChecked())

        def bayer(self):
            return next(k for k, rb in self.rb_bayer.items() if rb.isChecked())

        def atualiza_total(self):
            self.lbl_total.setText(f"= ate {self.sp_paletas.value() * self.sp_cores.value()} cores + fundo")

        def opcoes(self):
            return Opcoes(self.sp_larg.value(), self.sp_alt.value(), self.ajuste(), self.sp_paletas.value(),
                          self.sp_cores.value(), self.bayer(), self.sl_forca.value() / 10,
                          "linear", self.fundo, prioridade=self.prioridade)

        def escolher_entrada(self):
            if self.rb_pasta.isChecked():
                p = QFileDialog.getExistingDirectory(self, "Pasta com imagens", self.entrada or "")
            else:
                p, _ = QFileDialog.getOpenFileName(self, "Imagem", self.entrada or "",
                                                   "Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;Todos (*.*)")
            if p:
                self.entrada = os.path.normpath(p)
                self.lbl_ent.setText(encurtar(self.entrada))

        def escolher_saida(self):
            p = QFileDialog.getExistingDirectory(self, "Pasta de saida", self.saida or "")
            if p:
                self.saida = os.path.normpath(p)
                self.lbl_sai.setText(encurtar(self.saida))

        def escolher_fundo(self):
            c = QColorDialog.getColor(QColor(hexcor(self.fundo)), self, "Cor de fundo")
            if c.isValid():
                self.fundo = tuple(int(v) for v in encaixar_na_grade(
                    np.array((c.red(), c.green(), c.blue()), np.float32), NIV))
                self.btn_fundo.setStyleSheet(f"background:{hexcor(self.fundo)}")

        def arquivos(self):
            if not self.entrada or not os.path.exists(self.entrada):
                return []
            if os.path.isdir(self.entrada):
                return listar_imagens(self.entrada)
            return [self.entrada]

        # ---------------- previa e conversao ----------------
        def mostrar(self, res):
            self.ultimo = res
            self.previa.definir(gerar_previa(res, escala=1), res["origem"].size)

        def pre_visualizar(self):
            arqs = self.arquivos()
            if not arqs:
                QMessageBox.warning(self, "Aviso", "Escolha uma imagem ou pasta primeiro.")
                return False
            try:
                self.status.setText("Convertendo previa...")
                QApplication.processEvents()
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    with Image.open(arqs[0]) as im:
                        res = converter(im, self.opcoes())
                finally:
                    QApplication.restoreOverrideCursor()
                self.mostrar(res)
                usadas = [int((res["mapa"] == j).sum()) for j in range(len(res["paletas"]))]
                self.status.setText(f"{os.path.basename(arqs[0])}: tiles por paleta {usadas}")
                return True
            except Exception as e:
                QMessageBox.critical(self, "Erro", str(e))
                return False

        def converter(self):
            arqs = self.arquivos()
            if not arqs:
                QMessageBox.warning(self, "Aviso", "Escolha uma imagem ou pasta primeiro.")
                return
            if not self.saida:
                QMessageBox.warning(self, "Aviso", "Escolha a pasta de saida.")
                return
            op = self.opcoes()
            erros, ultimo = [], None
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                for i, f in enumerate(arqs, 1):
                    self.status.setText(f"Convertendo {i}/{len(arqs)}: {os.path.basename(f)}")
                    QApplication.processEvents()
                    try:
                        _, ultimo = converter_arquivo(f, self.saida, op, self.chk_previa.isChecked())
                    except Exception as e:
                        erros.append(f"{os.path.basename(f)}: {e}")
            finally:
                QApplication.restoreOverrideCursor()
            if ultimo:
                self.mostrar(ultimo)
            msg = f"{len(arqs) - len(erros)} de {len(arqs)} imagens convertidas."
            if erros:
                msg += "\n\nErros:\n" + "\n".join(erros[:15])
            self.status.setText(msg.split("\n")[0])
            self.salvar_config()
            QMessageBox.information(self, "Concluido", msg)

        # ---------------- conta-gotas ----------------
        def alternar_gotas(self):
            if self.btn_gotas.isChecked() and self.ultimo is None:
                if not self.pre_visualizar():
                    self.btn_gotas.setChecked(False)
                    return
            self.modo_gotas = self.btn_gotas.isChecked()
            if self.modo_gotas:
                self.previa.setCursor(QCursor(Qt.CrossCursor))
                self.status.setText("Conta-gotas: clique na imagem para escolher ate 16 cores. "
                                    "Rodinha do mouse = zoom, botao direito arrasta.")
            else:
                self.previa.unsetCursor()
                self.previa.vista = None       # sai do zoom junto com o conta-gotas
                self.previa.update()
                self.status.setText(f"{len(self.prioridade)} cores prioritarias.")

        def adicionar_prioridade(self, cor):
            if len(self.prioridade) >= 16:
                self.status.setText("Ja tem 16 cores prioritarias. Clique numa amostra para remover.")
                return
            cor = tuple(int(v) for v in encaixar_na_grade(np.array(cor, np.float32), NIV))
            if cor in self.prioridade:
                self.status.setText("Essa cor ja esta na lista.")
                return
            self.prioridade.append(cor)
            self.atualiza_amostras()
            self.reconverter()

        def remover_prioridade(self, i):
            if i < len(self.prioridade):
                del self.prioridade[i]
                self.atualiza_amostras()
                self.reconverter()

        def limpar_prioridade(self):
            if self.prioridade:
                self.prioridade = []
                self.atualiza_amostras()
                self.reconverter()

        def atualiza_amostras(self):
            for i, a_ in enumerate(self.amostras):
                if i < len(self.prioridade):
                    a_.setStyleSheet(f"background:{hexcor(self.prioridade[i])};border:1px solid #666")
                    a_.setToolTip("Clique para remover " + hexcor(self.prioridade[i]).upper())
                else:
                    a_.setStyleSheet("background:#f0f0f0;border:1px solid #bbb")
                    a_.setToolTip("")

        def reconverter(self):
            if self.ultimo is not None and self.arquivos():
                self.pre_visualizar()
                if self.modo_gotas:
                    self.status.setText(f"Conta-gotas: {len(self.prioridade)}/16 cores. "
                                        "Clique numa amostra para remover.")

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(NOME)
    j = Janela()
    j.show()
    principal_janela.janela = j      # usado pelos testes
    app.exec()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        principal_cli(sys.argv[1:])
    else:
        principal_janela()
