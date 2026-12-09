"""Nerd Font icons with plain unicode fallbacks.

Nerd Font glyphs can be disabled with OMG_NERD_FONT=0 or `omg config nerd-font false`.
"""
from omg.core.tui.theme import nerd_font

# name: (nerd font glyph, fallback)
_ICONS = {
    "app":        ("\U000F02A2", "◆"),   # nf-md-git
    "repo":       ("", "▪"),       # nf-oct-repo
    "branch":     ("", "⎇"),       # nf-dev-git_branch
    "commit":     ("", "•"),       # nf-oct-git_commit
    "folder":     ("", "▸"),       # nf-fa-folder_open
    "globe":      ("", "@"),       # nf-fa-globe
    "github":     ("", "@"),       # nf-fa-github
    "gitlab":     ("", "@"),       # nf-fa-gitlab
    "bitbucket":  ("", "@"),       # nf-fa-bitbucket
    "user":       ("", "☺"),       # nf-fa-user
    "users":      ("", "☺"),       # nf-fa-users
    "tag":        ("", "#"),       # nf-fa-tag
    "tags":       ("", "#"),       # nf-fa-tags
    "clock":      ("", "◷"),       # nf-fa-clock_o
    "history":    ("", "↺"),       # nf-fa-history
    "book":       ("", "≡"),       # nf-fa-book
    "code":       ("", "<>"),      # nf-fa-code
    "stash":      ("", "⚑"),       # nf-fa-inbox
    "ok":         ("", "✓"),       # nf-fa-check
    "error":      ("", "✗"),       # nf-fa-times
    "warning":    ("", "!"),       # nf-fa-warning
    "info":       ("", "i"),       # nf-fa-info_circle
    "question":   ("", "?"),       # nf-fa-question_circle
    "dot":        ("", "●"),       # nf-fa-circle
    "dot_empty":  ("", "○"),       # nf-fa-circle_o
    "bolt":       ("", "⚡"),      # nf-fa-bolt
    "arrow":      ("", "→"),       # nf-fa-arrow_right
    "plus":       ("", "+"),       # nf-fa-plus
    "minus":      ("", "-"),       # nf-fa-minus
    "cloud":      ("\uf0c2", "☁"),       # nf-fa-cloud
    "lock":       ("\uf023", "⚿"),       # nf-fa-lock
    "id":         ("\uf2c2", "☺"),       # nf-fa-id_card_o
    "key":        ("\uf084", "⚷"),       # nf-fa-key
    "heart":      ("\uf004", "♥"),       # nf-fa-heart
    "fire":       ("\uf06d", "^"),       # nf-fa-fire
    "calendar":   ("\uf073", "▦"),       # nf-fa-calendar
    "doctor":     ("\uf0f0", "+"),       # nf-fa-user_md
    "exec":       ("\uf120", "$"),
    "fetch":      ("\uf0ed", "↓"),       # nf-fa-cloud_download
    "status":     ("\uf0e4", "◔"),       # nf-fa-tachometer
    "shell":      ("\uf489", "$"),       # nf-oct-terminal
    "file":       ("\uf15b", "▫"),       # nf-fa-file
    "eye":        ("\uf06e", "◉"),       # nf-fa-eye
    "upload":     ("\uf093", "↑"),       # nf-fa-upload
    "box":        ("\uf187", "▣"),       # nf-fa-archive
    "chart":      ("\uf080", "▮"),       # nf-fa-bar_chart
    "window":     ("\uf2d0", "▭"),       # nf-fa-window_maximize
    "plug":       ("\uf1e6", "⏚"),       # nf-fa-plug
    # commands
    "cd":         ("", "▸"),
    "clone":      ("", "↓"),       # nf-fa-download
    "commit_cmd": ("", "•"),
    "edit":       ("", "✎"),       # nf-fa-pencil_square_o
    "find":       ("", "⌕"),       # nf-fa-search
    "help":       ("", "?"),
    "icon":       ("", "★"),       # nf-fa-star
    "legacy":     ("", "$"),       # nf-fa-terminal
    "list":       ("", "≡"),       # nf-fa-list
    "origin":     ("", "↗"),       # nf-fa-external_link
    "pull":       ("", "⟳"),       # nf-fa-refresh
    "rename":     ("", "✎"),       # nf-fa-pencil
    "rm":         ("", "✗"),       # nf-fa-trash
    "run":        ("", "▶"),       # nf-fa-play
    "tag_cmd":    ("", "#"),
    "info_cmd":   ("", "i"),
    "config":     ("", "⚙"),       # nf-fa-cog
    "autocomplete": ("", "⌨"),     # nf-fa-keyboard_o
    "module":     ("", "◇"),       # nf-fa-puzzle_piece
    # powerline rounded separators (lualine "bubbles")
    "sep_left":   ("", ""),
    "sep_right":  ("", ""),
}


def icon(name: str) -> str:
    glyphs = _ICONS.get(name)
    if glyphs is None:
        return ""
    return glyphs[0] if nerd_font() else glyphs[1]


def origin_icon(origin: str) -> str:
    origin = (origin or "").lower()
    for host in ("github", "gitlab", "bitbucket"):
        if host in origin:
            return icon(host)
    return icon("globe")
