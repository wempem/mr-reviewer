# Prompts

System prompts are stored as **versioned files**, never inline strings:

```
prompts/<name>/v<MAJOR>.<MINOR>.<PATCH>.md
```

## Rules

- **Never edit a published version in place.** Copy it to a new version and bump.
- **PATCH** — typo / whitespace only.
- **MINOR** — backward-compatible behavior tweak.
- **MAJOR** — meaningfully different prompt.
- Each file starts with a `---` frontmatter block (version + changelog); the
  loader strips it before use.
- Pin a specific version in `.env` (`AGENT_PROMPT_VERSION=v1.0.0`) for
  reproducible runs; use `latest` while developing.

This gives diffable history, safe rollback, and reproducibility — the same
reasons you version code and migrations.
