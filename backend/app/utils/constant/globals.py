from enum import Enum as PythonEnum

class UserRole(str, PythonEnum):
    STUDENT = "Student"
    FACULTY = "Faculty"
    ADMIN = "Admin"


class MediaType(str, PythonEnum):
    DOCUMENT = "document"
    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"


MEDIA_TYPE_BY_EXT: dict[str, MediaType] = {
    ".mp4": MediaType.VIDEO, ".webm": MediaType.VIDEO, ".mov": MediaType.VIDEO,
    ".avi": MediaType.VIDEO, ".mkv": MediaType.VIDEO, ".ogv": MediaType.VIDEO,
    ".mp3": MediaType.AUDIO, ".wav": MediaType.AUDIO, ".ogg": MediaType.AUDIO,
    ".flac": MediaType.AUDIO, ".aac": MediaType.AUDIO, ".m4a": MediaType.AUDIO,
    ".jpg": MediaType.IMAGE, ".jpeg": MediaType.IMAGE, ".png": MediaType.IMAGE,
    ".gif": MediaType.IMAGE, ".webp": MediaType.IMAGE, ".svg": MediaType.IMAGE,
    ".bmp": MediaType.IMAGE,
}

MIME_BY_EXT: dict[str, str] = {
    ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
    ".avi": "video/x-msvideo", ".mkv": "video/x-matroska", ".ogv": "video/ogg",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg",
    ".flac": "audio/flac", ".aac": "audio/aac", ".m4a": "audio/mp4",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml",
    ".bmp": "image/bmp", ".pdf": "application/pdf",
}


def detect_media_type(filename: str) -> MediaType:
    from pathlib import Path
    ext = Path(filename).suffix.lower()
    return MEDIA_TYPE_BY_EXT.get(ext, MediaType.DOCUMENT)


def get_mime_type(filename: str) -> str:
    from pathlib import Path
    ext = Path(filename).suffix.lower()
    return MIME_BY_EXT.get(ext, "application/octet-stream")

