import os
import shlex
import shutil
import sys

from omg.core.command import Command

BASH = r'''# oh-my-git shell integration ({shell}) - add to your rc file:
#   eval "$(omg init {shell})"
_omg_bin() {{ {bin} "$@"; }}
export OMG_SHELL={shell}

omg() {{
  if [ "$1" = cd ]; then
    shift
    local __omg_dir
    __omg_dir="$(OMG_SHELL_INTEGRATION=1 _omg_bin cd "$@")" || return $?
    [ -n "$__omg_dir" ] && builtin cd -- "$__omg_dir"
  elif [ "$1" = ui ]; then
    local __omg_file __omg_dir
    __omg_file="$(mktemp)"
    OMG_CD_FILE="$__omg_file" _omg_bin "$@"
    __omg_dir="$(cat "$__omg_file")"; rm -f "$__omg_file"
    [ -n "$__omg_dir" ] && builtin cd -- "$__omg_dir"
  else
    _omg_bin "$@"
  fi
}}
'''

BASH_COMPLETION = r'''
_omg_complete() {
  local line="${COMP_LINE:0:COMP_POINT}" cur IFS
  local -a words candidates
  read -ra words <<< "$line"
  [[ "$line" =~ [[:space:]]$ ]] && words+=("")
  cur="${words[${#words[@]}-1]}"
  IFS=$'\n'
  candidates=($(_omg_bin autocomplete "$(( ${#words[@]} - 1 ))" "${words[@]}" 2>/dev/null | tr ' ' '\n'))
  COMPREPLY=($(compgen -W "${candidates[*]}" -- "$cur"))
  # bash splits words on ':' (repo:path): drop what is already typed before it
  if [[ "$cur" == *:* && "$COMP_WORDBREAKS" == *:* ]]; then
    local prefix="${cur%:*}:"
    COMPREPLY=("${COMPREPLY[@]#"$prefix"}")
  fi
}
complete -o default -F _omg_complete omg
'''

ZSH_COMPLETION = r'''
_omg_zsh_complete() {
  local -a candidates
  candidates=(${(z)"$(_omg_bin autocomplete $((CURRENT - 1)) "${words[@]}" 2>/dev/null)"})
  compadd -Q -- $candidates
}
if (( $+functions[compdef] )); then compdef _omg_zsh_complete omg; fi
'''

FISH = r'''# oh-my-git shell integration (fish) - add to ~/.config/fish/config.fish:
#   omg init fish | source
set -gx OMG_SHELL fish

function _omg_bin
    {bin} $argv
end

function omg
    if test (count $argv) -gt 0; and test "$argv[1]" = cd
        set -l dir (env OMG_SHELL_INTEGRATION=1 {bin} cd $argv[2..-1]); or return $status
        test -n "$dir"; and builtin cd -- $dir
    else if test (count $argv) -gt 0; and test "$argv[1]" = ui
        set -l file (mktemp)
        env OMG_CD_FILE=$file {bin} $argv
        set -l dir (cat $file); rm -f $file
        test -n "$dir"; and builtin cd -- $dir
    else
        _omg_bin $argv
    end
end

function __omg_complete
    set -l words (commandline -opc) (commandline -ct)
    set -l cword (math (count $words) - 1)
    _omg_bin autocomplete $cword $words 2>/dev/null | string split ' '
end
complete -c omg -f -a '(__omg_complete)'
'''


def omg_executable() -> str:
    found = shutil.which("omg")
    if found and os.path.realpath(found) != os.path.realpath(sys.argv[0] if sys.argv else ""):
        return shlex.quote(found)
    if found:
        return shlex.quote(found)
    return f"{shlex.quote(sys.executable)} -m omg"


def script(shell: str, executable: str = None) -> str:
    executable = executable or omg_executable()
    if shell == "fish":
        return FISH.format(bin=executable)
    base = BASH.format(shell=shell, bin=executable)
    return base + (ZSH_COMPLETION if shell == "zsh" else BASH_COMPLETION)


class InitCommand(Command):
    name = "init"
    icon = "shell"
    group = "settings"
    order = 10
    help = "Shell integration (cd, completion)"
    description = ("omg init prints the shell integration: `omg cd` then changes the directory of the\n"
                   "current shell (no sub shell), and completion works for commands, options,\n"
                   "repositories, tags, profiles and selectors.")
    examples = ['eval "$(omg init bash)"    # ~/.bashrc', 'eval "$(omg init zsh)"     # ~/.zshrc',
                "omg init fish | source    # ~/.config/fish/config.fish"]

    def configure(self, parser):
        parser.add_argument("shell", nargs="?", choices=["bash", "zsh", "fish"],
                            help="your shell (default: guessed from $SHELL)")

    def run(self, ctx, args):
        shell = args.shell or os.path.basename(os.environ.get("SHELL", "bash"))
        if shell not in ("bash", "zsh", "fish"):
            shell = "bash"
        return script(shell)


COMMAND = InitCommand()
