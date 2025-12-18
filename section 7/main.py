import hashlib
from pathlib import Path
from unicodedata import digit
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Duplicate Detector API")


class FileItem(BaseModel):
    path: str  # path: /users/ricardo/....


class HashRequest(BaseModel):
    files: list[FileItem]  # files: [{path: /users/ricardo/....}]


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as file:
        while True:
            chunk = file.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()  # e3b0c12da2d2


@app.post("/duplicates")
def duplicates(payload: HashRequest):
    results = []

    for item in payload.files:
        # ~/x -> /Users/ricardo/x
        path = Path(item.path).expanduser().resolve()

        if not path.exists():
            results.append(
                {"path": item.path, "ok": False, "error": "not_found"})
            continue

        if not path.is_file():
            results.append(
                {"path": item.path, "ok": False, "error": "not_a_file"})
            continue

        try:
            digest = sha256_file(path)
            results.append({
                "path": str(path),
                "ok": True,
                "sha256": digest,
                "size": path.stat().st_size,
                "name": path.name
            })
        except PermissionError:
            results.append({"path": str(path), "ok": False,
                           "error": "permission_denied"})

        except Exception as e:
            results.append({"path": str(path), "ok": False, "error": str(e)})

    ok = [result for result in results if result.get("ok")]
    by_hash = {}

    for result in ok:
        by_hash.setdefault(result["sha256"], []).append(
            result)  # . = [archivo1, archivo2,...]

    dups = []

    for hash_key, group in by_hash.items():
        if len(group) > 1:
            dups.append({
                "hash": hash_key,
                "count": len(group),
                "keep": group[0]["path"],
                "duplicates": [group_item["path"] for group_item in group[1:]],
            })

    return {
        "scanned": len(results),
        "ok": len(ok),
        "duplicates_count": len(dups),
        "duplicates": dups,
        "results": results
    }
