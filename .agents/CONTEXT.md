# Local Project Context and Secure Coding Standards

Copy into the repo at: `.agents/CONTEXT.md`

These are the secure-by-default "paved roads" for this project. Antigravity must follow them when generating or refactoring code.

## Core standards

1. **Tool input validation**: Every agent tool and MCP tool must validate incoming parameters against a strict Pydantic schema, never by parsing raw dictionaries or strings.
2. **Secrets**: API keys and data-provider keys must be read from environment variables. Never hardcode a key, token, or password in any file.
3. **No raw shell execution**: Do not use `run_command` or raw shell tools unless explicitly approved by `.agents/hooks.json`.
4. **Pre-commit remediation loop**: If a git commit fails because of a pre-commit hook (for example a Semgrep finding), treat the violation as a refactoring task. Apply targeted fixes, run the tests to confirm no regressions, then attempt the commit again.
5. **Decision safety**: Never produce a recommendation to buy a gated or restricted item, and never recommend buying when computed net profit is at or below zero.

## TDD planning gate

During the plan phase, decompose each task into modular stages. Every implementation plan must include a dedicated **Security Boundaries and Assertions** section that lists the specific edge cases and abuse paths the feature must defend against (for example: malformed ASIN input, negative prices, attempts to bypass the gating check, or unbounded model/MCP calls).
