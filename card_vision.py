from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent
PIC_DIR = PROJECT_ROOT / "pic"
DATA_DIR = PROJECT_ROOT / "data"
CARD_DIR = DATA_DIR / "cards"
UPLOAD_DIR = DATA_DIR / "uploads"
CARD_INDEX_PATH = DATA_DIR / "card_index.json"
INVENTORY_PATH = DATA_DIR / "inventory.json"
NAME_OVERRIDES_PATH = DATA_DIR / "name_overrides.json"

CARD_CODE_RE = re.compile(r"(?:A?R?K0?1)[-_ ]?([A-Z]{2,4})[-_ ]?(\d{3})(L5)?")
LOOSE_CARD_CODE_RE = re.compile(r"^[A-Z]{1,5}[-_ ]?\d{3}$")
INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


_OCR_ENGINE = None


@dataclass
class TextLine:
    text: str
    confidence: float
    box: Tuple[int, int, int, int]


@dataclass
class CardCandidate:
    box: Tuple[int, int, int, int]
    kind: str
    source: str
    code: Optional[str]
    name: Optional[str]
    confidence: float = 0.0


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def imread_unicode(path: Path) -> np.ndarray:
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not read image: {path}")
    return image


def imwrite_unicode(path: Path, image: np.ndarray, quality: int = 96) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ext = path.suffix or ".jpg"
    params: List[int] = []
    if ext.lower() in {".jpg", ".jpeg"}:
        params = [cv2.IMWRITE_JPEG_QUALITY, quality]
    success, encoded = cv2.imencode(ext, image, params)
    if not success:
        raise ValueError(f"Could not encode image: {path}")
    encoded.tofile(str(path))


def sanitize_filename(value: str, fallback: str = "card") -> str:
    value = INVALID_FILENAME_CHARS.sub("_", value).strip().strip(".")
    value = re.sub(r"\s+", "_", value)
    return value or fallback


def normalize_code(text: str) -> Optional[str]:
    if not text:
        return None
    value = text.upper()
    value = value.replace("—", "-").replace("–", "-").replace("_", "-")
    value = value.replace(" ", "").replace("O", "0").replace("I", "1")
    value = value.replace("ARKO1", "ARK01").replace("ARK0I", "ARK01")
    match = CARD_CODE_RE.search(value)
    if not match:
        return None
    rarity, number, suffix = match.groups()
    return f"ARK01-{rarity}-{number}{suffix or ''}"


def looks_like_label_name(text: str) -> bool:
    clean = text.strip()
    if not clean:
        return False
    if normalize_code(clean):
        return False
    if len(clean) > 24:
        return False
    if "RHODES" in clean.upper() or "ARKN" in clean.upper():
        return False
    if "小红书" in clean:
        return False
    if re.search(r"[（(]共\d+款[）)]", clean):
        return False
    if re.fullmatch(r"\d+", clean):
        return False
    if LOOSE_CARD_CODE_RE.fullmatch(clean.upper().replace(" ", "")):
        return True
    return bool(re.search(r"[\u4e00-\u9fff]", clean))


def load_name_overrides() -> Dict[str, str]:
    if not NAME_OVERRIDES_PATH.exists():
        return {}
    with NAME_OVERRIDES_PATH.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return {str(k): str(v) for k, v in data.items()}


def get_ocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def ocr_lines(image: np.ndarray, scale: float = 2.0) -> List[TextLine]:
    if image.size == 0:
        return []

    working = image
    if scale and scale != 1.0:
        working = cv2.resize(
            image,
            None,
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_CUBIC,
        )

    result, _ = get_ocr_engine()(working)
    if not result:
        return []

    lines: List[TextLine] = []
    for item in result:
        points, text, confidence = item
        xs = [p[0] / scale for p in points]
        ys = [p[1] / scale for p in points]
        x0, y0, x1, y1 = int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))
        lines.append(TextLine(text=str(text).strip(), confidence=float(confidence), box=(x0, y0, x1, y1)))
    return sorted(lines, key=lambda line: (line.box[1], line.box[0]))


