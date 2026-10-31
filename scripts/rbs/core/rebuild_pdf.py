"""
PDF 文件处理核心模块。

后续所有 PDF 的解析、读取、重组都应在本模块扩展，
GUI 或其他调用方不要直接操作文件字节。

实现思路（文件流原样写出）：
  1. PDF 不是 ZIP/OOXML 包，不能按 ZIP 部件拆开重组
  2. 读取源 PDF 的完整原始字节
  3. 通过临时文件流写出一个全新文件
  4. 下载后的 PDF 与源文件字节 100% 一致
     （页面、字体、图片、注释、表单、附件均保留）

说明：
  - 不解析、不重写 PDF 对象树 / xref，避免任何内容变化
  - 仅校验 %PDF- 文件头，拒绝明显不是 PDF 的文件
"""

from __future__ import annotations

import io
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Union

PDF_EXTENSIONS = {".pdf"}
PDF_MAGIC = b"%PDF-"

PathLike = Union[str, os.PathLike]


class PdfRebuildError(Exception):
    """PDF 文件无法按预期方式处理时抛出。"""


@dataclass(frozen=True)
class PdfPart:
    """整份 PDF 文件流的只读描述，供界面展示或后续解析使用。"""

    name: str
    file_size: int
    compress_size: int
    compress_type: int = -1
    is_dir: bool = False

    @property
    def compress_type_name(self) -> str:
        return "RAW"


def _as_path(src: PathLike) -> Path:
    return Path(src).expanduser().resolve()


def _validate_path(src: Path) -> None:
    if not src.exists():
        raise PdfRebuildError(f"文件不存在：{src}")
    if not src.is_file():
        raise PdfRebuildError(f"不是文件：{src}")
    if src.suffix.lower() not in PDF_EXTENSIONS:
        raise PdfRebuildError(
            f"不支持的扩展名 {src.suffix or '(无)'}。请上传 PDF 文件。"
        )


def _read_pdf_bytes(src: Path) -> bytes:
    _validate_path(src)
    data = src.read_bytes()
    if not data.startswith(PDF_MAGIC):
        raise PdfRebuildError("该文件不是有效的 PDF（缺少 %PDF- 文件头）。")
    return data


def _ensure_pdf_bytes(data: bytes) -> bytes:
    if not data.startswith(PDF_MAGIC):
        raise PdfRebuildError("该字节流不是有效的 PDF（缺少 %PDF- 文件头）。")
    return data


def _write_via_temp(dest_path: Path, data: bytes) -> Path:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=dest_path.stem + "_",
        suffix=dest_path.suffix or ".pdf",
        dir=dest_path.parent,
    )
    os.close(fd)
    write_path = Path(tmp_name)
    try:
        write_path.write_bytes(data)
        os.replace(write_path, dest_path)
        return dest_path
    except Exception:
        write_path.unlink(missing_ok=True)
        raise


def _same_bytes(src_path: Path, dest_path: Path) -> bool:
    if src_path.stat().st_size != dest_path.stat().st_size:
        return False
    with src_path.open("rb") as fa, dest_path.open("rb") as fb:
        while True:
            chunk_a = fa.read(1024 * 1024)
            chunk_b = fb.read(1024 * 1024)
            if chunk_a != chunk_b:
                return False
            if not chunk_a:
                return True


class PdfPackage:
    """PDF 文档的统一入口，后续解析逻辑也挂在这个类上。"""

    def __init__(self, path: PathLike):
        self.path = _as_path(path)
        data = _read_pdf_bytes(self.path)
        self._parts = (
            PdfPart(
                name=self.path.name,
                file_size=len(data),
                compress_size=len(data),
            ),
        )

    @property
    def parts(self) -> tuple[PdfPart, ...]:
        return self._parts

    @property
    def suffix(self) -> str:
        return self.path.suffix.lower()

    @property
    def file_size(self) -> int:
        return self.path.stat().st_size

    @property
    def container(self) -> str:
        return "raw"

    def read_part(self, name: str) -> bytes:
        """读取整份 PDF 的原始字节。"""
        if name != self.path.name:
            raise PdfRebuildError(f"部件不存在：{name}")
        return _read_pdf_bytes(self.path)

    def rebuild(self, dest: PathLike) -> Path:
        """按原始字节写出一个全新的 PDF 文件。"""
        return rebuild_pdf(self.path, dest)

    def verify_against(self, other: PathLike) -> bool:
        return verify_rebuild(self.path, other)


def rebuild_pdf(src: PathLike, dest: PathLike) -> Path:
    """
    读取源 PDF 完整原始字节，通过文件流写出全新副本。

    返回生成文件的绝对路径。内容与源文件 100% 一致。
    """
    src_path = _as_path(src)
    dest_path = Path(dest).expanduser().resolve()
    return _write_via_temp(dest_path, _read_pdf_bytes(src_path))


def rebuild_pdf_bytes(src: PathLike | bytes | BinaryIO) -> bytes:
    """返回 PDF 原始字节流，不落盘。内容与源文件 100% 一致。"""
    if isinstance(src, (bytes, bytearray)):
        return _ensure_pdf_bytes(bytes(src))
    if hasattr(src, "read"):
        return _ensure_pdf_bytes(src.read())  # type: ignore[union-attr]
    return _read_pdf_bytes(_as_path(src))  # type: ignore[arg-type]


def verify_rebuild(src: PathLike, dest: PathLike) -> bool:
    """校验两个 PDF 的整文件字节是否完全一致。"""
    return _same_bytes(_as_path(src), _as_path(dest))


def suggested_download_name(src: PathLike) -> str:
    path = Path(src)
    suffix = path.suffix.lower() if path.suffix.lower() in PDF_EXTENSIONS else ".pdf"
    return f"{path.stem}_rebuilt{suffix}"
