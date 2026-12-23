"""In-memory recognition. No persistence of original files or unsolicited cloud fallback."""

import ctypes
import sys
from functools import lru_cache
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore

import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageOps

from .settings import ROOT

MODELS = ROOT / "models/zh"
slots = BoundedSemaphore(1)


@lru_cache(maxsize=1)
def preload_runtime():
    # The Windows system DLL may implement an older ABI than the Python wheels.
    capi = Path(find_spec("onnxruntime").origin).parent / "capi"
    if sys.platform == "win32":
        return ctypes.WinDLL(str(capi / "onnxruntime.dll"))
    # Linux sherpa-onnx-core provides the matching runtime for this binary.
    return None


@lru_cache(maxsize=1)
def speech_model():
    preload_runtime()
    import sherpa_onnx

    files = {
        key: str(MODELS / f"{key}-epoch-99-avg-1.int8.onnx") for key in ("encoder", "decoder", "joiner")
    }
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(MODELS / "tokens.txt"), num_threads=2, **files
    )


@lru_cache(maxsize=1)
def ocr_model():
    preload_runtime()
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def speech_ready() -> bool:
    return (MODELS / "tokens.txt").is_file() and all(
        (MODELS / f"{k}-epoch-99-avg-1.int8.onnx").is_file() for k in ("encoder", "decoder", "joiner")
    )


def speech(data: bytes) -> str:
    if len(data) % 2 or not 6400 <= len(data) <= 60 * 32000:
        raise HTTPException(422, "请提供 0.2 至 60 秒的有效语音。")
    if not speech_ready():
        raise HTTPException(503, "本地语音模型未安装，请改用文字输入。")
    samples = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
    model = speech_model()
    stream = model.create_stream()
    stream.accept_waveform(16000, samples)
    stream.accept_waveform(16000, np.zeros(9600, dtype=np.float32))
    stream.input_finished()
    while model.is_ready(stream):
        model.decode_stream(stream)
    return model.get_result(stream).strip()


def ocr(data: bytes) -> str:
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as image:
            if image.width * image.height > 16_000_000 or max(image.size) > 9000 or image.is_animated:
                raise HTTPException(422, "请使用不超过 1600 万像素的静态报告照片。")
            img = ImageOps.exif_transpose(image).convert("RGB")
            img.thumbnail((2048, 2048))
    except (Image.DecompressionBombError, ValueError, OSError, SyntaxError):
        raise HTTPException(422, "无法读取图片，请上传有效的 JPG 或 PNG。") from None
    lines, _ = ocr_model()(np.asarray(img)[:, :, ::-1].copy())
    return "\n".join(line[1] for line in lines or []).strip()


def recognize(kind: str, data: bytes) -> dict:
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "识别服务忙，请稍后再试。")
    try:
        result = speech(data) if kind == "voice" else ocr(data)
        if not result:
            raise HTTPException(422, "未识别到清晰内容，请重试或改用文字。")
        return {"text": result}
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - do not expose native provider errors or media metadata
        raise HTTPException(503, "本地识别暂时不可用，原文件未保存。") from None
    finally:
        slots.release()


def visual_frames(encoded: list[str]) -> list[str]:
    """Accept browser-sampled JPEG only. Decode and re-encode without metadata."""
    import base64

    result = []
    try:
        for raw in encoded:
            if not raw.startswith("data:image/jpeg;base64,") or len(raw) > 1_200_000:
                raise ValueError
            data = base64.b64decode(raw.split(",", 1)[1], validate=True)
            with Image.open(BytesIO(data), formats=["JPEG"]) as image:
                if max(image.size) > 1536 or min(image.size) < 8:
                    raise ValueError
                output = BytesIO()
                pixels = image.convert("RGB")
                pixels.info.clear()  # Pillow otherwise propagates JPEG comments.
                pixels.save(output, "JPEG", quality=90)
                result.append("data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode())
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "无法读取所选画面，请重新选择清晰的图片或短视频。") from None
    return result
