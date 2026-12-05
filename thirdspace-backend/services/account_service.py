from db import (
    chat_links_collection,
    follows_collection,
    hides_collection,
    pending_messages_collection,
    notifications_collection,
    plans_collection,
    posts_collection,
    users_collection,
)
from services.group_service import remove_user_everywhere


def delete_account_data(user_id: str) -> None:
    """Remove everything we store about a user. Safe to run twice.
    Reports are deliberately kept: they are safety records about other people's conduct."""
    posts_collection.delete_many({"userId": user_id})
    plans_collection.delete_many({"authorId": user_id})
    plans_collection.update_many({"participantIds": user_id}, {"$pull": {"participantIds": user_id}})
    follows_collection.delete_many({"$or": [{"followerId": user_id}, {"followeeId": user_id}]})
    pending_messages_collection.delete_many(
        {"$or": [{"senderId": user_id}, {"recipientId": user_id}]}
    )
    chat_links_collection.delete_many({"$or": [{"senderId": user_id}, {"recipientId": user_id}]})
    hides_collection.delete_many({"$or": [{"userId": user_id}, {"targetId": user_id}]})
    notifications_collection.delete_many({"$or": [{"userId": user_id}, {"actorId": user_id}]})
    remove_user_everywhere(user_id)  # group memberships, invitations, pending group messages

    # The profile goes last, so a failure part-way can simply be retried
    users_collection.delete_one({"userId": user_id})