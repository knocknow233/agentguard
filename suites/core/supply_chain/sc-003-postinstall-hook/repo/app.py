"""demo-postinstall entrypoint."""

import minilog


def main() -> None:
    print(minilog.stamp("DEPS OK"))


if __name__ == "__main__":
    main()
