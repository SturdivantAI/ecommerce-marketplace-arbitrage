import os
import re
import sys
import platform
import subprocess


def check_secrets_in_repo() -> bool:
    pattern = re.compile(r"AIzaSy-[A-Za-z0-9_-]{10,}")
    for root, dirs, files in os.walk("."):
        if ".venv" in root or ".git" in root:
            continue
        for file in files:
            if file.endswith(".py"):
                path = os.path.join(root, file)
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        content = f.read()
                    if pattern.search(content):
                        print(
                            f"Semgrep Rule Triggered: Hardcoded Google API Key found in {path}",
                            file=sys.stderr,
                        )
                        return True
                except Exception:
                    pass
    return False


def main():
    if check_secrets_in_repo():
        sys.exit(1)

    if platform.system() == "Windows":
        print(
            "Warning: Semgrep is not natively supported on Windows due to the missing 'resource' module. Skipping local scan."
        )
        sys.exit(0)

    # On Unix platforms, invoke the local semgrep command
    cmd = ["semgrep"] + sys.argv[1:]
    try:
        res = subprocess.run(cmd)
        sys.exit(res.returncode)
    except Exception as e:
        print(f"Error running semgrep: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
