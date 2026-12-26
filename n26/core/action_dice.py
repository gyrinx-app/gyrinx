"""Supply actual die faces to an action, from either the table or Gyrinx."""

import json

from n26.core.operations import Refusal
from n26.library.models import Dice


def checked_total(dice, faces):
    """Validate the individual faces before reading a table."""
    count = 2 if dice in (Dice.TWO_D6, Dice.D66, "2d3") else 1
    maximum = 3 if dice in (Dice.D3, "2d3") else 6
    if (
        not isinstance(faces, (list, tuple))
        or len(faces) != count
        or any(type(n) is not int or not 1 <= n <= maximum for n in faces)
    ):
        raise Refusal(f"Check the {Dice.label_for(dice)} roll you entered.")
    return faces[0] * 10 + faces[1] if dice == Dice.D66 else sum(faces)


class ActionDice:
    def __init__(self, entered=""):
        self.manual = bool(entered)
        self.used = []
        try:
            self.pending = json.loads(entered) if entered else []
        except ValueError, RecursionError:
            raise Refusal("Check the dice you entered.") from None
        if not isinstance(self.pending, list):
            raise Refusal("Check the dice you entered.")

    def roll(self, dice):
        if self.manual:
            if not self.pending:
                raise Refusal(f"Enter the {Dice(dice).label} roll before confirming.")
            faces = self.pending.pop(0)
            total = checked_total(dice, faces)
            self.used.append(faces)
        elif dice == Dice.TWO_D6:
            faces = [Dice.roll(Dice.D6), Dice.roll(Dice.D6)]
            total = sum(faces)
        else:
            total = Dice.roll(dice)
            faces = list(Dice.faces(dice, total))
        return total, faces

    def finish(self):
        if self.manual and (self.pending or not self.used):
            raise Refusal("The dice no longer match this action. Review your rolls.")
