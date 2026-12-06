"""Backward-compatible timeline model re-export."""

from app.models.event import Event, EventClaimSupport

TimelineEvent = Event

__all__ = ["Event", "TimelineEvent", "EventClaimSupport"]
