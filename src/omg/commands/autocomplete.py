import sys

from omg.core.command import Command


class AutocompleteCommand(Command):
    name = "autocomplete"
    hidden = True
    help = "Completion engine used by the shell integration"
    description = "omg autocomplete prints completion candidates (used by `omg init <shell>`)."

    def configure(self, parser):
        parser.add_argument("COMP_CWORD", help="index of the current word")
        parser.add_argument("COMP_WORDS", nargs="*", help="words of the command line")

    def parse(self, argv):
        # never fail: the shell is waiting for an answer
        if not argv or not argv[0].isdigit():
            sys.exit(1)
        import argparse
        return argparse.Namespace(COMP_CWORD=int(argv[0]), COMP_WORDS=argv[1:])

    def run(self, ctx, args):
        from omg.core.completion import complete
        current = args.COMP_WORDS[args.COMP_CWORD] if args.COMP_CWORD < len(args.COMP_WORDS) else ""
        candidates = complete(args.COMP_WORDS, args.COMP_CWORD)
        print(" ".join(c for c in candidates if c.startswith(current) or not current))


COMMAND = AutocompleteCommand()
