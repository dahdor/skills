# dahdor/skills

Public Agent Skills by dahdor, one folder per skill under `skills/<name>/`.

## Conventions

- Keep every skill completely generic and portable: no personal data, credentials, institution-specific procedures, or hardcoded machine paths.
- Write all skills, docs, commit messages, and PR titles in English. Use short imperative subjects for commits and PRs.
- Keep Markdown prose to one physical line per paragraph.
- Do not vendor third-party skills here; point to upstream repositories instead.

## Verification

- For modified Python scripts under `skills/*/scripts/`, verify syntax with `uv run python -m py_compile <script>`.
