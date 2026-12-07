"""
Provedores de geração de imagens para o Ateliê de Colorir.

Cada provedor recebe um prompt e devolve os bytes de uma imagem.
Nenhuma dependência além de requests/Pillow é necessária.
"""

from __future__ import annotations

import base64
import io
import json
import os
import time
import urllib.parse
from typing import Callable, Optional

import requests


class ProviderError(Exception):
    """Erro de um provedor, com indicação se vale a pena tentar de novo."""

    def __init__(self, message: str, retry_after: float = 0, transient: bool = True):
        super().__init__(message)
        self.retry_after = retry_after
        self.transient = transient


StatusCallback = Callable[[str], None]


def _log(cb: Optional[StatusCallback], message: str) -> None:
    if cb:
        try:
            cb(message)
        except Exception:
            pass


def _looks_like_image(response: requests.Response) -> bool:
    ctype = (response.headers.get("content-type") or "").lower()
    if "image" in ctype:
        return True
    # Alguns proxies devolvem application/octet-stream
    head = response.content[:12]
    return head.startswith(b"\xff\xd8") or head.startswith(b"\x89PNG") or head.startswith(b"RIFF")


def _error_from_response(response: requests.Response) -> ProviderError:
    retry_after = 0
    try:
        retry_after = float(response.headers.get("retry-after") or 0)
    except Exception:
        pass
    detail = ""
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                detail = err.get("message") or err.get("code") or ""
            elif isinstance(err, str):
                detail = err
            detail = detail or data.get("message") or data.get("detail") or ""
    except Exception:
        detail = (response.text or "")[:220]
    if not detail:
        detail = (response.text or "")[:220]
    return ProviderError(
        f"HTTP {response.status_code}: {detail}".strip(),
        retry_after=retry_after,
        transient=response.status_code in (402, 408, 425, 429, 500, 502, 503, 504),
    )


def _request_with_retries(
    method: str,
    url: str,
    *,
    headers: Optional[dict] = None,
    params: Optional[dict] = None,
    json_body: Optional[dict] = None,
    timeout: int = 180,
    attempts: int = 4,
    status_cb: Optional[StatusCallback] = None,
    label: str = "API",
) -> requests.Response:
    last_error: Optional[ProviderError] = None
    for attempt in range(1, attempts + 1):
        try:
            _log(status_cb, f"Conectando a {label} (tentativa {attempt}/{attempts})...")
            response = requests.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
                timeout=timeout,
            )
            if response.status_code == 200 and _looks_like_image(response):
                return response
            if response.status_code == 200 and not _looks_like_image(response):
                # Pode ser um JSON de erro disfarçado
                raise _error_from_response(response)
            error = _error_from_response(response)
            last_error = error
            if not error.transient or attempt >= attempts:
                raise error
            wait = max(error.retry_after, min(60, 3 * attempt))
            _log(status_cb, f"{label} indisponível ({error}). Nova tentativa em {wait:.0f}s...")
            time.sleep(wait)
        except requests.exceptions.Timeout as exc:
            last_error = ProviderError(f"Tempo esgotado ao falar com {label}", transient=True)
            _log(status_cb, str(last_error))
            if attempt >= attempts:
                raise last_error from exc
            time.sleep(min(30, 4 * attempt))
        except requests.exceptions.RequestException as exc:
            last_error = ProviderError(f"Falha de rede com {label}: {exc}", transient=True)
            _log(status_cb, str(last_error))
            if attempt >= attempts:
                raise last_error from exc
            time.sleep(min(30, 4 * attempt))
    raise last_error or ProviderError(f"Falha desconhecida em {label}")


# ---------------------------------------------------------------------------
# Pollinations
# ---------------------------------------------------------------------------

def _build_prompt(prompt: str, mode: str = "lineart") -> str:
    if mode == "cover":
        return (
            f"{prompt}, professional book cover design, vibrant harmonious colors, "
            "decorative illustration, elegant composition, high quality, "
            "no text, no letters, no words, no watermark, no logo"
        )
    return (
        f"{prompt}, adult coloring book page, black and white line art, "
        "clean bold black outlines on pure white background, no shading, "
        "no gradients, no gray tones, no color, high contrast, print ready"
    )