def crop_box(image: np.ndarray, box: Tuple[int, int, int, int], pad: int = 0) -> np.ndarray:
    x, y, w, h = box
    height, width = image.shape[:2]
    x0 = max(0, x - pad)
    y0 = max(0, y - pad)
    x1 = min(width, x + w + pad)
    y1 = min(height, y + h + pad)
    return image[y0:y1, x0:x1]


def detect_color_boxes(image: np.ndarray) -> List[Tuple[int, int, int, int]]:
    height, width = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = ((hsv[:, :, 1] > 25) | (hsv[:, :, 2] < 230)).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    min_area = max(12000, int(width * height * 0.006))
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    boxes: List[Tuple[int, int, int, int]] = []
    for idx in range(1, count):
        x, y, w, h, area = [int(v) for v in stats[idx]]
        ratio = w / max(h, 1)
        if area < min_area:
            continue
        if w < 90 or h < 90:
            continue
        if not (0.45 <= ratio <= 1.85):
            continue
        boxes.append((x, y, w, h))
    return sorted(boxes, key=lambda item: (item[1], item[0]))


def detect_edge_blocks(image: np.ndarray) -> List[Tuple[int, int, int, int]]:
    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 50, 150)
    edges = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11)), iterations=1)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25)))

    min_area = max(30000, int(width * height * 0.012))
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: List[Tuple[int, int, int, int]] = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        ratio = w / max(h, 1)
        if w * h < min_area:
            continue
        if y < height * 0.05 or h < 150 or w < 120:
            continue
        if not (0.45 <= ratio <= 1.85):
            continue
        boxes.append((x, y, w, h))
    return sorted(boxes, key=lambda item: (item[1], item[0]))


