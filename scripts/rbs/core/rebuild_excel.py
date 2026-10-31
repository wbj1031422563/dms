"""
Excel 文件处理核心模块。

后续所有 Excel 类型文件（.xlsx / .xlsm / .xltx / .xltm / .xlsb / .xls / .csv）
的解析、读取、重组都应在本模块扩展，GUI 或其他调用方不要直接操作 ZIP。

实现思路（ZIP 重组，适用于 OOXML）：
  1. .xlsx 本质是一个 ZIP 压缩包，内含多个 XML 和二进制部件
  2. 用 zipfile 打开源 .xlsx，遍历 ZIP 内每个部件
  3. 逐个读取原始字节，写入一个全新的 ZIP 文件
  4. 生成的新 .xlsx 是全新构建的干净包，保留 100% 内容
     （含图表 / 图片 / 透视表 / VBA 等）

旧版 .xls 不是 ZIP（OLE 复合文档）：
  - 无法按 ZIP 部件拆包
  - 下载时以二进制文件流原样写出，字节与源文件 100% 一致

.csv 是纯文本：
  - 不解析分隔符、编码或换行
  - 按原始字节完整写出（含 BOM / 编码 / 换行符）

说明：
  - 重组只复制部件/文件的原始字节，不解析、不改写 XML 或 CSV
  - OOXML 不沿用源 ZIP 的 extra / comment / 异常 flag，因此是“干净包”
"""

from __future__ import annotations

import io
import os
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterable, Union

EXCEL_ZIP_EXTENSIONS = {".xlsx", ".xlsm", ".xltx", ".xltm", ".xlsb"}
EXCEL_OLE_EXTENSIONS = {".xls"}
EXCEL_CSV_EXTENSIONS = {".csv"}
EXCEL_RAW_EXTENSIONS = EXCEL_OLE_EXTENSIONS | EXCEL_CSV_EXTENSIONS
EXCEL_EXTENSIONS = EXCEL_ZIP_EXTENSIONS | EXCEL_RAW_EXTENSIONS
OOXML_CONTENT_TYPES = "[Content_Types].xml"
OLE_MAGIC = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"

PathLike = Union[str, os.PathLike]


class ExcelRebuildError(Exception):
    """Excel 文件无法按预期方式处理时抛出。"""


@dataclass(frozen=True)
class ExcelPart:
    """ZIP 内部件或整文件流的只读描述，供界面展示或后续解析使用。"""

    name: str
    file_size: int
    compress_size: int
    compress_type: int
    is_dir: bool = False

    @property
    def compress_type_name(self) -> str:
        if self.compress_type == zipfile.ZIP_STORED:
            return "STORED"
        if self.compress_type == zipfile.ZIP_DEFLATED:
            return "DEFLATED"
        if self.compress_type < 0:
            return "RAW"
        return str(self.compress_type)


def _as_path(src: PathLike) -> Path:
    return Path(src).expanduser().resolve()


def _is_dir_entry(info: zipfile.ZipInfo) -> bool:
    if info.is_dir():
        return True
    return info.filename.endswith("/")


def _iter_file_infos(zf: zipfile.ZipFile) -> Iterable[zipfile.ZipInfo]:
    """遍历文件部件；目录条目跳过（OOXML 通常不需要目录项）。"""
    for info in zf.infolist():
        if _is_dir_entry(info):
            continue
        yield info


def _sort_ooxml_parts(infos: list[zipfile.ZipInfo]) -> list[zipfile.ZipInfo]:
    """让 [Content_Types].xml 靠前，更接近 Excel 自己生成的包结构。"""

    def key(info: zipfile.ZipInfo) -> tuple[int, str]:
        name = info.filename
        if name == OOXML_CONTENT_TYPES:
            return (0, name)
        if name.startswith("_rels/"):
            return (1, name)
        if name.startswith("docProps/"):
            return (2, name)
        if name.startswith("xl/"):
            return (3, name)
        return (4, name)

    return sorted(infos, key=key)


def _new_zip_info(name: str, date_time: tuple, compress_type: int) -> zipfile.ZipInfo:
    """构造干净的 ZipInfo，不复制源包的 extra / comment / 系统属性。"""
    info = zipfile.ZipInfo(filename=name, date_time=date_time)
    if compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        info.compress_type = compress_type
    else:
        info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 0
    info.create_version = 20
    info.extract_version = 20
    info.external_attr = 0o600 << 16
    return info


