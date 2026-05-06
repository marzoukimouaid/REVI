from flask import Blueprint, Response, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt
from tools.github_webhooks import GithubWebHook, parse_unified_diff
from tools.models import User, PullRequestReview
import requests
import json


github_bp = Blueprint("github", __name__)
github_webhook = GithubWebHook()


@github_bp.post("/webhook")
def handle_webhook():
    print(f"\n=== WEBHOOK RECEIVED ===")
    print(f"Event: {request.headers.get('X-GitHub-Event')}")
    print(f"Delivery: {request.headers.get('X-GitHub-Delivery')}")

    if not github_webhook.verify_signature(request):
        print("✗ Signature verification FAILED")
        return Response(status=403)
    
    print("✓ Signature verification passed")
    
    event_type = request.headers.get("X-GitHub-Event")
    payload = request.json

    if event_type == "installation":
        print("Processing installation event...")
        github_webhook.handle_installation(payload)
    
    elif event_type == "push":
        print("Processing push event...")
        github_webhook.handle_push(payload)

    elif event_type == "pull_request":
        print("Processing pull request event...")
        github_webhook.handle_pull_request(payload)

    print("=== WEBHOOK PROCESSING COMPLETE ===\n")

    return jsonify({"success": "webhook received"}), 200


@github_bp.get("/pull_requests")
@jwt_required()
def get_pull_requests():
    """
    Get all pull requests for the currently logged-in user.
    Returns PRs with file diffs.
    """
    try:
        # Get JWT claims containing GitHub credentials
        jwt_claims = get_jwt()
        github_access_token = jwt_claims.get("github_access_token")
        
        if not github_access_token:
            return jsonify({"error": "GitHub access token not available"}), 401
        
        # Fetch all user's repositories
        repos_response = requests.get(
            "https://api.github.com/user/repos",
            headers={
                "Authorization": f"token {github_access_token}",
                "Accept": "application/vnd.github.v3+json"
            },
            params={"type": "owner", "per_page": 100}
        )
        
        if repos_response.status_code != 200:
            return jsonify({"error": "Failed to fetch repositories"}), 400
        
        repos = repos_response.json()
        all_prs = []
        
        # For each repo, get all open PRs
        for repo in repos:
            repo_prs_response = requests.get(
                f"https://api.github.com/repos/{repo['full_name']}/pulls",
                headers={
                    "Authorization": f"token {github_access_token}",
                    "Accept": "application/vnd.github.v3+json"
                },
                params={"state": "open", "per_page": 100}
            )
            
            if repo_prs_response.status_code != 200:
                continue
            
            prs = repo_prs_response.json()
            
            for pr in prs:
                # Get PR files and diffs
                files_response = requests.get(
                    pr["url"] + "/files",
                    headers={
                        "Authorization": f"token {github_access_token}",
                        "Accept": "application/vnd.github.v3+json"
                    }
                )
                
                files_data = files_response.json() if files_response.status_code == 200 else []

                # Get the unified diff
                diff_response = requests.get(
                    pr["url"],
                    headers={
                        "Authorization": f"token {github_access_token}",
                        "Accept": "application/vnd.github.v3.diff"
                    }
                )

                diff = diff_response.text if diff_response.status_code == 200 else ""

                # Backfill missing per-file patches using the unified diff
                patches_map = parse_unified_diff(diff)
                for f in files_data:
                    if not f.get("patch"):
                        fallback = patches_map.get(f.get("filename", ""))
                        if fallback:
                            f["patch"] = fallback

                all_prs.append({
                    "id": pr["id"],
                    "number": pr["number"],
                    "title": pr["title"],
                    "description": pr["body"],
                    "state": pr["state"],
                    "created_at": pr["created_at"],
                    "updated_at": pr["updated_at"],
                    "author": pr["user"]["login"],
                    "repository": repo["full_name"],
                    "url": pr["html_url"],
                    "files": [
                        {
                            "filename": f["filename"],
                            "status": f["status"],
                            "additions": f["additions"],
                            "deletions": f["deletions"],
                            "patch": f.get("patch", ""),
                        }
                        for f in files_data
                    ],
                    "unified_diff": diff
                })
        
        return jsonify({
            "count": len(all_prs),
            "pull_requests": all_prs
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"Failed to fetch pull requests: {str(e)}"}), 500


