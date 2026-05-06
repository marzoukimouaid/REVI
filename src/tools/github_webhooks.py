import hmac
import hashlib
import json
import time
import re
from dotenv import load_dotenv
import os
from tools.models import User, PullRequestReview
from core.orchestrator.orchestrator_graph import build_orchestrator_graph
from core.orchestrator.orchestrator_state import OrchestratorState
import jwt
import requests

# Load environment variables
load_dotenv()


def parse_unified_diff(diff_text: str) -> dict:
    """Parse a unified diff into a mapping of filename -> patch text.

    This is a lightweight parser: it splits the diff on "diff --git"
    boundaries and extracts the filename from the "+++ b/..." or the
    header line. Returns an empty dict for an empty/invalid diff.
    """
    if not diff_text:
        return {}

    patches = {}
    parts = re.split(r"^diff --git ", diff_text, flags=re.MULTILINE)
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # try to find the new filename from the +++ b/ line
        m = re.search(r"^\+\+\+ b/(.+)$", part, flags=re.MULTILINE)
        if m:
            filename = m.group(1).strip()
        else:
            # fallback: extract from the header like "a/path b/path"
            hm = re.match(r"a/(\S+) b/(\S+)", part)
            filename = hm.group(2) if hm else None
        if not filename:
            continue
        # patch content should be the full hunk section for this file
        # include the leading diff header to keep context
        patch_text = part
        patches[filename] = patch_text

    return patches


