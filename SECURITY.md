# Security

MacroTelos is a small independent research project. There is no guaranteed response time.

## Which versions are covered

Only the latest release and the `main` branch.

## Report a problem

**Do not put details of a security problem in a public issue.**

1. If the repository's **Security** tab shows **Report a vulnerability**, use that. Only the maintainers can read it.
2. If it does not, [open an issue](https://github.com/MacroTelos/MacroTelos/issues) that says only "I would like to report a security problem". A maintainer will arrange a private way to talk.

Please say what you found, how to repeat it, and what it could affect.

## What matters most here

- Anything that saves or sends a key, a contact address or other personal details
- A downloaded file that can run code, or write outside the `data/` folder
- A way to download or store a source without a signed licence policy

The safeguards in place, and the ones that are missing, are listed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), section 4.

A wrong figure is not a security problem, but it matters just as much. Please open an ordinary issue for it.
