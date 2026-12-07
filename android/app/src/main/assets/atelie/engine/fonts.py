"""
Resolução de fontes para o motor do Ateliê de Colorir.

O app desktop usa as fontes do Windows; no Android não existe Georgia nem
Arial, então incluímos as fontes do sistema (Roboto/Noto) como alternativa.
A função devolve uma lista de caminhos em ordem de preferência; o chamador
verifica qual existe antes de abrir com o Pillow.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

WINDOWS_FONTS = r"C:\Windows\Fonts"
LINUX_FONTS = "/usr/share/fonts/truetype/dejavu"
BUNDLED_FONTS = str(Path(__file__).resolve().parent / "fonts")


def android_font_dir() -> str:
    root = os.environ.get("ANDROID_ROOT", "/system")
    return os.path.join(root, "fonts")


def font_candidates(
    *,
    serif: bool = True,
    bold: bool = False,
    italic: bool = False,
    script: bool = False,
) -> List[str]:
    """Caminhos possíveis para a fonte desejada, do mais para o menos específico."""
    candidates: List[str] = []
    android = android_font_dir()

    if script:
        candidates += [
            os.path.join(WINDOWS_FONTS, "segoescb.ttf"),
            os.path.join(WINDOWS_FONTS, "BRUSHSCI.TTF"),
            os.path.join(WINDOWS_FONTS, "GILSANUB.TTF"),
            os.path.join(android, "Cutive-Regular.ttf"),
            os.path.join(android, "DancingScript-Regular.ttf"),
        ]

    if serif:
        if bold and italic:
            candidates += [
                os.path.join(WINDOWS_FONTS, "georgiaz.ttf"),
                os.path.join(android, "NotoSerif-BoldItalic.ttf"),
                os.path.join(android, "NotoSerif-Italic.ttf"),
                os.path.join(android, "Roboto-BoldItalic.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSerif-BoldItalic.ttf"),
            ]
        elif bold:
            candidates += [
                os.path.join(WINDOWS_FONTS, "georgiab.ttf"),
                os.path.join(WINDOWS_FONTS, "timesbd.ttf"),
                os.path.join(android, "NotoSerif-Bold.ttf"),
                os.path.join(android, "NotoSerifDisplay-Bold.ttf"),
                os.path.join(android, "Roboto-Bold.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSerif-Bold.ttf"),
            ]
        elif italic:
            candidates += [
                os.path.join(WINDOWS_FONTS, "georgiai.ttf"),
                os.path.join(WINDOWS_FONTS, "timesi.ttf"),
                os.path.join(android, "NotoSerif-Italic.ttf"),
                os.path.join(android, "Roboto-Italic.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSerif-Italic.ttf"),
            ]
        else:
            candidates += [
                os.path.join(WINDOWS_FONTS, "georgia.ttf"),
                os.path.join(WINDOWS_FONTS, "times.ttf"),
                os.path.join(android, "NotoSerif-Regular.ttf"),
                os.path.join(android, "NotoSerifDisplay-Regular.ttf"),
                os.path.join(android, "Roboto-Regular.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSerif.ttf"),
            ]
        candidates += [
            os.path.join(WINDOWS_FONTS, "DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf"),
            os.path.join(LINUX_FONTS, "DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf"),
        ]
    else:
        if bold and italic:
            candidates += [
                os.path.join(WINDOWS_FONTS, "arialbi.ttf"),
                os.path.join(android, "Roboto-BoldItalic.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSans-BoldOblique.ttf"),
            ]
        elif bold:
            candidates += [
                os.path.join(WINDOWS_FONTS, "arialbd.ttf"),
                os.path.join(WINDOWS_FONTS, "segoeuib.ttf"),
                os.path.join(android, "Roboto-Bold.ttf"),
                os.path.join(android, "RobotoCondensed-Bold.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSans-Bold.ttf"),
            ]
        elif italic:
            candidates += [
                os.path.join(WINDOWS_FONTS, "ariali.ttf"),
                os.path.join(android, "Roboto-Italic.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSans-Oblique.ttf"),
            ]
        else:
            candidates += [
                os.path.join(WINDOWS_FONTS, "arial.ttf"),
                os.path.join(WINDOWS_FONTS, "segoeui.ttf"),
                os.path.join(android, "Roboto-Regular.ttf"),
                os.path.join(android, "RobotoCondensed-Regular.ttf"),
                os.path.join(BUNDLED_FONTS, "DejaVuSans.ttf"),
            ]
        candidates += [
            os.path.join(WINDOWS_FONTS, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
            os.path.join(LINUX_FONTS, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
        ]

    # Remove vazios preservando a ordem.
    return [path for path in candidates if path]
