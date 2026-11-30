"""Record of every generated QLC+ function and console page: stable IDs, fingerprints, detachment."""

from __future__ import annotations

import copy
import hashlib
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from lumiere.qlc.workspace import Workspace, q


@dataclass
class Entry:
    function_id: int
    fingerprint: str
    detached: bool = False


@dataclass
class Reconciliation:
    detached: list[str] = field(default_factory=list)
    removed_by_user: list[str] = field(default_factory=list)


def fingerprint(el: ET.Element) -> str:
    """SHA-256 of the canonical XML, ignoring indentation and QLC+'s `Color` on ShowFunction."""
    clone = copy.deepcopy(el)
    for node in clone.iter():
        node.tail = None
        if node.text is not None and not node.text.strip():
            node.text = None
        if node.tag == q("ShowFunction"):
            node.attrib.pop("Color", None)
    xml = ET.tostring(clone, encoding="unicode")
    canon = ET.canonicalize(xml_data=xml, strip_text=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


@dataclass
class Manifest:
    version: int = 1
    entries: dict[str, Entry] = field(default_factory=dict)
    pages: dict[str, int] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Manifest:
        path = Path(path)
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            entries = {k: Entry(int(v["function_id"]), str(v["fingerprint"]), bool(v.get("detached", False)))
                       for k, v in raw.get("entries", {}).items()}
            pages = {k: int(v) for k, v in raw.get("pages", {}).items()}
            return cls(int(raw.get("version", 1)), entries, pages)
        except (json.JSONDecodeError, AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid manifest file {path}: {exc}") from exc

    def save(self, path: Path) -> None:
        data = {
            "version": self.version,
            "entries": {k: {"function_id": e.function_id, "fingerprint": e.fingerprint, "detached": e.detached}
                        for k, e in self.entries.items()},
            "pages": dict(self.pages),
        }
        Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def record(self, key: str, element: ET.Element) -> None:
        """Record a freshly written function (attached)."""
        self.entries[key] = Entry(int(element.get("ID")), fingerprint(element), False)

    def record_page(self, key: str, widget_id: int) -> None:
        self.pages[key] = int(widget_id)

    def reserved_ids(self) -> set[int]:
        return {e.function_id for e in self.entries.values()}


def reconcile(ws: Workspace, manifest: Manifest) -> Reconciliation:
    """Compare the manifest to the workspace; mutate the manifest, never the workspace."""
    result = Reconciliation()
    for key, entry in sorted(manifest.entries.items()):
        if entry.detached:
            continue
        el = ws.function_element(entry.function_id)
        if el is None:
            entry.detached = True  # never recreated unless re-attached
            result.removed_by_user.append(key)
        elif fingerprint(el) != entry.fingerprint:
            entry.detached = True
            result.detached.append(key)
    return result


class Allocator:
    def __init__(self, ws: Workspace, manifest: Manifest) -> None:
        self.ws = ws
        self.manifest = manifest
        self._handed: set[int] = set()

    def id_for(self, key: str) -> int:
        entry = self.manifest.entries.get(key)
        if entry is not None and (entry.detached or self.ws.function_element(entry.function_id) is None):
            self._handed.add(entry.function_id)
            return entry.function_id
        # new key, or its recorded id is now taken by a function that is not ours
        reserved = self.manifest.reserved_ids() | self._handed
        new_id = self.ws.next_free_id(reserved)
        self._handed.add(new_id)
        if entry is not None:
            entry.function_id = new_id
        return new_id


def prepare_rebuild(ws: Workspace, manifest: Manifest) -> set[str]:
    """Remove what the next build will rewrite; return the keys concerned.

    Detached and user-removed entries stay untouched; buttons on the user's own pages are kept.
    """
    keys: set[str] = set()
    for key, entry in manifest.entries.items():
        if entry.detached:
            continue
        keys.add(key)
        ws.remove_function(entry.function_id)
    for widget_id in manifest.pages.values():
        ws.remove_vc_page_by_id(widget_id)
    return keys


def reattach(manifest: Manifest, keys: list[str] | Literal["all"]) -> None:
    if keys == "all":
        targets = list(manifest.entries)
    else:
        unknown = [k for k in keys if k not in manifest.entries]
        if unknown:
            raise ValueError(f"Unknown manifest keys {unknown}; known keys: {sorted(manifest.entries)}")
        targets = list(keys)
    for key in targets:
        manifest.entries[key].detached = False
