"""文档重组工具的桌面界面：支持多文件上传，重组后打包为 ZIP 下载。"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import zipfile
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.rebuild_excel import (  # noqa: E402
    EXCEL_EXTENSIONS,
    EXCEL_ZIP_EXTENSIONS,
    ExcelPackage,
    ExcelRebuildError,
    rebuild_excel,
    suggested_download_name as excel_suggested_name,
    verify_rebuild as excel_verify,
)
from core.rebuild_pdf import (  # noqa: E402
    PDF_EXTENSIONS,
    PdfPackage,
    PdfRebuildError,
    rebuild_pdf,
    suggested_download_name as pdf_suggested_name,
    verify_rebuild as pdf_verify,
)
from core.rebuild_ppt import (  # noqa: E402
    PPT_EXTENSIONS,
    PPT_ZIP_EXTENSIONS,
    PptPackage,
    PptRebuildError,
    rebuild_ppt,
    suggested_download_name as ppt_suggested_name,
    verify_rebuild as ppt_verify,
)
from core.rebuild_visio import (  # noqa: E402
    VISIO_EXTENSIONS,
    VISIO_ZIP_EXTENSIONS,
    VisioPackage,
    VisioRebuildError,
    rebuild_visio,
    suggested_download_name as visio_suggested_name,
    verify_rebuild as visio_verify,
)
from core.rebuild_word import (  # noqa: E402
    WORD_EXTENSIONS,
    WORD_ZIP_EXTENSIONS,
    WordPackage,
    WordRebuildError,
    rebuild_word,
    suggested_download_name as word_suggested_name,
    verify_rebuild as word_verify,
)

ALL_EXTENSIONS = (
    EXCEL_EXTENSIONS
    | WORD_EXTENSIONS
    | PPT_EXTENSIONS
    | PDF_EXTENSIONS
    | VISIO_EXTENSIONS
)

DEFAULT_THEME = ("#1F4E79", "#163A5C")
KIND_THEME = {
    "excel": ("#217346", "#185C37"),
    "word": ("#2B579A", "#1E3F73"),
    "ppt": ("#C43E1C", "#9A2E14"),
    "pdf": ("#B30B00", "#8B0900"),
    "visio": ("#39539B", "#2C417A"),
}
BG = "#F4F6F8"
CARD_BG = "#FFFFFF"
TEXT = "#1F2933"
MUTED = "#6B7280"

KIND_LABEL = {
    "excel": "Excel",
    "word": "Word",
    "ppt": "PowerPoint",
    "pdf": "PDF",
    "visio": "Visio",
}

UPLOAD_ERROR_TYPES = (
    ExcelRebuildError,
    WordRebuildError,
    PptRebuildError,
    PdfRebuildError,
    VisioRebuildError,
    ValueError,
    OSError,
)


@dataclass
class LoadedDoc:
    kind: str
    package: Any
    rebuild: Callable[[Path, Path], Path]
    verify: Callable[[Path, Path], bool]
    suggested_name: str
    error_cls: type[Exception]
    is_zip: bool
    filetypes: list[tuple[str, str]]

    @property
    def path(self) -> Path:
        return self.package.path

    @property
    def key(self) -> str:
        return str(self.path)


@dataclass
class PackItemResult:
    source_name: str
    arcname: str
    verified: bool
    error: str | None = None


@dataclass
class PackResult:
    dest: Path
    items: list[PackItemResult] = field(default_factory=list)

    @property
    def ok_items(self) -> list[PackItemResult]:
        return [item for item in self.items if item.error is None]

    @property
    def fail_items(self) -> list[PackItemResult]:
        return [item for item in self.items if item.error is not None]


def _kind_of(suffix: str) -> str | None:
    if suffix in EXCEL_EXTENSIONS:
        return "excel"
    if suffix in WORD_EXTENSIONS:
        return "word"
    if suffix in PPT_EXTENSIONS:
        return "ppt"
    if suffix in PDF_EXTENSIONS:
        return "pdf"
    if suffix in VISIO_EXTENSIONS:
        return "visio"
    return None


def _load_document(path: str | Path) -> LoadedDoc:
    src = Path(path)
    suffix = src.suffix.lower()
    kind = _kind_of(suffix)
    if kind == "excel":
        pkg = ExcelPackage(src)
        return LoadedDoc(
            kind="excel",
            package=pkg,
            rebuild=rebuild_excel,
            verify=excel_verify,
            suggested_name=excel_suggested_name(src),
            error_cls=ExcelRebuildError,
            is_zip=suffix in EXCEL_ZIP_EXTENSIONS,
            filetypes=[
                ("Excel 文件", " ".join(f"*{ext}" for ext in sorted(EXCEL_EXTENSIONS))),
                ("所有文件", "*.*"),
            ],
        )
    if kind == "word":
        pkg = WordPackage(src)
        return LoadedDoc(
            kind="word",
            package=pkg,
            rebuild=rebuild_word,
            verify=word_verify,
            suggested_name=word_suggested_name(src),
            error_cls=WordRebuildError,
            is_zip=suffix in WORD_ZIP_EXTENSIONS,
            filetypes=[
                ("Word 文件", " ".join(f"*{ext}" for ext in sorted(WORD_EXTENSIONS))),
                ("所有文件", "*.*"),
            ],
        )
    if kind == "ppt":
        pkg = PptPackage(src)
        return LoadedDoc(
            kind="ppt",
            package=pkg,
            rebuild=rebuild_ppt,
            verify=ppt_verify,
            suggested_name=ppt_suggested_name(src),
            error_cls=PptRebuildError,
            is_zip=suffix in PPT_ZIP_EXTENSIONS,
            filetypes=[
                ("PowerPoint 文件", " ".join(f"*{ext}" for ext in sorted(PPT_EXTENSIONS))),
                ("所有文件", "*.*"),
            ],
        )
    if kind == "pdf":
        pkg = PdfPackage(src)
        return LoadedDoc(
            kind="pdf",
            package=pkg,
            rebuild=rebuild_pdf,
            verify=pdf_verify,
            suggested_name=pdf_suggested_name(src),
            error_cls=PdfRebuildError,
            is_zip=False,
            filetypes=[
                ("PDF 文件", "*.pdf"),
                ("所有文件", "*.*"),
            ],
        )
    if kind == "visio":
        pkg = VisioPackage(src)
        return LoadedDoc(
            kind="visio",
            package=pkg,
            rebuild=rebuild_visio,
            verify=visio_verify,
            suggested_name=visio_suggested_name(src),
            error_cls=VisioRebuildError,
            is_zip=suffix in VISIO_ZIP_EXTENSIONS,
            filetypes=[
                ("Visio 文件", " ".join(f"*{ext}" for ext in sorted(VISIO_EXTENSIONS))),
                ("所有文件", "*.*"),
            ],
        )
    raise ValueError(
        f"不支持的文件类型 {suffix or '(无扩展名)'}。"
        "请上传 Excel / Word / PowerPoint / PDF / Visio。"
    )


def _unique_arcname(name: str, used: set[str]) -> str:
    candidate = name
    stem = Path(name).stem
    suffix = Path(name).suffix
    index = 2
    while candidate.lower() in used:
        candidate = f"{stem}_{index}{suffix}"
        index += 1
    used.add(candidate.lower())
    return candidate


def suggested_pack_name() -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"rebuilt_{stamp}.zip"


def pack_documents(
    docs: list[LoadedDoc],
    dest: Path,
    progress: Callable[[int, int, str], None] | None = None,
) -> PackResult:
    """逐个调用对应核心模块重组，再打成一个 ZIP。"""
    if not docs:
        raise ValueError("没有可打包的文件。")

    dest_path = Path(dest).expanduser().resolve()
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(
        prefix=dest_path.stem + "_",
        suffix=".zip",
        dir=dest_path.parent,
    )
    os.close(fd)
    tmp_zip = Path(tmp_name)
    items: list[PackItemResult] = []

    try:
        with tempfile.TemporaryDirectory(prefix="rbs_pack_") as tmp_dir:
            tmp_dir_path = Path(tmp_dir)
            used: set[str] = set()
            total = len(docs)
            with zipfile.ZipFile(
                tmp_zip,
                mode="w",
                compression=zipfile.ZIP_DEFLATED,
                allowZip64=True,
            ) as zf:
                for index, doc in enumerate(docs, start=1):
                    src = doc.path
                    arcname = _unique_arcname(doc.suggested_name, used)
                    if progress is not None:
                        progress(index, total, src.name)
                    try:
                        rebuilt = doc.rebuild(src, tmp_dir_path / arcname)
                        verified = doc.verify(src, rebuilt)
                        zf.write(rebuilt, arcname=arcname)
                        items.append(PackItemResult(src.name, arcname, verified))
                    except Exception as exc:  # noqa: BLE001
                        message = str(exc) if str(exc) else exc.__class__.__name__
                        items.append(PackItemResult(src.name, arcname, False, message))
            if not items or all(item.error is not None for item in items):
                raise RuntimeError("全部文件重组失败，未生成压缩包。")
        os.replace(tmp_zip, dest_path)
        return PackResult(dest_path, items)
    except Exception:
        tmp_zip.unlink(missing_ok=True)
        raise


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            from ctypes import windll

            windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _format_size(num: int) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{num} B"


def _upload_filetypes() -> list[tuple[str, str]]:
    all_pat = " ".join(f"*{ext}" for ext in sorted(ALL_EXTENSIONS))
    return [
        ("所有支持的文件", all_pat),
        ("Excel 文件", " ".join(f"*{ext}" for ext in sorted(EXCEL_EXTENSIONS))),
        ("Word 文件", " ".join(f"*{ext}" for ext in sorted(WORD_EXTENSIONS))),
        ("PowerPoint 文件", " ".join(f"*{ext}" for ext in sorted(PPT_EXTENSIONS))),
        ("PDF 文件", "*.pdf"),
        ("Visio 文件", " ".join(f"*{ext}" for ext in sorted(VISIO_EXTENSIONS))),
        ("所有文件", "*.*"),
    ]


class DocumentRebuildApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("文档重组工具")
        self.geometry("920x700")
        self.minsize(780, 600)
        self.configure(bg=BG)

        self.docs: list[LoadedDoc] = []
        self._busy = False

        self._setup_fonts()
        self._setup_style()
        self._build_ui()
        self._apply_theme(DEFAULT_THEME[0], DEFAULT_THEME[1])
        self._set_status("请上传一个或多个 Excel / Word / PowerPoint / PDF / Visio 文件")

    def _setup_fonts(self) -> None:
        family = "Microsoft YaHei UI" if sys.platform == "win32" else "TkDefaultFont"
        self.option_add("*Font", (family, 10))
        self.font_title = (family, 18, "bold")
        self.font_subtitle = (family, 10)
        self.font_button = (family, 11, "bold")
        self.font_mono = ("Consolas", 9) if sys.platform == "win32" else ("Courier", 9)

    def _setup_style(self) -> None:
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass
        self.style.configure("App.TFrame", background=BG)
        self.style.configure("Card.TFrame", background=CARD_BG)
        self.style.configure("Header.TFrame", background=DEFAULT_THEME[0])
        self.style.configure("Header.TLabel", background=DEFAULT_THEME[0], foreground="#FFFFFF")
        self.style.configure("CardTitle.TLabel", background=CARD_BG, foreground=TEXT, font=self.font_title)
        self.style.configure("Muted.TLabel", background=CARD_BG, foreground=MUTED)
        self.style.configure("Body.TLabel", background=CARD_BG, foreground=TEXT)
        self.style.configure("Status.TLabel", background="#EEF2F6", foreground=TEXT)
        self.style.configure(
            "Upload.TButton",
            background=DEFAULT_THEME[0],
            foreground="#FFFFFF",
            padding=(16, 8),
            font=self.font_button,
        )
        self.style.map(
            "Upload.TButton",
            background=[("active", DEFAULT_THEME[1]), ("disabled", "#9CA3AF")],
            foreground=[("disabled", "#F3F4F6")],
        )
        self.style.configure(
            "Download.TButton",
            background="#1D4ED8",
            foreground="#FFFFFF",
            padding=(16, 8),
            font=self.font_button,
        )
        self.style.map(
            "Download.TButton",
            background=[("active", "#1E40AF"), ("disabled", "#9CA3AF")],
            foreground=[("disabled", "#F3F4F6")],
        )
        self.style.configure(
            "Ghost.TButton",
            background="#E5E7EB",
            foreground=TEXT,
            padding=(12, 8),
        )
        self.style.configure(
            "Parts.Treeview",
            background=CARD_BG,
            fieldbackground=CARD_BG,
            foreground=TEXT,
            rowheight=26,
            font=self.font_mono,
        )
        self.style.configure("Parts.Treeview.Heading", font=self.font_button, background="#E8EEF5")

    def _apply_theme(self, color: str, color_dark: str) -> None:
        self.style.configure("Header.TFrame", background=color)
        self.style.configure("Header.TLabel", background=color, foreground="#FFFFFF")
        self.style.configure("Upload.TButton", background=color, foreground="#FFFFFF")
        self.style.map(
            "Upload.TButton",
            background=[("active", color_dark), ("disabled", "#9CA3AF")],
            foreground=[("disabled", "#F3F4F6")],
        )

    def _build_ui(self) -> None:
        header = ttk.Frame(self, style="Header.TFrame", padding=(24, 18))
        header.pack(fill="x")
        ttk.Label(header, text="文档重组工具", style="Header.TLabel", font=self.font_title).pack(
            anchor="w"
        )
        ttk.Label(
            header,
            text=(
                "一次可选择多个文件。OOXML（xlsx、docx、pptx、vsdx）按 ZIP 部件原样重组；"
                "PDF、CSV 与旧版 xls/doc/ppt/vsd/vds 按原始字节完整写出。下载时打包成一个 ZIP。"
            ),
            style="Header.TLabel",
            font=self.font_subtitle,
        ).pack(anchor="w", pady=(6, 0))

        body = ttk.Frame(self, style="App.TFrame", padding=20)
        body.pack(fill="both", expand=True)

        card = ttk.Frame(body, style="Card.TFrame", padding=20)
        card.pack(fill="both", expand=True)

        actions = ttk.Frame(card, style="Card.TFrame")
        actions.pack(fill="x")

        self.upload_btn = ttk.Button(
            actions,
            text="上传文件",
            style="Upload.TButton",
            command=self.on_upload,
        )
        self.upload_btn.pack(side="left")

        self.remove_btn = ttk.Button(
            actions,
            text="移除选中",
            style="Ghost.TButton",
            command=self.on_remove_selected,
            state="disabled",
        )
        self.remove_btn.pack(side="left", padx=(10, 0))

        self.clear_btn = ttk.Button(
            actions,
            text="清除全部",
            style="Ghost.TButton",
            command=self.on_clear,
            state="disabled",
        )
        self.clear_btn.pack(side="left", padx=(10, 0))

        self.download_btn = ttk.Button(
            actions,
            text="打包下载",
            style="Download.TButton",
            command=self.on_pack_download,
            state="disabled",
        )
        self.download_btn.pack(side="right")

        info = ttk.Frame(card, style="Card.TFrame", padding=(0, 16, 0, 8))
        info.pack(fill="x")
        self.file_var = tk.StringVar(value="尚未选择文件")
        self.meta_var = tk.StringVar(
            value="可一次选择多个文件，支持 .xlsx / .xls / .csv / .docx / .pptx / .pdf / .vsdx 等"
        )
        ttk.Label(info, textvariable=self.file_var, style="Body.TLabel").pack(anchor="w")
        ttk.Label(info, textvariable=self.meta_var, style="Muted.TLabel").pack(anchor="w", pady=(4, 0))

        paned = ttk.Panedwindow(card, orient="vertical")
        paned.pack(fill="both", expand=True)

        files_frame = ttk.Frame(paned, style="Card.TFrame")
        parts_frame = ttk.Frame(paned, style="Card.TFrame")
        paned.add(files_frame, weight=2)
        paned.add(parts_frame, weight=3)

        ttk.Label(
            files_frame,
            text="已上传文件（可多选；点选查看下方部件）",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 6))

        files_wrap = ttk.Frame(files_frame, style="Card.TFrame")
        files_wrap.pack(fill="both", expand=True)
        file_columns = ("name", "kind", "size", "method", "parts")
        self.file_tree = ttk.Treeview(
            files_wrap,
            columns=file_columns,
            show="headings",
            style="Parts.Treeview",
            selectmode="extended",
        )
        self.file_tree.heading("name", text="文件名")
        self.file_tree.heading("kind", text="类型")
        self.file_tree.heading("size", text="大小")
        self.file_tree.heading("method", text="重组方式")
        self.file_tree.heading("parts", text="部件数")
        self.file_tree.column("name", width=360, anchor="w")
        self.file_tree.column("kind", width=90, anchor="center")
        self.file_tree.column("size", width=90, anchor="e")
        self.file_tree.column("method", width=130, anchor="center")
        self.file_tree.column("parts", width=70, anchor="center")
        file_scroll = ttk.Scrollbar(files_wrap, orient="vertical", command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=file_scroll.set)
        self.file_tree.pack(side="left", fill="both", expand=True)
        file_scroll.pack(side="right", fill="y")
        self.file_tree.bind("<<TreeviewSelect>>", self._on_file_select)

        self.list_caption = ttk.Label(
            parts_frame,
            text="选中文件的内容列表",
            style="Muted.TLabel",
        )
        self.list_caption.pack(anchor="w", pady=(8, 6))

        parts_wrap = ttk.Frame(parts_frame, style="Card.TFrame")
        parts_wrap.pack(fill="both", expand=True)
        part_columns = ("name", "size", "compressed", "method")
        self.tree = ttk.Treeview(
            parts_wrap,
            columns=part_columns,
            show="headings",
            style="Parts.Treeview",
            selectmode="browse",
        )
        self.tree.heading("name", text="部件 / 文件")
        self.tree.heading("size", text="原始大小")
        self.tree.heading("compressed", text="压缩大小")
        self.tree.heading("method", text="写出方式")
        self.tree.column("name", width=480, anchor="w")
        self.tree.column("size", width=90, anchor="e")
        self.tree.column("compressed", width=90, anchor="e")
        self.tree.column("method", width=90, anchor="center")
        part_scroll = ttk.Scrollbar(parts_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=part_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        part_scroll.pack(side="right", fill="y")

        status_bar = ttk.Frame(self, padding=(20, 8))
        status_bar.pack(fill="x", side="bottom")
        status_bar.configure(style="App.TFrame")
        self.status_var = tk.StringVar()
        status_label = tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg="#EEF2F6",
            fg=TEXT,
            anchor="w",
            padx=12,
            pady=8,
        )
        status_label.pack(fill="x")

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _doc_by_key(self, key: str) -> LoadedDoc | None:
        for doc in self.docs:
            if doc.key == key:
                return doc
        return None

    def _selected_docs(self) -> list[LoadedDoc]:
        selected: list[LoadedDoc] = []
        for iid in self.file_tree.selection():
            doc = self._doc_by_key(iid)
            if doc is not None:
                selected.append(doc)
        return selected

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        has_file = bool(self.docs)
        has_selection = bool(self.file_tree.selection()) if has_file else False
        upload_state = "disabled" if busy else "normal"
        self.upload_btn.configure(state=upload_state)
        self.remove_btn.configure(state="disabled" if busy or not has_selection else "normal")
        self.clear_btn.configure(state="disabled" if busy or not has_file else "normal")
        self.download_btn.configure(state="disabled" if busy or not has_file else "normal")

    def _sync_theme(self) -> None:
        kinds = {doc.kind for doc in self.docs}
        if len(kinds) == 1:
            theme = KIND_THEME.get(next(iter(kinds)), DEFAULT_THEME)
        else:
            theme = DEFAULT_THEME
        self._apply_theme(theme[0], theme[1])

    def _refresh_summary(self) -> None:
        if not self.docs:
            self.file_var.set("尚未选择文件")
            self.meta_var.set(
                "可一次选择多个文件，支持 .xlsx / .xls / .csv / .docx / .pptx / .pdf / .vsdx 等"
            )
            return
        total = sum(doc.package.file_size for doc in self.docs)
        kinds = "、".join(sorted({KIND_LABEL[doc.kind] for doc in self.docs}))
        self.file_var.set(f"已上传 {len(self.docs)} 个文件    类型：{kinds}")
        self.meta_var.set(
            f"合计大小：{_format_size(total)}    打包下载将生成一个 ZIP，内含重组后的原格式文件"
        )

    def _clear_parts(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.list_caption.configure(text="选中文件的内容列表")

    def _render_files(self, select_keys: list[str] | None = None) -> None:
        current = list(self.file_tree.selection())
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)
        for doc in self.docs:
            mode = "ZIP 部件重组" if doc.is_zip else "原始字节流"
            self.file_tree.insert(
                "",
                "end",
                iid=doc.key,
                values=(
                    doc.path.name,
                    KIND_LABEL[doc.kind],
                    _format_size(doc.package.file_size),
                    mode,
                    len(doc.package.parts),
                ),
            )
        keys = select_keys if select_keys is not None else current
        exist = [key for key in keys if self.file_tree.exists(key)]
        if exist:
            self.file_tree.selection_set(exist)
            self.file_tree.see(exist[0])
        elif self.docs:
            last = self.docs[-1].key
            self.file_tree.selection_set(last)
            self.file_tree.see(last)
        self._sync_theme()
        self._refresh_summary()
        self._on_file_select()

    def _render_parts(self, doc: LoadedDoc | None) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        if doc is None:
            self.list_caption.configure(text="选中文件的内容列表")
            return
        if doc.is_zip:
            self.list_caption.configure(
                text=f"{doc.path.name} 的 ZIP 部件（重组时将逐个按原始字节写入新包）"
            )
        else:
            self.list_caption.configure(
                text=f"{doc.path.name} 将按原始字节完整写出，内容 100% 不变"
            )
        for part in doc.package.parts:
            self.tree.insert(
                "",
                "end",
                values=(
                    part.name,
                    _format_size(part.file_size),
                    _format_size(part.compress_size),
                    part.compress_type_name,
                ),
            )

    def _on_file_select(self, _event: tk.Event | None = None) -> None:
        selected = self._selected_docs()
        if len(selected) == 1:
            self._render_parts(selected[0])
        elif len(selected) > 1:
            self._clear_parts()
            self.list_caption.configure(text=f"已选中 {len(selected)} 个文件，打包下载将全部包含")
        else:
            self._clear_parts()
        if not self._busy:
            self.remove_btn.configure(state="normal" if selected else "disabled")

    def on_upload(self) -> None:
        if self._busy:
            return
        paths = filedialog.askopenfilenames(title="选择要上传的文件（可多选）", filetypes=_upload_filetypes())
        if not paths:
            return

        existing = {doc.key for doc in self.docs}
        added: list[LoadedDoc] = []
        skipped: list[str] = []
        failed: list[str] = []

        for raw in paths:
            path = Path(raw).expanduser().resolve()
            key = str(path)
            if key in existing:
                skipped.append(path.name)
                continue
            try:
                loaded = _load_document(path)
            except UPLOAD_ERROR_TYPES as exc:
                failed.append(f"{path.name}：{exc}")
                continue
            self.docs.append(loaded)
            existing.add(key)
            added.append(loaded)

        self._render_files(select_keys=[doc.key for doc in added] or None)
        self._set_busy(False)

        if added and not failed and not skipped:
            self._set_status(f"已添加 {len(added)} 个文件，当前共 {len(self.docs)} 个")
            return
        if added:
            self._set_status(
                f"已添加 {len(added)} 个；跳过重复 {len(skipped)} 个；失败 {len(failed)} 个"
            )
        elif failed and not skipped:
            self._set_status("上传失败")
        else:
            self._set_status("未添加新文件")

        details: list[str] = []
        if skipped:
            details.append("已跳过重复文件：\n" + "\n".join(skipped[:12]))
        if failed:
            details.append("未能上传：\n" + "\n".join(failed[:12]))
        if details:
            title = "部分文件未添加" if added else "上传失败"
            box = messagebox.showwarning if added else messagebox.showerror
            box(title, "\n\n".join(details))

    def on_remove_selected(self) -> None:
        if self._busy:
            return
        selected = self._selected_docs()
        if not selected:
            return
        keys = {doc.key for doc in selected}
        self.docs = [doc for doc in self.docs if doc.key not in keys]
        self._render_files()
        self._set_busy(False)
        self._set_status(f"已移除 {len(selected)} 个文件，当前共 {len(self.docs)} 个")

    def on_clear(self) -> None:
        if self._busy:
            return
        self.docs = []
        self._render_files()
        self._set_busy(False)
        self._set_status("已清除，请重新上传")

    def on_pack_download(self) -> None:
        if self._busy or not self.docs:
            return
        dest = filedialog.asksaveasfilename(
            title="保存打包 ZIP",
            defaultextension=".zip",
            initialfile=suggested_pack_name(),
            filetypes=[("ZIP 压缩包", "*.zip"), ("所有文件", "*.*")],
        )
        if not dest:
            return

        docs = list(self.docs)
        self._set_busy(True)
        self._set_status(f"正在重组并打包 {len(docs)} 个文件，请稍候…")

        def progress(index: int, total: int, name: str) -> None:
            self.after(0, lambda: self._set_status(f"正在重组 {index}/{total}：{name}"))

        def worker() -> None:
            error: Exception | None = None
            result: PackResult | None = None
            try:
                result = pack_documents(docs, Path(dest), progress=progress)
            except Exception as exc:  # noqa: BLE001
                error = exc

            def done() -> None:
                self._set_busy(False)
                if error is not None:
                    messagebox.showerror("打包下载失败", str(error))
                    self._set_status("打包失败")
                    return
                assert result is not None
                ok = result.ok_items
                fail = result.fail_items
                unverified = [item for item in ok if not item.verified]
                check = (
                    f"成功 {len(ok)} 个"
                    + (f"，失败 {len(fail)} 个" if fail else "")
                    + ("，内容校验全部通过" if ok and not unverified else "")
                    + (f"，{len(unverified)} 个校验未通过" if unverified else "")
                )
                self._set_status(f"已保存：{result.dest}    {check}")
                lines = [
                    f"已生成压缩包：\n{result.dest}",
                    "",
                    check,
                    "",
                    "压缩包内文件：",
                ]
                for item in ok:
                    mark = "校验通过" if item.verified else "校验未通过"
                    lines.append(f"  · {item.arcname}（{mark}）")
                if fail:
                    lines.append("")
                    lines.append("失败文件：")
                    for item in fail:
                        lines.append(f"  · {item.source_name}：{item.error}")
                lines.append("")
                lines.append("是否打开所在文件夹？")
                if messagebox.askyesno("打包完成", "\n".join(lines)):
                    self._open_folder(result.dest)

            self.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _open_folder(path: Path) -> None:
        folder = str(path.parent)
        try:
            if sys.platform == "win32":
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                os.system(f'open "{folder}"')
            else:
                os.system(f'xdg-open "{folder}"')
        except OSError:
            messagebox.showinfo("提示", f"文件已保存在：{folder}")


def main() -> None:
    _enable_dpi_awareness()
    app = DocumentRebuildApp()
    app.mainloop()


if __name__ == "__main__":
    main()
