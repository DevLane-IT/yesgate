# Security policy

## Reporting a problem

Please do not open a public issue. Use the
[private report form on GitHub](https://github.com/DevLane-IT/yesgate/security/advisories/new), or write to
**contact@devlane.fr**, with:

- the version;
- what an attacker could do, and what they need to begin with;
- the steps to reproduce it.

Do not send real secrets. You will get credit in the release notes if you want it.

This project has one maintainer, so no delay is promised, but security reports come before everything else. Please allow
time for a fix before publishing details.

## What counts

Anything that breaks a promise of the [threat model](docs/threat-model.md), for example:

- running an action without an approval, more than once per approval, or with other words than the ones shown;
- approving, lifting a stop, or managing passkeys without a passkey;
- reading outside the declared folders;
- changing the audit log without `verify-log` noticing, beyond the limits listed there.

The limits listed under "What is not protected" are known. Ideas to reduce them are welcome as ordinary issues.

## Supported versions

Only the latest release receives fixes.
