"""Supabase Storage helper for player and coach profile photos.

The Flutter app never talks to Supabase — Django uploads with the service key
(server-only) and hands the client a short-lived signed URL. We call the
Storage REST API directly with httpx rather than pulling the full supabase-py
SDK for two endpoints.

Every function degrades gracefully when Supabase env vars are unset (local
dev / tests): uploads raise a clear error, signed-URL generation returns None
so `photoUrl` is simply null and the client shows its avatar fallback.
"""

import os
from contextlib import contextmanager
from uuid import uuid4

import httpx
from django.conf import settings
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction

from config.upload_security import (
    MAX_UPLOAD_BYTES,
    read_limited_upload,
    sanitize_document,
    sanitize_image,
)

_TIMEOUT = 10.0
_UPLOAD_TIMEOUT = 120.0
MAX_PHOTO_BYTES = MAX_UPLOAD_BYTES
ALLOWED_PHOTO_TYPES = frozenset({'image/jpeg', 'image/png', 'image/webp'})
MAX_TOURNAMENT_DOCUMENT_BYTES = MAX_UPLOAD_BYTES
ALLOWED_TOURNAMENT_DOCUMENT_TYPES = frozenset(
    {
        'application/pdf',
        'image/jpeg',
        'image/png',
    }
)


def _config():
    """Reads the environment settings required by this storage backend."""
    url = os.environ.get('SUPABASE_URL')
    key = os.environ.get('SUPABASE_SERVICE_KEY')
    bucket = os.environ.get('SUPABASE_PHOTO_BUCKET', 'player-photos')
    return url, key, bucket


def is_configured():
    """Checks whether the storage credentials required for uploads are present."""
    url, key, _ = _config()
    return bool(url and key)


def _auth_headers(key):
    """Build Storage API headers for supported server-side Supabase keys.

    Current ``sb_secret_`` keys are opaque values and must be sent through
    ``apikey`` rather than parsed as bearer JWTs. Legacy service-role keys are
    JWTs; sending them in both headers preserves the authenticated service-role
    context while satisfying the API gateway. A publishable key is never an
    acceptable substitute for the backend-only service credential.
    """
    if key.startswith('sb_secret_'):
        return {'apikey': key}
    if key.count('.') == 2:
        return {'apikey': key, 'Authorization': f'Bearer {key}'}
    raise RuntimeError('SUPABASE_SERVICE_KEY must be an sb_secret_ key or legacy service-role JWT.')


@contextmanager
def replace_upload(new_path, delete):
    """Keep old objects until commit and discard a new object if saving fails."""

    def retire(old_path):
        if old_path and old_path != new_path:
            transaction.on_commit(lambda: delete(old_path), robust=True)

    try:
        with transaction.atomic():
            yield retire
    except Exception:
        delete(new_path)
        raise


def validate_photo_upload(upload):
    """Fully decode a photo and reject malformed or disguised content."""
    content_type = (getattr(upload, 'content_type', '') or '').lower()
    if content_type not in ALLOWED_PHOTO_TYPES:
        raise ValueError('Only JPEG, PNG, and WebP photos are allowed.')
    content = read_limited_upload(upload)
    sanitize_image(content, content_type)
    return content_type


def sanitized_photo_bytes(upload, content_type):
    """Reads a bounded image upload and sanitizes it before storage."""
    return sanitize_image(read_limited_upload(upload), content_type)


