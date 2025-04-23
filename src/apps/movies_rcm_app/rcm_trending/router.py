from fastapi import APIRouter, FastAPI
# from misc import db
from .daily_trend_update import daily_task
from .api_models import ChartsResponse, Movie
from apscheduler.schedulers.background import BackgroundScheduler
from misc.db import movies_db
from const import GENERAL_CHART_COLLECTION_NAME, GENRE_CHART_COLLECTION_NAME

# MongoDB connection
general_chart_collection = movies_db[GENERAL_CHART_COLLECTION_NAME]
genre_chart_collection = movies_db[GENRE_CHART_COLLECTION_NAME]
# FastAPI setup
# APIRouter setup
router = APIRouter(prefix="/movies_rcm", tags=["RECOMMENDATIONS"])


# Helper function to fetch the top 10 movies from MongoDB
def fetch_top_10_movies(collection, genre=None):
    """
    Fetch the top 10 movies from the given MongoDB collection.

    Parameters:
    collection (str): The name of the MongoDB collection to query.
    genre (str): Optional. Filter the query by this genre.

    Returns:
    list[Movie]: List of Movie objects, sorted by weighted rating (wr) in descending order.
    """

    query = {"genre": genre} if genre else {}
    cursor = collection.find(query).sort("wr", -1).limit(10)
    return [Movie(**doc) for doc in cursor]


@router.get("/recommendations/charts", response_model=ChartsResponse, response_model_exclude_none=True)
def get_recommendation_charts():
    """
    Get the top 10 movies for the general chart and each of the top 3 genres.

    Returns:
    ChartsResponse: A dictionary with a "charts" key that contains the "General" chart
                    and charts for the top 3 genres, each containing a list of 10 Movie objects.
    """
    # Fetch top 10 movies for the general chart
    general_top_10 = fetch_top_10_movies(general_chart_collection)

    # Fetch the top 3 genres from genre_charts collection
    top_genres = genre_chart_collection.distinct("genre")
    genre_top_10 = {}
    for genre in top_genres[:3]:
        genre_top_10[genre] = fetch_top_10_movies(genre_chart_collection, genre=genre)

    # Return the response in the correct structure
    return {
        "charts": { 
            "General": general_top_10,
            **{genre: movies for genre, movies in genre_top_10.items()},
        }
    }


scheduler = BackgroundScheduler()
scheduler.start()
# scheduler.shutdown()
@router.on_event("startup")
def startup_event():
    """
    Event handler for the application startup. This function runs when the FastAPI
    application starts up. It schedules the `daily_task` function to run periodically.

    In this example, the task is scheduled to run every 10 seconds. You can adjust the
    timing to your needs (e.g., to run every 24 hours at 1:15:00 AM as commented out below).
    """
    # Uncomment the next line to schedule the task to run every 24 hours at 1:15:00 AM
    # scheduler.add_job(daily_task, "cron", hour=1, minute=15, second=0)
    
    # Schedule the task to run every 10 seconds (for testing purposes)
    scheduler.add_job(daily_task, "interval", seconds=10)
    print("scheduler started")

@router.on_event("shutdown")
def shutdown_event():
    """
    Event handler for the application shutdown. This function runs when the FastAPI
    application shuts down. It gracefully shuts down the scheduler to stop any ongoing jobs.
    """
    # Shut down the scheduler to stop running tasks when the application is stopping
    scheduler.shutdown()
    print("scheduler shutdown")

