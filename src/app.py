from flask import Flask
from flask_cors import CORS
from tools.database import db, jwt
from dotenv import load_dotenv
from pathlib import Path
from blueprints.auth import auth_bp
from blueprints.github import github_bp
from blueprints.users import users_bp

app = Flask(__name__)
load_dotenv(Path(__file__).parent.parent / ".env")
app.config.from_prefixed_env()


def env_bool(value, default=False):
    if value is None:
        return default
    return str(value).lower() in {"1", "true", "yes", "on"}


app.config["JWT_TOKEN_LOCATION"] = ["headers", "cookies"]
app.config["JWT_COOKIE_SECURE"] = env_bool(app.config.get("JWT_COOKIE_SECURE"), False)
app.config["JWT_COOKIE_SAMESITE"] = app.config.get("JWT_COOKIE_SAMESITE", "Lax")
app.config["JWT_COOKIE_CSRF_PROTECT"] = env_bool(
    app.config.get("JWT_COOKIE_CSRF_PROTECT"), False
)

frontend_url = app.config.get("FRONTEND_URL", "http://localhost:5173")
CORS(
    app,
    resources={r"/*": {"origins": [frontend_url]}},
    supports_credentials=True,
    allow_headers=["Authorization", "Content-Type"],
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
)
db.init_app(app)
jwt.init_app(app)

with app.app_context():
    db.create_all()


app.register_blueprint(auth_bp, url_prefix="/auth")
app.register_blueprint(github_bp)
app.register_blueprint(users_bp, url_prefix="/users")






if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)