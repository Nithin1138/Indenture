# Security Policy

## Scope and Threat Model

**Indenture** is an offline-first, deterministic fixed-income pricing and quantitative research system. Its core execution and test suites do not require external network calls, live market-data credentials, or database servers.

Primary security and integrity concerns include:

- **Untrusted input parsing:** Term sheets, market snapshots, and demand manifests must be strictly validated without dynamic code execution (`eval`, `exec`, or dynamic imports from user input).
- **Numerical and type safety:** Reject non-finite values (`NaN`, `Infinity`) and binary floats in financial inputs.
- **Supply-chain integrity:** Dependencies are pinned in `uv.lock`, audited via `pip-audit`, and updated via Dependabot. GitHub Actions workflows pin third-party actions to full commit SHAs and request least-privilege token permissions.
- **Cryptographic caveat:** Any SHA-256 calculation digests planned for valuation receipts provide accidental-modification detection relative to a trusted reference digest, not author authentication or tamper-proof non-repudiation.

## Supported Versions

| Version | Supported |
|---|---|
| `main` (pre-1.0 scaffold) | Active development |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for suspected security vulnerabilities.

Instead, report security issues privately using GitHub Security Advisories for `https://github.com/Nithin1138/Indenture` (Security -> Advisories -> Report a vulnerability) or by contacting the repository maintainer directly.

Please include:

- A clear description of the vulnerability and potential impact.
- Minimal reproduction steps or input payload.
- Environment details (Python version, OS, commit SHA).

We aim to acknowledge reports within 72 hours and coordinate remediation before public disclosure.
