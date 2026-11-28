from dataclasses import dataclass

from closeout.reconcile import Reconciliation


@dataclass(frozen=True)
class CloseException:
    status: str
    details: dict

    def as_dict(self):
        return {'status': self.status, **self.details}


def summarize_exceptions(result: Reconciliation):
    if result.unverified:
        return tuple(CloseException('pending', item) for item in result.unverified)
    return tuple(CloseException('not_displayed', item) for item in result.not_displayed)
