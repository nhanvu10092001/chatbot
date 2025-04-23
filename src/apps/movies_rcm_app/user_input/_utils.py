def map_age_to_group(age: int) -> int:
    """
    Maps a given age to the nearest age group defined in `age_index_by_name`.
    """
    age_index_by_name = {1: 0, 18: 1, 25: 2, 35: 3, 45: 4, 50: 5, 56: 6}
    age_keys = sorted(age_index_by_name.keys())
    for group in age_keys:
        if age <= group:
            return group
    return age_keys[-1]  # If age exceeds all keys, return the last group
