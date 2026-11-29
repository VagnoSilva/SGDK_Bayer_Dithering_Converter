# Conversor de Imagens para Mega Drive

Converte capas, telas e artes em PNGs prontos para o **Mega Drive / Sega Genesis**,
no formato que o rescomp do [SGDK](https://github.com/Stephane-D/SGDK) espera.

![Janela do conversor: imagem original, convertida e mapa de paletas por tile](docs/janela.png)

O Mega Drive tem limites rígidos de cor: são só 512 cores possíveis, 4 paletas
de 16 cores, e cada bloco de 8x8 pixels (tile) só pode usar uma paleta. O
conversor resolve isso sozinho: escolhe as melhores paletas para a imagem,
decide qual paleta cada tile usa e aplica dithering Bayer para disfarçar a
falta de cores.

## Recursos

- **De 1 a 4 paletas combinadas.** Cada tile 8x8 usa a paleta que melhor
  representa as cores dele, como o VDP exige.
- **De 1 a 15 cores por paleta**, mais a cor de fundo (índice 0), que você
  escolhe.
- **Dithering Bayer 4x4** (visual de pixel-art), **Bayer 8x8** (mais suave) ou
  **nenhum**, com ajuste de força.
- **Conta-gotas com cores prioritárias.** Clique na imagem para marcar até 16
  cores importantes, como a de um logotipo, que a conversão deve preservar.
  A rodinha do mouse dá zoom e o botão direito arrasta a imagem.
- **Tamanho em múltiplos de 8** (padrão 160x224): cortar para preencher,
  encaixar com bordas ou esticar.
- **Conversão em lote** de uma pasta inteira (PNG, JPG, WEBP, BMP e GIF).
- **Prévia lado a lado**: original, convertida e mapa de paletas por tile.
- **Escolhas salvas** entre uma sessão e outra.
- **Linha de comando** para automatizar conversões.

## Download

Baixe a versão mais recente na página de
[**Releases**](../../releases/latest). Descompacte o `.zip` e abra
`Conversor de Imagens para Mega Drive.exe`. Não precisa instalar nada.

## Requisitos

- **Programa pronto:** Windows 10 ou 11, 64 bits.
- **Rodando pelo código-fonte:** Python 3.9 ou mais novo, com Pillow, numpy e
  PySide6.

## Como usar

1. Em **Entrada**, escolha **Um arquivo** ou **Pasta inteira** e clique em
   **Escolher entrada...**.
2. Clique em **Pasta de saida...** e escolha onde salvar os PNGs, por exemplo
   a pasta `res` do seu projeto SGDK.
3. Ajuste o tamanho, o número de paletas, as cores por paleta e o dithering.
4. Clique em **Pre-visualizar** para ver o resultado.
5. Se alguma cor importante sumiu, ligue o **Conta-gotas** e clique nela na
   imagem. A prévia é refeita na hora.
6. Clique em **Converter**.

### Pelo código-fonte

```
pip install pillow numpy pyside6
python conversor_imagens_md.py
```

### Linha de comando

```
python conversor_imagens_md.py ENTRADA SAIDA [opções]
```

| Opção | O que faz | Padrão |
|---|---|---|
| `--largura`, `--altura` | Tamanho de saída (múltiplos de 8) | 160 x 224 |
| `--ajuste` | `cortar`, `encaixar` ou `esticar` | `cortar` |
| `--paletas` | Paletas combinadas, de 1 a 4 | 3 |
| `--cores` | Cores por paleta, de 1 a 15 (sem contar o fundo) | 15 |
| `--bayer` | `0` (nenhum), `4` ou `8` | 4 |
| `--forca` | Força do dithering, de 0.0 a 3.0 | 1.0 |
| `--fundo` | Cor de fundo em hexadecimal | `000000` |
| `--prioridade` | Até 16 cores prioritárias, ex.: `FF0000,00FF00` | nenhuma |
| `--sem-previa` | Não salva a prévia em `_previas` | |

Exemplo, convertendo uma pasta de capas com 4 paletas e Bayer 8x8:

```
python conversor_imagens_md.py capas res\covers --paletas 4 --bayer 8
```

## Usando no SGDK

Cada imagem vira um **PNG indexado de 8 bits** com o mesmo nome do original:

- A paleta N ocupa os índices `N*16` a `N*16+15` (paleta 0 = índices 0 a 15,
  paleta 1 = 16 a 31, e assim por diante).
- O primeiro índice de cada paleta é a cor de fundo.
- Todo tile 8x8 usa índices de uma só paleta. O conversor confere isso em cada
  imagem e avisa se algum tile falhar.

Basta declarar a imagem no arquivo `.res` do seu projeto:

```
IMAGE capa "covers/capa.png" BEST
```

## Compilando

No Windows, dê dois cliques em `compilar.bat`. Ele instala as dependências
(Pillow, numpy, PySide6 e PyInstaller) e gera o programa em
`dist\Conversor de Imagens para Mega Drive\`. Para publicar uma versão,
compacte essa pasta inteira num `.zip` e anexe ao Release.

## Créditos

- Baseado no script `conversor_dither_Bayer.py`, de Vagno.
- Interface feita com [PySide6](https://doc.qt.io/qtforpython-6/) (Qt 6,
  licença LGPL).
- Usa [Pillow](https://python-pillow.org/) e [numpy](https://numpy.org/).
- A capa usada na captura de tela é só um exemplo, e os direitos são dos
  respectivos donos.

## Changelog

O histórico de versões está no [CHANGELOG.md](CHANGELOG.md).
