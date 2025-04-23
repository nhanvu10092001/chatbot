from fastapi import APIRouter, HTTPException
from bson import ObjectId
from misc.db import movies_db
from user_input.api_models import UserInput
from user_input._utils import map_age_to_group
from misc import mq_factory
from const import (
    OCCUPATIONS,
    USER_FEATURES_COLLECTION_NAME,
    GENDER_INDEX_BY_NAME,
    AGE_INDEX_BY_NAME,
)

# Initialize FastAPI app
router = APIRouter(prefix="/rcm_user_input", tags=["RECOMMENDATIONS"])

# MongoDB connection setup
user_features_collection = movies_db[USER_FEATURES_COLLECTION_NAME]

# Mapping data
gender_index_by_name = GENDER_INDEX_BY_NAME
age_index_by_name = AGE_INDEX_BY_NAME
occupations = OCCUPATIONS
occupation_index_by_name = {name: index for index, name in enumerate(occupations)}

# Offsets
gender_offset = 0
age_offset = gender_offset + len(gender_index_by_name)
occupation_offset = age_offset + len(age_index_by_name)

# Input model for API


@router.post("/process_user/")
def process_user(user: UserInput):
    """
    Processes user information and generates a unique user ID.
    Maps the user's age to the nearest age group and stores all data in MongoDB.
    """
    # Validate occupation
    if user.occupation not in occupation_index_by_name:
        raise HTTPException(status_code=400, detail="Invalid occupation.")

    # Map the user's age to the nearest age group
    age_group = map_age_to_group(user.age)

    # Map features
    gender_index = gender_index_by_name[user.gender] + gender_offset
    age_index = age_index_by_name[age_group] + age_offset
    occupation_index = occupation_index_by_name[user.occupation] + occupation_offset

    # Combine features
    user_features = [gender_index, age_index, occupation_index]

    # Generate a unique user ID
    user_id = str(ObjectId())  # Using MongoDB's ObjectId as the unique ID

    # Save to MongoDB
    user_data = {
        "user_id": user_id,
        "gender": user.gender,
        "age": user.age,
        "age_group": age_group,  # Save the mapped age group
        "occupation": user.occupation,
        "features": user_features,
    }
    user_features_collection.insert_one(user_data)
    producer = mq_factory.create_producer(queue_name="rcm_movie")
    producer.send(value={"user_id": user_id})
    # Return the user ID
    return {"message": "User processed successfully", "user_id": user_id}


@router.get("/valid_options/")
def get_valid_options():
    """
    Returns the valid options for gender, age, and occupation.
    This can be used by the UI to display the available choices to the user.
    """
    return {
        "genders": list(gender_index_by_name.keys()),
        "age_range": {"min": 0, "max": 120},
        "occupations": occupations,
    }
