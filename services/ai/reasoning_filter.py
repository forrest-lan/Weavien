"""Incremental filtering of model reasoning markup at the output boundary."""


class ReasoningFilter:
    def __init__(self):
        self.in_reasoning = False
        self.pending = ""
        self.reasoning = []

    def feed(self, text: str) -> str:
        self.pending += text
        output = []
        while self.pending:
            marker = "</think>" if self.in_reasoning else "<think>"
            index = self.pending.find(marker)
            if index >= 0:
                self._append(self.pending[:index], output)
                self.pending = self.pending[index + len(marker):]
                self.in_reasoning = not self.in_reasoning
                continue
            # Hold only a suffix which can become a delimiter on the next token.
            held = 0
            for length in range(1, min(len(marker), len(self.pending) + 1)):
                if self.pending.endswith(marker[:length]):
                    held = length
            ready = len(self.pending) - held
            self._append(self.pending[:ready], output)
            self.pending = self.pending[ready:]
            break
        return "".join(output)

    def _append(self, text, output):
        if text:
            (self.reasoning if self.in_reasoning else output).append(text)

    def finish(self) -> str:
        # An unterminated reasoning block stays private even at token limits.
        output = []
        self._append(self.pending, output)
        self.pending = ""
        return "".join(output)
