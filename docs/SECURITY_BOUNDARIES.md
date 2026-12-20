# Security boundaries

Run only in a trusted local Docker Desktop lab. The single internal bridge provides service DNS without an external routed network. No host ports, host networking, privileged mode or daemon socket are requested. Only central mounts the dedicated datasets/journal directory read-write. Operators use Docker exec. Build-time image retrieval is separate. The runtime has a read-only root, bounded scratch space, UID/GID 10001, no added privileges and all Linux capabilities dropped.

The host and Docker administrators remain trusted. Internal peers can reach each other. Network isolation does not provide authentication, encryption or protection against a compromised host. A peer can claim an existing identity. Frame limits, deadlines and resource ceilings limit exposure but do not prevent connection exhaustion. Never attach external networks or expose the listener to untrusted traffic.

Integration checks inspect the active bridge, membership, port bindings, mounts, user and privilege flags. They do not send probes to external destinations. Diagnostics include internal addresses and logs. Review before sharing.

## Phase 4

See [the persistence boundary](PERSISTENCE_AND_RECOVERY.md). The protocol remains unauthenticated and unencrypted. Trust all peers and the host. Only fixed cache group names can be requested for the current observation. No path, shell or forwarding parameter is accepted. The Docker host is trusted to launch workloads and select scope configurations. Raw journal files include observation and timing metadata. Keep them outside public repositories.

## Phase 2

The five internal ports are reachable by lab peers only under the configured topology. The traffic process stays idle unless explicitly invoked. Fixed checks have no target parameters. Handlers retain allowlisted categories and lengths only. No shell, proxy, forwarding, credentials, user files or transfer channels are supported. The UDP application limit applies after OS delivery. It cannot cap kernel work. Endpoint metadata remains sensitive. Export files are operator-managed.
