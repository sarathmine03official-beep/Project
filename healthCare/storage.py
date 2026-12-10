import posixpath
import uuid

import cloudinary
import cloudinary.uploader
from cloudinary_storage.storage import MediaCloudinaryStorage, RESOURCE_TYPES
from django.core.files.uploadedfile import UploadedFile
from django.utils.text import slugify


class PersistentMediaCloudinaryStorage(MediaCloudinaryStorage):
    """
    Media storage backend that preserves folder prefixes in Cloudinary public_id
    under both Fixed Folder Mode and Dynamic Folder Mode, and keeps names within
    Django ImageField's default max_length=100.
    """

    def _build_public_id(self, name):
        directory = posixpath.dirname(name)
        filename = posixpath.basename(name)
        stem, ext = posixpath.splitext(filename)
        safe_stem = slugify(stem)[:40] or 'file'
        unique_stem = f'{safe_stem}_{uuid.uuid4().hex[:8]}'

        if self._get_resource_type(name) == RESOURCE_TYPES['RAW'] and ext:
            unique_stem = f'{unique_stem}{ext.lower()}'

        return posixpath.join(directory, unique_stem) if directory else unique_stem

    def _upload(self, name, content):
        options = {
            'public_id': self._build_public_id(name),
            'resource_type': self._get_resource_type(name),
            'tags': self.TAG,
            'overwrite': False,
        }
        return cloudinary.uploader.upload(content, **options)

    def _save(self, name, content):
        name = self._normalise_name(name)
        name = self._prepend_prefix(name)
        if hasattr(content, 'seek'):
            try:
                content.seek(0)
            except Exception:
                pass
        content = UploadedFile(content, name)
        response = self._upload(name, content)
        return response['public_id']

    def _get_url(self, name):
        if name and name.startswith(('http://', 'https://')):
            return name
        return super()._get_url(name)
