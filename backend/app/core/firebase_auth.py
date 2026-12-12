from pathlib import Path
from threading import Lock

import firebase_admin
from firebase_admin import auth, credentials


class FirebaseAuthConfigurationError(RuntimeError):
    """Raised when Firebase Admin credentials are not configured correctly."""


_app_lock = Lock()
_APP_NAME = "ruletrace"


def _get_firebase_app(project_id: str, service_account_path: str):
    path = Path(service_account_path).expanduser()

    if not path.is_file():
        raise FirebaseAuthConfigurationError(
            "Firebase service-account file is missing."
        )

    with _app_lock:
        try:
            app = firebase_admin.get_app(_APP_NAME)
        except ValueError:
            try:
                certificate = credentials.Certificate(str(path))
                app = firebase_admin.initialize_app(
                    certificate,
                    options={"projectId": project_id},
                    name=_APP_NAME,
                )
            except Exception as exc:
                raise FirebaseAuthConfigurationError(
                    "Firebase Admin could not initialize."
                ) from exc

    return app


def verify_firebase_id_token(
    token: str,
    project_id: str,
    service_account_path: str,
) -> dict:
    app = _get_firebase_app(project_id, service_account_path)
    return auth.verify_id_token(token, app=app, check_revoked=True)