@github_bp.get("/pull_requests/history")
@jwt_required()
def get_pull_request_history():
    try:
        jwt_claims = get_jwt()
        github_user_id = jwt_claims.get("github_user_id")

        if not github_user_id:
            return jsonify({"error": "GitHub user ID not available"}), 401

        user = User.query.filter_by(github_user_id=github_user_id).first()
        if not user:
            return jsonify({"error": "User not found"}), 404

        reviews = PullRequestReview.query.filter_by(user_id=user.id).order_by(
            PullRequestReview.created_at.desc()
        )

        result = []
        for review in reviews:
            result.append(
                {
                    "id": review.id,
                    "repository": review.repository,
                    "pr_number": review.pr_number,
                    "pr_title": review.pr_title,
                    "pr_url": review.pr_url,
                    "action": review.action,
                    "status": review.status,
                    "created_at": review.created_at.isoformat(),
                    "agent_outputs": review.get_agent_outputs(),
                }
            )

        return jsonify({"count": len(result), "reviews": result}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to fetch review history: {str(e)}"}), 500


@github_bp.get("/pull_requests/<int:pr_number>")
@jwt_required()
def get_pull_request_detail(pr_number):
    """
    Get detailed information for a specific PR including full diff.
    
    Query params:
    - repo: required, format: "owner/repo"
    """
    try:
        repo = request.args.get("repo")
        
        if not repo:
            return jsonify({"error": "Missing 'repo' query parameter (format: owner/repo)"}), 400
        
        # Get JWT claims containing GitHub credentials
        jwt_claims = get_jwt()
        github_access_token = jwt_claims.get("github_access_token")
        
        if not github_access_token:
            return jsonify({"error": "GitHub access token not available"}), 401
        
        # Fetch PR details
        pr_response = requests.get(
            f"https://api.github.com/repos/{repo}/pulls/{pr_number}",
            headers={
                "Authorization": f"token {github_access_token}",
                "Accept": "application/vnd.github.v3+json"
            }
        )
        
        if pr_response.status_code == 404:
            return jsonify({"error": "Pull request not found"}), 404
        
        if pr_response.status_code != 200:
            return jsonify({"error": "Failed to fetch pull request"}), 400
        
        pr = pr_response.json()
        
        # Get PR files with patches
        files_response = requests.get(
            pr["url"] + "/files",
            headers={
                "Authorization": f"token {github_access_token}",
                "Accept": "application/vnd.github.v3+json"
            }
        )
        
        files_data = files_response.json() if files_response.status_code == 200 else []

        # Get unified diff
        diff_response = requests.get(
            pr["url"],
            headers={
                "Authorization": f"token {github_access_token}",
                "Accept": "application/vnd.github.v3.diff"
            }
        )

        diff = diff_response.text if diff_response.status_code == 200 else ""

        # Backfill missing per-file patches using the unified diff
        patches_map = parse_unified_diff(diff)
        for f in files_data:
            if not f.get("patch"):
                fallback = patches_map.get(f.get("filename", ""))
                if fallback:
                    f["patch"] = fallback
        
        # attempt to include latest agent review/analysis for this PR if available
        analysis = None
        try:
            review = PullRequestReview.query.filter_by(repository=repo, pr_number=pr_number).order_by(
                PullRequestReview.created_at.desc()
            ).first()
            if review:
                agent_outputs = review.get_agent_outputs() or {}
                decision = agent_outputs.get("decision") or {}

                def map_level_to_score(level: str) -> int:
                    if not level:
                        return 0
                    lvl = str(level).lower()
                    if lvl in ("none", "low"):
                        return 20 if lvl == "low" else 0
                    if lvl == "medium":
                        return 60
                    if lvl == "high":
                        return 90
                    try:
                        return int(level)
                    except Exception:
                        return 0

                impact = decision.get("impact_assessment", {})
                analysis = {
                    "verdict": (decision.get("final_decision") or "NEEDS_DISCUSSION").upper(),
                    "scores": {
                        "security": map_level_to_score(impact.get("security")),
                        "quality": map_level_to_score(impact.get("maintainability")),
                        "performance": map_level_to_score(impact.get("performance")),
                        "architecture": map_level_to_score(impact.get("functional")),
                    },
                    "timeline": agent_outputs.get("timeline") or [],
                    "decision": decision,
                    "agent_outputs": agent_outputs.get("agent_outputs") or agent_outputs,
                }
        except Exception:
            analysis = None

        return jsonify({
            "id": pr["id"],
            "number": pr["number"],
            "title": pr["title"],
            "description": pr["body"],
            "state": pr["state"],
            "created_at": pr["created_at"],
            "updated_at": pr["updated_at"],
            "author": pr["user"]["login"],
            "repository": repo,
            "url": pr["html_url"],
            "files": [
                {
                    "filename": f["filename"],
                    "status": f["status"],
                    "additions": f["additions"],
                    "deletions": f["deletions"],
                    "patch": f.get("patch", ""),
                    "raw_url": f["raw_url"],
                    "contents_url": f["contents_url"],
                }
                for f in files_data
            ],
            "unified_diff": diff,
            "commits": pr["commits"],
            "changed_files": pr["changed_files"],
            "additions": pr["additions"],
            "deletions": pr["deletions"],
            "analysis": analysis,
        }), 200
        
    except Exception as e:
        return jsonify({"error": f"Failed to fetch pull request details: {str(e)}"}), 500