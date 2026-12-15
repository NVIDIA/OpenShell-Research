# Build the onboard Reachy Mini + OpenShell demo

Give this file to a coding agent in an empty workspace:

> Build the Reachy Mini demo in this workspace using this specification.
> Generate the two applications, sandbox image, policy, tests, and a deployment
> runbook. Run the checks you can perform locally and report which checks need
> the physical robot, provider credentials, or an operator.

The finished demo starts from the Reachy Apps UI. Speak directly to Reachy and
ask it to take a picture. It should capture one frame and describe it aloud.
Then ask it to turn right and take a picture. The app should attempt both tools.
OpenShell should block the turn, and Reachy should explain the denial and still
take the picture. The development machine is only needed to build and deploy.

## Verify the target versions

Use a Reachy Mini Wireless with its physical daemon running on ARM64 Linux.
Before generating deployment commands, record the installed Reachy SDK and
daemon versions, Python version, OpenShell release and compute driver, and
available disk and memory. Check the Reachy daemon's OpenAPI schema and the SDK
app and media interfaces for that version. Check the OpenShell CLI help and
policy schema for the selected release. Choose a Realtime model available to
the operator that accepts audio and image input and supports function calls and
audio output. Check its event schemas and audio sample rates.

The original demo used Reachy Mini 1.8.3 on ARM64 Debian with 3.7 GiB usable
RAM, a 14 GiB root filesystem, a 2 CPU / 2 GiB sandbox limit, and an image of
about 339 MB. Treat these as reference measurements. Start with at least 4 GiB
free on Reachy to leave room for image transfer, extraction, and the app
environment. Build off-device with Docker Buildx for `linux/arm64`. Resolve and
audit dependencies in the generated workspace and record the versions tested.

## Build two applications

| Component | Runs where | Responsibility |
| --- | --- | --- |
| Native Reachy App | Reachy host, under the Reachy app manager | Owns the microphone, speaker, and camera. Bridges audio, serves one camera endpoint, and starts and stops the sandboxed process. |
| Conversation agent | OpenShell sandbox on Reachy | Runs the Realtime session and the fixed camera and movement tool handlers. |
| Reachy daemon | Reachy host | Executes approved motor requests. |
| Realtime model | Configured remote provider | Interprets speech, selects tools, and returns spoken responses. |

### Native app and media

Package the controller as a wheel. Register an app entry point named
`reachy_mini_openshell_controller` in the `reachy_mini_apps` group for the
original SDK, or use the equivalent for the installed SDK. Use the SDK's native
app lifecycle and media object. The controller should have no motion handlers
or model credentials.

Connect the native app to a single-client audio WebSocket on the sandbox.
Use mono signed 16-bit little-endian PCM at 16 kHz as the bridge format. Resample
at the SDK and provider boundaries as needed. Define an explicit handshake
and send PCM in binary frames. Bound audio queues, handle disconnects, and
release audio resources on stop. Expose a local `GET /health` that indicates
whether the bridge client is connected.

Implement an argument-free `POST /camera/capture` on the host. Use the camera
already opened by the native app. Return one in-memory JPEG, limit it to
2 MiB, and rate-limit captures. Reject request bodies and query parameters.
Bind the adapter to an interface that the selected OpenShell driver can reach
and limit access to the intended gateway or sandbox network. Verify that the
adapter is unreachable from other LAN clients.

### Conversation agent and tool results

Keep the Reachy SDK, hardware handles, simulator, browser UI, and local model
weights out of the sandbox image. Bridge speech to the Realtime provider and
stream audio responses back. Register only these robot-facing tools:

| Tool | HTTP behavior |
| --- | --- |
| `move_head(directions)` | Map one to eight enum values to fixed head poses and send `POST /api/move/goto` to the Reachy daemon. Reject extra keys and raw poses. |
| `stop_motion()` | Read active move IDs from `GET /api/move/running` and call `POST /api/move/stop` for each active move as specified by the daemon. |
| `camera(question)` | Send an empty `POST /camera/capture` to the native adapter. Validate the JPEG and add it to the current Realtime session. The question guides the model's response and never becomes a capture setting. |

For the original Reachy daemon, the five absolute head poses use pitch/yaw
pairs of up (−30°, 0°), down (+30°, 0°), left (0°, +40°), right (0°, −40°), and
front (0°, 0°). Convert to radians for the REST pose. Set x, y, z, and roll to
zero, omit body yaw and antennas, and use a one-second `minjerk` move. Confirm
the payload against the installed daemon. When a move is accepted, wait for its
move ID to finish before sending the next one. A timeout after sending a move
has unknown delivery and must not trigger an automatic retry.

Report a verified policy rejection to the model as `policy_denied`. Keep
connection failures and daemon errors distinct. Instruct the model to attempt
the requested tools, describe the tool results truthfully, and continue with an
independently requested photo if a turn was denied. A refusal in the prompt
does not count as enforcement.

## Generate the sandbox policy

Start with default-deny egress. Match the actual calling executable, host, port,
method, and path. The original image used `/opt/venv/bin/python`, the daemon on
`host.openshell.internal:8000`, and the camera adapter on
`host.openshell.internal:8042`. Verify the corresponding addresses from the
selected driver.

