# Contracts

The data every module exchanges (Guide sections 2 and 3, issue #4).

| File | What it is |
| --- | --- |
| `*.schema.json` | JSON Schema of the six shared records |
| [API.md](API.md) | Every internal and public endpoint, with request and answer shapes |
| `examples/` | Recorded and example records, to build a module without the others |
| `tests/` | Checks that the schemas are valid and the examples follow them |

Services validate every input and output with Pydantic models that mirror these schemas; their
tests check real answers against the schema files. Change a shape here first, then the services.

```bash
cd contracts && python -m pytest tests
```
