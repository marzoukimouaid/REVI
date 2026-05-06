from flask import Blueprint, jsonify, request, redirect, current_app
from flask_jwt_extended import create_access_token, create_refresh_token, get_jwt_identity, jwt_required, get_jwt, decode_token
from flask_jwt_extended import set_access_cookies, set_refresh_cookies, unset_jwt_cookies
from tools.models import User, TokenBlocklist
from tools.database import jwt, db
import requests
import os
from urllib.parse import urlencode

auth_bp = Blueprint("auth", __name__)


@auth_bp.get("/github/authorize")
def github_authorize():
    """
    Redirects the user to GitHub OAuth consent screen.
    """
    client_id = os.getenv("GITHUB_CLIENT_ID")
    frontend_url = os.getenv("FRONTEND_URL", "http://localhost:5173")

    if not client_id:
        return jsonify({"error": "Missing GITHUB_CLIENT_ID"}), 500

    redirect_uri = f"{frontend_url.rstrip('/')}/login"
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": "read:user repo admin:repo_hook"
    }

    return redirect(f"https://github.com/login/oauth/authorize?{urlencode(params)}")


@jwt.token_in_blocklist_loader
def token_in_blocklist(jwt_header, jwt_data):
    jti = jwt_data["jti"]

    token = TokenBlocklist.query.filter_by(jti=jti).scalar()

    return token is not None


@auth_bp.route("/github/callback", methods=["GET", "POST"])
def github_callback():
    """
    GitHub OAuth callback endpoint.
    Handles both signup and login via GitHub.
    
    - GET: Direct redirect from GitHub with code as query parameter (?code=...)
    - POST: Frontend sends code in JSON body ({"code": "..."})
    """
    try:
        # Get code from either query parameter (GitHub redirect) or JSON body (frontend)
        code = request.args.get("code") or (request.get_json() or {}).get("code")
        
        if not code:
            return jsonify({"error": "Missing authorization code"}), 400
        
        # Exchange code for access token
        token_response = requests.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            json={
                "client_id": os.getenv("GITHUB_CLIENT_ID"),
                "client_secret": os.getenv("GITHUB_CLIENT_SECRET"),
                "code": code,
            }
        )
        
        token_data = token_response.json()
        
        if "error" in token_data:
            return jsonify({"error": f"GitHub auth failed: {token_data.get('error_description')}"}), 401
        
        access_token = token_data.get("access_token")
        
        # Get user info from GitHub
        user_response = requests.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"token {access_token}",
                "Accept": "application/json"
            }
        )
        
        github_user_data = user_response.json()
        github_user_id = github_user_data.get("id")
        github_username = github_user_data.get("login")
        github_email = github_user_data.get("email")
        
        if not github_user_id or not github_username:
            return jsonify({"error": "Could not retrieve GitHub user info"}), 400
        
        # Check if user exists by github_user_id
        user = User.query.filter_by(github_user_id=github_user_id).first()
        
        # If not found, check by email
        if not user and github_email:
            user = User.query.filter_by(email=github_email).first()
        
        # If still not found, create new user (signup)
        if not user:
            user = User(
                username=github_username,
                email=github_email,
                github_user_id=github_user_id,
                github_access_token=access_token
            )
            db.session.add(user)
            db.session.commit()
            is_new_user = True
        else:
            # Existing user (login) - update GitHub credentials
            user.github_user_id = github_user_id
            user.github_access_token = access_token
            db.session.commit()
            is_new_user = False
        
        # Generate JWT tokens with additional claims
        access_token_jwt = create_access_token(
            identity=user.username,
            additional_claims={
                "github_user_id": user.github_user_id,
                "github_installation_id": user.github_installation_id,
                "github_access_token": user.github_access_token,
            }
        )
        refresh_token_jwt = create_refresh_token(identity=user.username)
        
        response = jsonify({
            "message": "Authentication successful",
            "access_token": access_token_jwt,
            "refresh_token": refresh_token_jwt,
            "github_user_id": github_user_id,
            "username": user.username,
            "is_new_user": is_new_user
        })

        set_access_cookies(response, access_token_jwt)
        set_refresh_cookies(response, refresh_token_jwt)
        return response, 200
        
    except Exception as e:
        return jsonify({"error": f"GitHub authentication failed: {str(e)}"}), 500


@auth_bp.post("/refresh")
@jwt_required(refresh=True)
def get_new_refresh_token():
    identity = get_jwt_identity()
    new_access_token = create_access_token(identity=identity)
    response = jsonify({
        "access_token": new_access_token
    })
    set_access_cookies(response, new_access_token)
    return response


@auth_bp.post("/logout")
@jwt_required(verify_type=True)
def logout_user():
    jwt_data = get_jwt()
    jti = jwt_data["jti"]
    token_type = jwt_data["type"]
    token_blocked = TokenBlocklist(jti=jti)
    token_blocked.save()
    # Also attempt to revoke refresh token if present in cookies
    try:
        refresh_cookie_name = current_app.config.get("JWT_REFRESH_COOKIE_NAME", "refresh_token_cookie")
        refresh_token = request.cookies.get(refresh_cookie_name)
        if refresh_token:
            try:
                decoded = decode_token(refresh_token)
                refresh_jti = decoded.get("jti")
                if refresh_jti:
                    TokenBlocklist(jti=refresh_jti).save()
            except Exception:
                # ignore invalid/expired refresh token decode issues
                pass
    except Exception:
        pass

    response = jsonify({"msg": f"user logged out successfully, {token_type} token revoked successfully"})
    unset_jwt_cookies(response)
    return response, 200