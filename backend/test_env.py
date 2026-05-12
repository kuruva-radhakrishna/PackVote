import numpy as np
import pandas as pd
from negotiation_env import PackVoteNegotiationEnv

# 1. Fake the MongoDB Database ("The Board")
# In production, this is pulled from your pymongo bridge
fake_destinations = pd.DataFrame({
    'city_name': ['Miami', 'San Juan', 'Banff'],
    'cost_index': [8, 5, 9],
    # Vibes: [Beach, Nightlife, Nature, City]
    'vibe_vector': [[1.0, 0.8, 0.2, 0.9], [1.0, 0.6, 0.5, 0.7], [0.0, 0.2, 1.0, 0.4]]
})

# 2. Fake the LLM User Constraints
# User 0 wants a cheap beach trip. User 1 wants a luxury mountain trip.
fake_users = {
    "user_0": {
        "budget_index": 6, 
        "vibe_vector": [1.0, 0.5, 0.2, 0.6], 
        "budget_weight": 0.6, 
        "vibe_weight": 0.4
    },
    "user_1": {
        "budget_index": 9, 
        "vibe_vector": [0.0, 0.1, 0.9, 0.2], 
        "budget_weight": 0.3, 
        "vibe_weight": 0.7
    }
}

# 3. Initialize the "Room"
env = PackVoteNegotiationEnv(
    num_agents=2, 
    destinations_df=fake_destinations, 
    user_constraints=fake_users
)
env.reset()

# 4. Run the Simulation Loop
print("Starting Negotiation Simulation...")

for agent in env.agent_iter():
    # Fetch the current state of the environment
    observation, reward, termination, truncation, info = env.last()
    
    if termination or truncation:
        action = None
    else:
        # For the dry run, the agent just takes a completely random action
        # (Propose a random city, or vote 'Accept')
        action = env.action_space(agent).sample()
        
    env.step(action)
    
    if action is not None:
        action_name = "Accept" if action == len(fake_destinations) else fake_destinations.iloc[action]['city_name']
        print(f"{agent} action: {action_name} | Current Reward: {reward:.2f}")

print("Simulation Complete. Final Nash Equilibrium Reached.")