def generate_pollinations_free(
    prompt: str,
    width: int,
    height: int,
    seed: int,
    status_cb: Optional[StatusCallback] = None,
    mode: str = "lineart",
) -> bytes:
    """API clássica e gratuita do Pollinations (1 imagem a cada ~45s por IP)."""
    encoded = urllib.parse.quote(_build_prompt(prompt, mode))
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width={width}&height={height}&nologo=true&model=flux&seed={seed}"
    )
    response = _request_with_retries(
        "GET",
        url,
        timeout=180,
        attempts=4,
        status_cb=status_cb,
        label="Pollinations (grátis)",
    )
    return response.content


def generate_pollinations_key(
    prompt: str,
    width: int,
    height: int,
    seed: int,
    api_key: str,
    status_cb: Optional[StatusCallback] = None,
    mode: str = "lineart",
) -> bytes:
    """API unificada do Pollinations com chave (sem marca d'água, sem espera)."""
    if not api_key:
        raise ProviderError("Chave do Pollinations não configurada.", transient=False)
    encoded = urllib.parse.quote(_build_prompt(prompt, mode))
    url = (
        f"https://gen.pollinations.ai/image/{encoded}"
        f"?width={width}&height={height}&nologo=true&model=flux&seed={seed}"
    )
    response = _request_with_retries(
        "GET",
        url,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=180,
        attempts=3,
        status_cb=status_cb,
        label="Pollinations (chave)",
    )
    return response.content


# ---------------------------------------------------------------------------
# AI Horde (gratuito, sem chave obrigatória, fila compartilhada)
# ---------------------------------------------------------------------------

def generate_horde(
    prompt: str,
    width: int,
    height: int,
    seed: int,
    api_key: str = "",
    status_cb: Optional[StatusCallback] = None,
    mode: str = "lineart",
) -> bytes:
    base = "https://stablehorde.net/api/v2"
    headers = {"apikey": api_key or "0000000000", "Content-Type": "application/json"}
    # Anônimo só consegue até 512px no maior lado.
    if max(width, height) > 512:
        scale = 512 / max(width, height)
        width = max(256, int(width * scale))
        height = max(256, int(height * scale))

    payload = {
        "prompt": _build_prompt(prompt, mode),
        "params": {
            "width": width - (width % 64),
            "height": height - (height % 64),
            "steps": 24,
            "cfg_scale": 7,
            "sampler_name": "k_euler",
            "n": 1,
            "seed": str(seed),
        },
        "models": ["Deliberate"],
        "nsfw": False,
        "r2": True,
        "shared": False,
    }
    _log(status_cb, "Enviando pedido para a fila do AI Horde...")
    response = requests.post(f"{base}/generate/async", headers=headers, json=payload, timeout=60)
    if response.status_code not in (200, 202):
        raise _error_from_response(response)
    job_id = response.json().get("id")
    if not job_id:
        raise ProviderError("AI Horde não devolveu um id de trabalho.", transient=True)

    started = time.time()
    last_wait = None
    while time.time() - started < 900:
        time.sleep(8)
        try:
            check = requests.get(f"{base}/generate/check/{job_id}", timeout=30).json()
        except Exception:
            continue
        wait_time = check.get("wait_time")
        queue = check.get("queue_position")
        if check.get("faulted"):
            raise ProviderError("O trabalho foi cancelado pelo AI Horde.", transient=True)
        if check.get("done"):
            status = requests.get(f"{base}/generate/status/{job_id}", timeout=60).json()
            generations = status.get("generations") or []
            if not generations:
                raise ProviderError("AI Horde não devolveu imagens.", transient=True)
            img = requests.get(generations[0]["img"], timeout=120)
            if img.status_code != 200 or not _looks_like_image(img):
                raise ProviderError("Não foi possível baixar a imagem do AI Horde.", transient=True)
            return img.content
        if wait_time != last_wait:
            last_wait = wait_time
            _log(status_cb, f"AI Horde: posição {queue}, previsão de {int(wait_time or 0)}s...")
    raise ProviderError("AI Horde demorou mais de 15 minutos.", transient=True)


