# Secure Coding Standards & Development Guidelines

This document outlines the secure coding standards and workflow guidelines for this repository.

## 1. Tool Input Validation
* Every tool must validate inputs using strict Pydantic schemas.
* Fail early on invalid formats, empty arguments, or out-of-range bounds.

## 2. Secrets Management
* API keys, tokens, and provider credentials must always be retrieved from environment variables (e.g. via `os.environ` or `dotenv`).
* Never hardcode secrets in source files, config files, or debug logs.
* Ensure all files containing secrets (e.g., `.env`) are listed in `.gitignore`.

## 3. Execution Control
* No raw shell execution is permitted unless explicitly approved by `hooks.json` policies.
* Standardize on programmatically executed Python functions or connection channels (like stdio pipes for MCP servers).

## 4. Pre-Commit Remediation Loop
* If a commit fails a pre-commit hook (such as ruff check, formatting, or ty type check):
  1. Treat the failure as a refactor task.
  2. Implement code fixes addressing the specific errors.
  3. Re-run all automated tests (e.g. `pytest`).
  4. Re-try the commit command.

## 5. Sourcing & Decision Safety
* **Gated Items**: Never recommend buying a gated or restricted item.
* **Profitability**: Never recommend buying an unprofitable item (net profit must be positive and ROI must satisfy minimum thresholds).
