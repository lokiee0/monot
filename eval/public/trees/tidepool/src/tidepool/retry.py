MAX_BACKOFF_SECONDS = 30


def backoff_delay(attempt):
    return min(4 * 2 ** attempt, MAX_BACKOFF_SECONDS)
