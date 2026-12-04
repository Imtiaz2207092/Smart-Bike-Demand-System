SHORTAGE_THRESHOLD = 0.20
SURPLUS_THRESHOLD = 0.80


def classify_station_status(
    available_bikes: int | None,
    capacity: int | None,
) -> str:
    if available_bikes is None or capacity in (None, 0):
        return "no_data"
    if available_bikes <= capacity * SHORTAGE_THRESHOLD:
        return "shortage"
    if available_bikes >= capacity * SURPLUS_THRESHOLD:
        return "surplus"
    return "balanced"
