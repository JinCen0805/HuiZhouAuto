"""前置主链上传文件的展示名。

被控系统按本地文件名登记附件（WebUploader 的 file.name）。素材内容仍用
fixtures/files 里的测试 PDF，上传前复制成规定文件名，避免三处都显示同一份原名。
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from core.config import PACKAGE_ROOT

SOURCE_PDF = PACKAGE_ROOT / "fixtures" / "files" / "wjc测试文件.pdf"
NAMED_DIR = PACKAGE_ROOT / "fixtures" / "files" / "named"

ARGUMENT_REPORT_NAME = "线下论证测试报告.pdf"
UNIQUENESS_MINUTES_NAME = "唯一性论证测试会议纪要.pdf"
SUPPLIER_REPLY_SUFFIX = "调研响应测试文件.pdf"

_UNSAFE = re.compile(r'[\\/:*?"<>|\r\n\t]+')


def supplier_reply_filename(supplier_name: str) -> str:
    """供应商名 + 调研响应测试文件。名字为空时只用后缀，避免出现前导加号。"""
    name = _UNSAFE.sub("", str(supplier_name or "")).strip().rstrip(".")
    if not name:
        return SUPPLIER_REPLY_SUFFIX
    return f"{name}{SUPPLIER_REPLY_SUFFIX}"


def named_copy(filename: str, source: Path = SOURCE_PDF) -> Path:
    """把素材复制成规定文件名，返回复制后的路径。"""
    if not source.is_file():
        raise FileNotFoundError(f"上传素材不存在：{source}")
    safe = Path(filename).name
    if not safe or safe in {".", ".."}:
        raise ValueError(f"上传文件名不合法：{filename}")
    NAMED_DIR.mkdir(parents=True, exist_ok=True)
    target = NAMED_DIR / safe
    shutil.copyfile(source, target)
    return target