class GithubWebHook:
    def __init__(self):
        # Load secret fresh each time to ensure it's available
        self.GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")
        if not self.GITHUB_WEBHOOK_SECRET:
            print("WARNING: GITHUB_WEBHOOK_SECRET not found in environment!")
    
    def verify_signature(self, request):
        """
        Verify GitHub webhook signature.
        GitHub sends X-Hub-Signature-256 header with HMAC-SHA256 signature.
        """
        signature_header = request.headers.get("X-Hub-Signature-256")

        if not signature_header:
            print("ERROR: Missing X-Hub-Signature-256 header")
            return False
        
        if not self.GITHUB_WEBHOOK_SECRET:
            print("ERROR: GITHUB_WEBHOOK_SECRET not configured")
            return False
        
        try:
            hash_algorithm, github_signature = signature_header.split("=", 1)
            
            # Create HMAC signature
            secret_bytes = self.GITHUB_WEBHOOK_SECRET.strip().encode("utf-8")
            payload_bytes = request.data

            mac = hmac.new(secret_bytes, msg=payload_bytes, digestmod=hashlib.sha256)
            expected_signature = mac.hexdigest()

            # Compare signatures
            is_valid = hmac.compare_digest(expected_signature, github_signature)
            
            if not is_valid:
                print(f"SIGNATURE MISMATCH!")
                print(f"Expected: {expected_signature}")
                print(f"Got:      {github_signature}")
            
            return is_valid
            
        except Exception as e:
            print(f"ERROR verifying webhook signature: {str(e)}")
            return False
    
    def handle_installation(self, payload):
        """
        Handle GitHub installation webhook event.
        Updates the user with github_user_id and github_installation_id from the webhook.
        Matches users by github_user_id (populated during OAuth) or email as fallback.
        """
        try:
            # Extract GitHub user ID and installation ID from the webhook payload
            github_user_id = payload.get("sender", {}).get("id")
            github_email = payload.get("sender", {}).get("email")
            installation_id = payload.get("installation", {}).get("id")
            action = payload.get("action")
            
            if not github_user_id or not installation_id:
                print("Missing github_user_id or installation_id in webhook payload")
                return False
            
            # Find user by github_user_id first (set during OAuth)
            user = User.query.filter_by(github_user_id=github_user_id).first()
            
            # If not found, try to match by email as fallback
            if not user and github_email:
                user = User.query.filter_by(email=github_email).first()
            
            if not user:
                print(f"No user found with github_user_id: {github_user_id} or email: {github_email}")
                return False
            
            # Update user with installation ID
            user.github_installation_id = installation_id
            user.save()
            
            print(f"User {user.username} updated with installation_id: {installation_id}")
            return True
            
        except Exception as e:
            print(f"Error handling installation webhook: {str(e)}")
            return False

    def handle_push(self, payload):
        print(payload)

    def handle_pull_request(self, payload):
        """
        Handle GitHub pull request webhook event.
        Retrieves PR details, evaluates with orchestrator, and stores review.
        """
        try:
            # Extract basic info from webhook payload
            installation_id = payload.get("installation", {}).get("id")
            pr_data = payload.get("pull_request", {})
            repo_data = payload.get("repository", {})
            action = payload.get("action")
            
            if not installation_id or not pr_data or not repo_data:
                print("Missing installation, PR, or repository data in webhook payload")
                return False
            
            # Find user by installation_id
            user = User.query.filter_by(github_installation_id=installation_id).first()
            
            if not user:
                print(f"No user found for installation {installation_id}")
                return False
            
            if not user.github_access_token:
                print(f"User {user.username} has no GitHub access token")
                return False
            
            # Extract PR and repo info
            pr_number = pr_data.get("number")
            repo_full_name = repo_data.get("full_name")
            pr_url = pr_data.get("url")
            
            print(f"\n{'='*60}")
            print(f"📝 Pull Request Event - Action: {action}")
            print(f"Repository: {repo_full_name}")
            print(f"PR #{pr_number}: {pr_data.get('title')}")
            print(f"Author: {pr_data.get('user', {}).get('login')}")
            print(f"{'='*60}\n")
            
            installation_token = self._get_installation_access_token(installation_id)
            api_token = installation_token or user.github_access_token

            if not api_token:
                print("No GitHub access token available for PR handling")
                return False

            # Fetch PR files with patches
            files_response = requests.get(
                f"{pr_url}/files",
                headers={
                    "Authorization": f"token {api_token}",
                    "Accept": "application/vnd.github.v3+json"
                }
            )
            
            files_data = files_response.json() if files_response.status_code == 200 else []
            
            # Fetch unified diff
            diff_response = requests.get(
                pr_url,
                headers={
                    "Authorization": f"token {api_token}",
                    "Accept": "application/vnd.github.v3.diff"
                }
            )
            
            unified_diff = diff_response.text if diff_response.status_code == 200 else ""

            # Backfill missing per-file patches by parsing the unified diff
            patches_map = parse_unified_diff(unified_diff)

            # If the API didn't include a 'patch' for a file (large or binary),
            # use the portion from the unified diff when available.
            for f in files_data:
                if not f.get("patch"):
                    fallback = patches_map.get(f.get("filename", ""))
                    if fallback:
                        f["patch"] = fallback

            pr_data["_files_data"] = files_data
            
            # Build orchestrator state
            state = OrchestratorState(
                files=[
                    {
                        "filename": f["filename"],
                        "status": f["status"],
                        "additions": str(f["additions"]),
                        "deletions": str(f["deletions"]),
                        "patch": f.get("patch", ""),
                    }
                    for f in files_data
                ],
                pr_metadata={
                    "id": str(pr_data.get("id")),
                    "number": str(pr_number),
                    "title": pr_data.get("title") or "",
                    "summary": pr_data.get("body") or "",
                    "state": pr_data.get("state") or "",
                    "action": action or "",
                    "author": pr_data.get("user", {}).get("login") or "",
                    "repository": repo_full_name or "",
                    "url": pr_data.get("html_url") or "",
                    "created_at": pr_data.get("created_at") or "",
                    "updated_at": pr_data.get("updated_at") or "",
                    "commits": str(pr_data.get("commits") or ""),
                    "changed_files": str(pr_data.get("changed_files") or ""),
                    "additions": str(pr_data.get("additions") or ""),
                    "deletions": str(pr_data.get("deletions") or ""),
                },
            )

            orchestrator = build_orchestrator_graph()
            result_state = orchestrator.invoke(state)
            agent_outputs = result_state.get("agent_outputs", {}) if isinstance(result_state, dict) else result_state.agent_outputs
            routing = result_state.get("routing", {}) if isinstance(result_state, dict) else result_state.routing
            
            print("✓ Orchestrator evaluation complete")
            
            print(f"\n{'='*60}\n")
            
            decision = self._judge_decision(agent_outputs, pr_data, repo_full_name)
            review = PullRequestReview(
                user_id=user.id,
                repository=repo_full_name,
                pr_number=pr_number or 0,
                pr_title=pr_data.get("title"),
                pr_url=pr_data.get("html_url"),
                action=action,
                status="completed",
            )
            review.set_agent_outputs({
                "routing": routing,
                "agent_outputs": agent_outputs,
                "decision": decision,
            })
            review.save()

            self._post_review_and_comment(
                user=user,
                repo_full_name=repo_full_name,
                pr_number=pr_number,
                decision=decision,
                api_token=api_token,
            )

            if decision.get("final_decision") == "request_changes":
                self._close_pull_request(user, repo_full_name, pr_number, api_token)

            return {
                "review_id": review.id,
                "routing": routing,
                "agent_outputs": agent_outputs,
                "decision": decision,
            }
            
        except Exception as e:
            print(f"Error handling pull request webhook: {str(e)}")
            import traceback
            traceback.print_exc()
            return False

    def _judge_decision(self, agent_outputs, pr_data, repo_full_name):
        files_changed = int(pr_data.get("changed_files") or 0)
        lines_added = int(pr_data.get("additions") or 0)
        lines_removed = int(pr_data.get("deletions") or 0)
        total_lines_changed = lines_added + lines_removed

        files_data = pr_data.get("_files_data", [])
        filenames = [f.get("filename", "") for f in files_data]
        primary_file_types = sorted({os.path.splitext(name)[1] for name in filenames if name})

        sensitive_patterns = [
            ".env",
            "requirements.txt",
            "package.json",
            "pom.xml",
            "dockerfile",
            "docker-compose",
            "auth",
            "security",
            "config",
            "settings",
            "secrets",
            "credentials",
        ]
        sensitive_file_touched = any(
            pattern in name.lower() for name in filenames for pattern in sensitive_patterns
        )

        secret_patterns = [
            r"AKIA",
            r"BEGIN RSA",
            r"PRIVATE KEY",
            r"ghp_",
            r"gho_",
            r"ghu_",
            r"ghs_",
            r"[A-Za-z0-9+/=]{40,}",
        ]
        secret_detected = False
        for file in files_data:
            patch = file.get("patch", "") or ""
            for pattern in secret_patterns:
                if re.search(pattern, patch):
                    secret_detected = True
                    break
            if secret_detected:
                break

        docs_exts = {".txt", ".md", ".rst"}
        only_docs = bool(primary_file_types) and all(ext in docs_exts for ext in primary_file_types)

        trivial_change = (
            only_docs
            and total_lines_changed <= 3
            and not sensitive_file_touched
            and not secret_detected
        )

        suppression_mode = (
            not sensitive_file_touched
            and not secret_detected
            and files_changed <= 2
            and total_lines_changed <= 5
            and not only_docs
        )

        security_risk = "none"
        if secret_detected:
            security_risk = "high"
        elif sensitive_file_touched:
            security_risk = "medium"

        functional_impact = "none"
        if only_docs:
            functional_impact = "none"
        elif files_changed > 10:
            functional_impact = "low"
        if total_lines_changed > 300:
            functional_impact = "medium"

        if files_changed > 30 or total_lines_changed > 1000:
            functional_impact = "high"

        performance_impact = "none"
        maintainability_impact = "none"

        confidence = 95
        if files_changed > 10:
            confidence -= 10
        if total_lines_changed > 300:
            confidence -= 15
        if sensitive_file_touched:
            confidence -= 15
        if secret_detected:
            confidence -= 25
        if trivial_change:
            confidence = 99
        confidence = max(50, min(100, confidence))

        if security_risk == "high" or functional_impact == "high":
            final_decision = "request_changes"
        elif security_risk == "medium" or functional_impact == "medium":
            final_decision = "comment"
        else:
            final_decision = "approve"

        key_changes = []
        for file in files_data[:5]:
            added = []
            removed = []
            patch = file.get("patch", "") or ""
            for line in patch.splitlines():
                if line.startswith("+") and not line.startswith("+++"):
                    added.append(line[1:120])
                elif line.startswith("-") and not line.startswith("---"):
                    removed.append(line[1:120])
            key_changes.append(
                {
                    "file_path": file.get("filename", "unknown"),
                    "added": added[:3],
                    "removed": removed[:3],
                }
            )

        impact_explanation_parts = [
            f"Files changed: {files_changed}",
            f"Total lines changed: {total_lines_changed}",
            f"Sensitive files touched: {'yes' if sensitive_file_touched else 'no'}",
            f"Secret patterns detected: {'yes' if secret_detected else 'no'}",
        ]

        if only_docs:
            impact_explanation_parts.append("Only documentation/text files modified.")

        impact_explanation = "; ".join(impact_explanation_parts)

        recommendations = []
        if security_risk != "none" or functional_impact in {"low", "medium", "high"}:
            if secret_detected:
                recommendations.append("Remove secrets from the diff and rotate exposed credentials.")
            if sensitive_file_touched:
                recommendations.append("Double-check sensitive configuration changes for least privilege.")
            if not recommendations:
                recommendations.append("Validate the change with targeted tests before merge.")
        else:
            recommendations.append("No action required. The change appears safe.")

        risk_details = "No elevated risks detected."
        if secret_detected or sensitive_file_touched:
            risk_details = (
                "Sensitive files or secret-like patterns detected; review carefully."
            )

        summary = pr_data.get("body") or pr_data.get("title") or ""
        if summary:
            summary = summary.strip().replace("\n", " ")[:300]
        else:
            summary = "No description provided."

        decision = {
            "final_decision": final_decision,
            "confidence": confidence,
            "summary": summary,
            "change_overview": {
                "files_modified": files_changed,
                "primary_file_types": primary_file_types,
                "lines_added": lines_added,
                "lines_removed": lines_removed,
                "key_changes": key_changes,
            },
            "impact_assessment": {
                "functional": functional_impact,
                "security": security_risk,
                "performance": performance_impact,
                "maintainability": maintainability_impact,
                "explanation": impact_explanation,
            },
            "risk_analysis": {
                "breaking_change": "no",
                "public_api_modified": "no",
                "sensitive_files_modified": "yes" if sensitive_file_touched else "no",
                "details": risk_details,
            },
            "recommendations": recommendations,
            "final_recommendation": (
                "PR can be merged safely." if final_decision == "approve" else "Review required before merge."
            ),
            "suppression_mode": suppression_mode,
            "trivial_change": trivial_change,
        }

        if trivial_change:
            decision["impact_assessment"] = {
                "functional": "none",
                "security": "none",
                "performance": "none",
                "maintainability": "none",
                "explanation": "Trivial documentation-only change with minimal line edits.",
            }
            decision["confidence"] = 99
            decision["recommendations"] = ["No action required."]

        if suppression_mode:
            decision["final_decision"] = "approve"
            decision["short_message"] = "AI Review: No issues detected. Safe to merge."

        return decision

    def _post_review_and_comment(self, user, repo_full_name, pr_number, decision, api_token):
        if not api_token:
            return

        review_event = "COMMENT"
        if decision.get("final_decision") == "approve":
            review_event = "APPROVE"
        elif decision.get("final_decision") == "request_changes":
            review_event = "REQUEST_CHANGES"

        if decision.get("suppression_mode"):
            body = decision.get("short_message", "AI Review: No issues detected. Safe to merge.")
        else:
            body = self._format_decision_comment(decision)

        review_response = requests.post(
            f"https://api.github.com/repos/{repo_full_name}/pulls/{pr_number}/reviews",
            headers={
                "Authorization": f"token {api_token}",
                "Accept": "application/vnd.github.v3+json",
            },
            json={"event": review_event, "body": body},
        )

        if review_response.status_code >= 300:
            print(
                "GitHub review API failed: "
                f"{review_response.status_code} {review_response.text}"
            )

        if not decision.get("suppression_mode"):
            comment_response = requests.post(
                f"https://api.github.com/repos/{repo_full_name}/issues/{pr_number}/comments",
                headers={
                    "Authorization": f"token {api_token}",
                    "Accept": "application/vnd.github.v3+json",
                },
                json={"body": body},
            )

            if comment_response.status_code >= 300:
                print(
                    "GitHub comment API failed: "
                    f"{comment_response.status_code} {comment_response.text}"
                )

    def _close_pull_request(self, user, repo_full_name, pr_number, api_token):
        if not api_token:
            return

        close_response = requests.patch(
            f"https://api.github.com/repos/{repo_full_name}/pulls/{pr_number}",
            headers={
                "Authorization": f"token {api_token}",
                "Accept": "application/vnd.github.v3+json",
            },
            json={"state": "closed"},
        )

        if close_response.status_code >= 300:
            print(
                "GitHub close PR API failed: "
                f"{close_response.status_code} {close_response.text}"
            )

    def _format_decision_comment(self, decision):
        change_overview = decision.get("change_overview", {})
        impact = decision.get("impact_assessment", {})
        risk = decision.get("risk_analysis", {})
        recommendations = decision.get("recommendations", [])

        key_changes = change_overview.get("key_changes", [])
        key_changes_lines = []
        for item in key_changes:
            key_changes_lines.append(f"- {item.get('file_path', 'unknown')}")
            for added in item.get("added", [])[:3]:
                key_changes_lines.append(f"  - Added: {added}")
            for removed in item.get("removed", [])[:3]:
                key_changes_lines.append(f"  - Removed: {removed}")
        if not key_changes_lines:
            key_changes_lines.append("- No key changes detected.")

        recommendations_lines = recommendations or [
            "No action required. The change appears safe."
        ]

        return (
            "## 🤖 AI Pull Request Review\n\n"
            "### 🧾 Decision\n"
            f"Status: {decision.get('final_decision', 'comment').upper()}\n"
            f"Confidence: {decision.get('confidence', 50)}%\n\n"
            "---\n\n"
            "### 📌 Summary\n"
            f"{decision.get('summary', '')}\n\n"
            "---\n\n"
            "### 🔎 Change Overview\n"
            f"Files Modified: {change_overview.get('files_modified', 0)}\n"
            f"Primary File Types: {', '.join(change_overview.get('primary_file_types', []))}\n"
            f"Lines Added: {change_overview.get('lines_added', 0)}\n"
            f"Lines Removed: {change_overview.get('lines_removed', 0)}\n\n"
            "Key Changes:\n"
            f"{chr(10).join(key_changes_lines)}\n\n"
            "---\n\n"
            "### 📊 Impact Assessment\n\n"
            f"Functional Impact: {impact.get('functional', 'medium').upper()}\n"
            f"Security Risk: {impact.get('security', 'medium').upper()}\n"
            f"Performance Impact: {impact.get('performance', 'medium').upper()}\n"
            f"Maintainability Impact: {impact.get('maintainability', 'medium').upper()}\n\n"
            "Explanation:\n"
            f"{impact.get('explanation', '')}\n\n"
            "---\n\n"
            "### 🧠 Risk Analysis\n"
            f"- Breaking Change: {risk.get('breaking_change', 'no').upper()}\n"
            f"- Public API Modified: {risk.get('public_api_modified', 'no').upper()}\n"
            f"- Sensitive Files Modified (auth, config, secrets): {risk.get('sensitive_files_modified', 'no').upper()}\n\n"
            "Details:\n"
            f"{risk.get('details', 'No elevated risks detected.')}\n\n"
            "---\n\n"
            "### 💡 Recommendations\n"
            f"{chr(10).join(recommendations_lines)}\n\n"
            "---\n\n"
            "### 🏁 Final Recommendation\n"
            f"{decision.get('final_recommendation', '')}\n"
        )

    def _get_installation_access_token(self, installation_id):
        app_id = os.getenv("APP_ID")
        private_key_path = os.getenv("PRIVATE_KEY_PATH")

        if not app_id or not private_key_path:
            return None

        try:
            with open(private_key_path, "r", encoding="utf-8") as key_file:
                private_key = key_file.read()
        except OSError as exc:
            print(f"Failed to read PRIVATE_KEY_PATH: {exc}")
            return None

        now = int(time.time())
        payload = {
            "iat": now - 60,
            "exp": now + 600,
            "iss": app_id,
        }

        app_jwt = jwt.encode(payload, private_key, algorithm="RS256")
        response = requests.post(
            f"https://api.github.com/app/installations/{installation_id}/access_tokens",
            headers={
                "Authorization": f"Bearer {app_jwt}",
                "Accept": "application/vnd.github+json",
            },
        )

        if response.status_code >= 300:
            print(
                "GitHub installation token failed: "
                f"{response.status_code} {response.text}"
            )
            return None

        data = response.json()
        return data.get("token")






