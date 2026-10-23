import os
import zipfile
from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image

# Configurable size limits (bytes)
DEFAULT_MAX_IMAGE_SIZE = 15 * 1024 * 1024       # 15 MB
DEFAULT_MAX_DOCUMENT_SIZE = 25 * 1024 * 1024    # 25 MB
DEFAULT_MAX_VIDEO_SIZE = 100 * 1024 * 1024      # 100 MB

ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}
ALLOWED_DOCUMENT_EXTENSIONS = {'.pdf', '.doc', '.docx', '.txt', '.csv', '.ppt', '.pptx'}
ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.webm', '.mov', '.mkv'}

OLE_MAGIC = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
EBML_MAGIC = b'\x1a\x45\xdf\xa3'


def format_bytes(bytes_num):
    if not bytes_num:
        return '0 B'
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_num < 1024.0:
            return f"{bytes_num:.1f} {unit}" if unit != 'B' else f"{int(bytes_num)} B"
        bytes_num /= 1024.0
    return f"{bytes_num:.1f} TB"


def validate_image_file(file):
    """
    Validate uploaded image:
    1. Size limit
    2. Allowed extension
    3. Binary header / PIL integrity check
    Returns determined mime_type string.
    """
    max_size = getattr(settings, 'MAX_IMAGE_SIZE', DEFAULT_MAX_IMAGE_SIZE)
    if file.size > max_size:
        raise ValidationError(
            f"Image file is too large ({format_bytes(file.size)}). "
            f"Maximum allowed size is {format_bytes(max_size)}."
        )

    ext = os.path.splitext(file.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed_list = ', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise ValidationError(
            f"Unsupported image format '{ext}'. Allowed image formats: {allowed_list}."
        )

    # Inspect image content using Pillow
    try:
        file.seek(0)
        img = Image.open(file)
        img.verify()
        format_name = (img.format or '').upper()
        if format_name not in {'JPEG', 'PNG', 'WEBP', 'GIF'}:
            raise ValidationError(
                f"File content is not a supported image format (detected {format_name})."
            )
        file.seek(0)
    except Exception as exc:
        file.seek(0)
        if isinstance(exc, ValidationError):
            raise
        raise ValidationError("The uploaded file is not a valid or readable image.")

    mime_map = {
        'JPEG': 'image/jpeg',
        'PNG': 'image/png',
        'WEBP': 'image/webp',
        'GIF': 'image/gif',
    }
    return mime_map.get(format_name, 'image/jpeg')


def validate_document_file(file):
    """
    Validate uploaded document:
    1. Size limit
    2. Allowed extension
    3. Magic bytes / header inspection
    Returns determined mime_type string.
    """
    max_size = getattr(settings, 'MAX_DOCUMENT_SIZE', DEFAULT_MAX_DOCUMENT_SIZE)
    if file.size > max_size:
        raise ValidationError(
            f"Document file is too large ({format_bytes(file.size)}). "
            f"Maximum allowed size is {format_bytes(max_size)}."
        )

    ext = os.path.splitext(file.name)[1].lower()
    if ext not in ALLOWED_DOCUMENT_EXTENSIONS:
        allowed_list = ', '.join(sorted(ALLOWED_DOCUMENT_EXTENSIONS))
        raise ValidationError(
            f"Unsupported document format '{ext}'. Allowed document formats: {allowed_list}."
        )

    file.seek(0)
    header = file.read(4096)
    file.seek(0)

    if ext == '.pdf':
        if not header.startswith(b'%PDF-'):
            raise ValidationError("File has a .pdf extension but is not a valid PDF document.")
        return 'application/pdf'

    elif ext in {'.docx', '.pptx'}:
        try:
            if not zipfile.is_zipfile(file):
                raise ValidationError(f"File has a {ext} extension but is not a valid Office document.")
        except Exception:
            raise ValidationError(f"Corrupted or invalid Office file ({ext}).")
        finally:
            file.seek(0)
        if ext == '.docx':
            return 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        return 'application/vnd.openxmlformats-officedocument.presentationml.presentation'

    elif ext in {'.doc', '.ppt'}:
        if not header.startswith(OLE_MAGIC):
            raise ValidationError(f"File has a {ext} extension but is not a valid binary Office document.")
        if ext == '.doc':
            return 'application/msword'
        return 'application/vnd.ms-powerpoint'

    elif ext in {'.txt', '.csv'}:
        if b'\x00' in header:
            raise ValidationError("Binary file uploaded as plain text document.")
        try:
            header.decode('utf-8')
        except UnicodeDecodeError:
            try:
                header.decode('latin-1')
            except Exception:
                raise ValidationError("Plain text file could not be decoded.")
        return 'text/csv' if ext == '.csv' else 'text/plain'

    return 'application/octet-stream'


def validate_video_file(file):
    """
    Validate uploaded video:
    1. Size limit
    2. Allowed extension
    3. Container header check
    Returns determined mime_type string.
    """
    max_size = getattr(settings, 'MAX_VIDEO_SIZE', DEFAULT_MAX_VIDEO_SIZE)
    if file.size > max_size:
        raise ValidationError(
            f"Video file is too large ({format_bytes(file.size)}). "
            f"Maximum allowed size is {format_bytes(max_size)}."
        )

    ext = os.path.splitext(file.name)[1].lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        allowed_list = ', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))
        raise ValidationError(
            f"Unsupported video format '{ext}'. Allowed video formats: {allowed_list}."
        )

    file.seek(0)
    header = file.read(64)
    file.seek(0)

    if ext in {'.mp4', '.mov'}:
        # ISO Base Media files have 'ftyp' or 'moov' in first 16 bytes
        if b'ftyp' not in header[:16] and b'moov' not in header[:32]:
            raise ValidationError(f"File has a {ext} extension but does not contain a valid MP4/MOV video stream.")
        return 'video/mp4' if ext == '.mp4' else 'video/quicktime'

    elif ext in {'.webm', '.mkv'}:
        if not header.startswith(EBML_MAGIC):
            raise ValidationError(f"File has a {ext} extension but is not a valid WebM/MKV video container.")
        return 'video/webm' if ext == '.webm' else 'video/x-matroska'

    return 'video/mp4'


def validate_content_payload(content_type, file, url=None, note_body=None, is_update=False, existing_file=None):
    """
    Enforces rules:
    - Image content must have an image file (unless already has a file on update).
    - Document content must have an accepted document file.
    - Video content must have an accepted video file (or external reference URL).
    - Note content must not require an uploaded file.
    - Online Reference (link) content must not require an uploaded file but should support URL.
    - Reject invalid combinations.
    """
    has_file = bool(file)
    effective_has_file = has_file or (is_update and bool(existing_file))

    if content_type == 'image':
        if not effective_has_file:
            raise ValidationError({'file': 'Image content requires an uploaded image file.'})
        if has_file:
            return validate_image_file(file)

    elif content_type == 'document':
        if not effective_has_file:
            raise ValidationError({'file': 'Document content requires an uploaded document file.'})
        if has_file:
            return validate_document_file(file)

    elif content_type == 'video':
        # Video can be an uploaded file or external video link (if url provided)
        if not effective_has_file and not url:
            raise ValidationError({'file': 'Video content requires an uploaded video file or a video URL.'})
        if has_file:
            return validate_video_file(file)

    elif content_type == 'note':
        if has_file:
            raise ValidationError({'file': 'Note content does not accept file uploads.'})

    elif content_type == 'link':
        if has_file:
            raise ValidationError({'file': 'Online Reference does not accept file uploads.'})
        if not url:
            raise ValidationError({'url': 'Online Reference requires a valid resource URL.'})

    return None
