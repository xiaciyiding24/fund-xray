# -*- coding: utf-8 -*-
"""持仓截图 OCR：tesseract（主，需安装二进制+chi_sim）-> easyocr（备）。

OCR 属于可选重依赖：两者都不可用时返回 ok=False 与安装指引，
不影响文本粘贴/文件导入/链接三条导入路径。
"""
import os
import re
import shutil


def tesseract_available():
    return bool(shutil.which("tesseract"))


def easyocr_available():
    try:
        import easyocr  # noqa: F401
        return True
    except ImportError:
        return False


def _preprocess(image_path):
    """灰度+放大+二值化预处理，提升手机截图识别率。"""
    from PIL import Image, ImageOps
    img = Image.open(image_path)
    img = ImageOps.exif_transpose(img).convert("L")
    w, h = img.size
    if max(w, h) < 1800:
        scale = 1800.0 / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)))
    return img


def _ocr_tesseract(img):
    import io
    import pytesseract
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    try:
        return pytesseract.image_to_string(img, lang="chi_sim+eng",
                                           config="--psm 6")
    except pytesseract.TesseractError:
        # 无中文包时退化英文（至少能提数字/代码）
        return pytesseract.image_to_string(img, config="--psm 6")


def _ocr_easyocr(image_path):
    import easyocr
    reader = easyocr.Reader(["ch_sim", "en"], gpu=False)
    lines = reader.readtext(image_path, detail=0, paragraph=True)
    return "\n".join(lines)


def ocr_image(image_path):
    """截图 -> 文本行。返回 {ok, text, engine, error}。"""
    if not os.path.isfile(image_path):
        return {"ok": False, "text": "", "error": "文件不存在: %s" % image_path}
    ext = os.path.splitext(image_path)[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
        return {"ok": False, "text": "", "error": "不支持的图片格式: %s" % ext}

    engines = []
    if tesseract_available():
        engines.append(("tesseract", lambda: _ocr_tesseract(_preprocess(image_path))))
    if easyocr_available():
        engines.append(("easyocr", lambda: _ocr_easyocr(image_path)))
    if not engines:
        return {"ok": False, "text": "", "engine": None,
                "error": ("未安装 OCR 引擎：请安装 tesseract(含 chi_sim 语言包) 并加入 PATH，"
                          "或 pip install easyocr；也可以直接复制粘贴持仓文本导入")}

    errors = []
    for name, fn in engines:
        try:
            text = fn()
            cleaned = "\n".join(
                line.strip() for line in re.split(r"[\r\n]+", text or "") if line.strip())
            if cleaned.strip():
                return {"ok": True, "text": cleaned, "engine": name, "error": None}
            errors.append("%s: 空结果" % name)
        except Exception as exc:
            errors.append("%s: %s" % (name, exc))
    return {"ok": False, "text": "", "engine": None,
            "error": "OCR 全部失败: " + "; ".join(errors)}
