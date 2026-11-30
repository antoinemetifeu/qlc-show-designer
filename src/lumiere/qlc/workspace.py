"""Load, edit and save a QLC+ 5 workspace (.qxw) without disturbing what we don't touch."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from lumiere import GENERATED_PREFIX
from lumiere._xml import parse_workspace

NS = "http://www.qlcplus.org/Workspace"
ET.register_namespace("", NS)


def q(tag: str) -> str:
    return f"{{{NS}}}{tag}"


class Workspace:
    def __init__(self, tree: ET.ElementTree, path: Path | None = None) -> None:
        self.tree = tree
        self.path = path
        # generated Audio functions: element -> absolute audio file (Source is made
        # relative to the project folder at save time)
        self.audio_sources: dict[ET.Element, Path] = {}

    @classmethod
    def load(cls, path: Path) -> Workspace:
        root = parse_workspace(Path(path))
        if root.find(q("Engine")) is None:
            raise ValueError(f"{path} is not a QLC+ workspace: it has no <Engine> section")
        return cls(ET.ElementTree(root), Path(path))

    @property
    def root(self) -> ET.Element:
        return self.tree.getroot()

    @property
    def engine(self) -> ET.Element:
        engine = self.root.find(q("Engine"))
        if engine is None:
            raise ValueError("Workspace has no <Engine>")
        return engine

    def _function_elements(self) -> list[ET.Element]:
        return self.engine.findall(q("Function"))

    def next_function_id(self) -> int:
        ids = [int(f.get("ID", "-1")) for f in self._function_elements()]
        return max(ids) + 1 if ids else 0

    def next_free_id(self, reserved: set[int]) -> int:
        """max(ids in use, reserved) + 1: deterministic and never reuses a recorded id."""
        used = {int(f.get("ID", "-1")) for f in self._function_elements()} | set(reserved)
        return max(used) + 1 if used else 0

    def function_element(self, function_id: int) -> ET.Element | None:
        for f in self._function_elements():
            if f.get("ID") == str(function_id):
                return f
        return None

    def vc_page_by_id(self, widget_id: int) -> ET.Element | None:
        """The top-level virtual-console page (Frame) holding the widget with this ID.

        Generated pages have no ID of their own: they are tracked by their first button.
        """
        vc = self.root.find(q("VirtualConsole"))
        if vc is None:
            return None
        for frame in vc.findall(q("Frame")):
            if frame.get("ID") == str(widget_id) or any(
                c.get("ID") == str(widget_id) for c in frame if c.tag != q("Frame")
            ):
                return frame
        return None

    def remove_vc_page_by_id(self, widget_id: int) -> bool:
        vc = self.root.find(q("VirtualConsole"))
        page = self.vc_page_by_id(widget_id)
        if vc is None or page is None:
            return False
        vc.remove(page)
        return True

    def remove_function(self, function_id: int) -> bool:
        f = self.function_element(function_id)
        if f is None:
            return False
        self.engine.remove(f)
        self.audio_sources.pop(f, None)
        return True

    def functions(self) -> list[tuple[int, str, str]]:
        out = []
        for f in self._function_elements():
            name, path = f.get("Name", ""), f.get("Path", "")
            out.append((int(f.get("ID", "-1")), f.get("Type", ""), f"{path}/{name}" if path else name))
        return out

    def insert_function(self, func: ET.Element) -> None:
        """Insert after the last existing Function (or before Monitor / at the end)."""
        engine = self.engine
        last = -1
        for i, child in enumerate(engine):
            if child.tag == q("Function"):
                last = i
        if last >= 0:
            engine.insert(last + 1, func)
            return
        for i, child in enumerate(engine):
            if child.tag == q("Monitor"):
                engine.insert(i, func)
                return
        engine.append(func)

    def generated_ids(self, prefix: str = GENERATED_PREFIX) -> dict[tuple[str, str], int]:
        """(Path, Name) -> ID of the generated functions (first one wins on duplicates)."""
        out: dict[tuple[str, str], int] = {}
        for f in self._function_elements():
            path = f.get("Path", "")
            if path.startswith(prefix):
                out.setdefault((path, f.get("Name", "")), int(f.get("ID", "-1")))
        return out

    def remove_generated(
        self,
        prefix: str = GENERATED_PREFIX,
        vc_titles: tuple[str, ...] = ("AI", "AI – Demo"),
    ) -> int:
        """Remove generated functions and the VC buttons pointing at them *on generated pages*.

        Buttons on the user's own pages are left alone (they keep pointing at the same ID when
        the generated function is re-created with its previous ID).
        """
        engine = self.engine
        removed: set[str] = set()
        for f in self._function_elements():
            if f.get("Path", "").startswith(prefix):
                removed.add(f.get("ID", ""))
                engine.remove(f)
                self.audio_sources.pop(f, None)
        vc = self.root.find(q("VirtualConsole"))
        if vc is not None and removed:
            targets = []
            pages = [fr for fr in vc.findall(q("Frame")) if fr.get("Caption") in vc_titles]
            for parent in (p for page in pages for p in page.iter()):
                for child in parent:
                    if child.tag != q("Button"):
                        continue
                    fn = child.find(q("Function"))
                    if fn is not None and fn.get("ID") in removed:
                        targets.append((parent, child))
            for parent, child in targets:
                parent.remove(child)
        return len(removed)

    def to_bytes(self, base: Path | None = None) -> bytes:
        """Serialize; generated audio Sources are made relative to `base` (folder of the target file)."""
        if base is None and self.path is not None:
            base = Path(self.path).resolve().parent
        self._relativize_audio(base)
        ET.indent(self.tree, space=" ")
        body = ET.tostring(self.root, encoding="unicode")
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE Workspace>\n' + body).encode("utf-8")

    def _relativize_audio(self, base: Path | None) -> None:
        for func, audio in self.audio_sources.items():
            source = func.find(q("Source"))
            if source is None:
                continue
            if base is None:
                source.text = str(audio)
                continue
            try:
                source.text = os.path.relpath(audio, base)
            except ValueError:  # different drive
                source.text = str(audio)

    def save(self, path: Path, backup: bool = True) -> Path | None:
        path = Path(path)
        bak: Path | None = None
        if backup and path.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            bak = path.with_name(f"{path.stem}.{stamp}.bak.qxw")
            bak.write_bytes(path.read_bytes())
        path.write_bytes(self.to_bytes(path.resolve().parent))
        self.path = path
        return bak
