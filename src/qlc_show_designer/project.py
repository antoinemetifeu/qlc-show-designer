"""Per-project companion folder: plan, manifest, named positions and song corrections."""

from pathlib import Path


class Companion:
    """Folder `<project name>.showdesigner/` next to the QLC+ project; created on first write."""

    def __init__(self, project: Path):
        self.project = Path(project)
        self.dir = self.project.parent / f"{self.project.stem}.showdesigner"

    @property
    def plan_path(self) -> Path:
        return self.dir / "plan.yaml"

    @property
    def manifest_path(self) -> Path:
        return self.dir / "manifest.json"

    @property
    def positions_path(self) -> Path:
        return self.dir / "positions.yaml"

    @property
    def songs_path(self) -> Path:
        """Song id -> audio file, remembered by analyze_song."""
        return self.dir / "songs.json"

    def corrections_path(self, song_id: str) -> Path:
        return self.dir / "corrections" / f"{song_id}.json"

    def write_text(self, path: Path, text: str) -> Path:
        """Write a file inside the companion folder, creating folders as needed."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path
