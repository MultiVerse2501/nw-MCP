"""Storage layer: novelWriter file format handling.

Clean-room parsers for ``nwProject.nwx`` and the content documents
(``content/*.md``, historically ``*.nwd``), built from the published
File Format Spec and observation of real project files only (no
novelWriter code is imported or copied), plus project lock detection and
-- in later phases -- the opt-in safe writer.
"""
