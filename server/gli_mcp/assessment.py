"""Scope, checklists, finding validation, signed report.json and re-check logic.

Rules enforced here (from the agreed design):
- A finding may only cite a requirement id that exists in the catalogue.
- Statuses describe readiness only; there is no pass, fail or compliant status.
- Hardware and process requirements cannot be marked "appears_addressed" on code evidence alone.
- An earlier issue only counts as resolved when it was re-examined and has evidence again.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import uuid
from datetime import datetime, timezone

from .catalogue import Catalogue, CatalogueError, sha256_text

DISCLAIMER = (
    "This is a readiness review prepared with an AI assistant and the GLI readiness MCP. "
    "It is not GLI certification, it is not a test result from GLI or any independent test laboratory, "
    "and it does not replace testing or assessment by GLI. Jurisdictional Minimum Internal Control "
    "Standards (MICS) are not covered by this GLI review. Findings are the reviewer's own and should be checked against "
    "the GLI text cited."
)

STATUSES = {
    "appears_addressed": "Appears addressed",
    "partial": "Partial",
    "gap": "Gap",
    "needs_evidence": "Needs evidence",
    "not_applicable": "Not applicable",
    "not_reviewed": "Not reviewed",
}
OPEN_STATUSES = {"gap", "partial", "needs_evidence"}
EVIDENCE_TYPES = {"code", "config", "document", "inspection", "report", "test", "other"}
NON_CODE_EVIDENCE = {"document", "inspection", "report"}

CHANGES = {
    "resolved": "Resolved",
    "improved": "Improved",
    "still_open": "Still open",
    "regressed": "Regressed",
    "unchanged": "Unchanged",
    "changed": "Changed",
    "not_rechecked": "Not re-checked",
    "new_in_scope": "New in scope",
}

REPORT_FORMAT = "gli-readiness-report"
REPORT_FORMAT_VERSION = "1.0"
CHECKLIST_KINDS = {"clause", "section", "control"}

WORDING_WARN = re.compile(r"\b(certified|certifies|compliant|passes|passed|approved by GLI|GLI[- ]approved)\b", re.I)

# --------------------------------------------------------------------- scope
# Each rule cites the GLI clause it is based on. These are suggestions only.
SCOPE_RULES = [
    {"component": "interactive_gaming", "label": "Online casino / interactive gaming platform",
     "standard": "GLI-19", "basis": ["GLI-19:1.4.1"]},
    {"component": "event_wagering", "label": "Sportsbook / event wagering system",
     "standard": "GLI-33", "basis": ["GLI-33:1.4.1"]},
    {"component": "gaming_device", "label": "Land-based gaming device (EGM)",
     "standard": "GLI-11", "basis": ["GLI-11:1.5.1"]},
    {"component": "cashless", "label": "Cashless system or technology (player account or electronic payment)",
     "standard": "GLI-16", "basis": ["GLI-16:1.4.1"]},
    {"component": "promotional_system", "label": "Casino promotional system (host system and devices)",
     "standard": "GLI-18", "basis": ["GLI-18:1.1.1", "GLI-18:1.3.3"]},
    {"component": "card_shuffler", "label": "Card shuffler or dealer shoe",
     "standard": "GLI-29", "basis": ["GLI-29:1.3.1"]},
    {"component": "progressive_jackpot", "label": "Progressive jackpot (external jackpot controller or multi-site system)",
     "standard": "GLI-12", "basis": ["GLI-12:1.3.1"]},
    {"component": "monitoring_system", "label": "Casino monitoring and control system or validation system",
     "standard": "GLI-13", "basis": ["GLI-13:1.3.1"]},
    {"component": "finite_ticket_system", "label": "Finite scratch ticket or pull-tab system",
     "standard": "GLI-14", "basis": ["GLI-14:1.1.1", "GLI-14:1.3.3"]},
    {"component": "bingo_keno", "label": "Electronic bingo or keno system",
     "standard": "GLI-15", "basis": ["GLI-15:1.1.1", "GLI-15:1.3.3"]},
    {"component": "bonusing_system", "label": "Casino bonusing system (bonus host system and devices)",
     "standard": "GLI-17", "basis": ["GLI-17:1.1.1", "GLI-17:1.3.3"]},
    {"component": "kiosk", "label": "Kiosk",
     "standard": "GLI-20", "basis": ["GLI-20:1.4.1"]},
    {"component": "client_server", "label": "Client-server game system (server based or server supported)",
     "standard": "GLI-21", "basis": ["GLI-21:1.5.1"]},
    {"component": "electronic_table_game", "label": "Electronic table game system with no live dealer",
     "standard": "GLI-24", "basis": ["GLI-24:1.4.1"]},
    {"component": "dealer_table_game", "label": "Dealer controlled electronic table game (live dealer)",
     "standard": "GLI-25", "basis": ["GLI-25:1.4.1"]},
    {"component": "wireless", "label": "Device or system operated over a wireless network (supplementary standard)",
     "standard": "GLI-26", "basis": ["GLI-26:1.4.1"]},
    {"component": "player_user_interface", "label": "Player user interface (system window) on gaming devices",
     "standard": "GLI-28", "basis": ["GLI-28:1.1.1", "GLI-28:1.2.6"]},
    {"component": "raffle_system", "label": "Electronic raffle system",
     "standard": "GLI-31", "basis": ["GLI-31:1.3.1"]},
    {"component": "live_gaming_studio", "label": "Live gaming studio (live dealer games offered remotely)",
     "standard": "GLI-LGS", "basis": ["GLI-LGS:1.1"]},
    {"component": "vendor_ancillary", "label": "Vendor integrating a business or ancillary application into a gaming production environment",
     "standard": "GLI-GSF-3", "basis": ["GLI-GSF-3:1.1", "GLI-GSF-3:1.2"]},
    {"component": "change_management_program", "label": "Change management program for continuous delivery (guide)",
     "standard": "GLI-CMP", "basis": ["GLI-CMP:1.1"]},
    {"component": "gli_submission", "label": "Preparing a submission of equipment to GLI for testing",
     "standard": "GLI-CSR", "basis": ["GLI-CSR:1.1.1"]},
]
# Clauses that point to the GLI Gaming Security Framework (GSF-1 is then suggested)
GSF_ONLINE_BASIS = {
    "interactive_gaming": ["GLI-19:1.3.3", "GLI-19:B.2.1"],
    "event_wagering": ["GLI-33:1.3.3", "GLI-33:B.2.1"],
    "cashless": ["GLI-16:1.3.3"],
    "progressive_jackpot": ["GLI-12:1.3.3"],
    "monitoring_system": ["GLI-13:1.3.3"],
    "live_gaming_studio": ["GLI-LGS:2.3"],
    "vendor_ancillary": ["GLI-GSF-3:1.1"],
}


def suggest_scope(cat: Catalogue, components: list[str], online: bool | None, max_gig: str | None) -> dict:
    known = {r["component"] for r in SCOPE_RULES}
    unknown = [c for c in components if c not in known]
    suggestions, seen = [], set()

    def add(std, reason, basis):
        if std in seen:
            for s in suggestions:
                if s["standard"] == std:
                    s["basis"] += [b for b in basis if b not in s["basis"]]
            return
        seen.add(std)
        suggestions.append({"standard": std, "title": cat.standards[std].title,
                            "version": cat.standards[std].version, "reason": reason, "basis": list(basis)})

    not_loaded = []
    for rule in SCOPE_RULES:
        if rule["component"] in components:
            if rule["standard"] not in cat.standards:
                not_loaded.append(rule["standard"])
                continue
            add(rule["standard"], rule["label"], rule["basis"])
    gsf_basis = [b for c in components for b in GSF_ONLINE_BASIS.get(c, [])]
    if gsf_basis or online is not None:
        add("GLI-GSF-1", "Common security controls for the gaming production environment",
            gsf_basis + ["GLI-GSF-1:1.1"])
        if online is not False and any(c in components for c in ("interactive_gaming", "event_wagering")) or online:
            add("GLI-GSF-5", "Additional controls for online gaming", ["GLI-GSF-5:1.1"])
        if online is False or "gaming_device" in components:
            add("GLI-GSF-4", "Additional controls for land-based gaming", ["GLI-GSF-4:1.1"])
        if any(c in components for c in ("interactive_gaming", "event_wagering")):
            add("GLI-GSF-2", "Technical security testing (vulnerability scans and penetration tests)",
                ["GLI-GSF-2:1.1", *(b for b in gsf_basis if b.endswith("B.2.1"))])
    for s in suggestions:
        s["basis"] = [{"id": b, "clause": cat.records[b]["ref"], "title": cat.records[b].get("title") or "",
                       "gli_text": cat.records[b]["text"]} for b in s["basis"] if b in cat.records]
    gig_note = None
    if any(s["standard"] == "GLI-GSF-1" for s in suggestions):
        gig_note = {
            "max_gig": max_gig,
            "basis": {"id": "GLI-GSF-1:Appendix", "gli_text": cat.records["GLI-GSF-1:Appendix"]["text"]},
            "note": "GSF-1 controls are tagged GIG1, GIG2 or GIG3. Pick the group that fits the enterprise; "
                    "the checklist then includes controls up to that group.",
        }
    return {
        "suggestion_only": True,
        "label": "Suggested scope. This is an interpretation of the scope clauses quoted below; the user must confirm it.",
        "standards": suggestions,
        "gsf_gig": gig_note,
        "unknown_components": unknown,
        "standards_not_loaded": not_loaded,
        "known_components": {r["component"]: r["label"] for r in SCOPE_RULES},
        "not_covered": "Jurisdictional MICS are not part of the GLI scope: use list_mics and build_regulator_package.",
    }


def normalise_scope(cat: Catalogue, scope: dict) -> dict:
    if not isinstance(scope, dict) or not (scope.get("standards") or scope.get("ids")):
        raise CatalogueError("Scope needs 'standards' (a list) or 'ids' (a list of requirement ids).")
    out = {
        "standards": sorted({cat.normalise_standard(s) for s in scope.get("standards") or []}),
        "chapters": {cat.normalise_standard(k): [str(c) for c in v]
                     for k, v in (scope.get("chapters") or {}).items()},
        "ids": [cat.resolve_id(i) for i in scope.get("ids") or []],
        "exclude_ids": [cat.resolve_id(i) for i in scope.get("exclude_ids") or []],
        "max_gig": scope.get("max_gig"),
        "domains": scope.get("domains") or None,
        "include_informative": bool(scope.get("include_informative", False)),
    }
    if out["max_gig"] and out["max_gig"] not in ("GIG1", "GIG2", "GIG3"):
        raise CatalogueError("max_gig must be GIG1, GIG2 or GIG3.")
    return out


def expand_scope(cat: Catalogue, scope: dict) -> list[str]:
    s = normalise_scope(cat, scope)
    ids = []
    for rid, r in cat.records.items():
        if r["standard"] not in s["standards"] or r["kind"] not in CHECKLIST_KINDS:
            continue
        chs = s["chapters"].get(r["standard"])
        if chs and str((r.get("chapter") or {}).get("number")) not in chs:
            continue
        if s["max_gig"] and r.get("applies_to_gig") and int(r["applies_to_gig"][-1]) > int(s["max_gig"][-1]):
            continue
        a = cat.annotations.get(rid) or {}
        if not s["include_informative"] and a.get("applicability") == "informative":
            continue
        if s["domains"] and a.get("domain") not in s["domains"]:
            continue
        ids.append(rid)
    ids += [i for i in s["ids"] if i not in ids]
    excl = set(s["exclude_ids"])
    ids = [i for i in ids if i not in excl]
    return sorted(ids, key=lambda i: (cat.records[i]["standard"], cat.records[i].get("seq", 0)))


CLIENT_INSTRUCTIONS = (
    "For each requirement: read the GLI text (gli_text) first, then the interpretation, which is a hint only. "
    "Look at the relevant code, configuration or documents and record ONE finding with: requirement_id, status "
    "(appears_addressed, partial, gap, needs_evidence, not_applicable, not_reviewed), evidence_refs "
    "(list of {type: code|config|document|inspection|report|test|other, ref: 'path/file.py:120-140' or document name}), "
    "note (what you found, in plain words), and suggested_fix where there is a gap. Rules: never call anything "
    "compliant, passed or certified; do not mark hardware or process requirements appears_addressed from code alone; "
    "use needs_evidence when it cannot be judged from what you can see; give a reason for not_applicable. "
    "When done, call validate_findings, fix anything rejected, then build_submission_package (it includes the "
    "presentation PDF and the signed report.json) or build_gap_report. After saving, always tell the user the full "
    "path of the folder and of the PDF and report.json, so they don't have to look for them."
)


def checklist(cat: Catalogue, scope: dict, offset: int = 0, limit: int = 25, compact: bool = False) -> dict:
    ids = expand_scope(cat, scope)
    page = ids[offset:offset + limit]
    items = []
    for rid in page:
        rec = cat.full_record(rid)
        if compact:
            rec = {k: rec[k] for k in ("id", "clause", "title", "gli_text", "interpretation") if k in rec}
        items.append(rec)
    nxt = offset + limit if offset + limit < len(ids) else None
    return {"total": len(ids), "offset": offset, "next_offset": nxt, "items": items,
            "instructions": CLIENT_INSTRUCTIONS, "disclaimer": DISCLAIMER}


# ------------------------------------------------------------------ findings
def validate_findings(cat: Catalogue, findings: list[dict], scope: dict | None = None) -> dict:
    in_scope = set(expand_scope(cat, scope)) if scope else None
    accepted, rejected, warnings, seen = [], [], [], set()
    for i, f in enumerate(findings or []):
        errs, warns = [], []
        if not isinstance(f, dict):
            rejected.append({"index": i, "errors": ["Finding must be an object."]})
            continue
        rid = (f.get("requirement_id") or "").strip()
        rec = cat.records.get(rid)
        if not rec:
            errs.append(f"Unknown requirement id '{rid}'. Only ids from the catalogue can be cited.")
        status = f.get("status")
        if status not in STATUSES:
            errs.append(f"Status '{status}' is not allowed. Use one of: {', '.join(STATUSES)}.")
        refs = f.get("evidence_refs") or []
        if not isinstance(refs, list):
            errs.append("evidence_refs must be a list.")
            refs = []
        for r in refs:
            if not isinstance(r, dict) or not r.get("ref"):
                errs.append("Each evidence ref needs a 'ref' (file and lines, document name or setting).")
            elif r.get("type", "other") not in EVIDENCE_TYPES:
                errs.append(f"Evidence type '{r.get('type')}' is not allowed. Use one of: {', '.join(sorted(EVIDENCE_TYPES))}.")
        note = (f.get("note") or "").strip()
        if rid in seen:
            errs.append(f"More than one finding for {rid}. Give one finding per requirement.")
        if rec and status in STATUSES:
            a = cat.annotations.get(rid) or {}
            domain = a.get("domain")
            types = {r.get("type", "other") for r in refs if isinstance(r, dict)}
            if status in ("appears_addressed", "partial") and not refs:
                errs.append(f"'{status}' needs at least one evidence reference.")
            if status in ("gap", "partial", "not_applicable", "needs_evidence") and not note:
                errs.append(f"'{status}' needs a note explaining it.")
            if status == "appears_addressed" and domain in ("hardware", "process") and not (types & NON_CODE_EVIDENCE):
                errs.append(
                    f"{rid} is mainly a {domain} requirement, so it can't appear addressed from code or config alone. "
                    "Add a document, inspection or report reference, or use needs_evidence.")
            if status == "appears_addressed" and domain == "mixed" and not (types & NON_CODE_EVIDENCE):
                warns.append(f"{rid} needs more than code (mixed). Consider adding a document or report reference.")
            if status == "not_applicable" and a.get("applicability") == "requirement":
                warns.append(f"{rid} is an unconditional requirement. The reason for not applicable will be shown prominently.")
            if in_scope is not None and rid not in in_scope:
                warns.append(f"{rid} is outside the confirmed scope.")
        for field in ("note", "suggested_fix"):
            m = WORDING_WARN.search(f.get(field) or "")
            if m:
                warns.append(f"The {field} uses '{m.group(0)}'. Reports must not claim compliance, a pass or certification.")
        if errs:
            rejected.append({"index": i, "requirement_id": rid, "errors": errs})
        else:
            seen.add(rid)
            accepted.append({
                "requirement_id": rid, "status": status,
                "evidence_refs": [{"type": r.get("type", "other"), "ref": r["ref"]} for r in refs],
                "note": note, "suggested_fix": (f.get("suggested_fix") or "").strip() or None,
            })
        if warns:
            warnings.append({"index": i, "requirement_id": rid, "warnings": warns})
    return {"accepted": len(accepted), "rejected": rejected, "warnings": warnings, "clean_findings": accepted,
            "ok": not rejected}


def require_valid(cat, findings, scope=None) -> list[dict]:
    v = validate_findings(cat, findings, scope)
    if not v["ok"]:
        msgs = "; ".join(f"#{r['index']} {r.get('requirement_id', '')}: {' '.join(r['errors'])}" for r in v["rejected"][:10])
        raise CatalogueError(f"{len(v['rejected'])} finding(s) rejected. Fix them and try again (validate_findings shows all): {msgs}")
    return v["clean_findings"]


# ------------------------------------------------------------------- signing
class Signer:
    """HMAC-SHA256 signing of report.json. The key is the only thing the server keeps."""

    def __init__(self, keys: str | None = None):
        spec = keys if keys is not None else os.environ.get("GLI_MCP_SIGNING_KEYS", "")
        self.keys: dict[str, bytes] = {}
        for part in filter(None, (p.strip() for p in spec.split(","))):
            kid, _, secret = part.partition(":")
            if not secret:
                raise ValueError("GLI_MCP_SIGNING_KEYS must be 'keyid:secret[,keyid:secret]'")
            self.keys[kid] = secret.encode()
        self.ephemeral = not self.keys
        if self.ephemeral:
            self.keys["dev-ephemeral"] = secrets.token_bytes(32)
        self.current = list(self.keys)[0]

    @staticmethod
    def canonical(payload: dict) -> bytes:
        body = {k: v for k, v in payload.items() if k != "signature"}
        return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

    def sign(self, payload: dict) -> dict:
        mac = hmac.new(self.keys[self.current], self.canonical(payload), hashlib.sha256).digest()
        payload["signature"] = {"alg": "HMAC-SHA256", "key_id": self.current,
                                "value": base64.urlsafe_b64encode(mac).decode().rstrip("=")}
        return payload

    def verify(self, payload: dict) -> tuple[bool, str]:
        sig = payload.get("signature") or {}
        key = self.keys.get(sig.get("key_id", ""))
        if not sig.get("value"):
            return False, "The report has no signature."
        if key is None:
            return False, f"The report was signed with key '{sig.get('key_id')}', which this server doesn't hold."
        mac = hmac.new(key, self.canonical(payload), hashlib.sha256).digest()
        ok = hmac.compare_digest(base64.urlsafe_b64encode(mac).decode().rstrip("="), sig["value"])
        return (True, "Signature verified.") if ok else (False, "The report was changed after it was produced.")


def parse_report(previous_report) -> dict:
    if isinstance(previous_report, dict):
        rep = previous_report
    else:
        try:
            rep = json.loads(previous_report)
        except (TypeError, json.JSONDecodeError) as e:
            raise CatalogueError(f"previous_report is not valid JSON ({e}). Pass the full contents of report.json.")
    if rep.get("format") != REPORT_FORMAT:
        raise CatalogueError("previous_report is not a report.json produced by this MCP.")
    return rep


# ------------------------------------------------------------------ re-check
def start_recheck(cat: Catalogue, signer: Signer, previous_report, mode: str = "all", offset: int = 0,
                  limit: int = 40, include_gli_text: bool = True) -> dict:
    rep = parse_report(previous_report)
    verified, why = signer.verify(rep)
    items, changed, removed = [], [], []
    for f in rep.get("findings", []):
        rid = f["requirement_id"]
        rec = cat.records.get(rid)
        if not rec:
            removed.append({"requirement_id": rid, "previous_status": f["status"],
                            "note": "This requirement is not in the current catalogue (removed or renumbered in a GLI revision)."})
            continue
        clause_changed = f.get("gli_text_sha256") and f["gli_text_sha256"] != sha256_text(rec["text"])
        if clause_changed:
            changed.append(rid)
        if mode == "all" or f["status"] in OPEN_STATUSES or f["status"] == "not_reviewed" or clause_changed:
            items.append({
                "requirement_id": rid, "clause": rec["ref"], "title": rec.get("title") or "",
                "gli_text": rec["text"] if include_gli_text or clause_changed else None,
                "clause_changed_since_previous_report": bool(clause_changed),
                "interpretation": cat.interpretation(rid),
                "previous": {k: f.get(k) for k in ("status", "note", "evidence_refs", "suggested_fix")},
            })
    return {
        "previous_report_id": rep.get("report_id"), "previous_created_at": rep.get("created_at"),
        "signature_verified": verified, "signature_message": why,
        "warning": None if verified else "The earlier report could not be verified. The new report will say so.",
        "mode": mode, "total_items": len(items), "offset": offset,
        "next_offset": offset + limit if offset + limit < len(items) else None,
        "items_to_recheck": items[offset:offset + limit], "clauses_changed": changed, "requirements_removed": removed,
        "scope": rep.get("scope"),
        "instructions": (
            "Page through with offset until next_offset is null. Look at each item again in the current code or documents and record a NEW finding for it (same format as "
            "build_checklist). Only mark it appears_addressed if you re-examined it and can cite evidence now. "
            "Then call build_gap_report or build_submission_package with the new findings and previous_report."),
    }


def compute_changes(cat: Catalogue, signer: Signer, findings: list[dict], previous_report) -> dict:
    rep = parse_report(previous_report)
    verified, why = signer.verify(rep)
    prev = {f["requirement_id"]: f for f in rep.get("findings", [])}
    new = {f["requirement_id"]: f for f in findings}
    changes, carried = {}, []
    for rid, f in new.items():
        p = prev.get(rid)
        if not p:
            changes[rid] = "new_in_scope"
            continue
        a, b = p["status"], f["status"]
        if a in OPEN_STATUSES and b == "appears_addressed":
            changes[rid] = "resolved"
        elif a == "gap" and b == "partial":
            changes[rid] = "improved"
        elif a == "appears_addressed" and b in ("gap", "partial"):
            changes[rid] = "regressed"
        elif a == "partial" and b == "gap":
            changes[rid] = "regressed"
        elif a == b:
            changes[rid] = "still_open" if b in OPEN_STATUSES else "unchanged"
        else:
            changes[rid] = "changed"
    for rid, p in prev.items():
        if rid not in new and rid in cat.records:
            carried.append({**p, "carried_over": True, "carried_from": rep.get("created_at")})
            changes[rid] = "not_rechecked"
    clause_changed = [rid for rid, p in prev.items() if rid in cat.records and p.get("gli_text_sha256")
                      and p["gli_text_sha256"] != sha256_text(cat.records[rid]["text"])]
    history = list(rep.get("history") or []) + [{
        "report_id": rep.get("report_id"), "created_at": rep.get("created_at"),
        "counts": rep.get("counts"), "signature_verified": verified,
    }]
    return {"changes": changes, "carried": carried, "clause_changed": clause_changed,
            "previous_report_id": rep.get("report_id"), "previous_created_at": rep.get("created_at"),
            "previous_verified": verified, "previous_verify_message": why, "history": history,
            "previous_scope": rep.get("scope")}


def counts(findings: list[dict]) -> dict:
    c = {s: 0 for s in STATUSES}
    for f in findings:
        c[f["status"]] += 1
    return c


def build_report_json(cat: Catalogue, signer: Signer, findings: list[dict], scope: dict, product: dict,
                      change_info: dict | None) -> dict:
    stds = sorted({cat.records[f["requirement_id"]]["standard"] for f in findings} | set(scope.get("standards") or []))
    payload = {
        "format": REPORT_FORMAT, "format_version": REPORT_FORMAT_VERSION,
        "report_id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "previous_report_id": change_info["previous_report_id"] if change_info else None,
        "history": change_info["history"] if change_info else [],
        "product": product, "scope": scope,
        "catalogue": {s: cat.standards[s].version for s in stds if s in cat.standards},
        "counts": counts(findings),
        "findings": [{
            **f, "version": f.get("version") if f.get("carried_over") else cat.records[f["requirement_id"]]["version"],
            "gli_text_sha256": f.get("gli_text_sha256") if f.get("carried_over")
            else sha256_text(cat.records[f["requirement_id"]]["text"]),
            "change": (change_info or {}).get("changes", {}).get(f["requirement_id"]),
        } for f in findings],
        "disclaimer": DISCLAIMER,
    }
    if change_info:
        payload["previous_report_verified"] = change_info["previous_verified"]
    return signer.sign(payload)
