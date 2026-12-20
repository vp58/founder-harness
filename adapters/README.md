# Adapters and Interop

Founder Harness is designed to sit **around** your existing memory engines, agent runtimes, and chat frontends rather than forcing you to rip and replace them.

## Supported Interop Patterns

1. **GBrain MCP Memory (`gbrain_bridge.py`):** Query a local GBrain Markdown/PGLite/Postgres memory store as a read-only `ContextSource` during pre-send sweeps, while keeping all write and outbound actions behind Founder Harness approval gates.
2. **OpenClaw / Hermes Pre-Send Hook:** Call `run_pre_send_sweep()` and `ApprovalGate.stage()` from any external agent tool wrapper before forwarding messages to WhatsApp, Slack, or Gmail.
3. **Frontends (Discord / Local Web Feed):** Any UI can render staged approval JSON files from `ApprovalGate.state_dir` as one-tap Approve / Void cards tied to the exact SHA-256 hash.
