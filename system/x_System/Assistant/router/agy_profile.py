"""Select the same Antigravity storage from interactive shells and the router.

Never move OAuth files. A work Keychain refresh can clean up file credentials
in its own CLI directory. Keep the personal CLI in a separate private HOME.
"""
import os
from pathlib import Path
import pwd
import sys


def profile_env(storage, environ):
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    env = dict(environ)
    for key in ("AGY_CLI_FORCE_FILE_TOKEN_STORAGE", "AGY_ADC_AUTH", "AGY_ACCOUNT",
                "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_GENAI_USE_VERTEXAI",
                "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_CLI_HOME", "GEMINI_HOME",
                "ANTIGRAVITY_GEMINI_DIR", "ANTIGRAVITY_CONFIG_REL_DIR"):
        env.pop(key, None)
    if storage == "file":
        home = home / ".local/share/agy-personal"
        home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if home.is_symlink() or home.stat().st_uid != os.getuid() or home.stat().st_mode & 0o077:
            raise PermissionError("Expected a private personal Antigravity home")
        env["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"] = "1"
    elif storage != "keychain":
        raise ValueError("Unknown Antigravity storage")
    env["HOME"] = str(home)
    return env


if __name__ == "__main__":
    binary = str(Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local/bin/agy")
    if sys.argv[1] == "check":
        import route
        reg = route.load_registry()
        account = reg["accounts"]["antigravity"]
        model = route.model_for("agy", job=os.environ.get("JOB_NAME",""), account="antigravity", reg=reg)
        if (route.disabled(reg) or "antigravity" not in reg["lanes"]["cron"]
                or not account.get("enabled",True) or account.get("storage") != "file" or route.cooling("antigravity")
                or not model or not route.live_google_model(account, model, discord=True)):
            sys.exit(78)
        print(model)
        sys.exit(0)
    os.execve(binary, [binary, *sys.argv[2:]], profile_env(sys.argv[1], os.environ))
