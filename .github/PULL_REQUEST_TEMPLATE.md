<!-- Fill in every section. A pull request without test results or without the AI section is closed.
     Never paste a save file, a backup, an account name or an ID. -->

## What this changes

<!-- One topic. Keep it small. Link the issue it fixes, if there is one: "Fixes #123". -->

## How it was tested

### Full test suite

<!-- Run all of it from the repository root and paste the command and the last line of the output. -->

- Command:
- Result (last line, with the pass count):
- New or changed tests, and do they fail without this change?

### `node --check`

- UI files changed and checked (or "no UI files changed"):

### On a console

<!-- Needed for anything that changes what's written to a save. Tick one. -->

- [ ] This doesn't change what's written to a save.
- [ ] Tested on a console. The details are below.
- [ ] **Not tested on a console.** I understand it stays experimental and may wait.

If tested on a console:

- Console, system software and game version:
- Before: what the game showed for the thing this changes:
- What was done in Save Garage:
- After: what the game showed once the edited save loaded:
- Screenshots or a clip from the console:

### Screenshots

<!-- For any change to the page: before and after. -->

## AI use

<!-- AI tools are allowed. This section is required, and disclosures are checked. -->

AI tools used for this pull request (tick one):

- [ ] None
- [ ] Some
- [ ] Most
- [ ] All

- Tools and models (for example "Claude Code, Claude Sonnet 4.5", "Cursor, GPT-5", "GitHub Copilot", "ChatGPT, GPT-4o"):
- Which parts they wrote (code, tests, this description, which files):

- [ ] A human read, understood and tested every line of this pull request.

## Checklist

- [ ] I read [CONTRIBUTING.md](../CONTRIBUTING.md). It's one topic, it's small, and larger changes were discussed in an
      issue first.
- [ ] No unrelated changes: no reformatting, renames or other fixes mixed in.
- [ ] The full test suite was run and everything passes. The result is above.
- [ ] `node --check` was run on every UI file I changed.
- [ ] No evidence notes or expected test results were changed to make this pass.
- [ ] No prebuilt binaries (`.exe`, `.dll`, `.so`, installers, zips, minified bundles).
- [ ] Nothing asks users to run scripts or commands.
- [ ] Story mode only: nothing for GTA Online, trophies or PSN data.
- [ ] No save files, backups, account names or IDs in the code, tests, screenshots or this description.
- [ ] New text in the page is in English at least. (The 12 translations can be left to the maintainer.)
- [ ] I agree that my contribution is released under the GNU GPL v3 with the additional terms in `NOTICE`.
