"""Shared XML helpers: namespace-free tag access and workspace parsing."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

WORKSPACE_NS = "http://www.qlcplus.org/Workspace"


def local(tag: str) -> str:
    """Tag name without the XML namespace."""
    return tag.rpartition("}")[2]


def child_text(elem: ET.Element, name: str, default: str = "") -> str:
    """Stripped text of the first direct child called `name` (namespace-agnostic)."""
    for c in elem:
        if local(c.tag) == name:
            return (c.text or "").strip()
    return default


def parse_workspace(source: Path | str | bytes) -> ET.Element:
    """Parse a .qxw file (path) or its bytes; tags always end up in the Workspace namespace."""
    if isinstance(source, bytes):
        root = ET.fromstring(source)
    else:
        root = ET.parse(source).getroot()
    if not root.tag.startswith("{"):
        for el in root.iter():
            if isinstance(el.tag, str):
                el.tag = f"{{{WORKSPACE_NS}}}{el.tag}"
    return root
