"""Real byte boundaries for each shared upload validator."""

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from academy.storage import validate_photo_upload, validate_tournament_document
from accounts.validators import MOBILE_COACH_LICENSE_MAX_BYTES, validate_coach_license_upload
from config.upload_security import MAX_UPLOAD_BYTES, read_limited_upload
from test_uploads import jpeg_bytes, pdf_bytes

MB = 1024 * 1024


def mobile_license(upload):
    validate_coach_license_upload(upload, max_bytes=MOBILE_COACH_LICENSE_MAX_BYTES)


def padded_pdf(size):
    # Insert whitespace before the cross-reference table, leaving object offsets intact.
    data = pdf_bytes()
    body, tail = data.rsplit(b'startxref\n', 1)
    offset = int(tail.splitlines()[0])
    table = body[offset:] + b'startxref\n'
    end = b'\n%%EOF\n'
    target = size - len(table) - len(end) - len(str(size))
    return body[:offset].ljust(target, b' ') + table + str(target).encode() + end


class UploadBoundaryTests(SimpleTestCase):
    def test_valid_photo_matrix(self):
        self.assertEqual(MAX_UPLOAD_BYTES, 50 * MB)
        for size in (1024, MB, 5 * MB, 10 * MB, 25 * MB, 49 * MB, 50 * MB):
            with self.subTest(size=size):
                image = SimpleUploadedFile('file.jpg', jpeg_bytes().ljust(size, b' '), 'image/jpeg')
                self.assertEqual(validate_photo_upload(image), 'image/jpeg')
                validate_tournament_document(image)
                validate_coach_license_upload(image)
                mobile_license(image)

    def test_exact_pdf_limit(self):
        document = SimpleUploadedFile('file.pdf', padded_pdf(50 * MB), 'application/pdf')
        self.assertEqual(document.size, 50 * MB)
        self.assertEqual(validate_tournament_document(document), 'application/pdf')
        validate_coach_license_upload(document)
        mobile_license(document)

    def test_invalid_sizes_and_misreported_length(self):
        for size in (0, 50 * MB + 1, 51 * MB):
            data = jpeg_bytes().ljust(size, b' ') if size else b''
            upload = SimpleUploadedFile('file.jpg', data, 'image/jpeg')
            for validate in (
                validate_photo_upload,
                validate_tournament_document,
                validate_coach_license_upload,
                mobile_license,
                read_limited_upload,
            ):
                with self.subTest(size=size, validator=validate.__name__):
                    with self.assertRaisesRegex(
                        (ValueError, ValidationError), '50 MB' if size else 'empty'
                    ):
                        validate(upload)
            if size:
                upload.size = 1024
                with self.assertRaisesMessage(ValueError, '50 MB'):
                    read_limited_upload(upload)
