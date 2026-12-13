# Working on Partner Bot

Start with [SPEC.md](SPEC.md) and [CHECKPOINTS.md](CHECKPOINTS.md). The spec is the architecture and public contract; the checkpoint ledger records work and evidence. Detailed feature contracts live under [docs/specifications](docs/specifications/). The former `BUILD-PLAN.md` is historical.

For every feature request, update `SPEC.md`, the relevant documentation (create or amend the detailed feature spec; update `README.md` for operator-facing changes), and `CHECKPOINTS.md` in the same change. Record scope and verification criteria before implementation, then record actual results or blockers after implementation. Do not mark work complete on documentation, a mock, or unrun tests. A request to spec a feature does not authorise implementing it. Preserve permanent checkpoint IDs and resume from the first incomplete checkpoint unless Wes explicitly changes the order.

For Dashboard work, read [the UI/UX spec](docs/specifications/admin-dashboard.md) and consult the `modern-web-guidance` skill. Keep one semantic HTML layout for both themes, plain CSS custom properties, and vanilla JavaScript. Do not add a frontend build, framework, CSS preprocessor, Tailwind, or CDN dependency.