def box_iou(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x0 = max(ax, bx)
    y0 = max(ay, by)
    x1 = min(ax + aw, bx + bw)
    y1 = min(ay + ah, by + bh)
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    if inter == 0:
        return 0.0
    return inter / float(aw * ah + bw * bh - inter)


def box_intersection_ratio(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x0 = max(ax, bx)
    y0 = max(ay, by)
    x1 = min(ax + aw, bx + bw)
    y1 = min(ay + ah, by + bh)
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    if inter == 0:
        return 0.0
    smaller = min(aw * ah, bw * bh)
    return inter / float(smaller)


def reduce_duplicate_boxes(boxes: Sequence[Tuple[int, int, int, int]], threshold: float = 0.55) -> List[Tuple[int, int, int, int]]:
    kept: List[Tuple[int, int, int, int]] = []
    for box in sorted(boxes, key=lambda item: item[2] * item[3], reverse=True):
        if any(box_iou(box, existing) > threshold for existing in kept):
            continue
        kept.append(box)
    return sorted(kept, key=lambda item: (item[1], item[0]))


def merge_upload_boxes(
    primary_boxes: Sequence[Tuple[int, int, int, int]],
    detail_boxes: Sequence[Tuple[int, int, int, int]],
    threshold: float = 0.52,
) -> List[Tuple[int, int, int, int]]:
    kept = list(detail_boxes)
    for box in primary_boxes:
        if any(box_iou(box, existing) > threshold for existing in kept):
            continue
        kept.append(box)
    return sorted(kept, key=lambda item: (item[1], item[0]))


def suppress_matched_results(results: Sequence[Dict[str, object]], threshold: float = 0.42) -> List[Dict[str, object]]:
    kept: List[Dict[str, object]] = []
    matched = [item for item in results if item.get("matched")]
    unmatched = [item for item in results if not item.get("matched")]
    def result_rank(item: Dict[str, object]) -> Tuple[int, int, float]:
        method_bonus = 1 if item.get("method") == "region" else 0
        return method_bonus, int(item.get("score", 0)), float(item.get("confidence", 0))

    matched.sort(key=result_rank, reverse=True)
    for item in matched:
        box = tuple(int(v) for v in item["box"])
        duplicate = False
        for existing in kept:
            existing_box = tuple(int(v) for v in existing["box"])
            same_card = item.get("code") == existing.get("code")
            if box_iou(box, existing_box) > threshold:
                duplicate = True
                break
            if same_card and box_intersection_ratio(box, existing_box) > 0.82:
                duplicate = True
                break
        if duplicate:
            continue
        kept.append(item)
    kept.extend(unmatched)
    return sorted(kept, key=lambda item: (int(item["box"][1]), int(item["box"][0])))


def metadata_from_lines(lines: Sequence[TextLine]) -> Tuple[Optional[str], Optional[str]]:
    code_index = -1
    code: Optional[str] = None
    for idx, line in enumerate(lines):
        found = normalize_code(line.text)
        if found:
            code = found
            code_index = idx
            break

    name: Optional[str] = None
    if code_index > 0:
        for line in reversed(lines[:code_index]):
            if looks_like_label_name(line.text):
                name = line.text.strip()
                break
    return code, name


def line_center(line: TextLine) -> Tuple[float, float]:
    x0, y0, x1, y1 = line.box
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def lines_in_region(
    lines: Sequence[TextLine],
    region: Tuple[int, int, int, int],
    x_tolerance: int = 0,
    y_tolerance: int = 0,
) -> List[TextLine]:
    x, y, w, h = region
    x0 = x - x_tolerance
    y0 = y - y_tolerance
    x1 = x + w + x_tolerance
    y1 = y + h + y_tolerance
    selected = []
    for line in lines:
        cx, cy = line_center(line)
        if x0 <= cx <= x1 and y0 <= cy <= y1:
            selected.append(line)
    return sorted(selected, key=lambda item: (item.box[1], item.box[0]))


def label_region_for_face(image: np.ndarray, box: Tuple[int, int, int, int]) -> Tuple[np.ndarray, Tuple[int, int]]:
    x, y, w, h = box
    height, width = image.shape[:2]
    x0 = max(0, x - int(w * 0.15))
    x1 = min(width, x + w + int(w * 0.15))
    y0 = min(height, y + h + 4)
    y1 = min(height, y + h + max(140, int(h * 0.45)))
    return image[y0:y1, x0:x1], (x0, y0)


def label_region_box(image: np.ndarray, box: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    x, y, w, h = box
    height, width = image.shape[:2]
    x0 = max(0, x - int(w * 0.15))
    x1 = min(width, x + w + int(w * 0.15))
    y0 = min(height, y + h + 4)
    y1 = min(height, y + h + max(140, int(h * 0.45)))
    return (x0, y0, max(1, x1 - x0), max(1, y1 - y0))


def metadata_for_face_from_lines(
    image: np.ndarray,
    box: Tuple[int, int, int, int],
    page_lines: Sequence[TextLine],
) -> Tuple[Optional[str], Optional[str]]:
    label_box = label_region_box(image, box)
    lines = lines_in_region(page_lines, label_box)
    code, name = metadata_from_lines(lines)
    if code:
        return code, name

    x, y, w, h = box
    face_region = (x, y, w, h)
    face_lines = lines_in_region(page_lines, face_region, x_tolerance=8, y_tolerance=8)
    code, face_name = metadata_from_lines(face_lines)
    return code, name or face_name


def derive_face_from_block_from_lines(
    image: np.ndarray,
    block: Tuple[int, int, int, int],
    page_lines: Sequence[TextLine],
) -> Tuple[Tuple[int, int, int, int], Optional[str], Optional[str]]:
    x, y, w, h = block
    lines = lines_in_region(page_lines, block, x_tolerance=8, y_tolerance=8)
    code, name = metadata_from_lines(lines)

    label_top: Optional[int] = None
    for line in lines:
        local_top = line.box[1] - y
        text = line.text.strip()
        if local_top < h * 0.72:
            continue
        if normalize_code(text) or looks_like_label_name(text):
            label_top = min(label_top, local_top) if label_top is not None else local_top

    face_h = h
    if label_top is not None:
        face_h = max(80, label_top - 12)

    ratio = w / max(face_h, 1)
    if ratio < 1.1:
        face_h = min(face_h, int(w * 1.36))
    else:
        face_h = min(face_h, int(w / 1.35))

    face_h = max(80, min(face_h, h))
    return (x, y, w, face_h), code, name


def median_dimensions(boxes: Sequence[Tuple[int, int, int, int]]) -> Tuple[float, float]:
    if not boxes:
        return 0.0, 0.0
    widths = sorted(box[2] for box in boxes)
    heights = sorted(box[3] for box in boxes)
    middle = len(boxes) // 2
    if len(boxes) % 2:
        return float(widths[middle]), float(heights[middle])
    return (widths[middle - 1] + widths[middle]) / 2.0, (heights[middle - 1] + heights[middle]) / 2.0


def is_full_color_candidate(candidate: CardCandidate, median_w: float, median_h: float) -> bool:
    if candidate.kind != "color":
        return False
    _, _, w, h = candidate.box
    if median_w <= 0 or median_h <= 0:
        return True
    return w >= median_w * 0.78 and h >= median_h * 0.78


def choose_best_candidate(candidates: Sequence[CardCandidate], median_w: float, median_h: float) -> CardCandidate:
    full_color = [candidate for candidate in candidates if is_full_color_candidate(candidate, median_w, median_h)]
    if full_color:
        return max(full_color, key=lambda item: item.box[2] * item.box[3])
    edge = [candidate for candidate in candidates if candidate.kind == "edge"]
    if edge:
        return max(edge, key=lambda item: item.box[2] * item.box[3])
    return max(candidates, key=lambda item: item.box[2] * item.box[3])


def extract_cards_from_source(source_path: Path) -> List[CardCandidate]:
    image = imread_unicode(source_path)
    color_boxes = detect_color_boxes(image)
    edge_boxes = detect_edge_blocks(image)
    median_w, median_h = median_dimensions(color_boxes)
    page_lines = ocr_lines(image, scale=1.5)

    candidates: List[CardCandidate] = []
    for box in color_boxes:
        code, name = metadata_for_face_from_lines(image, box, page_lines)
        if code:
            candidates.append(CardCandidate(box=box, kind="color", source=source_path.name, code=code, name=name, confidence=1.0))

    for block in edge_boxes:
        face_box, code, name = derive_face_from_block_from_lines(image, block, page_lines)
        if not code:
            continue
        # Very large edge boxes can contain more than one horizontal card.
        block_lines = lines_in_region(page_lines, block, x_tolerance=8, y_tolerance=8)
        unique_codes = {normalize_code(line.text) for line in block_lines if normalize_code(line.text)}
        unique_codes.discard(None)
        if len(unique_codes) > 1:
            continue
        candidates.append(CardCandidate(box=face_box, kind="edge", source=source_path.name, code=code, name=name, confidence=0.85))

    grouped: Dict[str, List[CardCandidate]] = {}
    for candidate in candidates:
        if candidate.code:
            grouped.setdefault(candidate.code, []).append(candidate)

    selected = [choose_best_candidate(group, median_w, median_h) for group in grouped.values()]
    return sorted(selected, key=lambda item: (item.code or "", item.source))


def build_card_library(pic_dir: Path = PIC_DIR, card_dir: Path = CARD_DIR, index_path: Path = CARD_INDEX_PATH) -> List[Dict[str, object]]:
    card_dir.mkdir(parents=True, exist_ok=True)
    source_paths = sorted(
        path for path in pic_dir.iterdir()
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    name_overrides = load_name_overrides()
    records: List[Dict[str, object]] = []
    seen_codes = set()

    for source_path in source_paths:
        image = imread_unicode(source_path)
        for candidate in extract_cards_from_source(source_path):
            if not candidate.code or candidate.code in seen_codes:
                continue
            seen_codes.add(candidate.code)
            name = name_overrides.get(candidate.code) or candidate.name or candidate.code
            basename = sanitize_filename(f"{name}-{candidate.code}", candidate.code)
            filename = f"{basename}.jpg"
            output_path = card_dir / filename
            card_image = crop_box(image, candidate.box, pad=2)
            imwrite_unicode(output_path, card_image)
            rarity = candidate.code.split("-")[1] if "-" in candidate.code else ""
            records.append(
                {
                    "code": candidate.code,
                    "name": name,
                    "rarity": rarity,
                    "filename": filename,
                    "image_path": str(output_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                    "source": source_path.name,
                    "box": list(candidate.box),
                    "created_at": now_iso(),
                }
            )

    records.sort(key=lambda item: str(item["code"]))
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with index_path.open("w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False, indent=2)
    return records


def load_card_index(index_path: Path = CARD_INDEX_PATH) -> List[Dict[str, object]]:
    if not index_path.exists():
        return []
    with index_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_inventory(path: Path = INVENTORY_PATH) -> Dict[str, object]:
    if not path.exists():
        return {"cards": {}, "updated_at": None}
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_inventory(data: Dict[str, object], path: Path = INVENTORY_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = now_iso()
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def add_inventory_counts(counts: Dict[str, int], path: Path = INVENTORY_PATH) -> Dict[str, object]:
    data = load_inventory(path)
    cards = data.setdefault("cards", {})
    for code, count in counts.items():
        current = cards.setdefault(code, {"count": 0, "updated_at": None})
        current["count"] = int(current.get("count", 0)) + int(count)
        current["updated_at"] = now_iso()
    save_inventory(data, path)
    return data


def reset_inventory(path: Path = INVENTORY_PATH) -> Dict[str, object]:
    data = {"cards": {}, "updated_at": now_iso()}
    save_inventory(data, path)
    return data


class CardRecognizer:
    def __init__(self, index: Optional[List[Dict[str, object]]] = None) -> None:
        self.index = index if index is not None else load_card_index()
        self.orb = cv2.ORB_create(nfeatures=1600)
        self.sift = cv2.SIFT_create(nfeatures=6000)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        self.sift_matcher = cv2.BFMatcher(cv2.NORM_L2)
        self.templates = []
        self._load_templates()

    def _load_templates(self) -> None:
        self.templates.clear()
        for record in self.index:
            path = PROJECT_ROOT / str(record["image_path"])
            if not path.exists():
                continue
            image = imread_unicode(path)
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            keypoints, descriptors = self.orb.detectAndCompute(gray, None)
            sift_keypoints, sift_descriptors = self.sift.detectAndCompute(gray, None)
            if descriptors is None or not keypoints:
                continue
            self.templates.append(
                {
                    "record": record,
                    "gray": gray,
                    "keypoints": keypoints,
                    "descriptors": descriptors,
                    "sift_keypoints": sift_keypoints,
                    "sift_descriptors": sift_descriptors,
                }
            )

    def detect_upload_regions(self, image: np.ndarray) -> List[Tuple[int, int, int, int]]:
        height, width = image.shape[:2]
        primary = detect_color_boxes(image)
        detail = detect_edge_blocks(image)
        boxes = merge_upload_boxes(primary, detail)
        if not boxes:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (5, 5), 0)
            edges = cv2.Canny(gray, 45, 145)
            edges = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)), iterations=1)
            edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (19, 19)))

            min_area = max(8000, int(width * height * 0.015))
            max_area = int(width * height * 0.92)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                x, y, w, h = cv2.boundingRect(contour)
                area = w * h
                ratio = w / max(h, 1)
                if area < min_area or area > max_area:
                    continue
                if w < 80 or h < 80:
                    continue
                if not (0.45 <= ratio <= 1.85):
                    continue
                boxes.append((x, y, w, h))
            boxes = reduce_duplicate_boxes(boxes)
        if not boxes:
            boxes = [(0, 0, width, height)]
        return boxes

    def match_crop(self, crop: np.ndarray) -> Optional[Dict[str, object]]:
        if not self.templates:
            return None
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        keypoints, descriptors = self.orb.detectAndCompute(gray, None)
        if descriptors is None or len(keypoints) < 8:
            return None

        best: Optional[Dict[str, object]] = None
        for template in self.templates:
            matches = self.matcher.knnMatch(descriptors, template["descriptors"], k=2)
            good = []
            for pair in matches:
                if len(pair) != 2:
                    continue
                first, second = pair
                if first.distance < 0.74 * second.distance:
                    good.append(first)
            score = len(good)
            confidence = min(0.99, score / 38.0)
            if score < 8:
                continue
            if best is None or score > int(best["score"]):
                best = {
                    "record": template["record"],
                    "score": score,
                    "confidence": round(confidence, 3),
                }
        return best

    def recognize_by_homography(self, image: np.ndarray) -> List[Dict[str, object]]:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        photo_keypoints, photo_descriptors = self.sift.detectAndCompute(gray, None)
        if photo_descriptors is None or len(photo_keypoints) < 40:
            return []

        height, width = gray.shape[:2]
        detections: List[Dict[str, object]] = []
        for template in self.templates:
            template_descriptors = template.get("sift_descriptors")
            template_keypoints = template.get("sift_keypoints")
            if template_descriptors is None or not template_keypoints or len(template_keypoints) < 10:
                continue

            matches = self.sift_matcher.knnMatch(template_descriptors, photo_descriptors, k=2)
            good = []
            for pair in matches:
                if len(pair) != 2:
                    continue
                first, second = pair
                if first.distance < 0.72 * second.distance:
                    good.append(first)
            if len(good) < 9:
                continue

            src = np.float32([template_keypoints[match.queryIdx].pt for match in good]).reshape(-1, 1, 2)
            dst = np.float32([photo_keypoints[match.trainIdx].pt for match in good]).reshape(-1, 1, 2)
            homography, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
            if homography is None or mask is None:
                continue

            inliers = int(mask.sum())
            if inliers < 8:
                continue

            template_gray = template["gray"]
            template_height, template_width = template_gray.shape[:2]
            corners = np.float32(
                [
                    [0, 0],
                    [template_width, 0],
                    [template_width, template_height],
                    [0, template_height],
                ]
            ).reshape(-1, 1, 2)
            points = cv2.perspectiveTransform(corners, homography).reshape(4, 2)
            if (
                points[:, 0].min() < -24
                or points[:, 1].min() < -24
                or points[:, 0].max() > width + 24
                or points[:, 1].max() > height + 24
            ):
                continue

            area = abs(cv2.contourArea(np.float32(points)))
            if area < max(9000, width * height * 0.006) or area > width * height * 0.22:
                continue

            x, y, w, h = cv2.boundingRect(np.int32(points))
            if w < 150 or h < 130:
                continue
            ratio = w / max(h, 1)
            if not (0.45 <= ratio <= 2.4):
                continue

            record = template["record"]
            confidence = min(0.99, inliers / 42.0)
            detections.append(
                {
                    "box": [int(x), int(y), int(w), int(h)],
                    "polygon": [[float(px), float(py)] for px, py in points],
                    "matched": True,
                    "code": record["code"],
                    "name": record["name"],
                    "rarity": record["rarity"],
                    "score": inliers,
                    "confidence": round(confidence, 3),
                    "method": "sift",
                }
            )
        return detections

    def recognize(self, image: np.ndarray, threshold: float = 0.24) -> Dict[str, object]:
        boxes = self.detect_upload_regions(image)
        results: List[Dict[str, object]] = []
        counts: Dict[str, int] = {}
        image_area = image.shape[0] * image.shape[1]

        for box in boxes:
            if box[2] * box[3] > image_area * 0.85 and len(boxes) == 1:
                continue
            crop = crop_box(image, box, pad=4)
            match = self.match_crop(crop)
            if not match or float(match["confidence"]) < threshold:
                results.append({"box": list(box), "matched": False})
                continue
            record = match["record"]
            code = str(record["code"])
            counts[code] = counts.get(code, 0) + 1
            results.append(
                {
                    "box": list(box),
                    "matched": True,
                    "code": code,
                    "name": record["name"],
                    "rarity": record["rarity"],
                    "score": match["score"],
                    "confidence": match["confidence"],
                    "method": "region",
                }
            )

        region_matches = sum(1 for result in results if result.get("matched"))
        if region_matches <= 2:
            results.extend(self.recognize_by_homography(image))
        results = suppress_matched_results(results)
        counts = Counter(result["code"] for result in results if result.get("matched"))
        return {"results": results, "counts": dict(counts)}


def annotate_results(image: np.ndarray, results: Sequence[Dict[str, object]]) -> np.ndarray:
    annotated = image.copy()
    for result in results:
        x, y, w, h = [int(v) for v in result["box"]]
        matched = bool(result.get("matched"))
        color = (52, 168, 83) if matched else (80, 80, 80)
        if result.get("polygon"):
            points = np.int32(result["polygon"])
            cv2.polylines(annotated, [points], True, color, 3)
        else:
            cv2.rectangle(annotated, (x, y), (x + w, y + h), color, 3)
        label = "unmatched"
        if matched:
            label = f"{result.get('code')} {result.get('confidence')}"
        cv2.putText(
            annotated,
            str(label)[:28],
            (x, max(22, y - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            color,
            2,
            cv2.LINE_AA,
        )
    return annotated
