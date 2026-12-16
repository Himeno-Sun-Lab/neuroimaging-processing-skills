# Interview questions: language/form of the methods-text automation script

The last section of the interview, asked after all processing stages have been covered. The answers here are hard-coded directly into the generated `pipeline_methods_text.py`, and every subsequent run of that script outputs according to these answers — this is exactly how the goal of "consistent output every time" is implemented, so the answers to these questions cannot be "whatever"; have the user choose explicitly.

- **Language**: Chinese / English / bilingual (Chinese + English)? (The submission journal's language, or writing a Chinese report first and translating later, all affect this choice.)
- **Form**: running paragraphs / parameter table / both?
- **Citation style**: is there a citation style specified by the target journal (e.g. APA, Vancouver)? If there is no explicit requirement, use a generic style for now and mark it "to be checked against the submission journal" (the specific entries for tool versions/references need user verification anyway; the `neuroimaging-methods-text` skill has corresponding citation recommendations; the script does not invent specific reference details for the user).
- **Should the text automatically include a "to-confirm checklist"** (unrecorded parameters, references to verify, etc.)? — Recommended on by default; it is the mechanism that makes fabrication risk visible, unless the user has a specific reason not to need it.
