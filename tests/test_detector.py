from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from ultralytics import YOLO

from advisor import sustainability_db
from detector import detect, open_image, summarise


@pytest.fixture(scope="module")
def model():
    return YOLO(Path(__file__).parent.parent / "best.pt")


def test_every_class_has_advice(model):
    assert set(model.names.values()) == set(sustainability_db)


def test_red_and_blue_are_not_swapped(model):
    annotated, _ = detect(model, Image.new("RGB", (320, 320), (220, 30, 30)))
    assert annotated.getpixel((5, 5)) == (220, 30, 30)


def test_summary_groups_items_and_adds_points():
    rows = summarise(["Can", "Straw", "Can"])
    assert [(row["name"], row["count"], row["points"]) for row in rows] == [("Can", 2, 300), ("Straw", 1, 0)]
    assert summarise([]) == []


def test_open_image_converts_and_rejects():
    png = BytesIO()
    Image.new("RGBA", (4, 4), (1, 2, 3, 128)).save(png, "PNG")
    assert open_image(png).mode == "RGB"
    with pytest.raises(OSError):
        open_image(BytesIO(b"not an image"))
