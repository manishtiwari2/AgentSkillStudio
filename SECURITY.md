# Security Policy

## Supported deployment

AgentSkill Studio is currently designed for **single-user local development**. It has no authentication or authorization and must not be exposed as a public multi-user service. Do not bind the API to an untrusted network. Before hosted/public deployment, implement authentication, object-level authorization, tenant isolation, quotas, audit controls, and a hardened isolated worker environment.

## Reporting a vulnerability

Do not file exploitable details in a public issue. Contact the repository maintainer privately with reproduction steps, affected version, and impact. Allow reasonable time for mitigation before public disclosure.

## Untrusted code and sandboxing

- Generated source, test fixtures, and imported skill content are untrusted.
- The preferred runner uses Docker with `--network=none`, non-root UID, read-only workspace mount, `--cap-drop=ALL`, `no-new-privileges`, PID/memory/CPU limits, ephemeral temp storage, timeout, output truncation, and automatic cleanup.
- Container isolation shares the host kernel and is not an absolute boundary. A kernel/container escape remains possible. For public multi-tenant use choose stronger isolation such as gVisor/Kata or disposable microVMs, separate hosts, hardened seccomp/AppArmor, and runtime monitoring.
- The local fallback is **not a sandbox**: it runs code as the current process user with access to that user's environment/files (except the reduced child environment). Use only trusted code. Disable it for untrusted tasks.
- Compose deliberately does not mount `/var/run/docker.sock`. Never expose the host Docker socket to generated code or to untrusted containers.
- Dependencies are not installed automatically in a benchmark sandbox. Control any dependency installation explicitly.

## Skills and prompt injection

`SKILL.md` uses `yaml.safe_load`; path resolution rejects absolute paths and traversal; body size limits apply; several prompt-injection phrases are flagged as warnings. Warnings are heuristic and do not establish safety. Loaded skill bodies are delimited as advisory guidance and cannot override platform safety requirements. Users should review imported skills as source code and restrict skill publication.

## Secrets and API

- Provider credentials are sourced from environment variables only; there is no credential table.
- Best-effort secret redaction runs before output/error persistence. Never pass real secrets in prompts, fixtures, task text, or generated code.
- Request-size checks and an in-memory per-process rate limit exist. These are not distributed controls; reverse-proxy and shared quotas are needed in scaled deployments.
- CORS allows configured origins and the preview domain pattern; update `CORS_ORIGINS` to your actual deployment origins.
- Use TLS and a secrets manager in production. Rotate a credential immediately if it appears in logs or a benchmark artifact.

## Dependency updates

CI runs Python and npm dependency vulnerability audits, skill validation, and Docker smoke checks. Review dependency updates before merging. These checks cover known advisories and tested behavior.
