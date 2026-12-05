# Post-quantum cryptography in Gyrinx

## Policy

The short version is that Gyrinx can let its providers handle most of this.
Google already offers hybrid post-quantum key exchange at the public edge, and
the data we hold is not especially sensitive. We do not need a separate
post-quantum migration project.

For now, the practical approach is:

- leave post-quantum key exchange enabled on the Google Cloud load balancers;
- keep the production platform and dependencies up to date through the usual
  maintenance;
- follow an urgent provider migration when it affects something Gyrinx uses;
  and
- switch off an affected integration or privileged path if its authentication
  becomes forgeable and the provider has no safe replacement.

Here, “urgent” means that a provider, standards body or government security
authority has evidence of a practical break, or expects one before the normal
provider migration can finish. Rumour and theoretical attacks that cannot be
used in practice do not meet that bar.

As often as practicable, a security review should confirm that neither public
load balancer defers post-quantum key exchange. It should also check for urgent
notices from Google Cloud, Discord, GitHub and the other providers named below.
There is no fixed review schedule and no need for continuous TLS monitoring.

We are not planning to implement our own post-quantum cryptography, move
signatures ahead of their providers, re-encrypt backups, introduce
customer-managed keys, upgrade OpenSSH, or pin an OpenSSL release just for
post-quantum readiness.

## Context

Gyrinx is a Django application run by one maintainer on Google Cloud. Most of
its data is game content, gangs and campaigns. It also stores some email
addresses, supporter details, webhook payloads, IP addresses and session audit
data. It does not hold financial, health, government or similarly sensitive
records.

Google Cloud terminates public TLS for the application and media CDN. A
read-only check on 3 December 2026 found no SSL policy attached to either HTTPS
proxy. Google therefore enables hybrid `X25519MLKEM768` key exchange for
clients that support it. This combines classical X25519 with the standard
ML-KEM-768 post-quantum mechanism.

Google also controls the internal route from its load balancer to Cloud Run.
Cloud SQL requires encrypted connections, with seven days of automated backups
and transaction logs. Google manages GCS, Pub/Sub, Scheduler, tracing and the
service identities used between them.

The separate analytics export bucket uses Google-managed encryption. It does
not have a customer-managed encryption key or an automatic lifecycle rule.
That is a general retention decision rather than evidence that the files rely
on RSA or elliptic-curve encryption.

The main public-key signatures Gyrinx relies on belong to providers. Discord
webhooks use Ed25519. Google signs the OpenID Connect tokens used for task
delivery. Web certificates and the GitHub App key also depend on provider
protocols. Patreon webhooks and Django signing use shared secrets instead.

The repository has no production SSH or virtual private network path. Cloud Run
is not administered through SSH. Any separate maintainer network or device
access sits outside this application.

Useful background:

- [account, session and mail flow](data-flows/account-session.md)
- [external integrations](data-flows/integrations.md)
- [deployment and runtime flow](data-flows/deployment.md)
- [Google Cloud post-quantum TLS guidance](https://docs.cloud.google.com/load-balancing/docs/post-quantum-tls)
- [Google Cloud post-quantum roadmap](https://cloud.google.com/blog/products/identity-security/pqc-in-plaintext-google-clouds-post-quantum-cryptography-roadmap)
- [NCSC migration timeline](https://www.ncsc.gov.uk/guidance/pqc-migration-timelines)
- [NCSC statement on the December 2026 research](https://www.ncsc.gov.uk/sites/default/files/2026-12/NCSC-statement-on-recent-post-quantum-cryptography-research_0.pdf)

## Analysis

| Area | Where we are | What that means for us |
| --- | --- | --- |
| Browser to application and CDN | Google supports hybrid `X25519MLKEM768`; both live proxies use its default policy | Do not opt out |
| Load balancer to Cloud Run | Google controls the internal transport and includes it in its post-quantum roadmap | Follow urgent Google guidance |
| Managed services and external APIs | Google and each remote provider control server support | Keep dependencies current and follow provider migrations |
| Backups and analytics exports | Provider-managed encryption protects them; Gyrinx does not control RSA or elliptic-curve wrapping | No post-quantum re-encryption work |
| Web and integration signatures | Web certificates, Discord, Google tokens and GitHub App signing depend on provider protocols | Let providers lead; disable a broken privileged integration if necessary |
| Django signing, passwords, TOTP and Patreon HMAC | These do not rely on vulnerable public-key exchange | No post-quantum change |
| SSH and VPN | Gyrinx has no production path for either | No application work |

Harvest-now, decrypt-later attacks matter most when intercepted data must stay
secret for years. Gyrinx has little data in that category. Account and
supporter details have some lasting sensitivity, but the likely harm remains
low.

Hybrid key exchange already covers the main retrospective threat for compatible
clients. A connection stays protected if either X25519 or ML-KEM-768 remains
secure. Older clients can still fall back to classical TLS, which is reasonable
for the data Gyrinx handles.

Signatures are different because an attacker cannot record one today and use a
later break to decrypt old data. A practical break would allow new forgery or
impersonation. The provider that defines each protocol needs to supply the
replacement before Gyrinx can move safely.

## Risk-accept rationale

We are comfortable accepting the remaining post-quantum risk. The likely harm
is low, and most of the useful controls belong to Google, Discord, GitHub and
the public certificate ecosystem. Building parallel cryptography would add
more maintenance and recovery risk than it removes.

This means accepting:

- classical TLS fallback for clients without hybrid support;
- provider-managed transport between Google Cloud services;
- the current web certificate, Discord, Google token and GitHub App signature
  schemes;
- provider-managed encryption and keys for Cloud SQL and GCS;
- no continuous monitoring of negotiated TLS groups;
- no post-quantum re-encryption of retained backups or exports; and
- no SSH or VPN work unless Gyrinx introduces one later.

We would revisit this if:

- a credible authority or provider reports a practical break that affects us;
- a provider requires a migration to keep its service secure;
- Gyrinx starts holding sensitive data that must remain confidential for
  years;
- Gyrinx starts managing its own TLS, public-key encryption, certificate
  authority, SSH service or VPN; or
- either public load balancer loses hybrid post-quantum key exchange.

If that happens, the response can stay focused on the affected mechanism. The
first choice is the provider's supported migration. If an integration can be
forged before a fix exists, switch it off and rotate any exposed authentication
material.
