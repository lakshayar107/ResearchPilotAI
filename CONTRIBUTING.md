# Contributing to ResearchPilot AI

1. **Pull the latest changes**
   ```bat
   git checkout main
   git pull
   ```
2. **Create a feature branch**
   ```bat
   git checkout -b feature-short-name
   ```
3. **Make your changes.** Keep them focused on one topic.
4. **Run the tests**
   ```bat
   cd backend
   .venv\Scripts\python -m pytest -q
   cd ..\frontend
   npm run build
   ```
5. **Commit** — first check `git status` and make sure `.env`, `data\`, `.venv\` and `node_modules\` are not listed.
   ```bat
   git add .
   git commit -m "Describe what changed and why"
   ```
6. **Push your branch**
   ```bat
   git push -u origin feature-short-name
   ```
7. **Open a pull request** on GitHub and ask a teammate to review it before merging into `main`.

Rules of thumb:

- Never commit API keys or your `.env`.
- Do not commit uploaded papers, the database, indexes or downloaded models (`data\` is git-ignored).
- If you add a Python package, add it to `backend\requirements.txt` and regenerate `backend\requirements-lock.txt` (keep its header lines).
- Do not change evaluation numbers or claims in the docs without real results to back them.