def upload_photo(user_id, content, content_type='image/jpeg'):
    """Upload photo bytes for a user; return the storage object path.

    Each version has its own key so failed replacements leave the old file intact.
    """
    url, key, bucket = _config()
    if not (url and key):
        raise RuntimeError(
            'Supabase Storage is not configured (SUPABASE_URL / SUPABASE_SERVICE_KEY unset).'
        )
    ext = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp'}.get(content_type, 'jpg')
    path = f'{user_id}-{uuid4().hex}.{ext}'
    endpoint = f'{url}/storage/v1/object/{bucket}/{path}'
    try:
        headers = _auth_headers(key)
        headers.update(
            {
                'Content-Type': content_type,
                'x-upsert': 'false',
            }
        )
        resp = httpx.post(
            endpoint,
            content=content,
            headers=headers,
            timeout=_UPLOAD_TIMEOUT,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise RuntimeError('Profile photo storage is temporarily unavailable.') from exc
    return f'{bucket}/{path}'


def delete_photo(photo_path):
    """Best-effort deletion for an obsolete object after replacement."""
    if not photo_path:
        return False
    url, key, _ = _config()
    if not (url and key):
        return False
    bucket, separator, obj = photo_path.partition('/')
    if not separator or not bucket or not obj:
        return False
    try:
        response = httpx.request(
            'DELETE',
            f'{url}/storage/v1/object/{bucket}',
            json={'prefixes': [obj]},
            headers=_auth_headers(key),
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def signed_photo_url(photo_path, expires=3600):
    """Return a signed URL for `photo_path` ("<bucket>/<object>"), or None when
    Supabase is unconfigured or the request fails (client falls back to the
    avatar initial)."""
    if not photo_path:
        return None
    cache_key = f'photo-signed-url:{expires}:{photo_path}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    url, key, _ = _config()
    if not (url and key):
        return None
    try:
        bucket, _, obj = photo_path.partition('/')
        endpoint = f'{url}/storage/v1/object/sign/{bucket}/{obj}'
        resp = httpx.post(
            endpoint,
            json={'expiresIn': expires},
            headers=_auth_headers(key),
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        signed = resp.json().get('signedURL') or resp.json().get('signedUrl')
        result = f'{url}/storage/v1{signed}' if signed else None
        if result:
            cache.set(cache_key, result, timeout=max(1, expires - 60))
        return result
    except Exception:
        return None


def invalidate_signed_photo_url(photo_path, expires=3600):
    """Discard a cached signed URL after replacing its storage object."""
    if photo_path:
        cache.delete(f'photo-signed-url:{expires}:{photo_path}')


def _tournament_config():
    """Reads the storage configuration used for tournament documents."""
    return (
        os.environ.get('SUPABASE_URL'),
        os.environ.get('SUPABASE_SERVICE_KEY'),
        os.environ.get('SUPABASE_SCHEDULE_BUCKET', 'tournament-schedules'),
    )


def validate_tournament_document(upload):
    """Fully parse a tournament PDF/image and reject active content."""
    content_type = (getattr(upload, 'content_type', '') or '').lower()
    if content_type not in ALLOWED_TOURNAMENT_DOCUMENT_TYPES:
        raise ValueError('Only PDF, JPEG, and PNG schedules are allowed.')
    sanitize_document(read_limited_upload(upload), content_type)
    return content_type


def sanitized_tournament_document_bytes(upload, content_type):
    """Reads a bounded tournament document and sanitizes its content."""
    return sanitize_document(read_limited_upload(upload), content_type)


def upload_tournament_document(club_id, schedule_id, content, content_type):
    """Store one schedule document, using Supabase or the local fallback."""
    extension = {
        'application/pdf': 'pdf',
        'image/jpeg': 'jpg',
        'image/png': 'png',
    }[content_type]
    object_name = f'{club_id}/{schedule_id}-{uuid4().hex}.{extension}'
    url, key, bucket = _tournament_config()
    if not (url and key):
        if not (settings.DEBUG or getattr(settings, 'TESTING', False)):
            raise RuntimeError('Supabase tournament-schedule storage is not configured.')
        local_name = f'tournament-schedules/{object_name}'
        saved = default_storage.save(local_name, ContentFile(content))
        return f'local/{saved}'

    endpoint = f'{url}/storage/v1/object/{bucket}/{object_name}'
    try:
        headers = _auth_headers(key)
        headers.update(
            {
                'Content-Type': content_type,
                'Content-Disposition': 'attachment',
                'x-upsert': 'false',
            }
        )
        response = httpx.post(
            endpoint,
            content=content,
            headers=headers,
            timeout=_UPLOAD_TIMEOUT,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RuntimeError('Tournament schedule storage is temporarily unavailable.') from exc
    return f'{bucket}/{object_name}'


def delete_tournament_document(document_path):
    """Deletes a tournament document from its configured local or remote storage."""
    if not document_path:
        return False
    if document_path.startswith('local/'):
        local_name = document_path.removeprefix('local/')
        if default_storage.exists(local_name):
            default_storage.delete(local_name)
            return True
        return False
    url, key, _ = _tournament_config()
    if not (url and key):
        return False
    bucket, separator, obj = document_path.partition('/')
    if not separator or not bucket or not obj:
        return False
    try:
        response = httpx.request(
            'DELETE',
            f'{url}/storage/v1/object/{bucket}',
            json={'prefixes': [obj]},
            headers=_auth_headers(key),
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def signed_tournament_document_url(document_path, expires=900):
    """Return an authorized short-lived URL without exposing service keys."""
    if not document_path:
        return None
    if document_path.startswith('local/'):
        if not (settings.DEBUG or getattr(settings, 'TESTING', False)):
            return None
        return default_storage.url(document_path.removeprefix('local/'))
    cache_key = f'tournament-signed-url:{expires}:{document_path}'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached
    url, key, _ = _tournament_config()
    if not (url and key):
        return None
    try:
        bucket, _, obj = document_path.partition('/')
        response = httpx.post(
            f'{url}/storage/v1/object/sign/{bucket}/{obj}',
            json={'expiresIn': expires},
            headers=_auth_headers(key),
            timeout=_TIMEOUT,
        )
        response.raise_for_status()
        signed = response.json().get('signedURL') or response.json().get('signedUrl')
        result = f'{url}/storage/v1{signed}' if signed else None
        if result:
            cache.set(cache_key, result, timeout=max(1, expires - 60))
        return result
    except Exception:
        return None


def invalidate_signed_tournament_document_url(document_path, expires=900):
    """Clears the cached signed URL after a tournament document changes."""
    if document_path:
        cache.delete(f'tournament-signed-url:{expires}:{document_path}')
