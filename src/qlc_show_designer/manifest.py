"""Record of every generated QLC+ function and console page: stable IDs, fingerprints, detachment."""

from __future__ import annotations

import copy
import hashlib
import json
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from qlc_show_designer import GENERATED_PREFIX
from qlc_show_designer.qlc.workspace import Workspace, q


@dataclass
class Entry:
    function_id: int
    fingerprint: str
    detached: bool = False
    reattach_pending: bool = False  # set by reattach, cleared when the build records the key again
    type: str = ""
    path: str = ""
    name: str = ""

    def is_ours(self, el: ET.Element) -> bool:
        """The element still is a generated function (not a user function that took the id).

        A rename in QLC+ keeps it ours (the fingerprint then reports it as edited).
        """
        if not el.get("Path", "").startswith(GENERATED_PREFIX):
            return False
        if not self.type:  # entry written without identity: nothing more to compare
            return True
        return (el.get("Type"), el.get("Path")) == (self.type, self.path)


@dataclass
class Page:
    caption: str
    widget_ids: list[int]
    detached: bool = False
    reattach_pending: bool = False


@dataclass
class Reconciliation:
    detached: list[str] = field(default_factory=list)
    removed_by_user: list[str] = field(default_factory=list)


def fingerprint(el: ET.Element) -> str:
    """SHA-256 of the canonical XML, ignoring indentation, QLC+'s `Color` on ShowFunction and the `Duration` of an Audio function's Speed."""
    clone = copy.deepcopy(el)
    for node in clone.iter():
        node.tail = None
        if node.text is not None and not node.text.strip():
            node.text = None
        if node.tag == q("ShowFunction"):
            node.attrib.pop("Color", None)
        if node.tag == q("Speed") and clone.get("Type") == "Audio":
            node.attrib.pop("Duration", None)  # QLC+ rewrites the audio length on save
    xml = ET.tostring(clone, encoding="unicode")
    canon = ET.canonicalize(xml_data=xml, strip_text=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def _find_page(ws: Workspace, page: Page, *, strict: bool) -> ET.Element | None:
    """The page we generated: same caption and (strict) exactly our widgets, or (loose) any of them."""
    wanted = set(page.widget_ids)
    for frame in ws.vc_pages(page.caption):
        have = ws.page_widget_ids(frame)
        if (have == wanted) if strict else bool(have & wanted):
            return frame
    return None


@dataclass
class Manifest:
    version: int = 1
    entries: dict[str, Entry] = field(default_factory=dict)
    pages: dict[str, Page] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> Manifest:
        path = Path(path)
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            entries = {
                k: Entry(int(v["function_id"]), str(v["fingerprint"]), bool(v.get("detached", False)),
                         bool(v.get("reattach_pending", False)), str(v.get("type", "")),
                         str(v.get("path", "")), str(v.get("name", "")))
                for k, v in raw.get("entries", {}).items()
            }
            pages = {
                k: Page(str(v["caption"]), [int(i) for i in v["widget_ids"]],
                        bool(v.get("detached", False)), bool(v.get("reattach_pending", False)))
                for k, v in raw.get("pages", {}).items()
            }
            return cls(int(raw.get("version", 1)), entries, pages)
        except (json.JSONDecodeError, AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid manifest file {path}: {exc}") from exc

    def save(self, path: Path) -> None:
        data = {
            "version": self.version,
            "entries": {k: asdict(e) for k, e in self.entries.items()},
            "pages": {k: asdict(p) for k, p in self.pages.items()},
        }
        Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def record(self, key: str, element: ET.Element) -> None:
        """Record a freshly written function (attached, no longer pending)."""
        if key in self.pages:
            raise ValueError(f"Key {key!r} is already used by a page")
        self.entries[key] = Entry(int(element.get("ID")), fingerprint(element), False, False,
                                  element.get("Type", ""), element.get("Path", ""), element.get("Name", ""))

    def record_page(self, key: str, caption: str, widget_ids: list[int]) -> None:
        if key in self.entries:
            raise ValueError(f"Key {key!r} is already used by a function")
        self.pages[key] = Page(caption, sorted(int(i) for i in widget_ids))

    def finish_build(self, built_keys: set[str] | list[str]) -> list[str]:
        """Clear `reattach_pending` on keys this build did not write; return them (stale)."""
        built = set(built_keys)
        stale = []
        for key, item in [*self.entries.items(), *self.pages.items()]:
            if item.reattach_pending and key not in built:
                item.reattach_pending = False
                stale.append(key)
        return sorted(stale)

    def reserved_ids(self) -> set[int]:
        return {e.function_id for e in self.entries.values()}


def reconcile(ws: Workspace, manifest: Manifest) -> Reconciliation:
    """Compare the manifest to the workspace; mutate the manifest, never the workspace.

    Entries and pages are reported under their manifest key. Entries waiting for a re-attachment
    are treated as attached: the next build overwrites them.
    """
    result = Reconciliation()
    for key, entry in sorted(manifest.entries.items()):
        if entry.detached or entry.reattach_pending:
            continue
        el = ws.function_element(entry.function_id)
        if el is None or not entry.is_ours(el):
            entry.detached = True  # never recreated unless re-attached
            result.removed_by_user.append(key)
        elif fingerprint(el) != entry.fingerprint:
            entry.detached = True
            result.detached.append(key)
    for key, page in sorted(manifest.pages.items()):
        if page.detached or page.reattach_pending:
            continue
        if _find_page(ws, page, strict=True) is not None:
            continue
        page.detached = True
        if _find_page(ws, page, strict=False) is not None:
            result.detached.append(key)  # widgets added or removed by hand
        else:
            result.removed_by_user.append(key)
    return result


class Allocator:
    def __init__(self, ws: Workspace, manifest: Manifest) -> None:
        self.ws = ws
        self.manifest = manifest
        self._ids: dict[str, int] = {}

    def is_available(self, key: str) -> bool:
        """Can generated chasers/shows reference this key?

        False for a key the user deleted, or whose id now belongs to a user function: it is not
        rebuilt (until re-attached) and must not be referenced.
        """
        entry = self.manifest.entries.get(key)
        if entry is None or not entry.detached:
            return True  # new, or attached (it will be written by this build)
        el = self.ws.function_element(entry.function_id)
        return el is not None and entry.is_ours(el)

    def id_for(self, key: str) -> int:
        if key in self._ids:
            return self._ids[key]
        entry = self.manifest.entries.get(key)
        if entry is not None and entry.detached:
            if not self.is_available(key):
                raise ValueError(
                    f"{key!r} was removed or replaced by the user and is not rebuilt; "
                    "re-attach it to generate it again"
                )
            new_id = entry.function_id
        elif entry is not None and self.ws.function_element(entry.function_id) is None:
            new_id = entry.function_id
        else:
            # new key, or the recorded id is now used by a function that is not ours
            reserved = self.manifest.reserved_ids() | set(self._ids.values())
            new_id = self.ws.next_free_id(reserved)
            if entry is not None:
                entry.function_id = new_id
        self._ids[key] = new_id
        return new_id


def prepare_rebuild(ws: Workspace, manifest: Manifest) -> set[str]:
    """Remove what the next build will rewrite; return the keys (functions and pages) concerned.

    Detached and user-removed entries stay untouched, and so does anything that is no longer
    the generated element we recorded. Buttons on the user's own pages are kept.
    """
    keys: set[str] = set()
    for key, entry in manifest.entries.items():
        if entry.detached:
            continue
        keys.add(key)
        el = ws.function_element(entry.function_id)
        if el is not None and entry.is_ours(el):
            ws.remove_function(entry.function_id)
    for key, page in manifest.pages.items():
        if page.detached:
            continue
        keys.add(key)
        frame = _find_page(ws, page, strict=not page.reattach_pending)
        if frame is not None:
            ws.remove_vc_frame(frame)
    return keys


def reattach(manifest: Manifest, keys: list[str] | Literal["all"]) -> None:
    """Mark entries and pages for overwriting at the next build (survives save/load)."""
    known = sorted(set(manifest.entries) | set(manifest.pages))
    targets = known if keys == "all" else list(keys)
    unknown = [k for k in targets if k not in known]
    if unknown:
        raise ValueError(f"Unknown manifest keys {unknown}; known keys: {known}")
    for key in targets:
        for item in (manifest.entries.get(key), manifest.pages.get(key)):
            if item is not None and item.detached:
                item.detached = False
                item.reattach_pending = True
