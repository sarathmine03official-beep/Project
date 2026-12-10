from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from django.contrib import admin
from healthCare.storage import PersistentMediaCloudinaryStorage
from reports.models import Doctor, Product


def make_test_image(filename='test.png'):
    buf = BytesIO()
    Image.new('RGB', (10, 10), color='blue').save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(filename, buf.read(), content_type='image/png')


class PersistentMediaCloudinaryStorageTests(TestCase):
    def test_build_public_id_preserves_folder_and_respects_max_length(self):
        storage = PersistentMediaCloudinaryStorage()
        long_name = 'media/doctors/' + ('very_long_doctor_portrait_name_' * 4) + '.png'
        public_id = storage._build_public_id(long_name)

        self.assertTrue(public_id.startswith('media/doctors/'))
        self.assertNotIn('.png', public_id)
        self.assertLessEqual(len(public_id), 100)

    def test_save_uses_explicit_public_id_and_builds_cloudinary_url(self):
        storage = PersistentMediaCloudinaryStorage()
        uploaded = make_test_image('Dr. Jane Doe.png')
        # Simulate stream already read during form validation
        uploaded.read()

        captured = {}

        def fake_upload(content, **options):
            captured['bytes'] = content.read()
            captured['options'] = options
            return {'public_id': options['public_id']}

        with patch('cloudinary.uploader.upload', side_effect=fake_upload):
            saved_name = storage._save('doctors/Dr. Jane Doe.png', uploaded)

        self.assertTrue(saved_name.startswith('media/doctors/dr-jane-doe_'))
        self.assertGreater(len(captured['bytes']), 0)
        self.assertEqual(captured['options']['public_id'], saved_name)
        self.assertNotIn('folder', captured['options'])
        self.assertIn('/image/upload/', storage.url(saved_name))
        self.assertTrue(storage.url(saved_name).endswith(saved_name))


@override_settings(
    STORAGES={
        'default': {'BACKEND': 'healthCare.storage.PersistentMediaCloudinaryStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
)
class AdminDoctorProductUploadTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username='admin_tester',
            email='admin@example.com',
            password='strong-password-123',
        )
        self.client.force_login(self.admin_user)

    def test_admin_add_doctor_and_product_save_and_render_urls(self):
        def fake_upload(content, **options):
            return {'public_id': options['public_id']}

        with patch('cloudinary.uploader.upload', side_effect=fake_upload):
            doc_resp = self.client.post(
                reverse('admin:reports_doctor_add'),
                data={
                    'name': 'Dr. Priya',
                    'specialization': 'Cardiology',
                    'experience': '10',
                    'hospital': 'City Hospital',
                    'image': make_test_image('priya.png'),
                },
            )
            prod_resp = self.client.post(
                reverse('admin:reports_product_add'),
                data={
                    'name': 'Pulse Oximeter',
                    'description': 'Digital fingertip oximeter',
                    'price': '1299.00',
                    'category': 'Devices',
                    'stock': '15',
                    'image': make_test_image('oximeter.png'),
                },
            )

        self.assertEqual(doc_resp.status_code, 302)
        self.assertEqual(prod_resp.status_code, 302)

        doctor = Doctor.objects.get(name='Dr. Priya')
        product = Product.objects.get(name='Pulse Oximeter')

        self.assertTrue(doctor.image.name.startswith('media/doctors/priya_'))
        self.assertTrue(product.image.name.startswith('media/products/oximeter_'))
        self.assertIn(doctor.image.name, doctor.image.url)
        self.assertIn(product.image.name, product.image.url)

        doctors_page = self.client.get(reverse('doctor_list'))
        products_page = self.client.get(reverse('product_list'))

        self.assertEqual(doctors_page.status_code, 200)
        self.assertEqual(products_page.status_code, 200)
        self.assertContains(doctors_page, doctor.image.url)
        self.assertContains(products_page, product.image.url)

        doctor_admin = admin.site._registry[Doctor]
        product_admin = admin.site._registry[Product]
        self.assertIn(doctor.image.url, doctor_admin.image_preview(doctor))
        self.assertIn(product.image.url, product_admin.image_preview(product))
