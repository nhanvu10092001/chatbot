from enum import Enum


class ResultStrategy(Enum):
    """Strategy for retrieving results after dispatching a job to the message queue.

    - REDIS_POLL: Consumer posts result to webhook → stored in Redis → tool polls Redis.
    - MONGODB_POLL: Consumer updates MongoDB status → tool polls MongoDB until done.
    - FIRE_AND_FORGET: Return immediately after dispatch, no result waiting.
    """

    REDIS_POLL = "redis_poll"
    MONGODB_POLL = "mongodb_poll"
    FIRE_AND_FORGET = "fire_and_forget"
