"""Storage: check free space and move finished streams to an archive disk, month by month.

A stream takes tens of GB (the VOD, clips, the summary, editable projects). `status()` reports the free space of
the disk that holds the creator's `clips_root`, what each stream takes, grouped by month, and whether the archive
disk (`archive_root` in the creator profile) is connected. `archive()` copies stream folders and their VODs to
<archive_root>/<month>/..., checks every file (size and count), keeps an index in the archive's LEEME/README, and
only then — and only when asked — deletes the local copies. `restore()` brings a stream back to edit it again.

Layout in the archive (it keeps each project's relative path to its VOD, so it opens from the archive too):
  <archive_root>/<month>/<clips folder>/<stream>/     the clips_root folder's name, e.g. "Clips"
  <archive_root>/<month>/<VOD folder>/<vod>           where "../../../VODs/x.mp4" lands from <stream>/_trabajo
<month> follows `archive_month_pattern` ("{yyyy}-{mm}", "{yyyy}-{mm} {month_name}", ...). Copies are resumable:
files are written as .part and renamed, and files already there (same size and date) are skipped. macOS
leftovers (.DS_Store, AppleDouble "._*" files on exFAT disks) are ignored.
"""
from __future__ import annotations

import collections
import filecmp
import os
import re
import shutil
import time
import unicodedata

from .config import HOME
from .files import read_json, write_json, write_text

VIDEO_EXT = (".mp4", ".mkv", ".mov", ".flv", ".ts")
EXPORT_EXT = (".fcpxml", ".xml")          # editable projects: their absolute paths are rewritten in the archive
MTIME_TOL = 2.0                           # exFAT keeps times to 10 ms, FAT to 2 s
INDEX_START, INDEX_END = "=== streamcut ===", "=== /streamcut ==="
DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


# ------------------------------------------------------------------------------- small helpers

def ignored(name: str) -> bool:
    return name == ".DS_Store" or name.startswith("._") or name.endswith(".part")


def files_of(path: str) -> dict:
    """{relative path: (size, mtime)} of every file under `path` (or of the file `path` itself, keyed by its
    name), without macOS leftovers. Paths are NFC: macOS gives accented names decomposed (NFD) and exFAT/NTFS
    disks keep them composed, so "Qué" on the Mac and on the archive disk would not match otherwise."""
    if os.path.isfile(path):
        st = os.stat(path)
        return {nfc(os.path.basename(path)): (st.st_size, st.st_mtime)}
    out = {}
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not ignored(d)]
        for f in files:
            if not ignored(f):
                p = os.path.join(root, f)
                st = os.stat(p)
                out[nfc(os.path.relpath(p, path))] = (st.st_size, st.st_mtime)
    return out


def nfc(name: str) -> str:
    return unicodedata.normalize("NFC", name)


def on_disk(folder: str, rel: str) -> str:
    """Path of `rel` (a key of files_of) in `folder`. macOS opens a file by either spelling of its accents; other
    systems only by the one it was saved with."""
    path = os.path.join(folder, rel)
    if not os.path.exists(path):
        other = os.path.join(folder, unicodedata.normalize("NFD", rel))
        if os.path.exists(other):
            return other
    return path


def is_export(rel: str) -> bool:
    return rel.endswith(EXPORT_EXT) and "_trabajo" not in rel.split(os.sep)


def same(src: tuple, dst: tuple | None, export: bool = False) -> bool:
    """Is the copy `dst` (size, mtime) up to date with `src`? Editable projects are rewritten after copying
    (their size changes), so for them a copy at least as new counts."""
    if dst is None:
        return False
    if export:
        return dst[1] >= src[1] - MTIME_TOL
    return dst[0] == src[0] and abs(dst[1] - src[1]) <= MTIME_TOL


def gb(n: float) -> float:
    return round(n / 1e9, 1)


