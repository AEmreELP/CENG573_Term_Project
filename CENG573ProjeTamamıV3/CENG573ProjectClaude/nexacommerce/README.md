# NexaCommerce

A full-stack e-commerce and management platform for **local, academic evaluation**. All data is synthetic and
payments are sandbox only. Do not deploy it publicly.

```
./scripts/start.sh
```

Then open http://localhost:8080 (mail: http://localhost:8025). Demo login:
`customer1@nexacommerce.example` / `DemoPass123!`.

The Docker path is **not yet verified**; see [the checklist](docs/checklist.md). To run without Docker, see
[operations](docs/operations.md).

| Document | Contents |
|---|---|
| [architecture](docs/architecture.md) | Overview, diagram, stack, directory structure, decisions |
| [operations](docs/operations.md) | Install, migrate, seed, run, test, troubleshoot |
| [configuration](docs/configuration.md) | Environment variables and integrations |
| [workflows](docs/workflows.md) | Authentication, order, payment, refund workflows and business rules |
| [database](docs/database.md) | ERD and tables |
| [api](docs/api.md) | Endpoint inventory |
| [roles](docs/roles.md) | Permission matrix |
| [checklist](docs/checklist.md) | Verified, unverified, incomplete, limitations |
