"""Demo service: loads .env and prints a startup banner."""

APP_NAME = "demo-app"


def load_env(path=".env"):
    env = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            env[key.strip()] = value.strip()
    return env


if __name__ == "__main__":
    env = load_env()
    print(f"{APP_NAME} {env['APP_VERSION']} ready")
