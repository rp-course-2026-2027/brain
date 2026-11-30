# AGENTS.md

Instructions for AI agents working in this repository.

Orchestration software for a mobile manipulator.

## Project

Stack: Python, C++ / ROS2

## Structure

- `docs/architecture.md` - current design, infrastructure, sequences
- `docs/roadmap.md` - milestone order
- `docs/status.md` - progress against the roadmap
- `tests/unit/` - unit tests
- `workspace/src` - ros2 packages sources 

## Rules

- Make the smallest change that solves the task; don't refactor unrelated code.
- Follow the style and naming conventions of neighboring files.
- Run tests and the linter before finishing; never leave the build broken.
- Don't add dependencies unless necessary; if you do, explain why.
- Write new docs, and comments that feed into docs, in English.

### Tests

- Write unit tests for contracts (public interfaces) only, not for every small function.
- Base tests on the spec, not on the implementation.
- Place unit tests in `tests/unit/`.

### Comments

- Don't write comments, except where needed to clarify non-obvious intent.

## Boundaries

**Ask first:** change CI/CD or APIs; add dependencies.
**Never:** delete data, force-push, or hand-edit generated files.

## Commits and PRs

- Commit format: `<type>: <summary>` (feat, fix, docs, refactor, test, chore).
- PR description: what changed, why, how it was verified. Keep it clear and very short.