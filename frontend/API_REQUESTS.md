# API change requests

The API contract is frozen at tag `contracts-v1`; changes are additive only (see
`CLAUDE.md` §2). Frontend work that needs a backend change records it here instead of
editing backend code. The backend owner implements it, regenerates the types with
`make api`, updates the MSW handlers, and marks the entry done.

Format: one section per request with the date, the endpoint or model, what is needed and why.
