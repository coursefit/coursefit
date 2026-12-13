# U1 Platform: Functional Design Clarification Questions

The answers in `u1-platform-functional-design-plan.md` are consistent with each other. One reason doesn't hold up, and the design depends on it.

## Ambiguity 1: Does hashing the source IP protect it? (Q7)
The Q7 answer says: "Hashing the IP keeps the raw address out of the database."

A plain SHA-256 of an IP address can be reversed in practice. There are only about 4.3 billion IPv4 addresses, so anyone with a copy of the table can hash every one of them in minutes and match the stored values. The raw address is out of the table, but the protection that reason assumes isn't there. Either the design keeps the hash and relies on something else, or it uses a keyed hash.

### Clarification Question 1
How should the failed-authentication counter (Q7) protect source IPs?

A) Keep plain SHA-256 and rely on short retention. Each failure-counter row is deleted once its 5-minute window has passed (cleanup runs with the counter upsert, so at most a few minutes of addresses exist at any time). The design documents state that the hash alone is not protection. No new secret is needed. (Recommended)

B) Use HMAC-SHA256 with a secret from Secrets Manager, so a copy of the table can't be reversed without the secret. Aditya would provision one more secret, and the app reads it at startup.

C) Store the raw IP with the same short retention as A. It's simpler and equally honest, since the hash adds little.

D) Other (please describe after [Answer]: tag below)

[Answer]: A: keep the plain hash and delete each counter row once its 5-minute window passes. The short retention is the real protection, not the hash, and the design documents should say so. HMAC would need another secret from Aditya for a short-lived abuse counter, which isn't worth it before Dec 16.
