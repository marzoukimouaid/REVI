from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, current_user
from tools.models import User
from tools.schemas import UserSchema
from tools.database import jwt




users_bp = Blueprint("users", __name__)


@jwt.user_lookup_loader
def user_lookup_callback(jwt_header, jwt_data):
    identity = jwt_data["sub"]
    return User.query.filter_by(username= identity).one_or_none()


@users_bp.get("/all")
@jwt_required()
def get_all_users():
    page = request.args.get("page", default=1, type=int)
    per_page = request.args.get("per_page", default=1, type=int)

    users = User.query.paginate(
        page = page, 
        per_page = per_page
    )

    result = UserSchema().dump(users, many=True)

    return jsonify({
        "users" : result,

    }), 200


@users_bp.get("/current")
@jwt_required()
def get_current_user():
    return jsonify({"user":  {"username": current_user.username, "email" : current_user.email}}),200



