# Private commercial authorization foundation

Internal development package. Not licensed for distribution yet. Do not copy this directory into the personal public repository. The root core wheel and default Docker image do not install this extension.

License format: unpadded base64url JSON payload, a dot, unpadded base64url Ed25519 signature over the fixed domain prefix and exact payload bytes. The trusted public key and installed capability manifest must come from reviewed server configuration. No issuer/signing utility, real key, payment provider or activation authority is included. A mandatory trusted callback must validate the unique license ID, tenant and exact payload digest against the current authoritative activation state. False, invalid or unavailable state denies access. The package does not claim offline revocation, real payment verification or replay prevention at issuance.

The guard combines RBAC and signed activation with installed feature and tier checks. It is not registered in the shared public API and no paid business endpoint is activated. Call it from private routes/workers only after authenticated tenant resolution and with fixed server-selected permissions. Do not accept the key, manifest, callback or permission from HTTP input.

Separate CI builds and inspects core and commercial wheels, runs synthetic tests and checks the installed dependencies. Neither wheel is published. No LICENSE is fabricated; owner-approved commercial terms and common-core licensing still gate distribution. Signing keys must stay outside both repos and the application. Provision a real activation/revocation adapter with reviewed transactional payment binding before use.
