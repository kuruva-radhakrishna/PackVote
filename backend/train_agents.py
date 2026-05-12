import ray
from ray import tune
from ray.rllib.env.wrappers.pettingzoo_env import PettingZooEnv
from ray.tune.registry import register_env
import pandas as pd

# Import our completed PettingZoo environment
from negotiation_env import PackVoteNegotiationEnv

# 1. The Same Fake Data from our Dry Run
fake_destinations = pd.DataFrame({
    'city_name': ['Miami', 'San Juan', 'Banff'],
    'cost_index': [8, 5, 9],
    'vibe_vector': [[1.0, 0.8, 0.2, 0.9], [1.0, 0.6, 0.5, 0.7], [0.0, 0.2, 1.0, 0.4]]
})

fake_users = {
    "user_0": {"budget_index": 6, "vibe_vector": [1.0, 0.5, 0.2, 0.6], "budget_weight": 0.6, "vibe_weight": 0.4},
    "user_1": {"budget_index": 9, "vibe_vector": [0.0, 0.1, 0.9, 0.2], "budget_weight": 0.3, "vibe_weight": 0.7}
}

# 2. Environment Creator Function
def env_creator(config):
    # Initialize our custom room
    env = PackVoteNegotiationEnv(
        num_agents=2, 
        destinations_df=fake_destinations, 
        user_constraints=fake_users
    )
    # Wrap it so RLlib can understand the AEC (turn-based) structure
    return PettingZooEnv(env)

# 3. Register the Environment with Ray
env_name = "packvote_negotiation_v1"
register_env(env_name, env_creator)

if __name__ == "__main__":
    # Start the Ray cluster locally
    ray.init()

    print("Starting Ray RLlib Training with PPO...")
    
    # 4. Configure the Algorithm
    # We use Proximal Policy Optimization (PPO), a robust, industry-standard algorithm
    config = {
        "env": env_name,
        "multiagent": {
            "policies": {
                "user_0": (None, None, None, {}),
                "user_1": (None, None, None, {}),
            },
            "policy_mapping_fn": lambda agent_id, episode, worker, **kwargs: agent_id,
        },
        "framework": "torch",
        "num_workers": 1, 
        
        # --- ADD THESE TWO LINES TO FIX THE CRASH ---
        "enable_rl_module_and_learner": False,
        "enable_env_runner_and_connector_v2": False,
    }

    # 5. Run the Training Loop
    # We will run for 10 iterations just to prove the neural networks are learning
    tune.run(
        "PPO",
        name="PPO_PackVote",
        stop={"training_iteration": 10},
        checkpoint_freq=5,
        config=config,
    )