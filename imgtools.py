"""Image helpers: turn any uploaded/downloaded picture into a clean 800x800 white-background JPEG."""
import numpy as np
from PIL import Image, ImageOps
SIZE = 800
def to_square_jpg(img, path, size=SIZE):
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((size, size))
    bg = Image.new("RGB", (size, size), (255, 255, 255))
    bg.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    bg.save(path, "JPEG", quality=88, optimize=True)
def save_photo(fileobj, path):
    img = Image.open(fileobj)
    img.load()
    to_square_jpg(img, path)
def avg_color(img):
    px = np.asarray(img.convert("RGB").resize((24, 24)).crop((6, 6, 18, 18))).reshape(-1, 3)
    return tuple(float(v) for v in px.mean(axis=0))
