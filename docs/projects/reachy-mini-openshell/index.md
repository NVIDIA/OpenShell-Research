# Reachy Mini + OpenShell

This project shows how to build a demo with OpenShell on an edge device.
A conversation agent runs in an onboard sandbox, trusted native code
owns the hardware, and local policy mediates the REST calls that can produce
physical effects on Reachy Mini.

## Start here

Read **[Designing OpenShell for the Edge: Why Policy Has to Live Next to the
Action](../../dev-notes/posts/2026-07-20-policy-controlling-reachy-mini-with-openshell.md)**
for the reusable edge architecture, implementation decisions, challenges, and
demo result.

Give the **[onboard build guide](https://github.com/NVIDIA/OpenShell-Research/blob/main/projects/use-case-examples/reachy-mini-openshell/ONBOARD_SETUP.md)**
to a coding agent in a separate workspace. It specifies the native Reachy App,
the sandboxed conversation agent, the policy, and the tests that show why
Reachy can take a picture while a turn is blocked.

## What runs where

| Component | Location | Responsibility |
| --- | --- | --- |
| Reachy daemon | Reachy Mini | Controls the physical motors and exposes the REST API. |
| OpenShell gateway | Reachy Mini | Creates the onboard sandbox and enforces REST method/path policy. |
| Conversation application | OpenShell sandbox on Reachy | Runs the Realtime conversation session and fixed REST tools. |
| Native controller | Reachy App on Reachy | Owns microphone, speaker, and camera; starts/stops the sandbox agent. |
