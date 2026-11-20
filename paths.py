"""Ruta segura para recursos empaquetados y datos modificables por el usuario."""
import os
import sys


def project_root() -> str:
    return os.path.dirname(os.path.abspath(__file__))


def resource_path(rel_path: str) -> str:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = project_root()
    return os.path.abspath(os.path.join(base, rel_path))


def user_data_path(rel_path: str) -> str:
    base = os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False) else project_root()
    path = os.path.abspath(os.path.join(base, rel_path))
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return path
