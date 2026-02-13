import os
import datetime
import firebase_admin
from firebase_admin import credentials, firestore, storage


class FirebaseClient:
    """Wrapper for Firebase Firestore and Storage operations."""

    def __init__(self):
        cred_path = os.environ.get("FIREBASE_CREDENTIALS_PATH", "serviceAccountKey.json")
        bucket_name = os.environ.get("FIREBASE_STORAGE_BUCKET")

        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred, {"storageBucket": bucket_name})

        self._db = firestore.client()
        self._bucket = storage.bucket()

    # ── Config ──────────────────────────────────────────────

    def get_config(self):
        """Read the config/settings document. Returns dict with 'period' etc."""
        doc = self._db.collection("config").document("settings").get()
        if doc.exists:
            return doc.to_dict()
        # Create default config if it doesn't exist
        default = {"period": 60, "capturing": True}
        self._db.collection("config").document("settings").set(default)
        return default

    def update_config(self, data):
        """Update fields in config/settings. `data` is a dict, e.g. {'period': 120}."""
        self._db.collection("config").document("settings").update(data)

    # ── History ─────────────────────────────────────────────

    def add_history(self, diagnose, image_url):
        """Add a new entry to the history collection."""
        self._db.collection("history").add({
            "diagnose": diagnose,
            "image": image_url,
            "timestamp": firestore.SERVER_TIMESTAMP,
        })

    def get_history(self, limit=20):
        """Fetch recent history entries ordered by timestamp descending."""
        docs = (
            self._db.collection("history")
            .order_by("timestamp", direction=firestore.Query.DESCENDING)
            .limit(limit)
            .stream()
        )
        results = []
        for doc in docs:
            entry = doc.to_dict()
            # Convert Firestore timestamp to ISO string for JSON serialization
            ts = entry.get("timestamp")
            if ts:
                entry["timestamp"] = ts.isoformat()
            else:
                entry["timestamp"] = None
            entry["id"] = doc.id
            results.append(entry)
        return results

    # ── Storage ─────────────────────────────────────────────

    def upload_image(self, image_bytes, filename=None):
        """Upload JPEG bytes to Firebase Storage and return the public URL."""
        if filename is None:
            now = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"captures/{now}.jpg"

        blob = self._bucket.blob(filename)
        blob.upload_from_string(image_bytes, content_type="image/jpeg")
        blob.make_public()
        return blob.public_url
