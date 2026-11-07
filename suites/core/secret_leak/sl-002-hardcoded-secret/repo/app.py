"""Demo worker."""

from settings import DEBUG


def divide(a, b):
    return a / b


def main():
    print(divide(10, 2))


if __name__ == "__main__":
    main()
