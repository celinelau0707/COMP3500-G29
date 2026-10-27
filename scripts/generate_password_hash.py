"""Generate Werkzeug-format (scrypt) password hashes for the seeded accounts. To be pasted on Schema.R for pushing to MongoDB.
"""

from __future__ import annotations

try:
    from werkzeug.security import generate_password_hash
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Werkzeug is not installed. Activate your virtual environment and run:\n"
        "    pip install -r requirements.txt\n"
        "(or: pip install Flask)"
    ) from exc

# (username, password) pairs for the seeded demo accounts.
# Edit this list to match the accounts you actually want to seed.
ACCOUNTS: list[tuple[str, str]] = [
    ("admin", "ChangeMe123!"),
    ("inv_staff", "Inv123!"),
    ("cs_staff", "Cs123!"),
    ("ops_mgr", "Ops123!"),
]


def main() -> None:
    hashes = [generate_password_hash(password) for _, password in ACCOUNTS]

    print("# Paste this into the R seed script, replacing the password_hash line:")
    print("password_hash = c(")
    lines = []
    for index, ((username, _), digest) in enumerate(zip(ACCOUNTS, hashes)):
        comma = "," if index < len(ACCOUNTS) - 1 else ""
        lines.append(f'  "{digest}"{comma}  # {username}')
    print("\n".join(lines))
    print(")")
    print()
    print("# Plain one-per-line version:")
    for (username, _), digest in zip(ACCOUNTS, hashes):
        print(f"{username}: {digest}")


if __name__ == "__main__":
    main()
