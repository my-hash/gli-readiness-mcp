"""Jurisdictional MICS and technical standards, loaded at call time from processed and hashed files.

Each document is a JSON file made by mics_import.py, kept in a MICS library folder (GLI_MICS_DIR) laid out as
<JURISDICTION>/<DOCUMENT>/<version>.json. Nothing is built into the server: every tool call loads the folder,
re-checks every record's SHA-256 and the document's records hash, and refuses any document that fails. The
folder is re-read only when a file in it changes.

The library has the same interface as the GLI Catalogue, so the same finding checks, signing and re-check logic
work for MICS. Its text is labelled as the regulator's text, never as GLI text.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from .catalogue import Catalogue, CatalogueError, Standard, sha256_text
from .mics_import import records_sha256, slug

DEFAULT_MICS_DIR = Path(__file__).resolve().parents[2] / "mics"
MICS_PREFIX = "MICS-"

MICS_DISCLAIMER = (
    "This is a readiness response prepared with an AI assistant and the GLI readiness MCP. It sets out, clause by "
    "clause, where the reviewer found the requirement appears to be met and where it does not yet appear to be met. "
    "It is not an approval or certification by the regulator, GLI or any test laboratory. Findings are the "
    "reviewer's own and should be checked against the regulator's text quoted for each clause."
)


def _version_key(v: str):
    return [int(p) if p.isdigit() else p for p in v.replace("-", ".").split(".")]


def mics_dir() -> Path:
    return Path(os.environ.get("GLI_MICS_DIR") or DEFAULT_MICS_DIR)


class MicsLibrary(Catalogue):
    """MICS documents as a catalogue. Use load_mics() rather than building one directly."""

    def __init__(self, directory: str | os.PathLike | None = None):
        self.rejected: list[dict] = []
        self.loaded_files: list[dict] = []
        super().__init__(directory or mics_dir())

    def _load(self) -> None:
        if not self.dir.exists():
            return
        by_doc: dict[str, list[tuple[str, Path, dict]]] = {}
        for path in sorted(self.dir.glob("*/*/*.json")):
            try:
                doc = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError) as e:
                self.rejected.append({"file": str(path), "reason": f"not readable JSON ({e})"})
                continue
            problem = self._check(doc)
            if problem:
                self.rejected.append({"file": str(path), "reason": problem})
                continue
            by_doc.setdefault(doc["standard"]["id"], []).append((doc["standard"]["version"], path, doc))
        for doc_id, versions in by_doc.items():
            versions.sort(key=lambda v: _version_key(v[0]))
            ver, path, doc = versions[-1]
            s = doc["standard"]
            std = Standard(id=doc_id, title=s["title"], version=ver, date=s.get("date", ""),
                           date_label=s.get("date_label", "Issue Date"), family=s.get("family", "Jurisdictional MICS"),
                           source_file=doc["source"]["file"], source_sha256=doc["source"]["sha256"],
                           records=doc["records"], glossary=doc.get("glossary", []),
                           versions=[v[0] for v in versions])
            std.jurisdiction = s.get("jurisdiction", "")
            std.issuer = s.get("issuer", "")
            std.extraction = doc.get("extraction", {})
            std.records_sha256 = doc["records_sha256"]
            std.source_url = doc["source"].get("url", "")
            self.standards[doc_id] = std
            for r in doc["records"]:
                self.records[r["id"]] = r
            self.loaded_files.append({"document": doc_id, "version": ver, "file": str(path)})

    @staticmethod
    def _check(doc: dict) -> str | None:
        """Return why a document can't be used, or None. Re-run on every load."""
        if doc.get("library") != "mics":
            return "not a MICS document made by mics_import.py"
        s = doc.get("standard") or {}
        if not str(s.get("id", "")).startswith(MICS_PREFIX) or not s.get("version"):
            return "missing document id or version"
        recs = doc.get("records") or []
        if not recs:
            return "has no records"
        ids = set()
        for r in recs:
            if r.get("text_sha256") != sha256_text(r.get("text", "")):
                return f"record {r.get('id')} text does not match its SHA-256 (the file was edited after import)"
            if r["id"] in ids:
                return f"duplicate record id {r['id']}"
            ids.add(r["id"])
        if doc.get("records_sha256") != records_sha256(recs):
            return "records hash does not match (records were added, removed or changed after import)"
        return None

    # ----------------------------------------------------------- lookups
    def normalise_standard(self, s: str) -> str:
        key = slug(s)
        for sid, std in self.standards.items():
            short = sid[len(MICS_PREFIX):]
            if key in (sid, short, slug(f"{std.jurisdiction} {short.split('-', 1)[-1]}"),
                       slug(f"{std.jurisdiction} {std.title}")):
                return sid
        loaded = ", ".join(self.standards) or "none"
        raise CatalogueError(f"Unknown MICS document '{s}'. Loaded: {loaded}. Use list_mics.")

    def jurisdiction_docs(self, jurisdiction: str) -> list[str]:
        j = slug(jurisdiction)
        docs = [sid for sid, s in self.standards.items() if slug(s.jurisdiction) == j]
        if not docs:
            have = sorted({s.jurisdiction for s in self.standards.values()}) or ["none"]
            raise CatalogueError(f"No MICS documents loaded for '{jurisdiction}'. Loaded jurisdictions: "
                                 f"{', '.join(have)}.")
        return docs

    def source_label(self, rid: str) -> str:
        s = self.standards[self.records[rid]["standard"]]
        return f"{s.jurisdiction} regulator text" if s.jurisdiction else "Regulator text"

    def wording(self, rid: str) -> list[tuple[str, str]]:
        return [(f"{self.source_label(rid)} (word for word):", self.records[rid]["text"])]

    def citation(self, rid: str) -> dict:
        c = super().citation(rid)
        r = self.records[rid]
        s = self.standards[r["standard"]]
        c.update({"jurisdiction": s.jurisdiction, "issuer": s.issuer, "pdf_page": r.get("pdf_page"),
                  "page_label": f"page {r['page']}" if r.get("page") else f"PDF page {r.get('pdf_page')}"})
        return c

    def full_record(self, rid: str, include_interpretation: bool = False) -> dict:
        r = self.records[rid]
        return {**self.citation(rid), "kind": r["kind"], "normative": r.get("normative"),
                "regulator_text": r["text"], "text_sha256": r["text_sha256"],
                "label": f"{self.source_label(rid)}, word for word from the processed and hashed source."}

    def interpretation(self, rid: str) -> None:
        return None

    def describe(self) -> list[dict]:
        out = []
        for sid, s in self.standards.items():
            x = s.extraction
            out.append({
                "id": sid, "jurisdiction": s.jurisdiction, "issuer": s.issuer, "title": s.title,
                "version": s.version, "issue_date": s.date, "versions_loaded": s.versions,
                "records": len(s.records), "requirements": sum(1 for r in s.records if r["kind"] == "clause"),
                "glossary_terms": len(s.glossary), "source_file": s.source_file, "source_sha256": s.source_sha256,
                "source_url": s.source_url, "records_sha256": s.records_sha256, "hash_check": "passed",
                "extraction_method": x.get("method"), "corrections_applied": len(x.get("corrections") or []),
                "verified_by": x.get("verified_by"), "verification_note": x.get("verification_note"),
            })
        return out


_cache: dict[str, tuple[tuple, MicsLibrary]] = {}
_lock = threading.Lock()


def load_mics(directory: str | os.PathLike | None = None) -> MicsLibrary:
    """Load (or reuse) the MICS library. Re-reads and re-verifies whenever a file in the folder changes."""
    d = Path(directory or mics_dir())
    files = sorted(d.glob("*/*/*.json")) if d.exists() else []
    stamp = tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in files)
    with _lock:
        hit = _cache.get(str(d))
        if hit and hit[0] == stamp:
            return hit[1]
        lib = MicsLibrary(d)
        _cache[str(d)] = (stamp, lib)
        return lib
