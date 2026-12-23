import os
from io import BytesIO

from django.conf import settings
from django.core.files.storage import default_storage
from PIL import Image, ImageOps


def resolve_media_path(stored_path):
    if not stored_path:
        return None

    raw_path = str(stored_path).strip()
    if os.path.isabs(raw_path) and os.path.exists(raw_path):
        return raw_path

    normalized = raw_path.replace('\\', '/').lstrip('/')
    if normalized.startswith('media/'):
        normalized = normalized[6:]

    try:
        if default_storage.exists(normalized):
            return default_storage.path(normalized)
    except Exception:
        pass

    candidate = os.path.join(settings.MEDIA_ROOT, normalized)
    return candidate if os.path.exists(candidate) else None


def docx_image_stream(stored_path, canvas_size=(1200, 800)):
    image_path = resolve_media_path(stored_path)
    if not image_path:
        return None

    try:
        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).convert('RGBA')
            contained = ImageOps.contain(image, canvas_size, Image.Resampling.LANCZOS)
            canvas = Image.new('RGBA', canvas_size, (255, 255, 255, 255))
            position = (
                (canvas_size[0] - contained.width) // 2,
                (canvas_size[1] - contained.height) // 2,
            )
            canvas.alpha_composite(contained, position)
            output = BytesIO()
            canvas.convert('RGB').save(output, format='PNG', optimize=True)
            output.seek(0)
            return output
    except Exception:
        return None
