# Contributing to ABC

Before starting or resuming a task, follow [ABC-OPS-001](docs/00-governance/ABC_OPERATING_RULES_FA.md) and read the relevant section of the [execution plan](docs/05-delivery/ABC_EXECUTION_PLAN_TO_LAUNCH_FA.md). Record the version, owner, reviewer, acceptance evidence and recovery point in the issue or PR.

Use an issue → isolated branch → PR → CI tests → review → protected merge workflow. Source-of-truth requirements are in `/docs`; experimental notes cannot silently replace approved contracts. New AI engines need typed contract, negative tests, data provenance and performance/quality measurement. New beauty service packs need specialist approval and independent safety/QA gates. No customer images, health information or real credentials in commits. Use demo fixtures that contain no personal data. Attach actual test and commit evidence to every completed issue.
