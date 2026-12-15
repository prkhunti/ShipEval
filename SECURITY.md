# Security Policy

ShipEval is alpha software. Security fixes target the current development version;
no long-term support or response-time commitment is offered.

Do not publish secrets, credentials, API keys, private endpoints, or private datasets in this repository. Use `.env.example` for safe placeholder configuration and keep local `.env` files out of version control.

If you find a security issue, use the repository's private **Report a
vulnerability** flow under GitHub Security Advisories. Do not open a public
issue containing exploit details, credentials, private endpoints, or sensitive
evaluation data.

The standalone CLI executes trusted Python targets in process without sandboxing
or hard timeouts. Review targets before running and restrict CI credentials.
Assertions and release thresholds do not establish comprehensive AI safety.