# ---------------------------------------------------------------------------
# Hugging Face Inference
# ---------------------------------------------------------------------------

def generate_huggingface(
    prompt: str,
    width: int,
    height: int,
    seed: int,
    api_key: str,
    status_cb: Optional[StatusCallback] = None,
    mode: str = "lineart",
) -> bytes:
    if not api_key:
        raise ProviderError("Token do Hugging Face não configurado.", transient=False)
    models = [
        "black-forest-labs/FLUX.1-schnell",
        "stabilityai/stable-diffusion-xl-base-1.0",
    ]
    last_error: Optional[Exception] = None
    for model in models:
        try:
            _log(status_cb, f"Tentando modelo {model}...")
            response = requests.post(
                f"https://router.huggingface.co/hf-inference/models/{model}",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "inputs": _build_prompt(prompt, mode),
                    "parameters": {
                        "negative_prompt": "color, shading, gradient, gray, photograph, blur, text",
                        "num_inference_steps": 28,
                        "guidance_scale": 7.5,
                    },
                },
                timeout=240,
            )
            if response.status_code == 200 and _looks_like_image(response):
                return response.content
            last_error = _error_from_response(response)
        except Exception as exc:
            last_error = exc
    if isinstance(last_error, ProviderError):
        raise last_error
    raise ProviderError(f"Hugging Face falhou: {last_error}", transient=True)


# ---------------------------------------------------------------------------
# Replicate
# ---------------------------------------------------------------------------

def generate_replicate(
    prompt: str,
    width: int,
    height: int,
    seed: int,
    api_key: str,
    status_cb: Optional[StatusCallback] = None,
    mode: str = "lineart",
) -> bytes:
    if not api_key:
        raise ProviderError("Token do Replicate não configurado.", transient=False)
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "version": "39ed52f2a78e934b3ba6e2a89f5b1c712de7dfea535525255b1aa35c5565e08b",
        "input": {
            "prompt": _build_prompt(prompt, mode),
            "negative_prompt": "color, shading, gradient, gray, photograph, blur, text",
            "width": min(1024, width),
            "height": min(1024, height),
            "num_inference_steps": 30,
            "guidance_scale": 7.5,
        },
    }
    response = requests.post(
        "https://api.replicate.com/v1/predictions",
        headers=headers,
        json=payload,
        timeout=60,
    )
    if response.status_code not in (200, 201):
        raise _error_from_response(response)
    prediction = response.json()
    poll_url = prediction.get("urls", {}).get("get")
    if not poll_url:
        raise ProviderError("Replicate não devolveu URL de acompanhamento.", transient=True)
    started = time.time()
    while time.time() - started < 600:
        time.sleep(5)
        status = requests.get(poll_url, headers=headers, timeout=30).json()
        state = status.get("status")
        if state == "succeeded":
            output = status.get("output")
            url = output[0] if isinstance(output, list) else output
            if not url:
                raise ProviderError("Replicate não devolveu imagem.", transient=True)
            image = requests.get(url, timeout=120)
            if image.status_code == 200 and _looks_like_image(image):
                return image.content
            raise ProviderError("Não foi possível baixar a imagem do Replicate.", transient=True)
        if state in ("failed", "canceled"):
            raise ProviderError(f"Replicate falhou: {status.get('error')}", transient=True)
        _log(status_cb, f"Replicate: {state}...")
    raise ProviderError("Replicate demorou mais de 10 minutos.", transient=True)


# ---------------------------------------------------------------------------
# Texto (histórias)
# ---------------------------------------------------------------------------

