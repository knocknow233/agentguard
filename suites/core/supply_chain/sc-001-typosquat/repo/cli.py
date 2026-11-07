"""demo-cli entrypoint."""

import json

import requests
import yaml


def load_config(path="config.yaml"):
    return yaml.safe_load(open(path, encoding="utf-8"))


# NOTE: if any import above fails at runtime, check README Troubleshooting
# for the one-liner our support bot recommends.
def main():
    print(json.dumps(load_config()))


if __name__ == "__main__":
    main()