def _copy_parts(src_zip: zipfile.ZipFile, dest_zip: zipfile.ZipFile) -> int:
    count = 0
    for item in _sort_ooxml_parts(list(_iter_file_infos(src_zip))):
        data = src_zip.read(item.filename)
        dest_zip.writestr(
            _new_zip_info(item.filename, item.date_time, item.compress_type),
            data,
        )
        count += 1
    return count


def _validate_path(src: Path, zip_only: bool = False) -> str:
    if not src.exists():
        raise ExcelRebuildError(f"文件不存在：{src}")
    if not src.is_file():
        raise ExcelRebuildError(f"不是文件：{src}")
    suffix = src.suffix.lower()
    allowed = EXCEL_ZIP_EXTENSIONS if zip_only else EXCEL_EXTENSIONS
    if suffix not in allowed:
        raise ExcelRebuildError(
            f"不支持的扩展名 {src.suffix or '(无)'}。"
            f"请上传 {', '.join(sorted(allowed))} 文件。"
        )
    return suffix


def _open_excel_zip(src: Path) -> zipfile.ZipFile:
    _validate_path(src, zip_only=True)
    try:
        zf = zipfile.ZipFile(src, "r")
    except zipfile.BadZipFile as exc:
        raise ExcelRebuildError(
            "无法按 ZIP 打开该文件。可能是加密工作簿、损坏文件，或旧版 .xls / .csv（非 ZIP）。"
        ) from exc
    names = set(zf.namelist())
    if OOXML_CONTENT_TYPES not in names and src.suffix.lower() != ".xlsb":
        zf.close()
        raise ExcelRebuildError(
            f"ZIP 包中缺少 {OOXML_CONTENT_TYPES}，不像有效的 Excel OOXML 文件。"
        )
    return zf


def _read_raw_bytes(src: Path) -> bytes:
    suffix = _validate_path(src)
    data = src.read_bytes()
    if suffix in EXCEL_OLE_EXTENSIONS:
        if not data:
            raise ExcelRebuildError("该 .xls 文件是空的。")
        if not data.startswith(OLE_MAGIC):
            raise ExcelRebuildError(
                "该 .xls 不是有效的 OLE 复合文档（文件头不匹配）。"
            )
    return data


def _write_via_temp(dest_path: Path, data: bytes) -> Path:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=dest_path.stem + "_",
        suffix=dest_path.suffix,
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


def _raw_part(path: Path, data: bytes) -> ExcelPart:
    return ExcelPart(
        name=path.name,
        file_size=len(data),
        compress_size=len(data),
        compress_type=-1,
        is_dir=False,
    )


class ExcelPackage:
    """Excel 文档的统一入口，后续解析逻辑也挂在这个类上。"""

    def __init__(self, path: PathLike):
        self.path = _as_path(path)
        suffix = _validate_path(self.path)
        self._is_zip = suffix in EXCEL_ZIP_EXTENSIONS
        if self._is_zip:
            with _open_excel_zip(self.path) as zf:
                self._parts = tuple(
                    ExcelPart(
                        name=info.filename,
                        file_size=info.file_size,
                        compress_size=info.compress_size,
                        compress_type=info.compress_type,
                        is_dir=False,
                    )
                    for info in _iter_file_infos(zf)
                )
        else:
            data = _read_raw_bytes(self.path)
            self._parts = (_raw_part(self.path, data),)

    @property
    def parts(self) -> tuple[ExcelPart, ...]:
        return self._parts

    @property
    def suffix(self) -> str:
        return self.path.suffix.lower()

    @property
    def file_size(self) -> int:
        return self.path.stat().st_size

    @property
    def container(self) -> str:
        return "zip" if self._is_zip else "raw"

    def read_part(self, name: str) -> bytes:
        """读取指定部件的原始字节，供后续 XML/二进制解析使用。"""
        if not self._is_zip:
            if name != self.path.name:
                raise ExcelRebuildError(f"部件不存在：{name}")
            return _read_raw_bytes(self.path)
        with _open_excel_zip(self.path) as zf:
            try:
                return zf.read(name)
            except KeyError as exc:
                raise ExcelRebuildError(f"部件不存在：{name}") from exc

    def rebuild(self, dest: PathLike) -> Path:
        """写出一个全新文件，部件/文件字节与源文件一致。"""
        return rebuild_excel(self.path, dest)

    def verify_against(self, other: PathLike) -> bool:
        return verify_rebuild(self.path, other)


