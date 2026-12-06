"""Versioned family partitions for the WP00 evaluation dataset."""
import hashlib
import json
import sqlite3


PARTITIONS = ("development", "benchmark", "holdout")
INDEPENDENT = ("benchmark", "holdout")


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def identifier(value):
    return isinstance(value, str) and bool(value.strip())


def load_catalog(directory):
    catalog = json.loads((directory / "families.json").read_text(encoding="utf-8"))
    index = json.loads((directory / "samples.json").read_text(encoding="utf-8"))
    version = catalog["version"]
    require(identifier(version) and index["version"] == version)
    partitions = {}
    members = {}
    for row in catalog["families"]:
        fid = row["familyId"]
        partition = row["partition"]
        require(identifier(fid) and fid not in partitions and partition in (*PARTITIONS, "reserve"))
        partitions[fid] = partition
    for row in index["samples"]:
        sid, fid = row["sampleId"], row["familyId"]
        require(identifier(sid) and sid not in members and fid in partitions)
        members[sid] = fid
    require(partitions and set(partitions) == set(members.values()))
    digest = hashlib.sha256(json.dumps([catalog, index], sort_keys=True).encode()).hexdigest()
    return version, partitions, members, digest


def report(version, revision, partitions, members, pending, event):
    stats = {}
    for group in INDEPENDENT:
        stats[group] = {"families": sum(p == group for p in partitions.values()),
                        "samples": sum(partitions[f] == group for f in members.values())}
    stats["total"] = {key: sum(stats[p][key] for p in INDEPENDENT) for key in ("families", "samples")}
    return {"status": "OK", "caseId": "TC-002", "version": version, "revision": revision,
            "families": partitions, "members": members, "independent": stats,
            "pendingReplacements": pending, "event": event}


def rejected(version, revision, issue):
    return {"status": "REJECTED", "caseId": "TC-002", "version": version,
            "revision": revision, "mismatches": [issue]}


def partition_change(request, partitions, members):
    assignments = request["assignments"]
    require(isinstance(assignments, dict) and assignments)
    require(all(s in members and group in PARTITIONS for s, group in assignments.items()))
    proposals = {}
    for sid, fid in members.items():
        proposals.setdefault(fid, set()).add(assignments.get(sid, partitions[fid]))
    if any(len(groups) != 1 for groups in proposals.values()):
        return "family_split"
    for fid, (group,) in proposals.items():
        old = partitions[fid]
        if old == group:
            continue
        if old == "retired" or (old == "development" and group in INDEPENDENT):
            return "prior_exposure"
        if old in INDEPENDENT and group == "development":
            return "use_expose"
        if old == "benchmark" and group == "holdout":
            return "benchmark_reuse"
        partitions[fid] = group
    return None


def dataset(request, database, catalog_dir):
    version, seed, members, digest = load_catalog(catalog_dir)
    conn = sqlite3.connect(database, timeout=10)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE TABLE IF NOT EXISTS snapshots "
                         "(revision INTEGER PRIMARY KEY, catalog TEXT, families TEXT, members TEXT, pending TEXT, event TEXT)")
            if not conn.execute("SELECT 1 FROM snapshots LIMIT 1").fetchone():
                conn.execute("INSERT INTO snapshots VALUES (1, ?, ?, ?, '{}', 'null')",
                             (digest, json.dumps(seed), json.dumps(members)))
            current = conn.execute("SELECT MAX(revision) FROM snapshots").fetchone()[0]
            revision = request.get("revision", current) if request["op"] == "stats" else current
            require(type(revision) is int and revision > 0)
            row = conn.execute("SELECT catalog, families, members, pending, event FROM snapshots WHERE revision=?",
                               (revision,)).fetchone()
            if not row:
                return rejected(version, current, "unknown_revision")
            if row[0] != digest:
                return rejected(version, current, "catalog_changed")
            partitions, members, pending, event = map(json.loads, row[1:])
            if request["op"] == "stats":
                return report(version, revision, partitions, members, pending, event)
            require(type(request["baseRevision"]) is int and identifier(request["version"]))
            if request["version"] != version or request["baseRevision"] != revision:
                return rejected(version, revision, "stale_version")
            if request["op"] == "partition":
                issue = partition_change(request, partitions, members)
                if issue:
                    return rejected(version, revision, issue)
                event = {"op": "partition"}
            elif request["op"] == "supplement":
                retired = request["retiredFamilyId"]
                fid, samples = request["familyId"], request["sampleIds"]
                require(identifier(retired) and identifier(fid) and isinstance(samples, list)
                        and samples and all(identifier(s) for s in samples))
                if retired not in pending:
                    return rejected(version, revision, "no_pending_replacement")
                if fid in partitions or len(samples) != len(set(samples)) or any(s in members for s in samples):
                    return rejected(version, revision, "reused_identity")
                partitions[fid] = pending.pop(retired)
                members.update((s, fid) for s in samples)
                event = {"op": "supplement", "retired": retired, "replacement": fid,
                         "replacementFrom": "new_family"}
            else:
                fid = members[request["sampleId"]]
                group = partitions[fid]
                if group == "retired":
                    return rejected(version, revision, "already_retired")
                partitions[fid] = "retired"
                spare = next((f for f in sorted(partitions) if partitions[f] == "reserve"), None)
                if group == "reserve":
                    spare = None
                elif spare is not None:
                    partitions[spare] = group
                else:
                    pending[fid] = group
                event = {"op": "expose", "retired": fid, "from": group, "replacement": spare,
                         "replacementFrom": "reserve" if spare else None,
                         "needsReplacement": group != "reserve" and spare is None}
            revision += 1
            conn.execute("INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?)",
                         (revision, digest, json.dumps(partitions), json.dumps(members),
                          json.dumps(pending), json.dumps(event)))
            return report(version, revision, partitions, members, pending, event)
    finally:
        conn.close()
