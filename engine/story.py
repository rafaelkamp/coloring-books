"""
Histórias para os livros de colorir com texto.

O módulo cuida de quatro coisas:

1. interpretar o roteiro no formato "Página X / Texto da história / Notas de
   ilustração";
2. montar o prompt que a IA recebe para escrever a história;
3. ter histórias prontas (offline) para quando não há IA disponível;
4. montar a página final: a ilustração com o texto da história logo abaixo.
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

try:
    from fonts import font_candidates
except ImportError:  # quando importado como pacote
    from .fonts import font_candidates

ENGINE_DIR = Path(__file__).resolve().parent
if not (ENGINE_DIR / "story_template.json").exists():
    _alt = os.environ.get("ATELIE_ENGINE_DIR", "")
    if _alt and (Path(_alt) / "story_template.json").exists():
        ENGINE_DIR = Path(_alt)
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import scenes  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


# ---------------------------------------------------------------------------
# Prompt padrão (modelo de roteiro)
# ---------------------------------------------------------------------------

def _load_template() -> Dict:
    path = ENGINE_DIR / "story_template.json"
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


_TEMPLATE = _load_template()

STORY_TEMPLATE = _TEMPLATE.get("prompt") or (
    "Crie em português do Brasil o roteiro original de um livro de colorir em forma de "
    "conto de fadas, para crianças de 4 a 7 anos."
)

STORY_EXAMPLE = _TEMPLATE.get("example") or ""


def build_story_prompt(request: str, theme: str = "", pages: int = 10) -> str:
    """Monta o prompt enviado ao modelo de texto."""
    parts = [STORY_TEMPLATE]
    if pages and pages != 10:
        parts[0] = parts[0].replace("divida a história em 10 páginas", f"divida a história em {pages} páginas")
    if theme:
        parts.append(f"Tema visual do livro: {theme}.")
    if request.strip():
        parts.append(f"Pedido do autor: {request.strip()}")
    parts.append(
        "Responda somente com o roteiro completo, usando exatamente os rótulos "
        '"Página X", "Texto da história:" e "Notas de ilustração:".'
    )
    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Leitura do roteiro
# ---------------------------------------------------------------------------

_MARKUP = r"^[ \t]*(?:#{1,6}[ \t]*)?(?:[-*•][ \t]*)?(?:\*+|_+)?[ \t]*"
_END = r"[ \t]*(?:\*+|_+)?[ \t]*(?::)?[ \t]*(?:\*+|_+)?[ \t]*$"

PAGE_RE = re.compile(_MARKUP + r"p[áa]gina[ \t]+(\d{1,2})" + _END, re.IGNORECASE)
TEXT_RE = re.compile(_MARKUP + r"texto[ \t]+d[ao][ \t]+hist[óo]ria", re.IGNORECASE)
NOTE_RE = re.compile(
    _MARKUP + r"(?:notas?[ \t]+d[ae][ \t]+ilustra[çc][ãa]o|ilustra[çc][ãa]o)",
    re.IGNORECASE,
)
MESSAGE_RE = re.compile(
    _MARKUP + r"mensagem[ \t]+educativa(?:[ \t]+do[ \t]+conto)?",
    re.IGNORECASE,
)
END_RE = re.compile(_MARKUP + r"fim[ \t]*[!.]*" + r"[ \t]*(?:\*+|_+)?[ \t]*$", re.IGNORECASE)


def _inline_rest(line: str, end: int) -> str:
    """Texto que vem logo depois do rótulo, na mesma linha.

    Aceita "Texto da história: Era uma vez..." e também o texto em outra linha.
    """
    rest = line[end:]
    rest = re.sub(r"^[ \t]*(?:\*+|_+)?[ \t]*(?::)?[ \t]*(?:\*+|_+)?[ \t]*", "", rest)
    rest = re.sub(r"(?:\*+|_+)[ \t]*$", "", rest)
    return rest.strip()


def _clean_lines(lines: List[str]) -> List[str]:
    return [line.strip() for line in lines if line.strip()]


def _clean_title(text: str) -> str:
    """Tira marcas de markdown e espaços extras do título."""
    cleaned = re.sub(r"^[ \t]*(?:#{1,6}[ \t]*)?(?:[-*•][ \t]*)?(?:\*+|_+)?[ \t]*", "", text or "")
    cleaned = re.sub(r"(?:\*+|_+)[ \t]*$", "", cleaned)
    return cleaned.strip(" \t-–—:")[:120]


def parse_story(text: str) -> Dict:
    """Lê um roteiro no formato combinado e devolve a história estruturada."""
    result: Dict = {
        "title": "",
        "summary": "",
        "message": "",
        "pages": [],
        "source_text": text or "",
    }
    if not text:
        return result

    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    pages: List[Dict] = []
    current: Optional[Dict] = None
    field: Optional[str] = None
    buffer: List[str] = []
    preamble: List[str] = []
    message_lines: List[str] = []
    in_message = False

    def flush() -> None:
        nonlocal buffer
        if current is None or field is None:
            buffer = []
            return
        content = " ".join(_clean_lines(buffer)).strip()
        if content or not (current.get(field) or "").strip():
            current[field] = content
        buffer = []

    for raw in lines:
        line = raw.rstrip()
        if END_RE.match(line):
            flush()
            field = None
            continue

        match = MESSAGE_RE.match(line)
        if match:
            flush()
            if current is not None:
                pages.append(current)
                current = None
            in_message = True
            field = None
            inline = _inline_rest(line, match.end())
            if inline:
                message_lines.append(inline)
            continue

        match = PAGE_RE.match(line)
        if match:
            flush()
            if current is not None:
                pages.append(current)
            current = {"index": int(match.group(1)), "text": "", "note": ""}
            field = None
            in_message = False
            continue

        match = TEXT_RE.match(line)
        if match:
            flush()
            if current is None or (current.get("text") or "").strip():
                # Roteiro sem "Página X": cada bloco de texto vira uma página.
                if current is not None:
                    pages.append(current)
                current = {"index": len(pages) + 1, "text": "", "note": ""}
            field = "text"
            in_message = False
            inline = _inline_rest(line, match.end())
            if inline:
                buffer.append(inline)
            continue

        match = NOTE_RE.match(line)
        if match:
            flush()
            if current is None:
                current = {"index": len(pages) + 1, "text": "", "note": ""}
            field = "note"
            in_message = False
            inline = _inline_rest(line, match.end())
            if inline:
                buffer.append(inline)
            continue

        if in_message:
            message_lines.append(line)
            continue
        if current is None and field is None:
            preamble.append(line)
            continue
        buffer.append(line)

    flush()
    if current is not None:
        pages.append(current)

    # Título e resumo vêm do começo do texto, antes da primeira página.
    head = _clean_lines(preamble)
    if head:
        result["title"] = _clean_title(head[0])
        if len(head) > 1 and len(head[1]) <= 200:
            result["summary"] = _clean_title(head[1])

    # Página sem número: usa a ordem em que aparecem.
    for position, page in enumerate(pages, start=1):
        if not page.get("index"):
            page["index"] = position
        page["text"] = (page.get("text") or "").strip()
        page["note"] = (page.get("note") or "").strip()

    result["pages"] = pages
    result["message"] = " ".join(_clean_lines(message_lines)).strip()
    return result


def format_story(story: Dict) -> str:
    """Devolve a história no formato de roteiro (o mesmo que o app espera)."""
    lines: List[str] = []
    title = (story.get("title") or "").strip()
    if title:
        lines.append(title)
    summary = (story.get("summary") or "").strip()
    if summary:
        lines.append(summary)
    lines.append("")

    for page in story.get("pages", []):
        lines.append(f"Página {int(page.get('index', 0))}")
        lines.append("Texto da história:")
        lines.append((page.get("text") or "").strip())
        lines.append("")
        lines.append("Notas de ilustração:")
        lines.append((page.get("note") or "").strip())
        lines.append("")

    lines.append("Fim!")
    message = (story.get("message") or "").strip()
    if message:
        lines.append("")
        lines.append("Mensagem educativa do conto")
        lines.append(message)
    return "\n".join(lines).strip() + "\n"


def count_pages(text: str) -> int:
    """Conta as páginas de um roteiro (usado para validar antes de criar)."""
    return len(parse_story(text).get("pages", []))


# ---------------------------------------------------------------------------
# Histórias prontas (sem IA)
# ---------------------------------------------------------------------------

STORIES: Dict[str, Dict] = {
    "reino": {
        "keywords": ["reino", "castelo", "princesa", "fada", "drag", "magia", "conto de fadas"],
        "title": "O Reino da Aurora e o Sino Perdido",
        "summary": "Um conto de fadas sobre uma menina corajosa, um coelhinho curioso e o valor de um presente.",
        "message": "A verdadeira magia está na gentileza: ajudar quem precisa e oferecer o que temos de mais bonito.",
        "pages": [
            ("Era uma vez uma menina chamada Lia, que vivia num castelo de torres prateadas e sonhava com aventuras.",
             "Lia olhando pela janela do castelo de torres prateadas, com flores no jardim."),
            ("Certa manhã, Lia encontrou Tico, um coelhinho de orelhas longas, chorando perto do lago.",
             "Lia ajoelhada ao lado do coelhinho Tico, que chora perto de um lago com lilás."),
            ("— Perdi meu sino de prata — contou Tico. Sem ele, o reino inteiro perde o brilho da manhã.",
             "Tico mostrando a Lia um cordão vazio, enquanto o céu começa a clarear."),
            ("Lia decidiu ajudar. Juntos seguiram pela trilha, entre flores do campo e cogumelos brilhantes.",
             "Lia e Tico caminhando por uma trilha com flores e cogumelos gigantes."),
            ("No caminho, eles conheceram a fada Aurora, que tinha asas de cristal e sapatos de folha.",
             "A fada Aurora voando diante de Lia e Tico, cercada por flores mágicas."),
            ("Aurora contou que o sino dormia no alto da Montanha do Eco, guardado por um dragão cansado.",
             "Lia, Tico e Aurora olhando uma montanha enorme, com um dragão adormecido no topo."),
            ("Com muito cuidado, Lia se aproximou do dragão e ofereceu a flor que guardava no bolso.",
             "Lia oferecendo uma flor ao dragão simpático, enquanto Tico e Aurora observam."),
            ("O dragão acordou, sorriu e entregou o sino de prata. O reino inteiro voltou a brilhar.",
             "O dragão entregando o sino de prata, com Lia, Tico e Aurora comemorando."),
            ("Ao anoitecer, Tico pendurou o sino na torre mais alta, e o som ecoou por todo o reino.",
             "Tico levantando as patinhas enquanto o sino brilha na torre do castelo."),
            ("Lia, Tico e Aurora voltaram para casa. Naquela noite, aprenderam que um gesto gentil muda o mundo.",
             "Lia, Tico, Aurora e o dragão juntos diante do castelo, sob um céu estrelado."),
        ],
    },
    "floresta": {
        "keywords": ["floresta", "animal", "jardim", "passarinho", "urso", "gato", "planta", "campo"],
        "title": "A Menina que Plantou uma Luz",
        "summary": "Um conto sobre uma menina que descobre que cuidar das pequenas coisas faz crescer coisas poderosas.",
        "message": "Cuidar do que é pequeno faz o mundo ficar grande. Todo gesto de carinho conta.",
        "pages": [
            ("Era uma vez uma menina chamada Bel, que morava numa casa pequena cercada de grama e trevos.",
             "Bel parada diante da casinha no campo, com trevos e grama ao redor."),
            ("Todo dia, Bel regava as plantas e cantava para os passarinhos que pousavam perto da janela.",
             "Bel regando as plantas e cantando para passarinhos pousados na janela."),
            ("Um dia, Piu, um passarinho de peito azul, chegou com as asas molhadas e muito triste.",
             "O passarinho Piu com asas molhadas diante de Bel, dentro da casinha."),
            ("— Perdi meu caminho e não consigo voar — disse Piu. Bel prometeu ajudar o novo amigo.",
             "Piu olhando para o céu enquanto Bel estende a mão para ajudar."),
            ("Bel fez um ninho de palha macia e plantou girassóis para dar sombra ao passinho.",
             "Bel montando um ninho de palha ao lado de girassóis altos."),
            ("No jardim, Sabiá, a coruja sábia, mostrou que os girassóis já apontavam para o sol.",
             "A coruja Sabiá pousada entre girassóis, enquanto Bel observa atentamente."),
            ("Bel regou todos os dias, mesmo quando chovia. As folhas ficaram verdes e fortes.",
             "Bel regando girassóis sob a chuva, com gotas caindo sobre as folhas."),
            ("Com o passar dos dias, os girassóis ficaram altos, e Piu ganhou forças para voar.",
             "Girassóis altos e o passarinho Piu abrindo as asas diante de Bel."),
            ("Na primavera, Piu cantou no galho mais alto e chamou os outros passarinhos para o jardim.",
             "Passarinhos pousados nos girassóis, enquanto Bel sorri com as mãos no colo."),
            ("Bel percebeu que, quando ela cuidava das pequenas coisas, o mundo inteiro crescia junto.",
             "Bel abraçando Piu entre girassóis altos, com o jardim inteiro florescendo."),
        ],
    },
    "mar": {
        "keywords": ["mar", "oceano", "praia", "baleia", "navio", "porto", "onda", "barco"],
        "title": "Marina e a Canção da Baleia",
        "summary": "Um conto sobre uma menina do litoral que aprende a ouvir o mar e a ajudar quem se perde.",
        "message": "Saber ouvir quem pede ajuda também é uma forma de coragem. Ninguém precisa estar sozinho.",
        "pages": [
            ("Era uma vez uma menina chamada Marina, que vivia numa vila de casas coloridas perto do mar.",
             "Marina olhando o mar azul da vila de casas coloridas ao amanhecer."),
            ("Certo dia, a vela de seu barco sumiu, e Marina não conseguiu voltar para casa a tempo.",
             "Marina no cais de madeira, ao lado do barco sem vela, com ondas grandes."),
            ("Foi então que ela ouviu uma canção suave: era Junia, uma baleia que cantava para viajantes.",
             "A baleia Junia emergindo das ondas, com gotinhas de água e a menina ao lado."),
            ("— Perdi o caminho de volta — disse Marina. Junia prometeu levá-la de volta até a praia.",
             "Marina conversando com a baleia Junia, que emerge das ondas calmamente."),
            ("Juntas, atravessaram o mar enquanto a lua crescia e as estrelas apareciam no céu.",
             "Marina sobre o dorso da baleia Junia, sob um céu estrelado com a lua."),
            ("No caminho, um polvo chamado Pipo se escondeu entre as pedras, com medo de ficar sozinho.",
             "O polvo Pipo escondido entre as rochas, com Marina e Junia por perto."),
            ("Marina acenou para Pipo e cantou com ele até que ele se animasse a sair da pedra.",
             "Marina cantando para o polvo Pipo, que sai timidamente de trás da rocha."),
            ("Junia os levou até a praia, e a vila inteira estava esperando com lanternas acesas.",
             "A baleia Junia na beira da praia, com a vila iluminada por muitas lanternas."),
            ("Aquela noite, Junia cantou para toda a vila, e as crianças dançaram na areia.",
             "Crianças dançando na areia sob a luz da lua, com a baleia Junia por perto."),
            ("Marina nunca mais se perdeu: agora sabia que o mar guarda histórias para quem sabe ouvir.",
             "Marina e Pipo na praia, vendo Junia saltar entre as ondas ao entardecer."),
        ],
    },
    "espaco": {
        "keywords": ["espaco", "planeta", "estrela", "astronauta", "foguete", "galaxia", "lua", "nave"],
        "title": "Tomé e o Planeta que Esqueceu as Estrelas",
        "summary": "Um conto sobre um menino que descobre que até um planetinho esquecido tem brilho para partilhar.",
        "message": "Brilhar é bonito, mas brilhar junto é melhor. Ninguém brilha sozinho.",
        "pages": [
            ("Era uma vez um menino chamado Tomé, que contava estrelas pela janela do seu quarto.",
             "Tomé na janela do quarto, olhando um céu estrelado com o telescópio."),
            ("Uma noite, uma estrela bem brilhante caiu perto do galo d'água e pediu ajuda ao menino.",
             "A estrela Luma brilhando perto de Tomé, agachado no jardim à noite."),
            ("— Perdi a luz do meu planeta — disse Luma. Ele estava escuro e triste no céu.",
             "Luma mostrando a Tomé um planeta apagado no céu estrelado."),
            ("Tomé pegou sua nave de papel e chamou Bip, seu robô de bolso, para ajudar na missão.",
             "Tomé e o robô Bip dentro de uma nave de papel, prontos para decolar."),
            ("Eles atravessaram o céu, passando por Saturno e pelos cometas, até chegar ao planetinho.",
             "Tomé e Bip em uma nave entre planetas, com cometas e estrelas ao redor."),
            ("O planeta tinha uma floresta escura e um sol apagado. Bip encontrou o interruptor da luz.",
             "O planetinho escuro, com Tomé, Bip e Luma perto de um sol apagado."),
            ("Tomé girou a manivela do moinho e o sol voltou a brilhar, aquecendo a floresta inteira.",
             "Tomé girando um moinho de luz enquanto a floresta do planeta floresce."),
            ("Com o sol aceso, os desenhos do chão ganharam cor e os animais voltaram a cantar.",
             "Animais do planeta saltando entre flores coloridas, com o sol aceso."),
            ("Luma ficou tão feliz que repartiu sua luz com as outras estrelas, clareando o céu inteiro.",
             "Luma repartindo sua luz entre estrelas, que brilham ao redor de Tomé e Bip."),
            ("Tomé voltou para casa e passou a cuidar de todas as estrelas do seu quintal.",
             "Tomé e Bip no jardim à noite, olhando o céu cheio de estrelas brilhantes."),
        ],
    },
}

THEME_TO_STORY = {
    "ocean": "mar",
    "space": "espaco",
    "animals": "floresta",
    "nature": "floresta",
    "flowers": "floresta",
    "fantasy": "reino",
    "christmas": "reino",
    "japanese": "reino",
}


def pick_story_template(request: str = "", theme: str = "") -> str:
    """Escolhe a história mais parecida com o pedido do usuário."""
    text = scenes.normalize(request or "")
    for key, story in STORIES.items():
        for word in story["keywords"]:
            if scenes.has(text, word):
                return key
    return THEME_TO_STORY.get(theme or "", "reino")


def local_story(request: str = "", theme: str = "", seed: int = 0) -> Dict:
    """Monta uma história completa no formato de roteiro, sem usar IA."""
    key = pick_story_template(request, theme)
    template = STORIES[key]
    pages = []
    for index, (text, note) in enumerate(template["pages"], start=1):
        pages.append({"index": index, "text": text, "note": note})
    return {
        "title": template["title"],
        "summary": template["summary"],
        "message": template["message"],
        "pages": pages,
        "source": "local",
        "template": key,
    }


# ---------------------------------------------------------------------------
# Prompt de ilustração
# ---------------------------------------------------------------------------

def illustration_prompt(note: str, theme_name: str = "", extra: str = "") -> str:
    """Monta o pedido de arte para a página da história."""
    note = (note or "").strip()
    parts = [note]
    if theme_name:
        parts.append(f"ambiente do livro: {theme_name}")
    parts.append("ilustração de livro de colorir infantil")
    if extra:
        parts.append(extra)
    parts.append("personagens sempre iguais, clima acolhedor")
    return ", ".join(part for part in parts if part)


# ---------------------------------------------------------------------------
# Montagem da página (texto + desenho)
# ---------------------------------------------------------------------------

def _font(size: int, *, bold: bool = False, serif: bool = True) -> ImageFont.FreeTypeFont:
    for path in font_candidates(serif=serif, bold=bold):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, max(10, int(size)))
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: float) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def compose_page(
    art_bytes: bytes,
    text: str,
    page_size: Tuple[int, int],
    accent: str = "#C9A227",
    page_number: Optional[int] = None,
) -> bytes:
    """Junta o desenho e o texto da história em uma página pronta para imprimir."""
    page_w, page_h = page_size
    art = Image.open(io.BytesIO(art_bytes)).convert("RGB")
    canvas = Image.new("RGB", (page_w, page_h), "white")
    canvas.paste(art, (0, 0))
    draw = ImageDraw.Draw(canvas)

    band_top = art.height
    band_h = max(120, page_h - band_top)
    margin = int(page_w * 0.08)

    # Linha divisória e detalhe decorativo
    accent_rgb = tuple(int(accent[i : i + 2], 16) for i in (1, 3, 5)) if len(accent) == 7 else (201, 162, 39)
    draw.line([(margin, band_top), (page_w - margin, band_top)], fill=accent_rgb, width=max(2, page_w // 500))
    dot_r = max(3, page_w // 300)
    draw.ellipse(
        [(page_w // 2 - dot_r, band_top - dot_r), (page_w // 2 + dot_r, band_top + dot_r)],
        outline=accent_rgb,
        width=max(1, page_w // 900),
    )

    clean = " ".join((text or "").split())
    size = int(band_h * 0.115)
    font = _font(size)
    lines = _wrap_text(draw, clean, font, page_w - 2 * margin)
    while len(lines) * size * 1.35 > band_h * 0.72 and size > int(band_h * 0.05):
        size -= max(2, size // 18)
        font = _font(size)
        lines = _wrap_text(draw, clean, font, page_w - 2 * margin)

    line_h = size * 1.35
    total_h = len(lines) * line_h
    y = band_top + max(size * 0.6, (band_h - total_h) / 2 - size * 0.1)
    for line in lines:
        draw.text((page_w / 2, y), line, font=font, fill=(32, 28, 24), anchor="ma")
        y += line_h

    if page_number:
        small = _font(int(page_h * 0.016), serif=False)
        draw.text(
            (page_w - margin, page_h - int(band_h * 0.08)),
            str(page_number),
            font=small,
            fill=(120, 112, 104),
            anchor="ra",
        )

    out = io.BytesIO()
    canvas.save(out, format="PNG", dpi=(300, 300), optimize=True)
    return out.getvalue()


# ---------------------------------------------------------------------------
# Linha de comando (usada pelo PHP para gerar a história antes do livro)
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Gerador de histórias do Ateliê de Colorir")
    parser.add_argument("--mode", default="local", choices=["local", "ai"])
    parser.add_argument("--prompt", default="")
    parser.add_argument("--theme", default="")
    parser.add_argument("--theme-name", default="")
    parser.add_argument("--provider", default="local")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument(
        "--request",
        default="",
        help="Arquivo JSON com as opções (usado pelo PHP para não passar texto pela linha de comando).",
    )
    args = parser.parse_args(argv)

    options = {
        "mode": args.mode,
        "prompt": args.prompt,
        "theme": args.theme,
        "theme_name": args.theme_name,
        "provider": args.provider,
        "api_key": args.api_key,
        "pages": args.pages,
    }

    if args.request:
        try:
            with open(args.request, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                options.update({key: data[key] for key in options if key in data})
        except Exception as exc:
            sys.stdout.write(json.dumps({"ok": False, "error": f"Pedido inválido: {exc}"}, ensure_ascii=False))
            return 1

    mode = str(options.get("mode") or "local").lower()
    request_text = str(options.get("prompt") or "")
    theme_key = str(options.get("theme") or "")
    theme_name = str(options.get("theme_name") or "")
    provider = str(options.get("provider") or "local")
    api_key = str(options.get("api_key") or "")
    pages = int(options.get("pages") or 10)

    try:
        if mode == "ai":
            import providers

            prompt = build_story_prompt(request_text, theme_name, pages)
            raw = providers.generate_text(
                prompt,
                provider=provider,
                api_key=api_key,
            )
            parsed = parse_story(raw)
            if len(parsed.get("pages", [])) < 2:
                raise ValueError("A IA não devolveu um roteiro no formato esperado.")
            parsed["source"] = "ia"
        else:
            parsed = local_story(request_text, theme_key)
            parsed["source"] = "local"

        payload = {
            "ok": True,
            "story": parsed,
            "text": format_story(parsed),
        }
        sys.stdout.write(json.dumps(payload, ensure_ascii=False))
        return 0
    except Exception as exc:
        sys.stdout.write(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
