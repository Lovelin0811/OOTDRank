from __future__ import annotations

import io
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings
from app.errors import ApiError

ImageKind = Literal["jpeg", "png", "gif", "webp", "heic", "unknown"]


def detect_kind(data: bytes) -> ImageKind:
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(data) >= 6 and data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand in (b"heic", b"heif", b"mif1", b"msf1", b"heix"):
            return "heic"
    return "unknown"


def _open_image(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        return ImageOps.exif_transpose(image)
    except UnidentifiedImageError as exc:
        raise ApiError(400, "无法识别为图片，请重新选择") from exc
    except OSError as exc:
        raise ApiError(400, "图片无法打开，请重新选择") from exc


def _to_rgb(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        alpha = image.split()[-1]
        background.paste(image.convert("RGBA"), mask=alpha)
        return background
    if image.mode == "P":
        return _to_rgb(image.convert("RGBA"))
    if image.mode != "RGB":
        return image.convert("RGB")
    return image


def _resize(image: Image.Image) -> Image.Image:
    max_edge = settings.analyze_image_max_edge
    width, height = image.size
    long_edge = max(width, height)
    if long_edge <= max_edge:
        return image
    scale = max_edge / float(long_edge)
    new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
    return image.resize(new_size, Image.Resampling.LANCZOS)


def _encode_jpeg(image: Image.Image) -> bytes:
    quality = 88
    while quality >= 55:
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
        data = buffer.getvalue()
        if len(data) <= settings.analyze_image_max_bytes:
            return data
        quality -= 8
    raise ApiError(413, "图片过大，请压缩后重选")


def prepare_analysis_jpeg(data: bytes) -> bytes:
    if not data:
        raise ApiError(400, "缺少图片文件")
    if len(data) > settings.max_upload_bytes:
        raise ApiError(413, "图片超过大小上限，请重选")

    kind = detect_kind(data)
    if kind == "unknown":
        raise ApiError(400, "不是支持的图片格式，请重新选择")
    if kind == "heic":
        raise ApiError(400, "暂不支持该图片格式，请改用 JPEG 或 PNG 后重选")

    image = _to_rgb(_open_image(data))
    image = _resize(image)
    jpeg = _encode_jpeg(image)
    if detect_kind(jpeg) != "jpeg":
        raise ApiError(400, "图片转换失败，请重新选择")
    return jpeg
