"""Private product photo storage. Only generated file keys are accepted."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
import logging
import re
import uuid
import os

from PIL import Image, ImageOps
from src.repositories.contracts import RepositoryPersistenceError

MAX_BYTES = 5 * 1024 * 1024
ROOT = Path(os.environ.get("UPLOAD_ROOT") or
            Path(__file__).resolve().parents[2] / "uploads" / "products")
FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
KEEP = object()


def normalize(upload):
    raw = upload.stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Product image exceeds 5 MB.")
    try:
        with Image.open(BytesIO(raw), formats=list(FORMATS)) as source:
            if source.width * source.height > 25000000 or getattr(source, "is_animated", False):
                raise ValueError
            if FORMATS[source.format] != upload.mimetype:
                raise ValueError
            source.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            photo = ImageOps.exif_transpose(source).convert("RGBA")
            photo.info.clear()
            output = BytesIO()
            photo.save(output, format="WEBP", quality=85, method=4)
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, OverflowError) as exc:
        raise ValueError("Invalid product image.") from exc


def location(key, business_id):
    if not isinstance(key, str) or not re.fullmatch(
        rf"products/{business_id}/[0-9a-f]{{32}}\.webp", key
    ):
        return None
    return ROOT / str(business_id) / key.rsplit("/", 1)[1]


def _discard(key, business_id):
    path = location(key, business_id)
    if path:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logging.getLogger(__name__).warning("Product image cleanup deferred: %s", key)


@contextmanager
def product_photo(business_id, image):
    """Wrap the DB transaction. Remove the old image only after commit."""
    change = {"previous": None, "key": None}
    if image is KEEP:
        yield change
        return
    if image is not None:
        key = f"products/{business_id}/{uuid.uuid4().hex}.webp"
        path = location(key, business_id)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                change["key"] = key
                out.write(image)
        except OSError as exc:
            _discard(change["key"], business_id)
            raise RepositoryPersistenceError("Could not store product image.") from exc
    try:
        yield change
    except BaseException:
        _discard(change["key"], business_id)
        raise
    else:
        _discard(change["previous"], business_id)
