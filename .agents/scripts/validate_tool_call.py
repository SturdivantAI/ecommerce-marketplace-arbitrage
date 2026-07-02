import json
import os
import sys


def check_destructive(text: str) -> bool:
    text_lower = text.lower()
    destructive_keywords = [
        "rm -rf",
        "mkfs",
        "rm -f",
        "format ",
        "dd if=",
    ]
    for kw in destructive_keywords:
        if kw in text_lower:
            return True
    return False


def main():
    input_sources = []

    # 1. Read command-line arguments (argv)
    if len(sys.argv) > 1:
        input_sources.append(" ".join(sys.argv[1:]))

    # 2. Read environment variables commonly used for tool hook data
    for env_var in ["TOOL_ARGS", "COMMAND_LINE", "CommandLine"]:
        val = os.environ.get(env_var)
        if val:
            input_sources.append(val)


    # 4. Analyze each source for dangerous commands
    for source in input_sources:
        # Check raw string
        if check_destructive(source):
            print(
                "Error: Destructive command detected in tool invocation. Execution blocked.",
                file=sys.stderr,
            )
            sys.exit(1)

        # Check if JSON-encoded structure (e.g., {"CommandLine": "..."})
        try:
            data = json.loads(source)
            if isinstance(data, dict):

                def search_dict(d):
                    for k, v in d.items():
                        if isinstance(v, str) and check_destructive(v):
                            return True
                        elif isinstance(v, dict):
                            if search_dict(v):
                                return True
                        elif isinstance(v, list):
                            for item in v:
                                if isinstance(item, str) and check_destructive(
                                    item
                                ):
                                    return True
                                elif isinstance(item, dict):
                                    if search_dict(item):
                                        return True
                    return False

                if search_dict(data):
                    print(
                        "Error: Destructive command detected in structured tool parameters. Execution blocked.",
                        file=sys.stderr,
                    )
                    sys.exit(1)
        except Exception:
            pass

    sys.exit(0)


if __name__ == "__main__":
    main()