def month_of(name: str, path: str | None = None) -> str:
    """"YYYY-MM" of a stream folder or a VOD: the date in its name, else the most common date in the names of
    the files inside, else the last modification."""
    m = DATE.search(name)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    if path and os.path.isdir(path):
        dates = collections.Counter(f"{m.group(1)}-{m.group(2)}" for f in os.listdir(path)
                                    for m in [DATE.search(f)] if m)
        if dates:
            return dates.most_common(1)[0][0]
    t = os.path.getmtime(path) if path and os.path.exists(path) else time.time()
    return time.strftime("%Y-%m", time.localtime(t))


def month_folder(month: str, prof: dict) -> str:
    """Folder name of a month in the archive, from the creator's `archive_month_pattern`."""
    from .creator import labels
    yyyy, mm = month.split("-")
    names = prof.get("month_names") or labels(prof.get("ui_language") or "en")["months"]
    pattern = prof.get("archive_month_pattern") or "{yyyy}-{mm}"
    return pattern.format(yyyy=yyyy, mm=mm, month_name=names[int(mm) - 1]).strip()


def _root(prof: dict) -> str:
    from .creator import clips_root
    return os.path.abspath(clips_root(prof))


def archive_root(prof: dict) -> str | None:
    r = prof.get("archive_root")
    return os.path.abspath(os.path.expanduser(r)) if r else None


def protected(prof: dict) -> list:
    """Paths never deleted: the creator's sound effects, streamcut's own folder (models, profiles)."""
    out = [HOME]
    if prof.get("sfx_dir"):
        out.append(os.path.expanduser(prof["sfx_dir"]))
    return [os.path.abspath(p) for p in out]


def _archived(path: str, prof: dict) -> bool:
    """Is `path` on the archive already (the original, not a local copy)?"""
    root = archive_root(prof)
    return bool(root) and _inside(path, root)


