import argparse
from getpass import getpass

from .auth import set_owner_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Configure MindVault's local owner sign-in.")
    parser.add_argument("command", choices=["set-password"])
    parser.parse_args()
    password = getpass("New MindVault password (14+ characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        parser.error("Passwords did not match.")
    try:
        set_owner_password(password)
    except ValueError as error:
        parser.error(str(error))
    print("MindVault owner password configured locally.")


if __name__ == "__main__":
    main()
