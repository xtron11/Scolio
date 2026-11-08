"""Аватар: центр-кроп и сжатие до 256×256 JPEG (Pillow)."""
import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

AVATAR_SIZE = 256


def process_avatar(fileobj) -> bytes:
    """Картинка JPG/PNG → квадрат 256×256 JPEG (поворот по EXIF, прозрачность на белом)."""
    image = Image.open(fileobj)
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        image = background
    else:
        image = image.convert("RGB")
    image = ImageOps.fit(image, (AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85, optimize=True)
    return out.getvalue()


def delete_avatar(user):
    if user.avatar:
        user.avatar.delete(save=False)
    user.avatar = None
    user.save(update_fields=["avatar"])


def save_avatar(user, fileobj):
    data = process_avatar(fileobj)
    if user.avatar:
        user.avatar.delete(save=False)
    user.avatar.save(f"{user.pk}-{uuid.uuid4().hex[:8]}.jpg", ContentFile(data), save=False)
    user.save(update_fields=["avatar"])
