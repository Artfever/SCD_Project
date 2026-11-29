# Prompts

Versioned prompt files used by M8 (ideation) and M12 (critic). M13 lists them in its registry.
Mounted read only into the services (`PROMPTS_DIR`, default `/app/prompts`), never baked into an
image. A change means raising `version` and running the evaluation again.

| File | Used by | Purpose |
| --- | --- | --- |
| `critic_judge.yaml` | critic | Optional second opinion that can only reject a claim |
| `ideation_ideator.yaml` | ideation | Phrase an idea from one gap |
| `ideation_skeptic.yaml` | ideation | Phrase one objection around its quote |

Fields: `name`, `version`, `system`, `template`. `template` uses `$name` placeholders. Fetched text
only ever goes into `template` (the user message), never into `system`.

The models are optional: without `MODEL_URL` the services use deterministic templates.
