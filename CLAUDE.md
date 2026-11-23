# Working in this repo

- When asked for a code review and/or security review, fix the findings in the same turn, then report what was fixed. Don't stop at a list of findings and wait to be asked.
- Run the end-to-end test after changes: `xvfb-run -a npm test` on headless Linux, `npm test` elsewhere.
