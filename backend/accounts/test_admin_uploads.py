from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from test_uploads import jpeg_bytes

from .admin import ClubAdminForm
from .models import Club
from .serializers import AdminClubSerializer


class AdminLicenseTests(TestCase):
    def test_admin_surfaces_only_persist_reencoded_license(self):
        club = Club.objects.create(name='License Club', slug='license')

        def upload():
            return SimpleUploadedFile(
                'license.jpg', jpeg_bytes() + b'unneeded trailing data', 'image/jpeg'
            )

        serializer = AdminClubSerializer(club, data={'coach_license': upload()}, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        form = ClubAdminForm(
            data={'name': club.name, 'slug': club.slug},
            files={'coach_license': upload()},
            instance=club,
        )
        form.is_valid()
        for surface, data in [('api', serializer.validated_data), ('site', form.cleaned_data)]:
            with self.subTest(surface=surface):
                content = data['coach_license'].read()
                self.assertTrue(content.startswith(b'\xff\xd8'))
                self.assertNotIn(b'unneeded trailing data', content)
