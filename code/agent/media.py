"""Multimodal creative inspection.

Each media file is inspected once by a vision model and the description is cached in
code/.media_cache/<hash>.json. Videos are turned into a timestamped contact sheet (one frame
every ~0.5-1 s, labelled mm:ss.f from the start of the original file) so the model can cite
exact moments; served windows are later intersected with these timestamps.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from . import llm
from .store import Store

CACHE = Path(__file__).resolve().parent.parent / ".media_cache"
VLM_MODEL = "gemini-3.5-flash-lite"

PROMPT_IMAGE = (
    "You are auditing an ad creative for a media buyer. Describe ONLY what is visible. Return JSON with keys: "
    "\"scene\" (1-2 sentences: people, objects, setting), \"on_image_text\" (every legible word on the image, "
    "verbatim, as a list), \"product_or_offer_shown\" (string), \"logo_or_brand_visible\" (bool), "
    "\"cta_visible\" (string or null), \"language_of_text\" (string), \"notable_details\" (list of short strings "
    "a reviewer might check: prices, disclaimers, crops, faces, cut-off text)."
)
PROMPT_VIDEO = (
    "This is a contact sheet of frames from one ad video. Each frame is labelled with its timestamp (mm:ss.f) "
    "from the start of the original file. Describe ONLY what is visible. Return JSON with keys: "
    "\"duration_s\" (number), \"timeline\" (list of {\"from\": \"mm:ss.f\", \"to\": \"mm:ss.f\", \"shows\": "
    "short description, \"on_screen_text\": verbatim text or null}), \"product_first_visible\" (timestamp or "
    "null), \"offer_or_price_first_visible\" (timestamp or null), \"cta_or_endcard\" (timestamp and text or "
    "null), \"language_of_text\" (string), \"notable_details\" (list of short strings)."
)


def _probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def contact_sheet(path: Path, out: Path, max_frames: int = 24) -> float:
    dur = _probe_duration(path)
    step = max(0.5, round(dur / max_frames, 1)) if dur else 1.0
    times = [round(i * step, 2) for i in range(int(dur / step) + 1)] or [0.0]
    times = [t for t in times if t < dur] or [0.0]
    frames = []
    with tempfile.TemporaryDirectory() as td:
        for i, t in enumerate(times[:max_frames]):
            fp = Path(td) / f"f{i}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1",
                            "-vf", "scale=320:-2", "-y", str(fp)], capture_output=True)
            if fp.exists():
                frames.append((t, Image.open(fp).convert("RGB")))
    if not frames:
        raise RuntimeError(f"no frames from {path}")
    w, h = frames[0][1].size
    cols = 6
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * (h + 18)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (t, im) in enumerate(frames):
        x, y = (i % cols) * w, (i // cols) * (h + 18)
        sheet.paste(im.resize((w, h)), (x, y + 18))
        m, s = divmod(t, 60)
        d.text((x + 4, y + 3), f"{int(m):02d}:{s:04.1f}", fill="black")
    sheet.save(out, quality=80)
    return dur


def describe(store: Store, rel_path: str) -> dict:
    p = store.media_abspath(rel_path)
    h = hashlib.sha256(rel_path.encode()).hexdigest()[:16]
    CACHE.mkdir(parents=True, exist_ok=True)
    cp = CACHE / f"{h}.json"
    if cp.exists():
        return json.loads(cp.read_text())
    if not p.exists():
        res = {"media_path": rel_path, "error": "missing file"}
    elif p.suffix.lower() in (".mp4", ".mov", ".webm"):
        with tempfile.TemporaryDirectory() as td:
            sheet = Path(td) / "sheet.jpg"
            dur = contact_sheet(p, sheet)
            r = llm.chat([{"role": "user", "content": [{"type": "text", "text": PROMPT_VIDEO},
                                                        llm.image_part(sheet)]}],
                         model=VLM_MODEL, json_mode=True)
            j = r["json"][0] if isinstance(r["json"], list) and r["json"] else r["json"]
            res = {"media_path": rel_path, "kind": "video", "duration_s": round(dur, 2), **(j if isinstance(j, dict) else {"raw": j})}
    else:
        r = llm.chat([{"role": "user", "content": [{"type": "text", "text": PROMPT_IMAGE},
                                                    llm.image_part(p)]}], model=VLM_MODEL, json_mode=True)
        j = r["json"][0] if isinstance(r["json"], list) and r["json"] else r["json"]
        res = {"media_path": rel_path, "kind": "image", **(j if isinstance(j, dict) else {"raw": j})}
    cp.write_text(json.dumps(res, ensure_ascii=False))
    return res


def describe_ad(store: Store, ad_id: str) -> list[dict]:
    ad = store.ads[ad_id]
    return [describe(store, f) for f in store.media_files(ad)]


# ---------------------------------------------------------------- compliance checks
import re as _re

PROMPT_CHECK = (
    "A media buyer must decide whether this ad creative can fill a placement. The placement's written "
    "requirement is:\n\"\"\"{req}\"\"\"\n{scope_note}\nAd copy: \"{copy}\"  CTA button: \"{cta}\".\n"
    "Judge ONLY from what is visible in the attached image(s){window_note}. Return JSON: "
    "{{\"satisfies\": true|false|null, \"what_is_visible\": short factual description of the relevant detail, "
    "\"reference\": exact timestamp range (mm:ss.f-mm:ss.f) or image detail or line of copy that decides it, "
    "\"reason\": one sentence}}. Use null only if the images cannot settle it."
)


def _crop_for(req: str):
    m = _re.search(r"(top|bottom|left|right|upper|lower)\s+(\d{1,3})%", req, _re.I)
    if not m:
        return None
    side, pct = m.group(1).lower(), int(m.group(2)) / 100
    side = {"upper": "top", "lower": "bottom"}.get(side, side)
    return side, pct


def _crop(img: Image.Image, side: str, pct: float) -> Image.Image:
    w, h = img.size
    box = {"top": (0, 0, w, int(h * pct)), "bottom": (0, int(h * (1 - pct)), w, h),
           "left": (0, 0, int(w * pct), h), "right": (int(w * (1 - pct)), 0, w, h)}[side]
    return img.crop(box)


def window_sheet(path: Path, out: Path, start_s: float, end_s: float, n: int = 12) -> None:
    step = max(0.25, (end_s - start_s) / n)
    frames = []
    with tempfile.TemporaryDirectory() as td:
        t, i = start_s, 0
        while t < end_s - 1e-6 and i < 18:
            fp = Path(td) / f"w{i}.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                            "-vf", "scale=360:-2", "-y", str(fp)], capture_output=True)
            if fp.exists():
                frames.append((t, Image.open(fp).convert("RGB")))
            t += step
            i += 1
    if not frames:
        raise RuntimeError("no frames in window")
    w, h = frames[0][1].size
    cols = 4
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * (h + 18)), "white")
    d = ImageDraw.Draw(sheet)
    for k, (t, im) in enumerate(frames):
        x, y = (k % cols) * w, (k // cols) * (h + 18)
        sheet.paste(im.resize((w, h)), (x, y + 18))
        m, s = divmod(t, 60)
        d.text((x + 4, y + 3), f"{int(m):02d}:{s:04.1f}", fill="black")
    sheet.save(out, quality=80)


def compliance_check(store: Store, ad_id: str, requirement: str, played_window_ms=None,
                     scope_note: str = "") -> dict:
    ad = store.ads[ad_id]
    key = hashlib.sha256(json.dumps([ad_id, requirement, played_window_ms, scope_note]).encode()).hexdigest()[:16]
    CACHE.mkdir(parents=True, exist_ok=True)
    cp = CACHE / f"check_{key}.json"
    if cp.exists():
        return json.loads(cp.read_text())
    parts, notes = [], []
    crop = _crop_for(requirement)
    with tempfile.TemporaryDirectory() as td:
        for k, rel in enumerate(store.media_files(ad)[:4]):
            p = store.media_abspath(rel)
            if not p.exists():
                continue
            if p.suffix.lower() in (".mp4", ".mov", ".webm"):
                sheet = Path(td) / f"s{k}.jpg"
                if played_window_ms:
                    window_sheet(p, sheet, played_window_ms[0] / 1000, played_window_ms[1] / 1000)
                    notes.append(f" (frames cover only the window that played: "
                                 f"{played_window_ms[0]/1000:.1f}s-{played_window_ms[1]/1000:.1f}s of the original)")
                else:
                    contact_sheet(p, sheet)
                parts.append(llm.image_part(sheet))
            else:
                img = Image.open(p).convert("RGB")
                if crop:
                    img = _crop(img, *crop)
                    notes.append(f" (image already cropped to the {crop[0]} {int(crop[1]*100)}% named in the requirement)")
                fp = Path(td) / f"i{k}.jpg"
                img.save(fp, quality=85)
                parts.append(llm.image_part(fp))
        prompt = PROMPT_CHECK.format(req=requirement, scope_note=scope_note, copy=ad.get("ad_copy") or "",
                                     cta=ad.get("cta") or "", window_note="".join(dict.fromkeys(notes)))
        r = llm.chat([{"role": "user", "content": [{"type": "text", "text": prompt}, *parts]}],
                     model=VLM_MODEL, json_mode=True)
    res = {"ad_id": ad_id, "requirement": requirement, "played_window_ms": played_window_ms,
           "cropped": bool(crop), **(r["json"][0] if isinstance(r["json"], list) and r["json"] else r["json"])}
    cp.write_text(json.dumps(res, ensure_ascii=False))
    return res
