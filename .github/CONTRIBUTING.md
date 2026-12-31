# Contributing to BHB

Thank you for trying BHB. It is an early experiment that changes along with Blood, which is itself very young.

## Issues, not pull requests

BHB accepts issues but not pull requests, which are turned off for this repository. Please open an issue instead, using one of the templates.

The same goes for patches, diffs and suggested code in an issue: they are not applied. Describe the problem and how to reproduce it, and the fix will be written in the project.

## Before you open an issue

- Search open and closed issues first. If yours already exists, comment only when you have a new reproduction, platform or commit.
- Use the latest commit on main. There are no releases yet, so the commit is the version.
- Keep one problem per issue.
- Check whether the behavior is intended. BHB stops on mistakes PHP only warns about, escapes HTML in <?= ?> by default and renames some PHP functions. These differences are described in references/specifications.md, under Relationship to PHP.
- [Feature development is frozen](../references/specifications.md#scope) while Blood stabilizes. We keep requests for later review. Describe a real use case and check the [deferred and out-of-scope lists](../references/specifications.md#not-included).
- If the bug is in Blood itself and you can reproduce it without BHB, report it to Blood: https://github.com/anomalyco/blood/issues

## What a good report contains

- The commit you built, from git rev-parse --short HEAD.
- Your operating system and architecture, and clang --version if the build fails.
- The full command you ran, including any options for bhb run, bhb bench or bhb serve.
- The smallest .bhb file that shows the problem.
- What you expected and what happened, with the full error output.

## People and agents

These rules apply equally to people and to tools or coding agents filing on someone's behalf. Every issue should be checked by hand and reproduced on the latest commit. Scripts that open issues in bulk are not welcome, and their issues are closed without review.

## Security

Do not report vulnerabilities in public issues. See SECURITY.md in this folder.

## License

By opening an issue you agree that any code in it may be used under the project's MIT license.