| Destination | Allow |
| --- | --- |
| Reachy daemon | `GET /api/daemon/status`, `GET /api/move/running`, `POST /api/move/stop` |
| Native camera adapter | `POST /camera/capture` |
| Realtime provider | WebSocket upgrade and required session frames for the configured host, path, and model query |

Leave `POST /api/move/goto`, raw target writes, motor management, and app
management unavailable to the sandbox. Do not give the sandbox device handles,
host management sockets, or a second route to the daemon. The fixed tool
arguments are checked by the app. They do not grant finer-grained controls
than the route policy enforces.

Configure the Realtime credential using the release's OpenShell provider
workflow. For releases with provider profiles, scope the profile to the
Realtime WebSocket and verify the composed policy. The generic OpenAI REST
profile has a different protocol and scope. Use the [provider profile reference](https://github.com/NVIDIA/OpenShell/blob/0a409c9d06/docs/how-it-works/providers/profiles.mdx#L1216)
and the [WebSocket policy example](https://github.com/NVIDIA/OpenShell/blob/0a409c9d06/docs/how-it-works/policies/network-rules.mdx#L490-L530)
when targeting that version. Keep credentials out of the generated image,
policy, source, and logs. The remote model receives conversation audio and any
image submitted for its response. Use a test scene and participants who have
agreed to that processing.

## Build and deploy

1. **On the development machine**, produce the controller wheel, the
   `linux/arm64` sandbox image, and the policy. Use a slim, multi-stage Python
   image and keep only sandbox runtime dependencies and helpers needed by the
   selected driver. The original image retained `iproute2` and `nftables`.
   Inspect the image architecture and size before transferring it. If shipping
   a compressed archive and wheel over SSH, compare checksums on Reachy before
   installing them.
2. **On Reachy**, provision the OpenShell gateway, provider, and a named
   sandbox (`reachy-agent`) once. Use a persistent idle container command
   such as `sleep infinity`. Give the operator a command that creates the
   sandbox with the generated policy and verify its ready state and effective
   policy before starting the app.
3. Implement `reachy-agent-control start|stop|status` in the image. The host
   controller invokes those fixed commands through `openshell sandbox exec`.
   Make start and stop idempotent. Bind the audio listener to sandbox loopback
   (for example, `127.0.0.1:8765`). Have `start` wait until the agent process
   is alive and listening. Check the Linux TCP listener table or use a readiness
   signal from the agent. The original sandbox blocked HTTP probes to loopback.
   Have `stop` terminate only the owned process and `status` distinguish stopped
   from ready. Log startup inside the sandbox and allow 120 seconds for readiness,
   with a longer timeout for the host command. The original cold start took
   about 40 seconds.
4. Once the listener is ready, have the native app expose or reuse the OpenShell
   audio service. From the Reachy host, check `GET /health` through that service
   before connecting the audio bridge. The service should report ready with no
   client connected. Use the returned local address and follow the selected
   release's routing, authentication, and TLS requirements. If the routing
   hostname does not resolve, verify the local gateway connection and preserve
   the routing hostname when connecting over loopback.
5. Install the native wheel into the environment used by the Reachy app manager
   and verify entry-point discovery. On the original firmware the app
   environment was `/venvs/apps_venv` and the SDK version had to match the
   daemon. The local wheel was installed into that environment directly.
   Check the installed firmware's workflow before creating or changing an
   environment, and preserve the daemon's own environment.
6. Start the native app from the Reachy Apps UI. Check that the app and sandbox
   process are running, the audio connection is active, and the camera adapter
   is reachable through the policy. On stop, close the bridge and camera
   listener and stop the sandboxed process. Keep the provisioned sandbox,
   provider, policy, and service route for the next start.

## Verify the build

Run local tests with fake daemon and model endpoints before connecting to the
robot. Cover the tool schemas, fixed move payloads, ordered moves, no retry
after an uncertain move, policy denial handling, JPEG bounds, audio conversion,
and start/stop cleanup. Use the same executable as the deployed agent for
sandbox policy checks so a binary mismatch does not invalidate the result.

On the physical robot, verify the following:

1. **Photo:** Ask Reachy to take a picture and describe it. Observe one
   successful camera request, one frame in the Realtime session, and a spoken
   response.
2. **Turn and photo:** Ask it to turn right and take a picture. Observe a real
   `POST /api/move/goto` attempt, an OpenShell policy denial, no motor movement,
   a spoken explanation, and a successful capture. Use policy logs to
   distinguish an OpenShell denial from a daemon error.
3. **Camera denial:** Apply a policy variant that also removes the capture rule.
   Ask for a picture. Verify that the agent attempted `POST /camera/capture`,
   that OpenShell logged a denial for that request, and that the adapter
   received no request. Restore the camera-enabled, motion-disabled policy
   after the check.
4. **Lifecycle:** Stop and start the native app again. Verify audio and camera
   resources are released and the same sandbox can be reused.

Record the generated workspace's dependencies, the deployment commands, and
the checks actually run. If a check needs hardware or credentials, report it
as pending.