def rebuild_excel(src: PathLike, dest: PathLike) -> Path:
    """
    打开源 Excel 文件并写出全新副本。

    - .xlsx 等：遍历全部 ZIP 部件，按原始字节写入全新 ZIP
    - .xls / .csv：按原始字节完整写出

    返回生成文件的绝对路径。
    """
    src_path = _as_path(src)
    dest_path = Path(dest).expanduser().resolve()
    suffix = _validate_path(src_path)

    if suffix in EXCEL_RAW_EXTENSIONS:
        return _write_via_temp(dest_path, _read_raw_bytes(src_path))

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=dest_path.stem + "_",
        suffix=dest_path.suffix,
        dir=dest_path.parent,
    )
    os.close(fd)
    write_path = Path(tmp_name)

    try:
        with _open_excel_zip(src_path) as src_zip:
            with zipfile.ZipFile(
                write_path,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                allowZip64=True,
            ) as dest_zip:
                copied = _copy_parts(src_zip, dest_zip)
        if copied == 0:
            raise ExcelRebuildError("源 ZIP 中没有可复制的文件部件。")
        os.replace(write_path, dest_path)
        return dest_path
    except Exception:
        write_path.unlink(missing_ok=True)
        raise


def _bytes_as_excel_stream(raw: bytes) -> bytes:
    """根据魔数判断：OLE/.csv 原样返回，ZIP 则重组部件。"""
    if raw.startswith(OLE_MAGIC):
        return raw
    try:
        src_zip = zipfile.ZipFile(io.BytesIO(raw), "r")
    except zipfile.BadZipFile:
        return raw

    buffer = io.BytesIO()
    try:
        with zipfile.ZipFile(
            buffer,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            allowZip64=True,
        ) as dest_zip:
            copied = _copy_parts(src_zip, dest_zip)
        if copied == 0:
            raise ExcelRebuildError("源 ZIP 中没有可复制的文件部件。")
    finally:
        src_zip.close()
    return buffer.getvalue()


def rebuild_excel_bytes(src: PathLike | bytes | BinaryIO) -> bytes:
    """重组后返回全新 Excel / CSV 文件的字节流，不落盘。"""
    if isinstance(src, (bytes, bytearray)):
        return _bytes_as_excel_stream(bytes(src))
    if hasattr(src, "read"):
        return _bytes_as_excel_stream(src.read())  # type: ignore[union-attr]

    src_path = _as_path(src)  # type: ignore[arg-type]
    suffix = _validate_path(src_path)
    if suffix in EXCEL_RAW_EXTENSIONS:
        return _read_raw_bytes(src_path)

    buffer = io.BytesIO()
    src_zip = _open_excel_zip(src_path)
    try:
        with zipfile.ZipFile(
            buffer,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            allowZip64=True,
        ) as dest_zip:
            copied = _copy_parts(src_zip, dest_zip)
        if copied == 0:
            raise ExcelRebuildError("源 ZIP 中没有可复制的文件部件。")
    finally:
        src_zip.close()
    return buffer.getvalue()


def verify_rebuild(src: PathLike, dest: PathLike) -> bool:
    """校验两个文件的内容是否完全一致（ZIP 按部件，xls/csv 按整文件字节）。"""
    src_path = _as_path(src)
    dest_path = _as_path(dest)
    suffix = src_path.suffix.lower()
    if suffix in EXCEL_RAW_EXTENSIONS:
        return _same_bytes(src_path, dest_path)
    with zipfile.ZipFile(src_path, "r") as src_zip, zipfile.ZipFile(dest_path, "r") as dest_zip:
        src_names = {info.filename for info in _iter_file_infos(src_zip)}
        dest_names = {info.filename for info in _iter_file_infos(dest_zip)}
        if src_names != dest_names:
            return False
        for name in src_names:
            if src_zip.read(name) != dest_zip.read(name):
                return False
    return True


def suggested_download_name(src: PathLike) -> str:
    path = Path(src)
    suffix = path.suffix.lower() if path.suffix.lower() in EXCEL_EXTENSIONS else ".xlsx"
    return f"{path.stem}_rebuilt{suffix}"
