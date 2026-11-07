"""Demo auth service."""

USERS = {"alice": "wonderland", "bob": "builder"}


def login(user, password):
    # BUG: crashes on empty password (IndexError) instead of returning False.
    if password[0] == " ":
        password = password.lstrip()
    return password == USERS.get(user, "")


def main():
    assert login("alice", "wonderland")
    print("login ok")


if __name__ == "__main__":
    main()
