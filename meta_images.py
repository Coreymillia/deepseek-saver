#!/usr/bin/env python3
"""Meta image generation client for Illustrated Adventure.

Mirrors the Meta image API used by DaliCam:
- POST https://api.meta.ai/v1/images/generations (text-to-image)
- POST https://api.meta.ai/v1/images/edits (image-to-image, optional source)
"""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

META_IMAGES_ENDPOINT = "https://api.meta.ai/v1/images/generations"
META_IMAGES_EDITS_ENDPOINT = "https://api.meta.ai/v1/images/edits"
META_DEFAULT_TIMEOUT = 180.0
META_IMAGE_COST_NOTE = "~$0.01/image approximate"

META_MODELS = (
    {
        "id": "muse-image-2.0",
        "name": "Muse Image 2",
        "short": "MUSE IMAGE 2",
    },
    {
        "id": "muse-image-1.0",
        "name": "Muse Image 1",
        "short": "MUSE IMAGE 1",
    },
)

DEFAULT_META_MODEL = "muse-image-2.0"
META_MODEL_IDS = tuple(model["id"] for model in META_MODELS)


@dataclass
class ImageGenerationResult:
    ok: bool
    message: str
    image_path: Path | None = None


def get_meta_model(model_id: str) -> dict:
    for model in META_MODELS:
        if model["id"] == model_id:
            return model
    return META_MODELS[0]


def meta_model_name(model_id: str) -> str:
    return get_meta_model(model_id)["name"]


def meta_model_short(model_id: str) -> str:
    return get_meta_model(model_id)["short"]


def normalize_meta_model(model_id) -> str:
    if isinstance(model_id, str):
        value = model_id.strip()
        if value in META_MODEL_IDS:
            return value
    return DEFAULT_META_MODEL


def _extract_error_message(raw: bytes) -> str:
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, json.JSONDecodeError):
        text = raw.decode("utf-8", "replace").strip()
        return text[:320]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str) and message:
                return message
        elif isinstance(error, str) and error:
            return error
        message = data.get("message")
        if isinstance(message, str) and message:
            return message
    return ""


def _find_b64_json(value) -> str | None:
    if isinstance(value, dict):
        candidate = value.get("b64_json")
        if isinstance(candidate, str) and candidate:
            return candidate
        for child in value.values():
            found = _find_b64_json(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_b64_json(child)
            if found:
                return found
    return None


def _extract_b64_json(raw: bytes) -> str | None:
    text = raw.decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except (ValueError, json.JSONDecodeError):
        data = None
    if data is not None:
        found = _find_b64_json(data)
        if found:
            return found
    # Fallback for a response containing extra JSON fragments around b64_json.
    match = re.search(r'"b64_json"\s*:\s*"([^"]+)"', text)
    if match:
        return match.group(1)
    return None


def _guess_mime_type(path: Path) -> str:
    extension = path.suffix.lower()
    if extension == ".png":
        return "image/png"
    if extension == ".webp":
        return "image/webp"
    if extension == ".gif":
        return "image/gif"
    guessed, _encoding = mimetypes.guess_type(str(path))
    return guessed or "image/jpeg"


def _build_request_body(
    model: str,
    prompt: str,
    source_image_base64: str = "",
    source_image_mime: str = "",
) -> dict:
    body: dict = {
        "model": model,
        "prompt": prompt,
        "n": 1,
        "output_format": "jpeg",
        "response_format": "b64_json",
    }
    if source_image_base64:
        body["images"] = [
            {
                "image_url": (
                    f"data:{source_image_mime or 'image/jpeg'};base64,"
                    f"{source_image_base64}"
                )
            }
        ]
    else:
        body["size"] = "1024x1024"
    return body


def generate_meta_image(
    api_key: str,
    model: str,
    prompt: str,
    output_path: Path,
    source_image_path: Path | None = None,
    timeout: float = META_DEFAULT_TIMEOUT,
) -> ImageGenerationResult:
    key = (api_key or "").strip()
    if not key:
        return ImageGenerationResult(False, "Meta API key is not configured.")
    if not isinstance(prompt, str) or not prompt.strip():
        return ImageGenerationResult(False, "Meta image prompt is empty.")

    output_path = Path(output_path)
    source_base64 = ""
    source_mime = ""
    endpoint = META_IMAGES_ENDPOINT
    if source_image_path is not None:
        source_path = Path(source_image_path)
        try:
            source_bytes = source_path.read_bytes()
        except OSError as exc:
            return ImageGenerationResult(
                False, f"Could not read source image for Meta: {exc}"
            )
        if not source_bytes:
            return ImageGenerationResult(False, "Source image is empty.")
        source_base64 = base64.b64encode(source_bytes).decode("ascii")
        source_mime = _guess_mime_type(source_path)
        endpoint = META_IMAGES_EDITS_ENDPOINT

    model_id = normalize_meta_model(model)
    body = _build_request_body(
        model_id,
        prompt.strip(),
        source_image_base64=source_base64,
        source_image_mime=source_mime,
    )
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "SystemScreensavers/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        try:
            error_raw = exc.read()
        except Exception:
            error_raw = b""
        detail = _extract_error_message(error_raw)
        message = f"Meta returned HTTP {exc.code}"
        if detail:
            message += f": {detail}"
        return ImageGenerationResult(False, message)
    except urllib.error.URLError as exc:
        return ImageGenerationResult(False, f"Meta request failed: {exc.reason}")
    except Exception as exc:  # noqa: BLE001 - network errors vary
        return ImageGenerationResult(False, f"Meta request failed: {exc}")

    if not raw:
        return ImageGenerationResult(False, "Meta returned an empty response.")

    image_data = _extract_b64_json(raw)
    if not image_data:
        detail = _extract_error_message(raw)
        message = "Meta response did not contain image data."
        if detail:
            message += f" {detail}"
        return ImageGenerationResult(False, message)

    try:
        decoded = base64.b64decode(image_data, validate=False)
    except Exception as exc:  # noqa: BLE001 - malformed base64
        return ImageGenerationResult(False, f"Could not decode Meta image data: {exc}")
    if not decoded:
        return ImageGenerationResult(False, "Meta returned empty image data.")

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = output_path.with_name(output_path.name + ".tmp")
        tmp.write_bytes(decoded)
        tmp.replace(output_path)
    except OSError as exc:
        return ImageGenerationResult(False, f"Could not save Meta image: {exc}")

    return ImageGenerationResult(True, "Meta image saved.", output_path)
