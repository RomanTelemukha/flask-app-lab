import os
import uuid
import bleach
from PIL import Image, UnidentifiedImageError
from flask import current_app
from werkzeug.utils import secure_filename

ALLOWED_TAGS = [
    "p", "br", "strong", "b", "em", "i", "u", "s",
    "ul", "ol", "li", "h1", "h2", "h3", "h4", "blockquote", "a"
]
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "target", "rel"]
}


def sanitize_html(content):
    if not content:
        return ""
    return bleach.clean(
        content,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        strip=True
    )


def save_product_image(image_file):
    if not image_file or not getattr(image_file, "filename", None):
        return None
    filename_raw = secure_filename(image_file.filename)
    ext = os.path.splitext(filename_raw)[1].lower().lstrip(".")
    allowed = current_app.config.get("ALLOWED_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
    if ext not in allowed:
        raise ValueError("Недозволений формат зображення")

    upload_dir = current_app.config.get(
        "UPLOAD_FOLDER",
        os.path.join(current_app.root_path, "static", "uploads")
    )
    os.makedirs(upload_dir, exist_ok=True)
    new_filename = f"{uuid.uuid4().hex}.{ext}"
    save_path = os.path.join(upload_dir, new_filename)

    image_file.stream.seek(0)
    try:
        img = Image.open(image_file.stream)
        img.verify()
        image_file.stream.seek(0)
        img = Image.open(image_file.stream)
        if img.mode in ("RGBA", "P") and ext in ("jpg", "jpeg"):
            img = img.convert("RGB")
        img.thumbnail((1200, 1200))
        img.save(save_path)
    except (UnidentifiedImageError, OSError):
        raise ValueError("Завантажений файл не є коректним зображенням")

    return f"uploads/{new_filename}"