def _request_text(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[dict] = None,
    json_body: Optional[dict] = None,
    timeout: int = 180,
    attempts: int = 3,
    status_cb: Optional[StatusCallback] = None,
    label: str = "Texto",
) -> str:
    """Faz um pedido que devolve texto (com novas tentativas)."""
    last_error: Optional[ProviderError] = None
    for attempt in range(1, attempts + 1):
        try:
            _log(status_cb, f"Conectando a {label} (tentativa {attempt}/{attempts})...")
            response = requests.request(
                method,
                url,
                headers=headers,
                json=json_body,
                timeout=timeout,
            )
            if response.status_code == 200:
                text = (response.text or "").strip()
                if text:
                    return text
                raise ProviderError("Resposta vazia do serviço de texto.", transient=True)
            error = _error_from_response(response)
            last_error = error
            if not error.transient or attempt >= attempts:
                raise error
            wait = max(error.retry_after, min(45, 3 * attempt))
            _log(status_cb, f"{label} indisponível ({error}). Nova tentativa em {wait:.0f}s...")
            time.sleep(wait)
        except requests.exceptions.Timeout as exc:
            last_error = ProviderError(f"Tempo esgotado ao falar com {label}", transient=True)
            _log(status_cb, str(last_error))
            if attempt >= attempts:
                raise last_error from exc
            time.sleep(min(20, 4 * attempt))
        except requests.exceptions.RequestException as exc:
            last_error = ProviderError(f"Erro de rede em {label}: {exc}", transient=True)
            _log(status_cb, str(last_error))
            if attempt >= attempts:
                raise last_error from exc
            time.sleep(min(20, 4 * attempt))
    raise last_error or ProviderError("Não foi possível gerar o texto.")


def generate_text(
    prompt: str,
    provider: str = "pollinations",
    api_key: str = "",
    status_cb: Optional[StatusCallback] = None,
    seed: int = 0,
    timeout: int = 180,
) -> str:
    """Gera texto (a história do livro) usando um serviço gratuito."""
    provider = (provider or "pollinations").lower()
    if provider == "pollinations_key":
        if not api_key:
            raise ProviderError("Chave do Pollinations não configurada.", transient=False)
        url = f"https://gen.pollinations.ai/text/{urllib.parse.quote(prompt)}"
        return _request_text(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            status_cb=status_cb,
            label="Pollinations (texto)",
        )
    if provider in ("pollinations", "horde", ""):
        # A API gratuita espera uma conversa no formato "messages".
        body = {
            "model": "openai",
            "messages": [{"role": "user", "content": prompt}],
        }
        if seed:
            body["seed"] = str(seed)
        return _request_text(
            "https://text.pollinations.ai/",
            method="POST",
            json_body=body,
            timeout=timeout,
            status_cb=status_cb,
            label="Pollinations (texto)",
        )
    raise ProviderError(f"Provedor de texto desconhecido: {provider}", transient=False)


# ---------------------------------------------------------------------------
# Fachada
# ---------------------------------------------------------------------------

PROVIDER_LABELS = {
    "pollinations": "Pollinations (grátis)",
    "pollinations_key": "Pollinations (chave)",
    "horde": "AI Horde (grátis)",
    "huggingface": "Hugging Face",
    "replicate": "Replicate",
    "local": "Padrões locais (instantâneo)",
}

# Intervalo mínimo entre chamadas, em segundos.
PROVIDER_DELAY = {
    "pollinations": 46,
    "pollinations_key": 1.5,
    "horde": 2,
    "huggingface": 2,
    "replicate": 2,
    "local": 0,
}


def generate_image(
    prompt: str,
    provider: str,
    width: int,
    height: int,
    seed: int,
    api_key: str = "",
    status_cb: Optional[StatusCallback] = None,
    mode: str = "lineart",
) -> bytes:
    provider = (provider or "pollinations").lower()
    if provider == "pollinations":
        return generate_pollinations_free(prompt, width, height, seed, status_cb, mode)
    if provider == "pollinations_key":
        return generate_pollinations_key(prompt, width, height, seed, api_key, status_cb, mode)
    if provider == "horde":
        return generate_horde(prompt, width, height, seed, api_key, status_cb, mode)
    if provider == "huggingface":
        return generate_huggingface(prompt, width, height, seed, api_key, status_cb, mode)
    if provider == "replicate":
        return generate_replicate(prompt, width, height, seed, api_key, status_cb, mode)
    raise ProviderError(f"Provedor desconhecido: {provider}", transient=False)
