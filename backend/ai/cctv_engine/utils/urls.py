"""Convert absolute engine paths into web-served URLs."""
from __future__ import annotations

import os
from typing import Optional

from backend.config.config import settings


def static_url(abs_path: Optional[str]) -> Optional[str]:
    """Convert an absolute frame/face path into the served /static/cctv URL."""
    if not abs_path:
        return None
    output_root = os.path.abspath(settings.CCTV_OUTPUT_DIR)
    norm = os.path.normpath(abs_path)
    if norm.startswith(output_root):
        rel = os.path.relpath(norm, output_root).replace("\\", "/")
        return f"{settings.CCTV_OUTPUT_PREFIX}/{rel}"
    return None