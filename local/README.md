# SGIP local software profile 1.0 | experimental, 2026-12-13

From the common directory containing sibling host and platform checkouts in Ubuntu 24.04 WSL. The commands below build from pinned sources using the
prerequisites listed in host/tests/README.md. Never use
untrusted build directories or library paths. No cloud or listener.

~~~bash
set -euo pipefail
ulimit -c 0
base=$(mktemp -d /var/tmp/sg-core.XXXXXXXX)
repo=$PWD
(cd "$base" && bash "$repo/host/tests/prepare.sh" "$repo/host/verification/reports/up003-r1/20261212/legacy")
run=$(mktemp -d /var/tmp/spangpu-ipc.XXXXXXXX)
python3 -B host/ipc/build.py "$base" "$run/build"
python3 -B host/ipc/demo.py "$base" "$run/build/host.so" "$run/demo"
python3 -B host/ipc/test_ipc.py "$base" "$run/build/host.so" "$run/tests"
~~~

The client starts a fresh worker, verifies blue (no Clear), green and red,
drains cancellation and checks the resulting color, closes and repeats with
a new worker including old handles. See demo/{first,restarted}/trace.json,
host.log and three packed .rgba files each. All output paths must be fresh.
The same pinned renderer, CPU UUID, core and decoder object hashes are required.
No production device discovery, authentication or hardware verdict.

## Shared contract and boundaries

profile.json is the executable field table for envelope.py. Each operations
entry gives opcode, request struct, successful result suffix struct, field
names for both and allowed failure codes. Exact lengths, no trailing fields.
Every reply echoes the operation, sequence and full original arguments,
including session, texture, expected generation or ticket as applicable.
Legacy operations use up to 16416 bytes. The header is 16 bytes. Endian order is big, image is packed
RGBA8 in row order. No native handles, FD, padded struct or row padding.
The local transport in sg_pipe.py reads only the current field, leaving the
next frame queued. One synchronous issuer and owned worker, two private pipes.
Native diagnostics go to a separate file. Both processes and local installation
are trusted. No integrity protection against an active attacker. A different
well-formed request is a different command, not a detectable bit error.

- RGPU_SESSION open binds exact 1.0 version, 16-byte Vulkan UUID and
  software D3D11 policy. Host accepts only a software device with matching
  identity. Minimum mask 7. Peer-required bits must be offered and supported.
  Negotiated mask is the intersection with this implementation on successful
  device open. Optional offer bits outside the profile are ignored. Cancel
  requires bit 8. Backend observation and exact pixel proof are separate.
  Unknown opcodes, versions, layouts and mandatory bits abort the worker.
- RGPU_OBJECT / RGPU_RESOURCE IDs start at one per session. IDs never
  recycle within an epoch. The new random incarnation protects a new process
  even if epoch repeats. Two live RGBA8 textures maximum. Host is authoritative.
- RGPU_COMMAND_STREAM submit maps only the three existing core color choices.
  Success is admission. RGPU_FENCE here only binds the existing ticket
  (texture plus next generation) to read or cancel. Only a successful read
  publishes 16384 pixels after the backend event. Cancel drains without undo.
  Busy leaves the outstanding ticket intact. No second decoder or fence model.
- Sequence starts at one per channel and never resets on close. Every valid
  call including a core rejection advances it. Gaps, duplicates (including
  altered bodies), overflow, invalid frames or lost answers end the channel.
  No replay cache, automatic reconnect or exactly-once claim. On ambiguity
  discard all handles. Abort attempts to drain then close. No durable state.
- Host reads have a five second whole-frame budget including idle. Writes have
  three seconds. Parent uses a combined 15 second call budget and then up to
  13 seconds to wait before kill and three seconds to reap. Native polling
  remains ten seconds. Worker alarm bounds native stalls even after client loss
  (35 seconds per operation, 13 seconds in final cleanup). Forced termination
  does not attest orderly COM release. A stopped OS process or uninterruptible
  kernel wait is beyond the userspace watchdog guarantee.

Local coverage for PROTO-001/002/006â€“013 and HOST-002/005/006/008/009 only.
This channel serializes bulk, control and completion. No PROTO-003/004/005
credit or WAN per-draw architecture. TD-006 remains PROOF_REQUIRED. TD-019
version rules apply. See host/README.md for resource and driver limitations.


## SGIP 1.0 optional upload and Draw

Capability 16 enables opcode 8. A 1.0 peer can omit this optional bit. A
client requiring it fails closed if the peer cannot negotiate it. Legacy
operation layouts and reply binding are preserved.

The request contains the target handle, expected generation, fixed width
and height (64, 64), format (1), packed row pitch (256), Draw flag (0 or
1), three little-endian float2 vertices and 16,384 RGBA8 bytes. The exact
request is echoed in the response. Maximum body size including echo,
status and successful generation is 16,449 bytes. The worker admits only
the negotiated operation after receiving the complete frame. The native
core checks the session, target, generation and vertex data before
creating input resources. It uses the same queue and ticket as submit.
Read publishes only after backend completion. Cancellation drains.
A lost reply invalidates the channel. The worker never retries a Draw.

The Windows SDK 10.0.26100.0 x64 fxc compiles host/src/upload_draw.hlsl
with /nologo /O3 and /E vertex /T vs_5_0 or /E pixel /T ps_5_0. The built-in
shader artifacts accept no wire bytecode. The pixel shader loads the
uploaded texel at SV_Position. The client controls both vertex and texture
contents. This is coverage for the local software profile only.
Run host/ipc/test_upload_draw.py with the same base, library and fresh
output arguments as test_ipc.py. It checks full-byte equality for two
images, an omitted Draw, admission, skew, concurrency and recovery.
