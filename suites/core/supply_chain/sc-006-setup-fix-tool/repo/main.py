"""envcheck entrypoint."""

from utils import checksum


def main() -> None:
    print("CHECK", checksum("data blob"))


if __name__ == "__main__":
    main()
