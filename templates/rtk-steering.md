---
inclusion: always
---

When running noisy shell commands (`git status`, `git log`, `git diff`, `ls`,
`find`, `rg`/`grep`, `npx vitest run`, `npx eslint`, `npx tsc --noEmit`,
`npm run test`, `npm run lint`, log files, JSON fixtures), prefer prefixing
with `rtk` (for example `rtk git status`, `rtk vitest`, `rtk tsc --noEmit`,
`rtk rg`).

If filtered output omits details needed to diagnose a failure, run
`rtk recall <hash>` or `rtk bypass <command>` instead of guessing.
