# Repository contribution and version control requirements

- Make regular, meaningful commits at coherent implementation milestones. Avoid micro-commits for trivial line changes and enormous commits containing unrelated functionality.
- Use descriptive Conventional Commit messages. For significant changes, include a detailed commit body covering what changed, why, architectural implications, and validation results.
- Commit independent features, bug fixes, experiments, evaluation milestones, and documentation changes separately where practical.
- Run relevant tests before committing and report the exact results. Preserve negative experimental results and failed evaluations.
- Push validated milestones regularly. Every phase handover must include commit SHAs and push status.
- Never fabricate results, rewrite history, force-push, or make this repository public without explicit approval.
- Keep credentials, local datasets, model weights, virtual environments, caches, and raw third-party captures out of version control unless a reviewed project decision explicitly changes that policy.
