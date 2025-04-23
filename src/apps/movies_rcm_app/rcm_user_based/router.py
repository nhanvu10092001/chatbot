import math
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from misc.db import movies_db
from const import (
    MOVIES_METADATA_COLLECTION_NAME,
    MOVIELENS_COLLECTION_NAME,
    RCM_COLLECTION_NAME,
)

router = APIRouter(prefix="/rcm_user_based", tags=["RECOMMENDATIONS"])

# MongoDB setup

rcm_collection = movies_db[RCM_COLLECTION_NAME]
movielens_collection = movies_db[MOVIELENS_COLLECTION_NAME]
movies_metadata_collection = movies_db[MOVIES_METADATA_COLLECTION_NAME]


def sanitize_floats(movie_data):
    """Replace any special float values with None or another placeholder."""
    for movie in movie_data:
        for key, value in movie.items():
            if isinstance(value, float):
                if math.isinf(value) or math.isnan(value):
                    movie[key] = None  # Replace with None or a valid default
    return movie_data


@router.get("/get_recommended_movies/{user_id}")
async def get_recommended_movies(user_id: str):
    """
    Retrieve all movie details for the recommended movies of a given user_id.

    Args:
        user_id (str): The user ID.

    Returns:
        dict: A dictionary containing the user_id and detailed properties of recommended movies.
    """
    # Fetch the recommended movies for the given user_id
    user_data = rcm_collection.find_one({"user_id": user_id})

    if not user_data or "recommended_movies" not in user_data:
        raise HTTPException(
            status_code=404, detail="Recommended movies not found for the given user_id"
        )

    recommended_movie_ids = user_data["recommended_movies"]

    # Fetch movie titles from movielens1m_metadata based on the recommended movie IDs
    movies = list(
        movielens_collection.find(
            {"movieId": {"$in": recommended_movie_ids}}, {"_id": 0, "title": 1}
        )
    )

    if not movies:
        raise HTTPException(
            status_code=404, detail="No titles found for the recommended movies"
        )

    movie_titles = [movie["title"] for movie in movies]

    # Fetch full movie details from movies_metadata based on the titles
    movie_details = list(
        movies_metadata_collection.find({"title": {"$in": movie_titles}}, {"_id": 0})
    )

    if not movie_details:
        raise HTTPException(
            status_code=404, detail="No movie details found for the titles"
        )

    for movie in movie_details:
        if "_id" in movie:
            movie["_id"] = str(movie["_id"])

    # Sanitize floats (handle NaN, Inf, -Inf)
    sanitized_movie_details = sanitize_floats(movie_details)
    # Return the response
    return JSONResponse(
        content={"user_id": user_id, "recommended_movies": sanitized_movie_details}
    )
