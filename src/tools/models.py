# src/tools/models.py
from tools.database import db
from datetime import datetime, timezone
import uuid
import json
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.String(), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(db.String(), nullable=False)
    email = db.Column(db.String(), nullable=True)
    password = db.Column(db.Text(), nullable=True)  # Optional for GitHub OAuth users
    github_user_id = db.Column(db.BigInteger(), unique=True, nullable=True)
    github_installation_id = db.Column(db.BigInteger(), unique=True, nullable=True)
    github_access_token = db.Column(db.Text(), nullable=True)
    is_active = db.Column(db.Boolean(), default=True, nullable=False)
    
    def set_password(self, password):
        self.password = generate_password_hash(password)

    def check_password(self, password):
        if not self.password:
            return False
        return check_password_hash(self.password, password)


    @classmethod
    def get_user_by_username(cls, username):
        return cls.query.filter_by(username = username).first()
    

    def save(self):
        db.session.add(self)
        db.session.commit()

    def delete(self):
        db.session.remove(self)
        db.session.commit()


class TokenBlocklist(db.Model):
    id = db.Column(db.Integer(), primary_key= True)
    jti = db.Column(db.String(), nullable= True)
    created_at = db.Column(db.DateTime(), default= datetime.now())


    def __repr__(self):
        return "<token : {}>".format(self.jti)
    
    def save(self):
        db.session.add(self)
        db.session.commit()


class PullRequestReview(db.Model):
    __tablename__ = "pull_request_reviews"

    id = db.Column(db.String(), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(), db.ForeignKey("users.id"), nullable=False)
    repository = db.Column(db.String(), nullable=False)
    pr_number = db.Column(db.Integer(), nullable=False)
    pr_title = db.Column(db.String(), nullable=True)
    pr_url = db.Column(db.String(), nullable=True)
    action = db.Column(db.String(), nullable=True)
    status = db.Column(db.String(), nullable=False, default="completed")
    agent_outputs = db.Column(db.Text(), nullable=True)
    created_at = db.Column(db.DateTime(), default=datetime.utcnow)

    def set_agent_outputs(self, outputs):
        self.agent_outputs = json.dumps(outputs)

    def get_agent_outputs(self):
        if not self.agent_outputs:
            return {}
        return json.loads(self.agent_outputs)

    def save(self):
        db.session.add(self)
        db.session.commit()