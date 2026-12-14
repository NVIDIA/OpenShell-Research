# Projects

This directory contains self-contained OpenShell projects grouped by their
semantic kind. Each project lives under `tools/`, `research/`, or
`use-case-examples/` with its own dependencies, runtime notes, and source
layout.

Adding a project? Start with the [project guidelines](PROJECT_GUIDELINES.md),
including how its location determines the automated review kind.

## Tools

- `openshell-middleware-manager`: `omm` CLI that creates and updates version-matched
  Python and Rust OpenShell supervisor middleware projects.
- `openshell-agent-runner`: `oar` CLI for launching ephemeral agents in
  OpenShell sandboxes.
- `openshell-exporter`: OpenShell event collector, normalizer, redactor, and
  CloudEvents or OTLP exporter.
- `cedar-lexer`: Pygments syntax highlighting for Cedar policies and the Dogwood
  temporal extension, used by the documentation site.

## Research

- [Pi redaction experiment](research/pi-admission/README.md): specification and
  results for redaction on model requests versus redaction before session storage.
- `long-horizon-agent-evals`: Persistent agent experiments over configurable
  time horizons and repeated parallel attempts, starting with GitHub policy
  review.

## Use case examples

These projects offer reference implementations or build guides for OpenShell use cases.
They demonstrate end-to-end patterns that readers can understand and adapt;
they are not presented as production-ready applications.

- [Reachy Mini + OpenShell](use-case-examples/reachy-mini-openshell/README.md):
  Agent build guide for a robot-native conversation and policy demo.
- `robotics-policy-prover`: Robotics demonstration of policy-proving
  agent-generated actions before execution.
