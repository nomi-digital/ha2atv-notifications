"""Pictures that show in place of an icon, and the files they are kept in."""

from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image
from support import pictures


def _bytes(image, kind="PNG"):
    out = BytesIO()
    image.save(out, kind)
    return out.getvalue()


class PicturesTest(unittest.TestCase):
    def test_gets_smaller_and_keeps_its_shape(self):
        small = pictures.small_picture(_bytes(Image.new("RGB", (3000, 1500))))
        with Image.open(BytesIO(small)) as image:
            self.assertEqual(image.size, (960, 480))

    def test_keeps_what_is_see_through(self):
        for image in (Image.new("RGBA", (9, 9)), Image.new("LA", (9, 9))):
            with Image.open(BytesIO(pictures.small_picture(_bytes(image)))) as small:
                self.assertEqual(small.getpixel((4, 4))[3], 0)

    def test_refuses_what_is_too_large(self):
        data = _bytes(Image.new("RGB", (100, 100)))
        for limit in ("_MOST_BYTES", "_MOST_PIXELS"):
            with mock.patch.object(pictures, limit, 50), self.assertRaises(ValueError):
                pictures.small_picture(data)

    def test_reads_only_inside_the_folder(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root, "www")
            folder.mkdir()
            Path(root, "secret").write_bytes(b"secret")
            (folder / "sam.jpg").write_bytes(b"sam")
            (folder / "link").symlink_to(Path(root, "secret"))
            self.assertEqual(pictures._read(folder, "sam.jpg"), b"sam")
            for name in ("../secret", "link", str(Path(root, "secret"))):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    pictures._read(folder, name)

    def test_removes_all_but_those_kept(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("a", "b"):
                Path(root, name).write_bytes(b"x")
            pictures.remove_pictures(Path(root), {"a"})
            self.assertEqual(pictures.read_picture(Path(root), "a"), b"x")
            self.assertIsNone(pictures.read_picture(Path(root), "b"))
