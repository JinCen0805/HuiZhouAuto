"""登录验证码识别（本地 OCR，不依赖打码平台/网络）。

本地登录页验证码为 160×70、4 位数字/小写字母、随机颜色 + 干扰线，用 ddddocr
（onnxruntime 模型）识别；模型首次加载约 0.5s，之后单张 ~5ms。

依赖：`pip install --user ddddocr`（用户级安装，不改 DSH 运行时目录）。
"""
from __future__ import annotations

_ocr = None


def _get_ocr():
    global _ocr
    if _ocr is None:
        try:
            import ddddocr
        except ImportError as exc:  # noqa: BLE001
            raise RuntimeError(
                "未安装验证码 OCR 依赖 ddddocr：请执行 "
                "`python -m pip install --user ddddocr`") from exc
        _ocr = ddddocr.DdddOcr(show_ad=False)
    return _ocr


def recognize(png_bytes: bytes) -> str:
    """识别验证码图片，返回清洗后的字母数字串（通常 4 位）。"""
    if not png_bytes:
        return ""
    text = _get_ocr().classification(png_bytes) or ""
    return "".join(ch for ch in text if ch.isalnum())
