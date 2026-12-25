from django.db.models import Q
from django.utils import timezone

from .models import Message, Profile

# Functions for the messages between a dietitian and a client.

# The client page shows this many messages, until "Load earlier messages" is clicked.
PAGE_SIZE = 30


# Return the full name of a person, or the email if there is no name.
def get_name(user):
    return user.get_full_name() or user.email


# Return the first letters of the name, for example "SA" for "Dr. Sarah Ahmed".
def get_initials(user):
    words = [word for word in get_name(user).split() if not word.endswith(".")]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][0].upper()
    return (words[0][0] + words[-1][0]).upper()


# Return all messages between two people, oldest first.
def get_conversation(person, other):
    return Message.objects.filter(
        Q(sender=person, receiver=other) | Q(sender=other, receiver=person)
    ).order_by("id")


# Put a date above the first message of each day.
# previous is the message before this list, or None if there is none.
def add_dates(chat_messages, previous=None):
    last_day = timezone.localdate(previous.created_at) if previous else None
    for message in chat_messages:
        day = timezone.localdate(message.created_at)
        message.new_day = day if day != last_day else None
        last_day = day
    return chat_messages


# Mark everything that the reader received from the sender as read.
def mark_as_read(reader, sender):
    Message.objects.filter(sender=sender, receiver=reader, is_read=False).update(is_read=True)


# Return one row of the conversation list.
def get_conversation_row(person, other):
    return {
        "user": other,
        "name": get_name(other),
        "initials": get_initials(other),
        "last": get_conversation(person, other).last(),
        "unread": Message.objects.filter(sender=other, receiver=person, is_read=False).count(),
    }


# Return the conversation list of a dietitian: one row for each active client.
def get_dietitian_conversations(dietitian):
    profiles = Profile.objects.filter(
        dietitian=dietitian, user__role="user", user__is_active=True
    ).select_related("user").order_by("user_id")
    rows = [get_conversation_row(dietitian, profile.user) for profile in profiles]
    # The conversation with the newest message comes first.
    return sorted(rows, key=lambda row: row["last"].id if row["last"] else 0, reverse=True)


# Return the conversation list of a client: only the assigned dietitian.
def get_client_conversations(client):
    dietitian = client.profile.dietitian
    return [get_conversation_row(client, dietitian)] if dietitian else []


# Return the messages that a dietitian received from the clients they have now.
def get_received_messages(dietitian):
    return Message.objects.filter(
        receiver=dietitian, sender__profile__dietitian=dietitian, sender__is_active=True
    )


# Count the unread messages of a dietitian, for the sidebar and the dashboard.
def count_unread(dietitian):
    return get_received_messages(dietitian).filter(is_read=False).count()


# Return the 3 newest messages from clients, for the dashboard.
def get_recent_messages(dietitian):
    newest = get_received_messages(dietitian).select_related("sender").order_by("-id")[:3]
    return [
        {"message": message, "name": get_name(message.sender), "initials": get_initials(message.sender)}
        for message in newest
    ]
