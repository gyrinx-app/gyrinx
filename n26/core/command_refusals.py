"""A recovered refusal reserves the gang's request key without a ledger entry."""

from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from django.contrib.auth.models import User

from n26.core.models import Gang, ModelChoiceReceipt
from n26.core.operations import Refusal


@dataclass(frozen=True)
class CommandRefusalKey:
    gang: Gang
    actor: User
    request_key: UUID
    action: str
    canonical_payload: str

    def _identity(self):
        return {
            "action": self.action,
            "digest": sha256(self.canonical_payload.encode()).hexdigest(),
        }

    def previous_message(self) -> str | None:
        receipt = ModelChoiceReceipt.objects.filter(
            gang=self.gang, request_key=self.request_key
        ).first()
        if receipt is None:
            return None
        if receipt.actor_id != self.actor.pk or receipt.payload != self._identity():
            raise Refusal("This request was already used for a different decision.")
        return receipt.result["message"]

    def retain(self, message: str) -> None:
        ModelChoiceReceipt.objects.create(
            gang=self.gang,
            actor=self.actor,
            request_key=self.request_key,
            payload=self._identity(),
            result={"outcome": "unavailable", "message": message},
        )