def _inside(path: str, folder: str) -> bool:
    path, folder = nfc(os.path.abspath(path)), nfc(os.path.abspath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


# ------------------------------------------------------------------------------- what is on the disk

def _project(path: str) -> dict | None:
    """project.json of a stream folder (None if it is not a streamcut project)."""
    try:
        return read_json(os.path.join(path, "_trabajo", "project.json"))
    except (OSError, ValueError):
        return None


def _vod_of(path: str, meta: dict) -> str | None:
    from .project import absolute
    src = meta.get("src")
    return absolute(src, os.path.join(path, "_trabajo")) if src else None


def _running(path: str) -> bool:
    from .project import read_jobs
    return any(j.get("state") == "running" for j in read_jobs(os.path.join(path, "_trabajo")))


def vods_root(prof: dict, projects: list | None = None) -> str | None:
    """Where the VODs are: the creator's `vods_root`, else the folder holding the local projects' VODs."""
    if prof.get("vods_root"):
        return os.path.abspath(os.path.expanduser(prof["vods_root"]))
    dirs = collections.Counter(os.path.dirname(p["vod"]) for p in projects or [] if p.get("vod"))
    return dirs.most_common(1)[0][0] if dirs else None


def local_items(prof: dict) -> list:
    """Every stream folder in clips_root (projects and plain folders) and every VOD in the VOD folder no
    local project uses: [{"kind", "name", "path", "month", "size", "files", "vod", "vod_size", "newest"}]."""
    root = _root(prof)
    items = []
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            path = os.path.join(root, name)
            if ignored(name) or not os.path.isdir(path):
                continue
            fs = files_of(path)
            meta = _project(path)
            vod = _vod_of(path, meta) if meta else None
            it = {"kind": "project" if meta else "folder", "name": name, "path": path, "month": month_of(name, path),
                  "size": sum(s for s, _t in fs.values()), "files": len(fs),
                  "newest": max((t for _s, t in fs.values()), default=os.path.getmtime(path)),
                  "vod": vod if vod and os.path.exists(vod) else None}
            # a VOD edited straight from the archive disk takes no space here
            it["vod_size"] = os.path.getsize(it["vod"]) if it["vod"] and not _archived(it["vod"], prof) else 0
            if meta and not it["vod"] and vod:
                it["vod_missing"] = vod
            items.append(it)
    used = {os.path.abspath(i["vod"]) for i in items if i.get("vod")}
    vr = vods_root(prof, items)
    if vr and os.path.isdir(vr):
        for name in sorted(os.listdir(vr)):
            path = os.path.join(vr, name)
            if ignored(name) or not os.path.isfile(path) or not name.lower().endswith(VIDEO_EXT):
                continue
            if os.path.abspath(path) in used:
                continue
            st = os.stat(path)
            items.append({"kind": "vod", "name": name, "path": path, "month": month_of(name, path),
                          "size": st.st_size, "files": 1, "newest": st.st_mtime, "vod": None, "vod_size": 0})
    return items


def destinations(item: dict, prof: dict, root: str) -> dict:
    """Where an item goes in the archive: {"dest", "vod_dest", "relink"}. A project's VOD goes where its
    relative path points from the archived project, if that stays inside the month folder; otherwise to the
    month's VOD folder (and the archived project is re-linked)."""
    month_dir = os.path.join(root, month_folder(item["month"], prof))
    clips_dir = os.path.basename(_root(prof).rstrip(os.sep))
    if item["kind"] == "vod":
        vod_dir = os.path.basename(os.path.dirname(item["path"]))
        return {"dest": os.path.join(month_dir, vod_dir, item["name"]), "vod_dest": None, "relink": False}
    dest = os.path.join(month_dir, clips_dir, item["name"])
    out = {"dest": dest, "vod_dest": None, "relink": False}
    if item.get("vod") and _archived(item["vod"], prof):
        out.update({"vod_dest": item["vod"], "relink": True})     # stays where it is
    elif item.get("vod"):
        rel = os.path.relpath(item["vod"], os.path.join(item["path"], "_trabajo"))
        vd = os.path.normpath(os.path.join(dest, "_trabajo", rel))
        if not _inside(vd, month_dir) or _inside(vd, dest):
            vd = os.path.join(month_dir, os.path.basename(os.path.dirname(item["vod"])), os.path.basename(item["vod"]))
            out["relink"] = not _inside(item["vod"], item["path"])
        if _inside(item["vod"], item["path"]):
            vd = None                                    # the VOD lives inside the project: copied with it
        out["vod_dest"] = vd
    return out


def pending(src: str, dest: str) -> int:
    """Bytes of `src` (file or folder) missing or out of date in its copy `dest`."""
    a = files_of(src)
    if os.path.isfile(src):
        d = (os.path.getsize(dest), os.path.getmtime(dest)) if os.path.isfile(dest) else None
        return 0 if same(next(iter(a.values())), d) else a[os.path.basename(src)][0]
    b = files_of(dest) if os.path.isdir(dest) else {}
    return sum(v[0] for k, v in a.items() if not same(v, b.get(k), is_export(k)))


def sync_state(src: str, dest: str) -> str:
    """"no" (not in the archive), "yes" (same files) or "outdated" (the local copy changed since)."""
    if not os.path.exists(dest):
        return "no"
    a, b = files_of(src), files_of(dest)
    if os.path.isfile(src):
        b = {os.path.basename(src): b.get(os.path.basename(dest))} if b else {}
    return "yes" if all(same(v, b.get(k), is_export(k)) for k, v in a.items()) else "outdated"


# ------------------------------------------------------------------------------- status

def status(prof: dict | None = None) -> dict:
    """Free space where the streams are, what each stream takes (by month), the archive disk, and a warning
    when free space is under the creator's `storage_warn_gb`."""
    from . import creator
    prof = prof or creator.load()
    root = _root(prof)
    du = shutil.disk_usage(root if os.path.exists(root) else os.path.expanduser("~"))
    items = local_items(prof)
    aroot = archive_root(prof)
    connected = bool(aroot and os.path.isdir(aroot))
    streams, months = [], collections.OrderedDict()
    for it in items:
        size = it["size"] + it.get("vod_size", 0)
        row = {"name": it["name"], "kind": it["kind"], "month": it["month"], "gb": gb(size),
               "idle_hours": round((time.time() - it["newest"]) / 3600, 1)}
        if it.get("vod"):
            row["vod"] = it["vod"]
        if connected:
            d = destinations(it, prof, aroot)
            st = sync_state(it["path"], d["dest"])
            if st == "yes" and d["vod_dest"]:
                st = sync_state(it["vod"], d["vod_dest"])
            row["archived"] = st
        streams.append(row)
        m = months.setdefault(it["month"], {"month": it["month"], "gb": 0.0, "streams": 0})
        m["gb"] = round(m["gb"] + size / 1e9, 1)
        m["streams"] += it["kind"] != "vod"
    out = {"clips_root": root, "free_gb": gb(du.free), "total_gb": gb(du.total),
           "used_pct": round(100 * (du.total - du.free) / du.total), "streams_gb": gb(sum(
               i["size"] + i.get("vod_size", 0) for i in items)),
           "by_month": list(months.values()), "streams": streams,
           "archive": {"root": aroot, "connected": connected}}
    if connected:
        adu = shutil.disk_usage(aroot)
        out["archive"].update({"free_gb": gb(adu.free), "total_gb": gb(adu.total)})
    warn = float(prof.get("storage_warn_gb") or 0)
    if warn and du.free / 1e9 < warn:
        out["warning"] = (f"only {gb(du.free)} GB free (less than {warn:g} GB): archive finished streams"
                          + ("" if connected else " (connect the archive disk first)" if aroot else
                             " (set archive_root in the creator profile)"))
    return out


# ------------------------------------------------------------------------------- archive

def select(items: list, month: str | None = None, names: list | None = None, idle_hours: float = 48) -> list:
    """The items to archive: the ones named, or those of `month` ("YYYY-MM"), or else every one untouched for
    `idle_hours`. Projects with a job running are never taken."""
    now = time.time()
    out = []
    for it in items:
        if names:
            ok = it["name"] in names
        elif month:
            ok = it["month"] == month
        else:
            ok = now - it["newest"] >= idle_hours * 3600
        if ok and not (it["kind"] == "project" and _running(it["path"])):
            out.append(it)
    if names:
        missing = set(names) - {i["name"] for i in out}
        if missing:
            raise ValueError(f"not found (or busy): {sorted(missing)}")
    return out


def _copy_file(src: str, dst: str) -> None:
    """Copy without macOS extended attributes (they become ._ files on exFAT), keep the date, write as .part."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part"
    shutil.copyfile(src, tmp)
    st = os.stat(src)
    os.utime(tmp, (st.st_atime, st.st_mtime))
    os.replace(tmp, dst)


def copy(src: str, dest: str, progress=None, done: list | None = None) -> int:
    """Copy file or folder `src` to `dest`, skipping files already there and up to date. Returns bytes copied.
    `progress(bytes_done)` after each file; `done` = [bytes so far] shared across calls."""
    done = done if done is not None else [0]
    copied = 0
    have = files_of(dest) if os.path.exists(dest) else {}
    for rel, st in files_of(src).items():
        s = src if os.path.isfile(src) else on_disk(src, rel)
        d = dest if os.path.isfile(src) else os.path.join(dest, rel)
        if os.path.isfile(src):
            dst_st = (os.path.getsize(dest), os.path.getmtime(dest)) if os.path.exists(dest) else None
        else:
            dst_st = have.get(rel)
        if not same(st, dst_st, is_export(rel)):
            _copy_file(s, d)
            copied += st[0]
        done[0] += st[0]
        if progress:
            progress(done[0])
    return copied


def check(src: str, dest: str) -> list:
    """Problems of the copy `dest` of `src`: a missing or truncated file, a different number of files."""
    a = files_of(src)
    if os.path.isfile(src):
        if not os.path.exists(dest):
            return [f"missing: {dest}"]
        b = {nfc(os.path.basename(src)): (os.path.getsize(dest), os.path.getmtime(dest))}
    else:
        b = files_of(dest) if os.path.exists(dest) else {}
    out = []
    for rel, (size, _t) in a.items():
        if rel not in b:
            out.append(f"missing: {os.path.join(dest, rel) if os.path.isdir(dest) else dest}")
        elif b[rel][0] != size and not is_export(rel):
            out.append(f"size differs ({b[rel][0]} != {size} bytes): {os.path.join(dest, rel)}")
    if len(b) < len(a):
        out.append(f"{len(b)} files in the archive, {len(a)} here: {dest}")
    return out


def _rewrite_paths(project_dir: str, pairs: list) -> None:
    """Point absolute paths in the editable projects of `project_dir` from old to new places."""
    from .project import Project
    p = Project(project_dir)
    for old, new in pairs:
        if old and new:
            p._rewrite_exports(old, new)


def _relink(project_dir: str, vod: str) -> None:
    """Point project.json / clips.json of a project (moved as files, not through Project) at `vod`."""
    from .project import relative
    work = os.path.join(project_dir, "_trabajo")
    for name in ("project.json", "clips.json"):
        p = os.path.join(work, name)
        if os.path.exists(p):
            d = read_json(p)
            if "src" in d:
                d["src"] = relative(vod, work)
                write_json(p, d)


def plan(prof: dict | None = None, month: str | None = None, names: list | None = None,
         idle_hours: float = 48) -> dict:
    """What archive() would do, without touching anything."""
    from . import creator
    prof = prof or creator.load()
    aroot = archive_root(prof)
    if not aroot:
        raise ValueError("no archive_root in the creator profile (the folder on the archive disk)")
    items = select(local_items(prof), month, names, idle_hours)
    rows, to_copy = [], 0
    for it in items:
        d = destinations(it, prof, aroot)
        row = {"name": it["name"], "kind": it["kind"], "month": it["month"], "path": it["path"], "dest": d["dest"],
               "gb": gb(it["size"] + it.get("vod_size", 0)), "files": it["files"]}
        state = sync_state(it["path"], d["dest"]) if os.path.isdir(aroot) else "no"
        if it.get("vod"):
            row.update({"vod": it["vod"], "vod_dest": d["vod_dest"], "relink": d["relink"]})
            if d["vod_dest"] and state == "yes" and os.path.isdir(aroot):
                state = sync_state(it["vod"], d["vod_dest"])
        if it.get("vod_missing"):
            row["warning"] = f"its VOD is not where the project says ({it['vod_missing']}): only the folder is archived"
        row["archived"] = {"no": "new", "yes": "already archived", "outdated": "update (the local copy is newer)"}[state]
        if state != "yes":
            to_copy += pending(it["path"], d["dest"]) if os.path.isdir(aroot) else it["size"]
            if d["vod_dest"]:
                to_copy += pending(it["vod"], d["vod_dest"]) if os.path.isdir(aroot) else it.get("vod_size", 0)
        rows.append(row)
    out = {"archive_root": aroot, "connected": os.path.isdir(aroot), "items": rows, "copy_gb": gb(to_copy)}
    if out["connected"]:
        out["archive_free_gb"] = gb(shutil.disk_usage(aroot).free)
    return out


def archive(prof: dict | None = None, month: str | None = None, names: list | None = None, dry_run: bool = True,
            delete_source: bool = False, idle_hours: float = 48, progress=None) -> dict:
    """Copy streams (projects with their VOD, plain folders, loose VODs) to the archive and check every file.
    `dry_run` (default): only say what would happen. `delete_source`: after every copy checks out, delete the
    local copies (never the creator's tools). Resumable: run it again after an interruption."""
    from . import creator
    prof = prof or creator.load()
    p = plan(prof, month, names, idle_hours)
    if dry_run:
        return {**p, "dry_run": True}
    if not p["connected"]:
        raise ValueError(f"the archive disk is not connected ({p['archive_root']} not found)")
    if p["copy_gb"] * 1e9 > shutil.disk_usage(p["archive_root"]).free - 1e9:
        raise ValueError(f"not enough space in the archive: {p['copy_gb']} GB to copy, "
                         f"{p['archive_free_gb']} GB free")
    total = sum(r["gb"] for r in p["items"]) * 1e9
    done, problems, copied = [0], [], 0

    def prog(n):
        if progress:
            progress({"done_gb": gb(n), "total_gb": gb(total), "pct": round(100 * n / total) if total else 100})

    before = {}                                         # what each source was when it was copied
    for r in p["items"]:
        before[r["path"]] = (files_of(r["path"]), files_of(r["vod"]) if r.get("vod") else None)
        copied += copy(r["path"], r["dest"], prog, done)
        bad = check(r["path"], r["dest"])
        if r.get("vod") and r.get("vod_dest"):
            copied += copy(r["vod"], r["vod_dest"], prog, done)
            bad += check(r["vod"], r["vod_dest"])
        if r["kind"] == "project" and not bad:        # the archived project opens from the archive
            _rewrite_paths(r["dest"], [(r["path"], r["dest"]), (r.get("vod"), r.get("vod_dest"))])
            if r.get("relink") and r.get("vod_dest"):
                _relink(r["dest"], r["vod_dest"])
        r["ok"] = not bad
        problems += bad
    write_index(prof)
    out = {**p, "dry_run": False, "copied_gb": gb(copied), "problems": problems, "ok": not problems}
    if delete_source:
        # copying takes hours: a stream edited or rendered meanwhile is not (all) in the archive
        changed = [r["name"] for r in p["items"] if before[r["path"]] !=
                   (files_of(r["path"]), files_of(r["vod"]) if r.get("vod") else None)]
        out["deleted"] = ([] if problems else
                          delete_local(prof, [r for r in p["items"] if r["name"] not in changed]))
        if problems:
            out["not_deleted"] = "some files did not check out: nothing was deleted"
        elif changed:
            out["not_deleted"] = f"changed while copying, not deleted (archive again): {', '.join(changed)}"
    return out


def delete_local(prof: dict, rows: list) -> list:
    """Delete archived local copies (after archive() checked them). Refuses anything in the archive itself or
    outside clips_root and the VOD folder, the folders themselves, and anything holding the creator's tools."""
    root = _root(prof)
    vr = vods_root(prof, [{"vod": r.get("vod")} for r in rows])
    allowed = [x for x in (root, vr) if x]
    keep = protected(prof)
    # VODs still used by a local project that is not being archived stay
    staying = {os.path.abspath(i["vod"]) for i in local_items(prof)
               if i.get("vod") and i["name"] not in {r["name"] for r in rows}}
    deleted = []
    for r in rows:
        targets = [r["path"]] + ([r["vod"]] if r.get("vod") and r.get("vod_dest") else [])
        for t in targets:
            t = os.path.abspath(t)
            if (not any(_inside(t, a) and t != a for a in allowed) or any(_inside(k, t) or _inside(t, k) for k in keep)
                    or t in staying or _archived(t, prof) or not os.path.exists(t)):
                continue
            if os.path.isdir(t):
                shutil.rmtree(t)
            else:
                os.remove(t)
            deleted.append(t)
    return deleted


# ------------------------------------------------------------------------------- index (LEEME / README)

def index_path(prof: dict) -> str:
    from .creator import labels
    root = archive_root(prof)
    readme = labels(prof.get("ui_language") or "en")["readme"]
    return os.path.join(root, f"{readme} - {os.path.basename(root)}.txt")


def index_text(prof: dict) -> str:
    """The archive's contents, month by month (what streamcut keeps up to date in the LEEME/README)."""
    from .creator import labels
    lab = labels(prof.get("ui_language") or "en")
    root = archive_root(prof)
    lines = [INDEX_START, lab["index_title"].format(date=time.strftime("%Y-%m-%d")), ""]
    for month in sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and not ignored(d)):
        lines.append(month + "/")
        mdir = os.path.join(root, month)
        for sub in sorted(d for d in os.listdir(mdir) if os.path.isdir(os.path.join(mdir, d)) and not ignored(d)):
            entries = sorted(e for e in os.listdir(os.path.join(mdir, sub)) if not ignored(e))
            lines.append(f"  {sub}/ ({len(entries)})")
            lines += [f"    {e}" for e in entries]
        lines.append("")
    lines.append(INDEX_END)
    return "\n".join(lines) + "\n"


def write_index(prof: dict) -> str:
    """Add or refresh streamcut's index at the end of the archive's LEEME/README; the rest of the file (what
    the creator wrote) is kept."""
    path = index_path(prof)
    text = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    if INDEX_START in text and INDEX_END in text:
        a, b = text.index(INDEX_START), text.index(INDEX_END) + len(INDEX_END)
        text = text[:a] + index_text(prof).rstrip("\n") + text[b:]
    else:
        text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + index_text(prof)
    write_text(path, text)
    return path


# ------------------------------------------------------------------------------- restore

def find_archived(prof: dict, name: str) -> str:
    """Path of stream folder `name` in the archive (any month)."""
    if not name or os.path.basename(name) != name or name in (".", ".."):
        raise ValueError(f"give a stream folder name, not a path: {name!r}")
    root = archive_root(prof)
    if not root or not os.path.isdir(root):
        raise ValueError(f"the archive disk is not connected ({root} not found)")
    clips_dir = os.path.basename(_root(prof).rstrip(os.sep))
    hits = [os.path.join(root, m, clips_dir, name) for m in os.listdir(root)
            if os.path.isdir(os.path.join(root, m, clips_dir, name))]
    if not hits:
        raise ValueError(f"no stream {name!r} in the archive ({root})")
    return sorted(hits)[-1]


def restore(name: str, prof: dict | None = None, with_vod: bool = True, progress=None) -> dict:
    """Bring stream `name` (and its VOD) back from the archive to clips_root, to edit or re-render it. Files
    already here and up to date are skipped. The archive copy is kept. ValueError if something here is newer than
    in the archive: it would be lost."""
    from . import creator
    from .project import absolute
    prof = prof or creator.load()
    src = find_archived(prof, name)
    dest = os.path.join(_root(prof), name)
    meta = _project(src)
    vod_src = vod_dest = None
    if meta and with_vod and meta.get("src"):
        vod_src = absolute(meta["src"], os.path.join(src, "_trabajo"))
        rel = os.path.relpath(vod_src, os.path.join(src, "_trabajo"))
        vod_dest = os.path.normpath(os.path.join(dest, "_trabajo", rel))
        vr = vods_root(prof)
        if vr and not _inside(vod_dest, os.path.dirname(_root(prof))):
            vod_dest = os.path.join(vr, os.path.basename(vod_src))
        if not os.path.exists(vod_src):
            raise ValueError(f"the VOD of {name!r} is not in the archive ({vod_src})")
    total = files_of(src)
    here = files_of(dest) if os.path.isdir(dest) else {}
    newer = [f for f, st in total.items() if f in here and not is_export(f) and here[f][1] > st[1] + MTIME_TOL
             and not filecmp.cmp(on_disk(src, f), on_disk(dest, f), shallow=False)]
    if newer:
        raise ValueError(f"{dest} has newer files than the archive ({', '.join(sorted(newer)[:3])}"
                         f"{', ...' if len(newer) > 3 else ''}): archive it first, or move that folder away")
    size = sum(s for s, _t in total.values()) + (os.path.getsize(vod_src) if vod_src else 0)
    done = [0]

    def prog(n):
        if progress:
            progress({"done_gb": gb(n), "total_gb": gb(size), "pct": round(100 * n / size) if size else 100})

    copy(src, dest, prog, done)
    problems = check(src, dest)
    if vod_src:
        copy(vod_src, vod_dest, prog, done)
        problems += check(vod_src, vod_dest)
    if meta and not problems:
        _rewrite_paths(dest, [(src, dest), (vod_src, vod_dest)])
        if vod_dest and os.path.normpath(absolute(meta["src"], os.path.join(dest, "_trabajo"))) != vod_dest:
            _relink(dest, vod_dest)
    return {"name": name, "from": src, "to": dest, "vod": vod_dest, "ok": not problems, "problems": problems}
