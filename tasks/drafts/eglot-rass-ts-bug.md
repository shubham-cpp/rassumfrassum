# DRAFT (not filed): eglot.el's `("rass ts")` alternative can never start

For the user to decide whether to file (OQ5).  Nothing has been posted.
Suggested channel: `M-x report-emacs-bug`.

---

**Subject:** eglot: TypeScript alternative `("rass ts")` names a nonexistent program

In `eglot-server-programs` on master (lisp/progmodes/eglot.el, the
`js-mode`/`typescript-ts-mode` entry, around line 273), the first
alternative is:

    '(("rass ts")
      ("typescript-language-server" "--stdio"))

`eglot-alternatives` turns each alternative into a list with
`(if (listp a) a (list a))` (around line 210).  `("rass ts")` is
already a list whose car is the single string `"rass ts"`, so Eglot
looks for an executable literally named `rass ts`, with a space.  No
such program exists, so this alternative is never chosen.

Two further problems:

- rassumfrassum has no `ts` preset; its TypeScript presets are
  `tslint` (typescript-language-server + eslint) and `tsbiome`
  (typescript-language-server + biome).
- The Python entry just above uses the correct form, `("rass" "python")`.

Suggested fix: `("rass" "tslint")`, or drop the alternative.

To reproduce: install rassumfrassum (`pip install rassumfrassum`) and
typescript-language-server, open a `.ts` file, `M-x eglot`.  Eglot
falls through to `typescript-language-server` instead of rass.

(Reproduction not run: Emacs is not installed on the machine this was
drafted on; the analysis is from reading eglot.el master.)
