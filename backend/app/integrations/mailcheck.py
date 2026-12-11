"""Check the mailbox settings in .env without sending anything:

    docker compose exec backend python -m app.integrations.mailcheck

Logs in to SMTP and IMAP and prints ok or the provider's error. Passwords are never printed.
"""
from .messaging import EmailChannel


def main() -> int:
    ch = EmailChannel()
    r = ch.check()
    print(f"server : {ch.host}:{ch.port} ({'SSL' if ch.use_ssl else 'STARTTLS' if ch.use_tls else 'plain'})"
          f"{'  <- local test inbox (Mailpit), mail does not leave this computer' if ch.is_test_server else ''}")
    print(f"from   : {r['from']}")
    print(f"smtp   : {r['smtp']}")
    print(f"imap   : {ch.imap_host or '-'}  {r['imap']}")
    return 0 if r["smtp"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
