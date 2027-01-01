"""Gets and keeps the pictures that show in place of an icon."""

from collections.abc import Iterable
from io import BytesIO
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from PIL import Image as Picture, ImageOps

from homeassistant.components import image
from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.components.media_player.const import DATA_COMPONENT
from homeassistant.const import ATTR_ENTITY_PICTURE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CAMERA_TIMEOUT_SECONDS

_LARGEST = (960, 960)
_MOST_PIXELS = 50_000_000
_MOST_BYTES = 20_000_000
# Where Home Assistant keeps what someone uploaded, such as the photo of a person.
_UPLOADED = re.compile(r"/api/image/serve/([0-9A-Za-z_-]+)/[^/]+")
_LOCAL = "/local/"


async def async_entity_picture(hass: HomeAssistant, entity_id: str) -> bytes:
    """Return the photo of a person, the cover of what plays, or an image."""
    domain = entity_id.partition(".")[0]
    if domain == image.DOMAIN:
        found = await image.async_get_image(hass, entity_id, CAMERA_TIMEOUT_SECONDS)
        return found.content
    if domain == MEDIA_PLAYER_DOMAIN and (
        player := hass.data[DATA_COMPONENT].get_entity(entity_id)
    ):
        data, _ = await player.async_get_media_image()
        if data:
            return data
    state = hass.states.get(entity_id)
    address = state and state.attributes.get(ATTR_ENTITY_PICTURE)
    if not address:
        raise ValueError("It has no picture")
    parts = urlsplit(address)
    if parts.scheme in ("http", "https"):
        return await _async_download(hass, address)
    path = unquote(parts.path)
    if uploaded := _UPLOADED.fullmatch(path):
        folder, name = Path(hass.config.path("image")), f"{uploaded[1]}/original"
    elif path.startswith(_LOCAL):
        folder, name = Path(hass.config.path("www")), path.removeprefix(_LOCAL)
    else:
        raise ValueError("Its picture is not a file")
    return await hass.async_add_executor_job(_read, folder, name)


def _read(folder: Path, name: str) -> bytes:
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("Its picture is outside the folder for pictures")
    if path.stat().st_size > _MOST_BYTES:
        raise ValueError("The picture is too large")
    return path.read_bytes()


async def _async_download(hass: HomeAssistant, address: str) -> bytes:
    async with async_get_clientsession(hass).get(address) as response:
        response.raise_for_status()
        data = bytearray()
        async for part in response.content.iter_chunked(65536):
            data += part
            if len(data) > _MOST_BYTES:
                raise ValueError("The picture is too large")
    return bytes(data)


def small_picture(data: bytes) -> bytes:
    """Return a picture no larger than it ever shows."""
    if len(data) > _MOST_BYTES:
        raise ValueError("The picture is too large")
    with Picture.open(BytesIO(data)) as picture:
        if picture.width * picture.height > _MOST_PIXELS:
            raise ValueError(f"The picture is too large: {picture.size}")
        picture.draft("RGB", _LARGEST)
        upright = ImageOps.exif_transpose(picture)
        see_through = upright.has_transparency_data
        upright = upright.convert("RGBA" if see_through else "RGB")
        upright.thumbnail(_LARGEST)
        out = BytesIO()
        upright.save(out, "PNG" if see_through else "JPEG", quality=90)
    return out.getvalue()


def read_picture(folder: Path, key: str) -> bytes | None:
    """Return a picture that was kept, or None if it is gone."""
    try:
        return (folder / key).read_bytes()
    except OSError:
        return None


def remove_pictures(folder: Path, kept: Iterable[str]) -> None:
    """Remove every picture but those in `kept`."""
    if folder.is_dir():
        for path in folder.iterdir():
            if path.name not in kept:
                path.unlink(missing_ok=True)
