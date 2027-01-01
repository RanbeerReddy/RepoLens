# Security Policy

## Reporting a Vulnerability

Please do not open a public issue for security vulnerabilities.

Instead, use GitHub's private vulnerability reporting on this repository (**Security → Report a vulnerability**) or contact the maintainer directly via the profile linked on GitHub.

Include steps to reproduce, affected endpoints or files, and any proof of concept.

## Scope Notes

RepoLens accepts local directory paths, Git repository URLs, and `.zip` archive uploads for indexing. When running RepoLens in shared or networked environments:

- Do not expose the backend port (`8080`) or Neo4j (`7474`/`7687`) directly to the public internet without authentication and TLS.
- Restrict `CORS_ORIGINS` and `HOST_REPOS_DIR` to trusted origins and directories.
- Change the default Neo4j password (`repolens_dev_password`) in `.env` and `docker-compose.yml`.
