"""Loads the GLI requirements catalogue, interpretation notes and CIS safeguards,
and builds an in-memory full-text index.

GLI text is returned exactly as stored in the catalogue. Interpretation notes are
kept in a separate structure and are always labelled as interpretation.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "catalogue"

INTERPRETATION_LABEL = (
    "Claude's interpretation (AI). Not GLI text and not GLI guidance. "
    "Check against the GLI text before relying on it."
)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass
class Standard:
    id: str
    title: str
    version: str
    date: str
    date_label: str
    family: str
    source_file: str
    source_sha256: str
    records: list = field(default_factory=list)
    glossary: list = field(default_factory=list)
    versions: list = field(default_factory=list)


class CatalogueError(ValueError):
    pass


class Catalogue:
    def __init__(self, directory: str | os.PathLike | None = None):
        self.dir = Path(directory or os.environ.get("GLI_CATALOGUE_DIR") or DEFAULT_DIR)
        self.standards: dict[str, Standard] = {}
        self.records: dict[str, dict] = {}
        self.annotations: dict[str, dict] = {}
        self.annotation_label = INTERPRETATION_LABEL
        self.cis: dict[str, dict] = {}
        self.cis_meta: dict = {}
        self._load()
        self._build_index()

    # ------------------------------------------------------------------ load
    def _load(self) -> None:
        index = json.loads((self.dir / "index.json").read_text())
        for std_id, entry in index["standards"].items():
            current = entry["current"]
            meta = entry["versions"][current]
            doc = json.loads((self.dir / meta["file"]).read_text())
            s = doc["standard"]
            std = Standard(
                id=std_id, title=s["title"], version=s["version"], date=s["date"],
                date_label=s.get("date_label", ""), family=s.get("family", ""),
                source_file=doc["source"]["file"], source_sha256=doc["source"]["sha256"],
                records=doc["records"], glossary=doc.get("glossary", []),
                versions=sorted(entry["versions"].keys()),
            )
            self.standards[std_id] = std
            for r in doc["records"]:
                if r["id"] in self.records:
                    raise CatalogueError(f"duplicate record id {r['id']}")
                self.records[r["id"]] = r
            ann_path = self.dir / "annotations" / std_id / f"{current}.json"
            if ann_path.exists():
                ann = json.loads(ann_path.read_text())
                for a in ann["annotations"]:
                    rec = self.records.get(a["id"])
                    stale = rec is None or a.get("text_sha256") != sha256_text(rec["text"])
                    self.annotations[a["id"]] = {**a, "stale": stale}
        cis_path = self.dir / "CIS-Controls" / "8.1.2.json"
        if cis_path.exists():
            cis = json.loads(cis_path.read_text())
            self.cis = {s["id"]: s for s in cis["safeguards"]}
            self.cis_meta = {
                "title": cis["source_document"]["title"],
                "version": cis["source_document"]["version"],
                "license": cis["source_document"]["license"],
            }

    def _build_index(self) -> None:
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute(
            "CREATE VIRTUAL TABLE rec USING fts5(id UNINDEXED, standard UNINDEXED, ref, title, text, context,"
            " tokenize='porter unicode61')"
        )
        rows = []
        for r in self.records.values():
            ctx = " ".join(filter(None, [
                (r.get("chapter") or {}).get("title"),
                (r.get("section") or {}).get("title"),
                (r.get("group") or {}).get("title"),
            ]))
            text = r["text"]
            # GSF-1 CIS rows carry only a title; index the CIS safeguard wording too.
            cis = self.cis.get(r["ref"]) if r["ref"].startswith("CIS-") else None
            if cis:
                text = (text + "\n" + cis["text"]).strip()
            rows.append((r["id"], r["standard"], r["ref"], r.get("title") or "", text, ctx))
        self.db.executemany("INSERT INTO rec VALUES (?,?,?,?,?,?)", rows)

    # ---------------------------------------------------------------- lookup
    def resolve_id(self, requirement_id: str | None = None, standard: str | None = None,
                   ref: str | None = None) -> str:
        if requirement_id:
            rid = requirement_id.strip()
            if rid in self.records:
                return rid
            raise CatalogueError(f"Unknown requirement id '{rid}'. Use search_requirements to find valid ids.")
        if standard and ref:
            std = self.normalise_standard(standard)
            rid = f"{std}:{ref.strip()}"
            if rid in self.records:
                return rid
            raise CatalogueError(f"{std} has no clause '{ref}'.")
        raise CatalogueError("Give a requirement id, or a standard and clause number.")

    def normalise_standard(self, s: str) -> str:
        key = s.strip().upper().replace(" ", "")
        for std in self.standards:
            if key in (std.upper(), std.upper().replace("GLI-", "")):
                return std
        raise CatalogueError(f"Unknown standard '{s}'. Loaded: {', '.join(self.standards)}")

    def interpretation(self, rid: str) -> dict | None:
        a = self.annotations.get(rid)
        if not a:
            return None
        return {
            "label": self.annotation_label,
            "applicability": a["applicability"],
            "condition": a.get("condition"),
            "domain": a["domain"],
            "verification": a["verification"],
            "evidence_needed": a["evidence_needed"],
            "stale": a["stale"],
        }

    def citation(self, rid: str) -> dict:
        r = self.records[rid]
        s = self.standards[r["standard"]]
        return {
            "id": rid, "standard": r["standard"], "standard_title": s.title, "version": r["version"],
            "clause": r["ref"], "title": r.get("title") or "", "page": r.get("page"),
            "section": (r.get("section") or {}).get("title") or (r.get("group") or {}).get("title"),
            "chapter": (r.get("chapter") or {}).get("title"),
        }

    def full_record(self, rid: str, include_interpretation: bool = True) -> dict:
        r = self.records[rid]
        out = {
            **self.citation(rid),
            "kind": r["kind"],
            "gli_text": r["text"],
            "gli_text_sha256": sha256_text(r["text"]),
            "normative": r.get("normative"),
            "applies_to_gig": r.get("applies_to_gig"),
            "external_standards_named": r.get("references") or [],
        }
        if r["ref"].startswith("CIS-") and r["ref"] in self.cis:
            c = self.cis[r["ref"]]
            out["cis_safeguard"] = {
                "source": f"{self.cis_meta.get('title')} v{self.cis_meta.get('version')}",
                "title": c["title"], "asset_type": c.get("asset_type"),
                "security_function": c.get("security_function"),
                "implementation_groups": c.get("implementation_groups"), "text": c["text"],
            }
        if include_interpretation:
            out["interpretation"] = self.interpretation(rid)
        return out

    def wording(self, rid: str) -> list[tuple[str, str]]:
        """What to quote for a requirement in a report, as (label, text) pairs.

        Most records quote GLI text. GSF-1 CIS rows carry only a title in the GLI document, so for those the CIS
        safeguard wording is quoted instead, labelled as coming from the CIS guide and not from GLI.
        """
        r = self.records[rid]
        if (r.get("text") or "").strip():
            return [("GLI text (word for word):", r["text"])]
        if r["ref"].startswith("CIS-"):
            out = [("GLI text:", f"The GLI document lists this safeguard by title only: \"{r.get('title') or ''}\".")]
            c = self.cis.get(r["ref"])
            if c and c.get("text"):
                src = f"{self.cis_meta.get('title')} v{self.cis_meta.get('version')}"
                out.append((f"{src} safeguard wording (from the CIS guide, not GLI text):", c["text"]))
            return out
        return [("GLI text:", "The GLI document gives a heading only for this item; its sub-clauses hold the "
                              "requirements.")]

    # ---------------------------------------------------------------- search
    def search(self, query: str = "", standards: list[str] | None = None, domain: str | None = None,
               applicability: str | None = None, verification: str | None = None,
               max_gig: str | None = None, chapter: str | None = None, normative_only: bool = False,
               limit: int = 20, offset: int = 0) -> tuple[list[str], int]:
        stds = {self.normalise_standard(s) for s in standards} if standards else None
        if query.strip():
            terms = re.findall(r"[\w.\-]+", query)
            fts = " OR ".join('"' + t.replace('"', "") + '"' for t in terms) if terms else '""'
            rows = self.db.execute(
                "SELECT id FROM rec WHERE rec MATCH ? ORDER BY bm25(rec, 0, 0, 5.0, 3.0, 1.0, 1.5)", (fts,)
            ).fetchall()
            ids = [r[0] for r in rows]
        else:
            ids = sorted(self.records, key=lambda i: (self.records[i]["standard"], self.records[i].get("seq", 0)))
        ids = [i for i in ids if self._passes(i, stds, domain, applicability, verification, max_gig, chapter,
                                               normative_only)]
        return ids[offset:offset + limit], len(ids)

    def _passes(self, rid, stds, domain, applicability, verification, max_gig, chapter, normative_only) -> bool:
        r = self.records[rid]
        if stds and r["standard"] not in stds:
            return False
        if normative_only and not r.get("normative"):
            return False
        if chapter and str((r.get("chapter") or {}).get("number")) != str(chapter):
            return False
        if max_gig and r.get("applies_to_gig"):
            if int(r["applies_to_gig"][-1]) > int(max_gig[-1]):
                return False
        a = self.annotations.get(rid)
        if domain and (not a or a["domain"] != domain):
            return False
        if applicability and (not a or a["applicability"] != applicability):
            return False
        if verification and (not a or verification not in a["verification"]):
            return False
        return True

    def glossary(self, term: str, standard: str | None = None) -> list[dict]:
        t = term.strip().lower()
        stds = [self.normalise_standard(standard)] if standard else list(self.standards)
        exact, partial = [], []
        for sid in stds:
            s = self.standards[sid]
            for g in s.glossary:
                name = g["term"].strip()
                hit = {"standard": sid, "version": s.version, "term": name, "definition": g["definition"]}
                if name.lower() == t:
                    exact.append(hit)
                elif t in name.lower():
                    partial.append(hit)
        return exact or partial[:20]
