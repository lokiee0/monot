from tidepool.poller import poll_station


def backfill_range(station, first_day, last_day):
    return [poll_station(station, day) for day in range(first_day, last_day + 1)]
