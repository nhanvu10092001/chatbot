# Import necessary libraries
import pandas as pd
import numpy as np
from misc.db import movies_db
from const import GENERAL_CHART_COLLECTION_NAME, GENRE_CHART_COLLECTION_NAME, MOVIES_METADATA_COLLECTION_NAME   

# Connect to MongoDB collections
general_chart_collection = movies_db[GENERAL_CHART_COLLECTION_NAME]
genre_chart_collection = movies_db[GENRE_CHART_COLLECTION_NAME]
movies_collection = movies_db[MOVIES_METADATA_COLLECTION_NAME]

def daily_task():
    """
    This function is executed as a scheduled task. It loads movie data from MongoDB,
    processes it to create a general movie chart and genre-specific charts, and then 
    updates MongoDB with these charts. It also updates the `trend_update_processed` 
    field for processed movies.
    """
    
    def load_data_from_mongo():
        """
        Loads movie data from MongoDB that has not been processed yet (`trend_update_processed` = 0).
        It processes the 'genres' field to ensure it is a list and extracts the release year.
        
        Returns:
            DataFrame: Processed movie data.
        """
        cursor = movies_collection.find({"trend_update_processed": 0})
        data = pd.DataFrame(list(cursor))
        
        if not data.empty:
            # Ensure 'genres' is processed as a list, filling empty values with empty string
            data['genres'] = data['genres'].fillna('')  
            # Split by comma and strip spaces
            data['genres'] = data['genres'].apply(lambda x: [genre.strip() for genre in x.split(',')] if isinstance(x, str) else [])
            # Extract year from release date
            data['year'] = pd.to_datetime(data['release_date'], errors='coerce').apply(lambda x: str(x).split('-')[0] if pd.notnull(x) else np.nan)
        
        return data

    def weighted_rating(x, m, C):
        """
        Calculates the weighted rating for a movie based on its vote count and average vote.
        
        Args:
            x (Series): A row of movie data.
            m (float): The minimum vote count required to be considered.
            C (float): The average vote across all movies.
        
        Returns:
            float: The weighted rating for the movie.
        """
        v = x['vote_count']
        R = x['vote_average']
        return (v / (v + m) * R) + (m / (m + v) * C)

    def calculate_c_and_m(data, percentile=0.95):
        """
        Calculates the mean vote (C) and the minimum vote count threshold (m) for the dataset.
        These values are used to calculate weighted ratings and determine qualified movies.
        
        Args:
            data (DataFrame): The movie data.
            percentile (float): The percentile for determining the minimum vote count (default is 95%).
        
        Returns:
            tuple: The mean vote (C) and the minimum vote count (m).
        """
        vote_counts = data[data['vote_count'].notnull()]['vote_count'].astype('int')
        vote_averages = data[data['vote_average'].notnull()]['vote_average'].astype('int')
        C = vote_averages.mean()     # Mean vote across all movies
        m = vote_counts.quantile(percentile)  # 95th percentile vote count threshold across all movies
        return C, m

    def get_qualified_movies(data):
        """
        Filters the movies to get only those that have a vote count greater than or equal to the 
        minimum threshold (m) and valid vote averages. It then calculates the weighted rating 
        for each movie.
        
        Args:
            data (DataFrame): The movie data.
        
        Returns:
            DataFrame: A dataframe containing the top 250 qualified movies based on weighted rating.
        """
        vote_counts = data[data['vote_count'].notnull()]['vote_count'].astype('int')
        vote_averages = data[data['vote_average'].notnull()]['vote_average'].astype('int')
        C = vote_averages.mean()
        m = vote_counts.quantile(0.95)
        qualified = data[(data['vote_count'] >= m) & (data['vote_count'].notnull()) & (data['vote_average'].notnull())][['title', 'year', 'vote_count', 'vote_average', 'popularity', 'genres']]
        qualified['vote_count'] = qualified['vote_count'].astype('int')
        qualified['vote_average'] = qualified['vote_average'].astype('int')
        qualified['wr'] = qualified.apply(weighted_rating, axis=1, args=(m, C))
        return qualified.sort_values('wr', ascending=False).head(250)

    def build_and_save_general_chart(data, C, m):
        """
        Builds the general movie chart based on weighted ratings and saves it to MongoDB.
        
        Args:
            data (DataFrame): The movie data.
            C (float): The average vote across all movies.
            m (float): The minimum vote count required for qualification.
        
        Returns:
            DataFrame: The top 250 movies sorted by weighted rating.
        """
        qualified = data[(data['vote_count'] >= m) & (data['vote_average'].notnull())][['title', 'year', 'vote_count', 'vote_average', 'popularity', 'genres']]
        qualified['vote_count'] = qualified['vote_count'].astype('int')
        qualified['vote_average'] = qualified['vote_average'].astype('int')
        qualified['wr'] = qualified.apply(lambda x: weighted_rating(x, m, C), axis=1)
        general_chart = qualified.sort_values('wr', ascending=False).head(250)
        
        # Convert the DataFrame to a dictionary and save to MongoDB
        general_chart_dict = general_chart.to_dict(orient="records")
        general_chart_collection.delete_many({})  # Clear the previous data
        general_chart_collection.insert_many(general_chart_dict)
        print("General chart saved to MongoDB.")
        return general_chart

    def get_top_genres(qualified, top_n=3):
        """
        Gets the top N genres based on total vote count.
        
        Args:
            qualified (DataFrame): The qualified movie data.
            top_n (int): The number of top genres to return (default is 3).
        
        Returns:
            DataFrame: The top N genres with the highest vote counts.
        """
        genre_counts = qualified.explode('genres')  # Flatten genres into separate rows
        genre_vote_counts = genre_counts.groupby('genres')['vote_count'].sum().reset_index()
        return genre_vote_counts.sort_values('vote_count', ascending=False).head(top_n)

    def build_and_save_genre_chart(genre, data, C, m):
        """
        Builds a genre-specific movie chart and saves it to MongoDB.
        
        Args:
            genre (str): The genre for which to build the chart.
            data (DataFrame): The movie data.
            C (float): The average vote across all movies.
            m (float): The minimum vote count required for qualification.
        """
        genre_data = data[data['genres'].apply(lambda genres: genre in genres)]  # Filter by genre
        qualified = genre_data[(genre_data['vote_count'] >= m) & (genre_data['vote_average'].notnull())][['title', 'year', 'vote_count', 'vote_average', 'popularity']]
        qualified['vote_count'] = qualified['vote_count'].astype('int')
        qualified['vote_average'] = qualified['vote_average'].astype('int')
        qualified['wr'] = qualified.apply(lambda x: weighted_rating(x, m, C), axis=1)
        genre_chart = qualified.sort_values('wr', ascending=False).head(250)
        
        # Convert to dictionary, add genre info, and save to MongoDB
        genre_chart_dict = genre_chart.to_dict(orient="records")
        for movie in genre_chart_dict:
            movie["genre"] = genre  # Add genre field for filtering in MongoDB
        genre_chart_collection.insert_many(genre_chart_dict)
        print(f"Genre chart for {genre} saved to MongoDB.")

    def main():
        """
        Main function to load data, calculate C and m, and build/save both general and genre charts.
        """
        # Load unprocessed movie data
        data = load_data_from_mongo()
        
        # Skip processing if no new data
        if data.empty:
            print("No new movies to process.")
            return

        # Calculate common C and m values
        C, m = calculate_c_and_m(data)
        
        # Save the general movie chart to MongoDB
        general_chart = build_and_save_general_chart(data, C, m)
        
        # Get the top genres and save individual genre charts
        top_genres = get_top_genres(general_chart)
        genre_chart_collection.delete_many({})  # Clear previous genre charts
        for genre in top_genres['genres'].tolist():
            build_and_save_genre_chart(genre, data, C, m)

        # Update processed flag for movies
        movies_collection.update_many({"trend_update_processed": 0}, {"$set": {"trend_update_processed": 1}})
        print("Updated trend_update_processed field for processed movies.")

    # Run the main function
    main()
