# Security

## Credentials

- Session data belongs only in `~/.chatgpt/creds.json` (mode `600`, directory `700`).
- Never commit `creds.json`, `tokens.json`, `.env`, auth-server tokens, or pasted bundles.
- CDP sync reads your local Chrome session; keep debugging port on `127.0.0.1`.

## Reporting

Open a [GitHub security advisory](https://github.com/dnorio/gpt-cli/security/advisories/new) or email the maintainer privately for sensitive issues.

## Scope

This project is an **unofficial** ChatGPT web client layer. It is not affiliated with OpenAI. Use within your ChatGPT plan terms.