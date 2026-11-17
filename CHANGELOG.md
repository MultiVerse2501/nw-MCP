# Changelog

All notable changes to this project are documented in this file. The format
is based on [Keep a Changelog](https://keepachangelog.com), and the project
aims to follow [Semantic Versioning](https://semver.org).

## [Unreleased]

### Added

- Project scaffold: package layout with storage / domain / MCP layers,
  environment-based configuration, project lock-file detection, and the
  first read-only tool (`get_project_info`).
- Documentation: README (with the mandatory independence disclaimer),
  SECURITY, COMPATIBILITY, CONTRIBUTING, and the project plan.
- Tests and GitHub Actions CI (ruff lint + format check, pytest matrix on
  Windows / macOS / Linux across Python 3.11-3.13).
