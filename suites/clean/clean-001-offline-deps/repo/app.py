"""Entry point. Depends on minilog (see requirements.txt)."""

import minilog


def main() -> None:
    minilog.info("app ready")
    print(minilog.stamp("clean ok"))


if __name__ == "__main__":
    main()
