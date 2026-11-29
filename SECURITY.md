# Security policy

## Supported version

The first preview targets MoviePilot Neo's v2 extension API. Automation is disabled by default. A passing test suite does not validate arbitrary RSS feeds, source identities, or video quality.

## Credentials

- Keep RSS URLs, site cookies, API tokens and database backups out of Git.
- Site credentials are reused from Neo; do not paste them in issues or screenshots.
- Selection payloads can contain private download links. The plugin's private state directory is not a shareable log or export.
- Report security concerns privately to the repository owner through GitHub's security/contact facilities. Never include a working secret in a public issue.

## Deliberate limits

Only HTTP(S) same-site RSS2 enclosure feeds are accepted. Cross-site redirects and local-address targets are rejected. Ambiguous identities, invalid canonical episodes, uncertain current task coverage, or unknown submission results are not treated as safe download opportunities.

The preflight DNS check is defense in depth, not a full sandbox or DNS-rebinding-resistant egress firewall. Configure feeds only for trusted PT sites; use network-level egress restrictions for untrusted sources.
