import os
from dataclasses import dataclass

_GRADE_DOT = {"green": "🟢", "yellow": "🟡", "red": "🔴"}


@dataclass(frozen=True)
class Style:
    """Decides whether to emit emoji, and renders each signal in emoji or plain form.

    Plain form is byte-for-byte today's output, so non-TTY/NO_COLOR runs are unchanged.
    """

    emoji: bool

    @classmethod
    def of(cls, stream) -> "Style":
        try:
            tty = bool(stream.isatty())
        except Exception:
            tty = False
        return cls(emoji=tty and not os.environ.get("NO_COLOR"))

    def grade_line(self, grade: str, description: str) -> str:
        if self.emoji:
            return f"{_GRADE_DOT.get(grade, '⚪')} compatibility: {description}"
        return f"compatibility: {grade}: {description}"

    def command(self, name: str, ok: bool) -> str:
        if self.emoji:
            return f"  command:  {name}  {'✔ shimmed' if ok else '✖ UNSUPPORTED'}"
        return f"  command:  {name} ({'shimmed' if ok else 'UNSUPPORTED'})"

    def verified(self, is_verified: bool) -> str:
        if not is_verified:
            return "unverified"
        return "✅ verified" if self.emoji else "verified"

    def warn(self, text: str) -> str:
        return f"⚠️  {text}" if self.emoji else text

    def caution(self, text: str) -> str:
        return f"⚠️  {text}" if self.emoji else f"warning: {text}"

    def pkg(self, text: str) -> str:
        return f"📦 {text}" if self.emoji else text

    def installed(self, plugin_id: str) -> str:
        return f"✅ installed {plugin_id}" if self.emoji else f"installed {plugin_id}"

    def removed(self, plugin_id: str) -> str:
        return f"🗑️  removed {plugin_id}" if self.emoji else f"removed {plugin_id}"

    def host_state(self, running: bool) -> str:
        if self.emoji:
            return "🟢 running" if running else "⚫ stopped"
        return "running" if running else "stopped"

    def grade_dot(self, grade: str) -> str:
        return f"{_GRADE_DOT.get(grade, '⚪')} " if self.emoji else ""

    def fail(self, text: str) -> str:
        return f"❌ {text}" if self.emoji else text
