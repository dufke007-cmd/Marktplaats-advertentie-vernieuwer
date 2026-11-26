import io

from PIL import Image

from mpreposter.photos import hamming

from conftest import jpeg_bytes


def test_same_photo_is_stored_once(archive):
    data = jpeg_bytes(1)
    a = archive.photos.add_bytes(data)
    b = archive.photos.add_bytes(data)
    assert a.id == b.id
    assert len(archive.db.all_photos()) == 1
    assert archive.photos.path_for(a).read_bytes() == data  # origineel ongewijzigd bewaard
    assert (a.width, a.height) == (900, 1600)
    assert archive.photos.thumbnail_for(a).exists()


def test_resized_copy_is_recognised_as_duplicate(archive):
    original = archive.photos.add_bytes(jpeg_bytes(2))
    img = Image.open(io.BytesIO(jpeg_bytes(2))).resize((450, 800))
    buffer = io.BytesIO()
    img.save(buffer, "JPEG", quality=70)
    smaller = archive.photos.add_bytes(buffer.getvalue())
    other = archive.photos.add_bytes(jpeg_bytes(3))
    assert smaller.id != original.id
    similar = [p.id for p, _ in archive.photos.find_similar(original)]
    assert smaller.id in similar
    assert other.id not in similar
    assert hamming(original.dhash, other.dhash) > 6


def test_upload_copy_has_no_exif_or_gps(archive, tmp_path):
    photo = archive.photos.add_bytes(jpeg_bytes(4, exif_gps=True))
    with Image.open(archive.photos.path_for(photo)) as img:
        assert img.getexif()  # origineel heeft wél EXIF
    target = archive.photos.export_for_upload(photo, tmp_path / "01.jpg")
    with Image.open(target) as img:
        assert not img.getexif()
        assert img.size == (900, 1600)


def test_invalid_file_is_rejected(archive):
    import pytest
    from mpreposter.photos import PhotoError
    with pytest.raises(PhotoError):
        archive.photos.add_bytes(b"geen foto")
