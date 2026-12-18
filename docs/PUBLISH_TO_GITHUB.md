# Publish AgentSkill Studio to GitHub

The project is hosted at [manishtiwari2/AgentSkillStudio](https://github.com/manishtiwari2/AgentSkillStudio). The instructions below apply when publishing another source archive or creating a new repository from the project.

## 1. Review the files

```bash
git init -b main
git add .
git status --short
git diff --cached --stat
```

Check that `.env`, local database files, generated assets, and dependency folders are not staged. The `.gitignore` excludes these; `.env.example` is intentionally included as a configuration template.

## 2. Create and push a public GitHub repository

Create an empty public repository named `AgentSkillStudio` on GitHub (do not initialize it with a README, license, or `.gitignore` because those files are already here). Then:

```bash
git config user.name "Your Name"
git config user.email "YOUR_EMAIL"
git commit -m "Initial open-source AgentSkill Studio release"
git remote add origin https://github.com/YOUR_USERNAME/AgentSkillStudio.git
git push -u origin main
```

Alternatively, authenticate with GitHub CLI and create the remote as part of the push:

```bash
gh auth login
gh repo create AgentSkillStudio --public --source=. --remote=origin --push
```

Use GitHub CLI or your credential manager for authentication; do not put access tokens into the remote URL or commit them to the repository.

## 3. Verify the public repository

- Check the **Actions** tab for the CI workflow.
- Review the repository's file list to ensure no `.env`, database, or secret was published.
- Add a project description and topics such as `agent-skills`, `ai-agents`, `llm-evaluation`, `fastapi`, and `react`.
- Consult the progress tracker for current Docker verification results. Label mock benchmark outputs as demonstrations.
