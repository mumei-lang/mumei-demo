These minimized Claim Books preserve the `dual_checker_release` objects from
Core's [published #2125 measurement](https://github.com/mumei-lang/mumei/blob/fc3dfbdc290cb61d5761cd640b7530f393e113f7/docs/evidence/2026-12-26-dual-checker-release-profile/measurement.json)
without changing their values or fields:

- Accepted: `positive_anchors.modules[0].runs[0].dual_checker_release`.
- Rejected: `representative.modules[0].runs[0].dual_checker_release`.

The measurement did not store the complete Claim Books. The enclosing
`schema` is from [Core's serializer](https://github.com/mumei-lang/mumei/blob/c9b4549983a920408721c8a9b85fa151504b4aba/mumei-core/src/claimbook.rs).
Refresh the fixtures from Core when adopting a new producer shape.
