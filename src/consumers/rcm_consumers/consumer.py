import os
from mq import AbstractConsumer
from kafka import KafkaConsumer
import boto3
from PIL import Image
from io import BytesIO
import json
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient
import torch
from consumer_models import FactorizationMachine
from const import (
    BOOTSTRAP_SERVERS,
    RCM_CONSUMER_QUEUE,
    MONGO_URL,
    MOVIES_RCM_DB_NAME,
    USER_FEATURES_COLLECTION_NAME,
    RECOMMENDATION_COLLECTION_NAME,
    RCM_USER_BASED_COLLECTION_NAME,
)

# Database name

# MongoDB configuration
client = MongoClient(MONGO_URL)
db = client[MOVIES_RCM_DB_NAME]
user_collection = db[USER_FEATURES_COLLECTION_NAME]
recommendation_collection = db[RECOMMENDATION_COLLECTION_NAME]
rcm_user_based = db[RCM_USER_BASED_COLLECTION_NAME]


# Kafka consumer configuration
class RCMConsumer(AbstractConsumer):
    def __init__(self, bootstrap_servers, queue_name):
        """
        Initialize a new instance of the RCMConsumer class.

        Parameters:
            bootstrap_servers (str): A comma-separated list of one or more Kafka brokers.
            queue_name (str): The name of the Kafka queue to consume from.

        Returns:
            None
        """
        self.bootstrap_servers = bootstrap_servers
        self.queue_name = queue_name
        self.consumer = KafkaConsumer(
            queue_name,
            bootstrap_servers=bootstrap_servers,
            enable_auto_commit=False,  # Disable auto commit to manually control when offsets are committed
            auto_offset_reset="earliest",
            group_id="my-consumer-group",
        )
        self.__initmodel__()

    def __initmodel__(self):
        """
        Initialize the FactorizationMachine model for the RCMConsumer.

        This method loads a pre-trained model checkpoint from a file and sets up
        the FactorizationMachine model with specified input features and factor dimensions.
        The model is then set to evaluation mode.

        The model is used to predict movie recommendations based on user and movie features.

        Returns:
            None
        """
        checkpoint = torch.load("weight.pth")
        self._model = FactorizationMachine(num_inputs=3931, num_factors=100)
        self._model.load_state_dict(checkpoint)
        self._model.eval()

    def _process(self, message, **kwargs):
        """
        Process a message from the RCM queue.

        This function consumes a message from the RCM queue, extracts the user ID and
        movie features from the message, and uses the FactorizationMachine model to
        predict the most suitable 10 movies for the user based on the user's features.
        The 10 movies are then saved to the MongoDB database.

        Args:
            message (str): The message from the RCM queue.

        Returns:
            None
        """
        taken = []
        # Decode and process the message
        while len(taken) < 10:
            data = json.loads(message.value.decode("utf-8"))
            user_id = data["user_id"]
            user_features = get_user_features(user_id)
            movie_features, movie_id = get_random_movie_features()
            padded_movie_features = process_movie_features(
                movie_features, user_features, 3931
            )
            input_model = torch.IntTensor(user_features + padded_movie_features)
            output = self._model(input_model.reshape(1, -1))
            predicted_class = torch.argmax(output).item()
            if predicted_class in {2} and movie_id not in taken:
                taken.append(movie_id)

        save_recommendations_to_mongo(user_id, taken)

        # Save the 10 suitable movies for the user


# Function to download image from MinIO
def get_random_movie_features():
    """
    Retrieve a random document from the movie_features collection in the movie_recommender database,
    and return the value of the 'movie_features' key.

    Returns:
        list: The value of the 'movie_features' key, or None if no document is found.
    """
    # Connect to the MongoDB server

    # Use aggregation to get a random document
    random_document = list(
        recommendation_collection.aggregate([{"$sample": {"size": 1}}])
    )

    # Check if a document was found
    if random_document:
        movie_data = random_document[0]
        return movie_data.get("movie_features", None), movie_data.get("movie_id", None)

    # Return None if no document was found
    return None


def get_user_features(user_id):
    """
    Fetch user features from MongoDB for the given user_id.

    Args:
        user_id (str): The ID of the user.

    Returns:
        list: The user's features if found.

    Raises:
        ValueError: If the user document or 'features' field is missing.
    """
    user_data = user_collection.find_one({"user_id": user_id})

    # Handle missing user or features field
    if not user_data or "features" not in user_data:
        raise ValueError(
            f"User data or 'features' field not found for user_id: {user_id}"
        )

    return user_data["features"]


def process_movie_features(movie_features, new_user_feature, padding_idx):
    """
    Process movie features based on the given data and padding length.

    Args:
        movie_feature (list): List of movie IDs.
        movie_features (list): List of features for each movie.
        new_user_feature (list): Feature vector for a user.
        padding_idx (int): Value used to pad the movie features.

    Returns:
        list: Padded movie feature vectors.
    """
    # Fetch corresponding movie features using the movie_ids

    # Pad movie features
    padded_movie_features = movie_features + [padding_idx] * (
        23 - len(movie_features) - len(new_user_feature)
    )
    return padded_movie_features


def save_recommendations_to_mongo(user_id, taken):
    """
    Save the recommended movie IDs to MongoDB under the user's record.

    Args:
        user_id (str): The user ID.
        taken (list): List of recommended movie IDs.
    """
    # Prepare the document to be saved
    document = {
        "user_id": user_id,  # Use user_id as the document ID
        "recommended_movies": taken,  # Store the list of recommended movie IDs
    }

    # Insert or update the document
    rcm_user_based.update_one(
        {"user_id": user_id},  # Check if a document with the user_id exists
        {"$set": document},  # If exists, update the recommendations
        upsert=True,  # If not exists, create a new document
    )


if __name__ == "__main__":
    consumer = RCMConsumer(BOOTSTRAP_SERVERS, RCM_CONSUMER_QUEUE)
    consumer.start()
