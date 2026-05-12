import pandas as pd
from pymongo import MongoClient

def get_destinations_dataframe(mongo_uri: str) -> pd.DataFrame:
    """
    Pulls the 'Board' from MongoDB and formats it into a Pandas DataFrame
    for the MARL agents to process.
    """
    client = MongoClient(mongo_uri)
    db = client.packvote_db
    
    # Fetch all destinations, excluding the MongoDB specific '_id' object
    cursor = db.destinations.find({}, {"_id": 0})
    destinations_list = list(cursor)
    
    if not destinations_list:
        return pd.DataFrame() # Return empty if no data exists yet
        
    # Convert list of dictionaries to DataFrame
    df = pd.json_normalize(destinations_list)
    
    # The dataframe will automatically flatten nested objects! 
    # e.g., 'coordinates.lat', 'vibes.beach'
    return df

# Example usage:
# df = get_destinations_dataframe("YOUR_MONGODB_CONNECTION_STRING")
# print(df.head())