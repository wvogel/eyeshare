"""On-the-fly ZIP streaming.

Members are read and compressed chunk by chunk while the response is already
being written to the client — nothing is staged in a temp file or held in
memory first. Peak memory is one chunk plus the archive's own bookkeeping,
regardless of how large the folder is.
"""

from __future__ import annotations

import os
import stat as stat_module
import time
import zipfile
from collections.abc import Iterable, Iterator

CHUNK_SIZE = 256 * 1024

# Deflating an already-compressed payload costs CPU for ~zero gain and would
# throttle the stream, so those members are stored verbatim instead.
PRECOMPRESSED_EXTENSIONS = frozenset({
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".avif",
    ".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm",
    ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac",
    ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar",
})

# Anything at or above this needs ZIP64 headers for the member.
_ZIP64_LIMIT = 2**32 - 1


class _StreamBuffer:
    """Write sink for `zipfile` that hands out bytes as soon as they are written.

    `zipfile` needs `tell()` but copes without `seek()`: when seeking fails it
    switches to data descriptors, writing each member's CRC and sizes *after*
    its payload. That is precisely what makes the archive streamable — nothing
    has to be known up front.
    """

    def __init__(self) -> None:
        self._data = bytearray()
        self._offset = 0

    def write(self, data: bytes) -> int:
        self._data += data
        self._offset += len(data)
        return len(data)

    def tell(self) -> int:
        return self._offset

    def flush(self) -> None:
        pass

    def seekable(self) -> bool:
        return False

    def seek(self, *_args: object, **_kwargs: object) -> int:
        raise OSError("stream is not seekable")

    def drain(self) -> bytes:
        data = bytes(self._data)
        self._data.clear()
        return data


def _compress_type(name: str) -> int:
    ext = os.path.splitext(name)[1].lower()
    return zipfile.ZIP_STORED if ext in PRECOMPRESSED_EXTENSIONS else zipfile.ZIP_DEFLATED


def _zip_info(arcname: str, st: os.stat_result) -> zipfile.ZipInfo:
    # ZIP timestamps start at 1980; older mtimes would raise on write.
    date_time = time.localtime(st.st_mtime)[:6]
    if date_time[0] < 1980:
        date_time = (1980, 1, 1, 0, 0, 0)
    info = zipfile.ZipInfo(arcname.replace(os.sep, "/"), date_time=date_time)
    info.compress_type = _compress_type(arcname)
    info.file_size = st.st_size
    info.external_attr = 0o644 << 16
    return info


def stream_zip(members: Iterable[tuple[str, str]]) -> Iterator[bytes]:
    """Yield a ZIP archive of `(absolute path, name inside the archive)` pairs.

    Members that vanish or turn unreadable between listing and streaming are
    skipped: the download is already in flight, so failing it wholesale would
    lose everything that came before.
    """
    buffer = _StreamBuffer()
    with zipfile.ZipFile(buffer, "w", allowZip64=True) as archive:
        for abs_path, arcname in members:
            try:
                st = os.stat(abs_path)
            except OSError:
                continue
            if not stat_module.S_ISREG(st.st_mode):
                continue

            info = _zip_info(arcname, st)
            try:
                source = open(abs_path, "rb")  # noqa: SIM115 — closed in the finally below
            except OSError:
                continue
            try:
                with archive.open(info, "w", force_zip64=st.st_size > _ZIP64_LIMIT) as dest:
                    while True:
                        chunk = source.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        dest.write(chunk)
                        data = buffer.drain()
                        if data:
                            yield data
            finally:
                source.close()

            data = buffer.drain()
            if data:
                yield data

    # Central directory, written by ZipFile.close() on leaving the block.
    yield buffer.drain()
