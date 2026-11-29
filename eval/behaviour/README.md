# End-to-end behaviour tests (issue #30)

The nine services of M1 to M3, M8, M9, M11 to M13 and the scorer run as real processes and are used
through the public gateway. One small stub plays the outside world: knowledge base, analyst,
scouts and the model server.

| Test file | Covers |
| --- | --- |
| `tests/test_behaviour.py` | Invalid model output, model timeout, empty source, poisoned page |
| `tests/test_journeys.py` | Validate, challenge, what-if, history, compare, cache, profile change, Discover, ownership, replay, evaluation harness and tuning |

```bash
cd eval/behaviour && python -m pytest tests
```

No Docker or model is needed. With `TEST_DATABASE_URL` set (as in CI) the profile service uses a
throwaway Postgres database; otherwise `support/memory_profile.py` replaces its SQL layer only.
