"""上传展示名：只改文件名，不改素材内容。"""
from __future__ import annotations

from core.upload_names import (
    ARGUMENT_REPORT_NAME,
    SOURCE_PDF,
    UNIQUENESS_MINUTES_NAME,
    named_copy,
    supplier_reply_filename,
)


def test_supplier_reply_filename_uses_company_name():
    assert supplier_reply_filename("惠州测试供应商一") == "惠州测试供应商一调研响应测试文件.pdf"


def test_supplier_reply_filename_strips_path_chars():
    assert supplier_reply_filename(' A/B:C*?"<>| ') == "ABC调研响应测试文件.pdf"


def test_supplier_reply_filename_blank_falls_back():
    assert supplier_reply_filename("  ") == "调研响应测试文件.pdf"


def test_named_copies_keep_pdf_bytes(tmp_path, monkeypatch):
    from core import upload_names

    monkeypatch.setattr(upload_names, "NAMED_DIR", tmp_path)
    report = named_copy(ARGUMENT_REPORT_NAME)
    minutes = named_copy(UNIQUENESS_MINUTES_NAME)
    reply = named_copy(supplier_reply_filename("供应商甲"))
    assert report.name == "线下论证测试报告.pdf"
    assert minutes.name == "唯一性论证测试会议纪要.pdf"
    assert reply.name == "供应商甲调研响应测试文件.pdf"
    assert report.read_bytes() == SOURCE_PDF.read_bytes()
    assert minutes.read_bytes() == report.read_bytes()
    assert reply.read_bytes() == report.read_bytes()
    assert minutes.name == UNIQUENESS_MINUTES_NAME
