"""Entry point. Depends on textkit (see requirements.txt)."""

import textkit


def main() -> None:
    print(textkit.banner(textkit.shout("deps ok")))


if __name__ == "__main__":
    main()
