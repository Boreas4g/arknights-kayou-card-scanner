from __future__ import annotations

from collections import Counter
from pathlib import Path
from uuid import uuid4

from flask import Flask, jsonify, render_template, request, send_from_directory

from card_vision import (
    CARD_DIR,
    CARD_INDEX_PATH,
    DATA_DIR,
    UPLOAD_DIR,
    CardRecognizer,
    add_inventory_counts,
    annotate_results,
    build_card_library,
    imread_unicode,
    imwrite_unicode,
    load_card_index,
    load_inventory,
    now_iso,
    reset_inventory,
)


app = Flask(__name__)


def ensure_library() -> None:
    if not CARD_INDEX_PATH.exists():
        build_card_library()


def inventory_payload():
    index = load_card_index()
    inventory = load_inventory()
    counts = inventory.get("cards", {})
    total_owned = 0
    cards = []
    for card in index:
        code = str(card["code"])
        count = int(counts.get(code, {}).get("count", 0))
        total_owned += count
        cards.append(
            {
                **card,
                "count": count,
                "image_url": f"/cards/{card['filename']}",
            }
        )
    rarity_counts = Counter(card["rarity"] for card in cards if card["count"] > 0)
    return {
        "cards": cards,
        "summary": {
            "library_total": len(cards),
            "owned_kinds": sum(1 for card in cards if card["count"] > 0),
            "owned_total": total_owned,
            "rarity_counts": dict(sorted(rarity_counts.items())),
            "updated_at": inventory.get("updated_at"),
        },
    }


@app.route("/")
def index():
    ensure_library()
    return render_template("index.html")


@app.get("/api/inventory")
def api_inventory():
    ensure_library()
    return jsonify(inventory_payload())


@app.post("/api/inventory/reset")
def api_reset_inventory():
    reset_inventory()
    return jsonify(inventory_payload())


@app.post("/api/scan")
def api_scan():
    ensure_library()
    upload = request.files.get("image")
    if upload is None or upload.filename == "":
        return jsonify({"error": "missing image"}), 400

    suffix = Path(upload.filename).suffix.lower() or ".jpg"
    upload_name = f"{now_iso().replace(':', '-')}-{uuid4().hex[:8]}{suffix}"
    upload_path = UPLOAD_DIR / upload_name
    upload_path.parent.mkdir(parents=True, exist_ok=True)
    upload.save(upload_path)

    image = imread_unicode(upload_path)
    recognizer = CardRecognizer()
    recognition = recognizer.recognize(image)
    add_inventory_counts(recognition["counts"])

    annotated = annotate_results(image, recognition["results"])
    annotated_name = f"{Path(upload_name).stem}-annotated.jpg"
    annotated_path = UPLOAD_DIR / annotated_name
    imwrite_unicode(annotated_path, annotated)

    return jsonify(
        {
            "scan": recognition,
            "annotated_url": f"/uploads/{annotated_name}",
            "inventory": inventory_payload(),
        }
    )


@app.post("/api/library/rebuild")
def api_rebuild_library():
    records = build_card_library()
    return jsonify({"library_total": len(records), "inventory": inventory_payload()})


@app.get("/cards/<path:filename>")
def card_file(filename: str):
    return send_from_directory(CARD_DIR, filename)


@app.get("/uploads/<path:filename>")
def upload_file(filename: str):
    return send_from_directory(UPLOAD_DIR, filename)


if __name__ == "__main__":
    ensure_library()
    app.run(host="127.0.0.1", port=5000, debug=True)

