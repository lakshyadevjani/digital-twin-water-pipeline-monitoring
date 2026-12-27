"""Explicit, local-only Firebase adapter. Importing this module never connects."""
from pathlib import Path
import os


def connect_firestore():
    key_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not key_path or not Path(key_path).is_file():
        raise RuntimeError("Set GOOGLE_APPLICATION_CREDENTIALS to a private service-account JSON file outside the repository.")
    import firebase_admin
    from firebase_admin import credentials, firestore
    try:
        firebase_admin.get_app()
    except ValueError:
        firebase_admin.initialize_app(credentials.Certificate(key_path))
    return firestore.client()
