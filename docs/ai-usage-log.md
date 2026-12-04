# AI-usage log

Required by the course. Add a row whenever AI writes or changes something, and record what you
changed afterwards and why.

| Date | Tool | What was asked for | What you changed | Why |
| --- | --- | --- | --- | --- |
| 2026-11-27 | Claude Code | Read the course documents and set up the local environment (tools, Python environment, images, models, cluster) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Initialise git; write `.gitignore`, `AGENTS.md`, `CLAUDE.md` | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Repository structure: service skeletons, Dockerfiles, Kubernetes manifests, network policies, CI workflow, scripts, Compose file, Jenkinsfile, `config/verdict.yaml` | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | README, work plan, memory budget, proposed decision records, issues, milestones, repository settings | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Tool layer M5 (#9): code and tests | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Scouts M4 (#13): connectors, CronJobs and tests | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Knowledge base M6 (#8): schema, search API, seed cards, tests | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Ingestion M6i (#14): job, tests, collected snapshot of 9,251 cards | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Retrieval (#15): embeddings, hybrid search, reranker, evaluation queries and judgements, CI gate | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Niche and trend analyst M7 (#16): clustering, trends, gaps, tests | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Rubrics (#17): drafted anchors and examples for six dimensions | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Scoring service M10 (#26): API, validation, fallback, model server overlay, base model measurement | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Dataset tool (#24): draft, review, split, report; local trial run | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Jenkins (#5): server image, configuration as code, pipeline, scripts | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Handoff page, status updates, restack script | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Dated plan to the 6 December deadline, handoff update, merge settings | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-28 | Claude Code | Replace the dated schedule with an ordered task list; add AI identity rules to the handoff | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-29 | OpenAI Codex | Set up Taha’s checkout and convert both course PDFs for future agent sessions. Codex created the local Markdown copies, updated AGENTS.md and ignore rules, configured Git hooks and the WSL limit, and tested the bootstrap revision in a separate checkout. | Pending Taha’s confirmation | Keep the references readable locally and check the development environment before reviewing the bootstrap. |
| 2026-11-29 | OpenAI Codex | Review and approve pending PRs in order with specific comments. Codex checked the stack and posted the bootstrap approval on #36, documenting a false-pass case in the NetworkPolicy test. | Pending confirmation by Taha | Record the review evidence and why review stopped at #37, which still targets the bootstrap branch. |
| 2026-11-29 | OpenAI Codex | Merge #36 and recheck #37. Merged the approved bootstrap, updated #37 from main, ran its 46 tests, and approved it after all 22 CI checks passed. The review flagged date-form Retry-After handling and credential scope. | Pending confirmation by Taha | Verify the tool layer before its separate merge decision. |
| 2026-11-29 | Claude Code | "Complete all of my issues", using parallel sub-agents. Wrote the shared contracts (#4), verdict engine (#7, #19, tuning tool for #33), profile and gateway (#6, #11), orchestrator and replay (#10, #22), validators (#18), critic and ideation (#20, #21), agentops, evaluation harness and labelling tool (#28, #29, #32), web UI (#12, #23), end-to-end behaviour tests (#30), Kubernetes and Compose wiring, decision records 0007 to 0009 and the report draft | Not yet reviewed | |
| 2026-11-29 | Claude Code | Review, approve and merge pull requests #49 to #60 under Artfever's account after local and cluster tests | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-29 | Claude Code | Find and fix the knowledge base out-of-memory crash and the model server cache growth (#31) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Jenkins success and failure runs; make rollback restore only what a release changed (#5) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Load test of the whole system; fix the slow keyword query and database health check; adjust profile memory (#31) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Support Gemini as the hosted model and pace training data drafting (#26, #24) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | "Merge Artfever PRs", then "approve 65 and merge it": read the diffs, wrote the review notes, approved and merged #61, #63, #64 and #65 under Taha's account after CI passed. Nothing was rerun on a cluster | Not yet reviewed | |
| 2026-11-30 | Claude Code | Draft training rows with Gemini; add risky and oversized ideas, risk features, abstain on uncited scores (#24) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Spreadsheet export and import for scoring the training rows by hand (#24) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Import the member's spreadsheet scores, check coverage and consistency, publish the training data (#24) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Prepare the Colab notebook and the training, evaluation and merge script for the scoring model (#25); tested on CPU with a tiny model only | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Record the first Colab run; compare base, trained and hosted models through a model server, on the CPU and hosted (#25, #27) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Correct two faults of the first training set: features for all dimensions from the validators' code, and abstention examples (#24) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-11-30 | Claude Code | Route the scorer's hosted fallback through the tool layer (#26, pull request #69) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-01 | Claude Code | Take the screenshots of the platform tasks by script from the running cluster, Jenkins and the retrieval evaluation, including a deliberately broken gateway release and its rollback; write the captions (#35, #5, #31) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-01 | Claude Code | Measure the second model's three sizes and the base on the CPU, record the results with their uncertainty and weak points, fill report section 5, serve the Q5_K_M file (#25, #27) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-01 | Claude Code | Deploy the fine-tuned model to the cluster, check the hosted fallback, validate 12 AI-written sample ideas and record verdicts, latency and cost in the report (#26, #31, #35) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-02 | Claude Code | Find why the tool layer was killed for lack of memory during the card collection, bound its cache by size and raise its memory limit to 256 Mi, with a test (#14, #31) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-02 | Claude Code | Collect 24 months of cards and refresh the snapshot and niche analysis; run the evaluation on the 24 labelled ideas twice; tune T_go and the floor with a leave-one-out check; compare the hosted model on the same requests; write the results into the report (#32, #33, #35) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-02 | Claude Code | Retake the screenshots of the pods and resource use with the fine-tuned model, and add the evaluation result, the labelled set and the model release (#35) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-02 | Claude Code | Accept a short niche, title or answer at the input rail while still checking it for injection, harm and private data; tests in the critic and gateway (#62) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-02 | Claude Code | Count commits, pull requests and reviews per member from git and GitHub for the contribution table; put the README architecture diagram into the report as Figure 1 (#35) | Not yet reviewed | |
| 2026-12-02 | Claude Code | Check the nine decision records against the code and measurements and update three stale ones (0001, 0002, 0008); mark the six rubrics agreed after checking anchors, examples and feature names; review the 22 retrieval queries against their cards and record three loose ones; draft the weight justification and next steps in the report (#3, #17, #35) | Not yet reviewed | |
| 2026-12-02 | Claude Code | Take the interface, trace, dashboard and drift screenshots by script with a demo account, write the captions, and note the wrong cache hit rate (#35) | Reviewed by Muhammad Shaheer (2026-12-02) | |
| 2026-12-02 | Claude Code | Enter the member's name, roll number, hours and confirmations in the report, decision record, contribution table and this log (#35) | Reviewed by Muhammad Shaheer (2026-12-02) | The member reported having reviewed the log and the retrieval judgements |
| 2026-12-02 | Claude Code | At the member's request: review, approve and merge pull requests #77 to #79; write the member's side of the deliberate merge conflict, resolve it and capture two of the three screenshots (#34); the member captured the GitHub one | Not yet reviewed | |
| 2026-12-02 | Claude Code | Review and merge pull requests #80 and #81 at the member's request, resolve their log and README conflict, check the new screenshots for private details; add the three GitHub screenshots under new numbers with captions (#34, #35) | Not yet reviewed | |
| 2026-12-02 | Claude Code | Correct the README status table and paragraph to match the report and the cluster runs (#35) | Not yet reviewed | |
| 2026-12-02 | Claude Code | Enter the member's roll number and approximate hours (21) and the typed signatures of both members (each confirmed in the session by the member himself), in the report and the contribution table (#2, #35) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Find the repository files that no longer matter, remove the finished hand-off and runbook pages, trim the dated progress notes from the plan and check that no link breaks (#105) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Find why the dashboard's cache hit rate was always 100 %, trace the cache lookups that miss, add a test and update the known-limit line in the report (#103) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add light and dark design tokens, a theme toggle, motion tokens, a reduced-motion rule, a design guide and tests for contrast and the rules (#85) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the Scene wrapper with lazy three.js, WebGL, reduced-motion and frame-rate fallbacks, test stubs and the 3D design rules (#86) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the radar chart, the gate-by-gate verdict reveal with skip and reduced-motion handling, a count-up that keeps the final text in the page, and tests (#89) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the live agent pipeline graph for Validate and Discover runs, derived from the run events, with paused, failed and reduced-motion states, stage colours and tests (#90) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the lazily loaded 3D constellation hero on the login and Validate pages with its static fallback, a scene palette tied to the dark tokens, and tests (#87) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the 3D niche map for Discover with list fallback, a caption that only shows with the scene, sync with the niche drop-down, and tests (#88) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add keyed page entrances, shaped skeleton loaders, hover and press feedback, row and alert entrances, all behind the reduced-motion rule, with tests (#91) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Extract the shared WebGL and scene mock for the UI tests and add tests for the capability check, reduced-motion hook, pages without WebGL and the run-page graph (#92) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Build the app shell: header with icons and account menu, mobile menu, breadcrumbs, 404 page, error boundary, lazy-loaded pages, type and table styles, with tests (#107) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Build the home page: hero, quick actions, profile summary with hours worked out, verdict counts and recent ideas, the four steps of a verdict, empty and error states, with tests (#108) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the score gauge with the verdict's threshold bands, a confidence ring and a verdict donut on the dashboard, all SVG with accessible names, with tests (#109) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add example ideas and a character counter, live hours total, toasts, busy buttons, a copy-summary button, empty states and the field alignment fix, with tests (#110) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Retake the interface screenshots after the new interface, add the home, niche map, reveal and live pipeline views, update captions, report, README and contribution counts, and export the PDFs (#93, #35) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Review pull request #115 (screenshots, captions, counts) and check the course requirements against the code (#116 to #123) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Count the team size in the hours shown by the interface and name the grey niches, with tests (#116) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Stop what-if from appending a note to the idea; ask for a revised idea for score changes, with tests (#117) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Cache knowledge base searches in Redis through M2, with tests (#118) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Point the idea agents at the hosted model through the tool layer in the model overlay and record it in decision 0005 (#119) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the model import Job and make load_model.sh verify the file through it (#120) | Not yet reviewed | |
| 2026-12-03 | Claude Code | Add the chat view for validating an idea, with tests (#121) | Not yet reviewed | |
| 2026-12-03 | Claude Code | State in the report what is rule based and how the system differs from the description; correct a screenshot caption (#123) | Not yet reviewed | |
| 2026-12-03 | Claude Code | At the member's request: review pull request #115 again with its new screenshot, approve it with follow-up notes under the member's account and merge it | Not yet reviewed | |
| 2026-12-04 | Claude Code | At the member's request: review pull requests #124 to #130, try #124, #125, #126, #128 and #129 on the cluster, decide not to merge #127 (privacy, model wording could affect a verdict, never run) and remove its claims from the report | Not yet reviewed | |
| 2026-12-04 | Claude Code | At the member's request: change #127 so that only the Ideator uses the hosted model and the Skeptic never does, with a test; update decision 0005 and the report; try it on the cluster | Not yet reviewed | |
| 2026-12-03 | Claude Code | At the member's request: rerun the checks on `main` and close issues #2 and #94 | Not yet reviewed | |
| 2026-12-04 | Claude Code | The member asked the AI to write the retrieval queries (#122); this was not done, because the course asks for hand-written ones. Recount the contribution table, state in the report that the requirement is not met and export the report and screenshot PDFs (#35) | Not yet reviewed | |
| 2026-12-04 | Claude Code | Put in the reworded retrieval queries the member supplied, rerun the retrieval evaluation and update the numbers. The member asked to mark them as hand-written; the AI declined, because they reword its draft, and recorded their origin instead (#122) | Not yet reviewed | |
| 2026-12-05 | Claude Code | At the member's request, after the member confirmed that they reworded q12 to q22 and re-confirmed their signature: check #132 against the CI results, approve and merge it under the member's account, date the signature and rebuild the PDFs (#35) | Not yet reviewed | |
| 2026-12-05 | Claude Code | `main` failed after #132 because a new opentelemetry-api release broke every request: reproduce it, pin 1.45.3 (#134, #135) and, after the other member approved, merge the fix under the member's account | Not yet reviewed | |
