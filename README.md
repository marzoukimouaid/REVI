# REVI — AI-Powered Pull Request Review Platform 🤖🔍

REVI is a production-oriented AI system that analyzes GitHub pull requests, generates structured review feedback, highlights risks, and assists engineering teams with code quality, security, and performance review workflows.

It combines a Flask backend, GitHub OAuth / webhook integration, a multi-agent review pipeline, and a React + Vite frontend with real-time session-aware UI behavior.

## ✨ Highlights

- 🔐 GitHub OAuth login and session handling
- 🪝 GitHub webhook ingestion and signature verification
- 🧠 Multi-agent review orchestration
- 📊 PR dashboards, analytics, and security findings views
- ⚡ Real-time updates via WebSocket events
- 🧩 Structured review output for summaries, findings, and verdicts

## 🏗️ Architecture

### Backend

- **Flask** API with blueprints
- **JWT**-based authentication
- **GitHub integration** for OAuth, PR fetching, and webhook processing
- **SQLAlchemy** models for users, reviews, and token revocation
- **Agent layer** for summarization, security, quality, performance, and architecture analysis

### Frontend

- **React 18 + TypeScript**
- **React Router v6** for routing and layouts
- **Zustand** for auth and live UI state
- **TanStack Query** for server state and caching
- **Tailwind CSS** for a dark, modern UI
- **Recharts** for analytics visualizations

## 🚀 Getting Started

### Prerequisites

- Python 3.12+
- Node.js 18+
- GitHub OAuth App credentials
- GitHub App credentials and webhook secret

### 1) Backend setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```env
GITHUB_WEBHOOK_SECRET=your_webhook_secret
GITHUB_CLIENT_ID=your_github_oauth_client_id
GITHUB_CLIENT_SECRET=your_github_oauth_client_secret
FLASK_JWT_SECRET_KEY=your_jwt_secret
FLASK_SQLALCHEMY_DATABASE_URI=sqlite:///db.sqlite3
FRONTEND_URL=http://localhost:5173
```

Run the backend:

```bash
cd src
python app.py
```

### 2) Frontend setup

```bash
cd frontend
npm install
npm run dev
```

Optional frontend env variables:

```env
VITE_API_URL=http://localhost:5000
VITE_WS_URL=ws://localhost:5000/ws
```

## 🔐 Authentication Flow

1. User clicks **Continue with GitHub**
2. Backend redirects to GitHub OAuth
3. GitHub returns the `code` to the frontend
4. Frontend exchanges the code with the backend
5. Backend creates a session and sets secure cookies / JWT state
6. The UI loads authenticated data automatically

## 📦 Deploy

### Backend deployment

- Set all secrets as environment variables
- Use PostgreSQL or another production database instead of SQLite
- Configure HTTPS and secure cookie settings
- Ensure your GitHub OAuth App callback URL matches your deployed frontend URL

### Frontend deployment

- Build the app with:

```bash
npm run build
```

- Deploy the generated static files to your hosting platform
- Set `VITE_API_URL` to your deployed backend URL
- Set `VITE_WS_URL` to the backend WebSocket endpoint

### Webhook / callback URLs

- GitHub OAuth callback: `https://your-frontend-domain/login`
- GitHub webhook endpoint: `https://your-backend-domain/github/webhook`

## 🧪 Notes

- The project is designed to evolve toward a fully dynamic review platform.
- Review pages, analytics, and agent monitoring are built to connect directly to backend APIs.
- Add rate limiting, observability, and queue-based processing before production rollout.


