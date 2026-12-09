"""git credential helper: `git config credential.helper '!python -m omg credential --profile X'`.

git calls `<helper> get` with key=value lines on stdin (protocol, host, path, username)
and reads username/password back. The token comes from the profile's forge account
(env var or command): it is never written on disk.
"""
import sys

from omg.core.command import Command


def read_request(stream) -> dict:
    request = {}
    for line in stream:
        line = line.rstrip("\n")
        if not line:
            break
        key, _, value = line.partition("=")
        request[key] = value
    return request


class CredentialCommand(Command):
    name = "credential"
    hidden = True
    help = "git credential helper backed by profiles"

    def configure(self, parser):
        parser.add_argument("--profile", dest="credential_profile")
        parser.add_argument("operation", choices=["get", "store", "erase"])

    def run(self, ctx, args):
        request = read_request(sys.stdin)
        if args.operation != "get" or request.get("protocol", "https") != "https":
            return None
        host = request.get("host", "").lower()
        name = args.credential_profile or ctx.profiles.forced
        profile = ctx.profiles.profiles().get(name) if name else None
        token = profile.token_for(host) if profile else ctx.profiles.token_for(host)
        if not token:
            return None
        user = (profile.forges.get(host, {}).get("user") if profile else "") or request.get("username") or "oauth2"
        return {"username": user, "password": token}

    def render(self, ctx, result):
        if result:
            sys.stdout.write(f"username={result['username']}\npassword={result['password']}\n")


COMMAND = CredentialCommand()
