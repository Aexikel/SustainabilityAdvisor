"""Finds waste items in photos and looks up what to do with them."""

from collections import Counter
from threading import Lock

from PIL import Image, ImageOps

from advisor import sustainability_db

# Streamlit shares one model between all visitors, and it is not thread-safe.
_model_lock = Lock()


def open_image(file):
    """Open an upload as RGB, the right way up. Raises OSError if it is not an image."""
    try:
        return ImageOps.exif_transpose(Image.open(file)).convert("RGB")
    except Image.DecompressionBombError as error:
        raise OSError("Image is too large") from error


def detect(model, image):
    """Return the photo with boxes drawn on it, and the name of every item found."""
    # Pass the PIL image itself: YOLO reads NumPy arrays as BGR, which swaps red and blue.
    with _model_lock:
        result = model(image, verbose=False)[0]
    annotated = Image.fromarray(result.plot()[:, :, ::-1])
    return annotated, [model.names[int(c)] for c in result.boxes.cls]


def summarise(names):
    """Group detections into one row per item type, most points first."""
    rows = []
    for name, count in Counter(names).items():
        info = sustainability_db[name]
        rows.append(
            {
                "name": name,
                "count": count,
                "category": info["category"],
                "advice": info["advice"],
                "points": info["rri_score"] * count,
            }
        )
    return sorted(rows, key=lambda row: (-row["points"], row["name"]))
