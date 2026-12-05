"""SLS catalogue agent — manual pilot. Generate six reviewable previews, then stage approved catalogue changes."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import google.auth
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from PIL import Image, ImageOps
import requests

SLOTS = [(m, v) for m in ("M01", "M02", "M03") for v in ("front", "back")]
CATEGORIES = {"EL": "elegance", "PE": "premium", "RB": "bridal", "RW": "ready"}
MAX_BYTES = 25 * 1024 * 1024
PROMPT = """Reference-based garment edit for a real Aari blouse material product catalogue.
Image 1 is the LOCKED model and pose. Image 2 is the sleeve/shoulder embroidery.
Image 3 is the back neckline. Image 4 is the front neckline.
Edit only the blouse material and the minimum surrounding pixels needed to fit it.
Preserve the reference model's facial features, skin tone and texture, body proportions,
hairstyle, ornaments, camera angle, pose, lighting and background. Never invent a new model.
Accurately reproduce the photographed material's colour, silk sheen, weave, zari and Aari
embroidery placement, pattern, and neckline. Make fabric look lightly steam-ironed and
wrinkle-free while preserving its original silk reflectance. Do not turn silk into matte cotton.
No invented motifs, additional ornaments, text, borders, collage or extra people.
Produce a single photorealistic catalogue portrait, with appropriate modest blouse fit.
If construction details are unclear, do not invent complex embroidery."""
def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def validate_product(p):
    if not isinstance(p, dict) or not re.fullmatch(r"(EL|PE|RB|RW)-[0-9]{3,6}", str(p.get("id", ""))):
        raise ValueError("Invalid SKU")
    if p.get("category") != CATEGORIES[p["id"].split("-")[0]]:
        raise ValueError("SKU/category mismatch")
    for k in ("name", "color", "material"):
        if not isinstance(p.get(k), str) or not p[k].strip():
            raise ValueError("Missing product field: " + k)
    if type(p.get("price")) not in (int, float) or not 0 < p["price"] < 100000:
        raise ValueError("Enter verified MYR price")
    if p.get("stock") not in ("Stock Available", "Out of Stock", "Pre-order"):
        raise ValueError("Enter verified stock status")
    return {k: p[k] for k in ("id","category","name","color","material","price","stock")}

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def drive_service():
    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/drive.readonly"])
    return build("drive", "v3", credentials=credentials, cache_discovery=False)

def get_file(drive, file_id):
    meta = drive.files().get(fileId=file_id, fields="id,name,mimeType,size,trashed", supportsAllDrives=True).execute()
    if meta.get("trashed") or int(meta.get("size", 0)) > MAX_BYTES:
        raise ValueError("Drive file unavailable or exceeds size cap")
    stream = io.BytesIO()
    downloader = MediaIoBaseDownload(stream, drive.files().get_media(fileId=file_id, supportsAllDrives=True))
    done = False
    while not done:
        _, done = downloader.next_chunk()
        if stream.tell() > MAX_BYTES:
            raise ValueError("Drive file exceeds size cap")
    return stream.getvalue()

def get_children(drive, folder_id):
    items = []
    token = None
    while True:
        result = drive.files().list(q="'%s' in parents and trashed = false" % folder_id,
            fields="nextPageToken,files(id,name,mimeType,size)", pageToken=token,
            supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        items.extend(result.get("files", []))
        token = result.get("nextPageToken")
        if not token:
            return items

def exact_child(items, name):
    found = [f for f in items if f["name"] == name]
    if len(found) != 1:
        raise ValueError("Expected exactly one source file named " + name)
    return found[0]["id"]

def image_bytes(raw):
    with Image.open(io.BytesIO(raw)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((2048, 2048))
        out = io.BytesIO()
        image.save(out, format="PNG")
        return out.getvalue()

def generate(args):
    config = read_json(args.config)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.folder):
        raise ValueError("Invalid Drive folder ID")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Set OPENAI_API_KEY securely in the environment")
    model = os.environ.get("SLS_IMAGE_MODEL", "gpt-image-2.5-sunburst")
    drive = drive_service()
    items = get_children(drive, args.folder)
    p = validate_product(json.loads(get_file(drive, exact_child(items, "product.json"))))
    refs = config["models"]
    if set(refs) != {"%s-%s" % slot for slot in SLOTS} or len(set(refs.values())) != 6:
        raise ValueError("Configure six distinct, human-verified reference file IDs")
    source_names = ("P01.jpg", "P02.jpg", "P03.jpg")
    sources = [image_bytes(get_file(drive, exact_child(items, n))) for n in source_names]
    model_refs = {k: image_bytes(get_file(drive, v)) for k,v in refs.items()}
    if len(set(hashlib.sha256(v).hexdigest() for v in model_refs.values())) != 6:
        raise ValueError("Duplicate model reference images")
    dest = Path(args.drafts).resolve() / p["id"]
    if dest.exists():
        raise FileExistsError("Draft already exists; inspect it or choose another draft directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        work = Path(temp)
        hashes = {}
        for m, v in SLOTS:
            slot = "%s-%s" % (m, v)
            files = [("image[]", ("%s.png" % slot, model_refs[slot], "image/png"))]
            files.extend(("image[]", (n.replace(".jpg", ".png"), raw, "image/png")) for n,raw in zip(source_names, sources))
            response = requests.post("https://api.openai.com/v1/images/edits",
                headers={"Authorization": "Bearer " + key},
                data={"model":model,"prompt":PROMPT + "\nRequested view: " + v + ". Preserve image 1 identity and view.",
                      "n":1,"size":"1024x1536","quality":"high","output_format":"png"},
                files=files, timeout=(30, 600))
            if not response.ok:
                raise RuntimeError("Image edit failed for " + slot + " (HTTP %s)" % response.status_code)
            raw = base64.b64decode(response.json()["data"][0]["b64_json"], validate=True)
            name = slot + ".webp"
            with Image.open(io.BytesIO(raw)) as im:
                im = im.convert("RGB")
                im.thumbnail((1600, 1600))
                im.save(work / name, "WEBP", quality=90, method=6)
            hashes[name] = sha(work / name)
            print("Generated", name, flush=True)
        # Review sheet is local only; the original sources are not committed.
        sheet = Image.new("RGB", (900, 900), "white")
        for i, (m,v) in enumerate(SLOTS):
            with Image.open(work / ("%s-%s.webp" % (m,v))) as im:
                tile = ImageOps.contain(im, (300, 450))
                sheet.paste(tile, ((i//2)*300+(300-tile.width)//2, (i%2)*450))
        sheet.save(work / "review.jpg", quality=92)
        (work / "manifest.json").write_text(json.dumps({"product":p,"sha256":hashes}, indent=2), encoding="utf-8")
        shutil.copytree(work, dest)
    print("DRAFT ONLY:", dest, "Review all six against the physical material before approving.")

def publish(args):
    if not args.approve:
        raise ValueError("Human approval required: review the images and use --approve")
    source = Path(args.draft).resolve()
    manifest = read_json(source / "manifest.json")
    p = validate_product(manifest["product"])
    expected = {"%s-%s.webp" % slot for slot in SLOTS}
    if set(manifest["sha256"]) != expected:
        raise ValueError("Six-image manifest required")
    for name, expected_sha in manifest["sha256"].items():
        if sha(source / name) != expected_sha:
            raise ValueError("Draft changed after generation: " + name)
        with Image.open(source / name) as im:
            im.verify()
    repo = Path(args.repo).resolve()
    catalogue = repo / "products.js"
    current = catalogue.read_text(encoding="utf-8")
    # Do not modify production branch or work on top of unrelated changes.
    branch = subprocess.check_output(["git","branch","--show-current"], cwd=repo, text=True).strip()
    if not branch or branch == "main" or branch == "master":
        raise ValueError("Use a dedicated review branch, not main/master")
    if subprocess.check_output(["git","status","--porcelain"], cwd=repo, text=True).strip():
        raise ValueError("Repository must have a clean worktree; put drafts outside the repo")
    target = repo / "images" / "products" / p["id"]
    if target.exists():
        raise FileExistsError("Product images already exist; do not overwrite without a separate review")
    entry = dict(p, image="images/products/" + p["id"] + "/M01-front.webp",
                 defaultModel="M01", status=p["stock"])
    entry["modelImages"] = {m:{v:"images/products/"+p["id"]+"/%s-%s.webp"%(m,v) for v in ("front","back")} for m in ("M01","M02","M03")}
    payload = json.dumps(entry, ensure_ascii=True, allow_nan=False)
    patch = "\n// SLS agent approved catalogue entry\n;(()=>{const p="+payload+";const a=window.SHOP.products;const i=a.findIndex(x=>x.id===p.id);if(i<0)a.push(p);else a[i]={...a[i],...p};})();\n"
    target.mkdir(parents=True)
    try:
        for name in expected:
            shutil.copy2(source / name, target / name)
        catalogue.write_text(current + patch, encoding="utf-8")
        subprocess.run(["node","--check",str(catalogue)], check=True, cwd=repo)
    except BaseException:
        catalogue.write_text(current, encoding="utf-8")
        shutil.rmtree(target)
        raise
    print("Prepared six images and catalogue update. Review git diff and open a PR; nothing pushed.")

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--config", required=True)
    gen.add_argument("--folder", required=True)
    gen.add_argument("--drafts", required=True)
    pub = sub.add_parser("publish")
    pub.add_argument("--draft", required=True)
    pub.add_argument("--repo", default=".")
    pub.add_argument("--approve", action="store_true")
    args = ap.parse_args()
    (generate if args.command == "generate" else publish)(args)

if __name__ == "__main__":
    main()
