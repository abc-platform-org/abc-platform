"""Canonical link from a local calendar appointment to the existing ENG-01 broker."""
from uuid import UUID

from .store import DomainError


def resolve_appointment(con, requested):
    """Derive authority-bearing fields from the booking, never from the browser."""
    raw = requested["appointment_id"]
    try:
        appointment = UUID(raw)
        if str(appointment) != raw:
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise DomainError(400, "invalid_consultation_appointment") from None
    row = con.execute("SELECT abc.salon_consultation_appointment(%s) AS booking",
                      (appointment,)).fetchone()
    booking = row["booking"] if row else None
    if not booking or any(booking.get(field) != value for field, value in requested.items()):
        raise DomainError(403, "consultation_appointment_unavailable")
    return booking
