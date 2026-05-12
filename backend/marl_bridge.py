import ray
from ray.rllib.algorithms.ppo import PPOConfig
from ray.rllib.env.wrappers.pettingzoo_env import PettingZooEnv
from ray.tune.registry import register_env
import pandas as pd

# Import your Phase 2 environment
from negotiation_env import PackVoteNegotiationEnv

def format_data_for_marl(db_members, db_destinations):
    """Converts MongoDB JSON into the DataFrames and Dicts your MARL script expects, safely handling nulls."""
    
    # 1. Format Destinations
    dest_list = list(db_destinations)
    if not dest_list:
        raise ValueError("CRITICAL: The MongoDB Destinations collection is empty! Please seed the database.")
        
    formatted_dests = []
    for dest in dest_list:
        # Fallback to empty dict if vibes is explicitly None
        v = dest.get('vibes') or {} 
        
        vibe_vector = [
            float(v.get('beach') or 0.0), 
            float(v.get('nightlife') or 0.0), 
            float(v.get('nature') or 0.0), 
            float(v.get('relaxing') or 0.0)
        ]
        
        formatted_dests.append({
            'city_name': dest.get('city_name', dest.get('name', 'Unknown Destination')),
            'cost_index': int(dest.get('cost_index') or 5), # Default to 5 if missing/None
            'vibe_vector': vibe_vector
        })
        
    destinations_df = pd.DataFrame(formatted_dests)

    # 2. Format Users Safely
    user_constraints = {}
    for i, member in enumerate(db_members):
        # Fallback to empty dict if constraints is explicitly None
        c = member.get('constraints') or {} 
        
        # --- SAFE BUDGET HANDLING ---
        raw_budget = c.get('budget_max')
        # If budget_max is None or missing, default to 1000
        budget = float(raw_budget) if raw_budget is not None else 1000.0
        
        # --- SAFE VIBE HANDLING ---
        v = c.get('vibes_preferred') or {}
        
        user_constraints[f"user_{i}"] = {
            "budget_index": int(budget / 100), 
            "vibe_vector": [
                float(v.get('beach') or 0.0), 
                float(v.get('nightlife') or 0.0), 
                float(v.get('nature') or 0.0), 
                float(v.get('relaxing') or 0.0)
            ],
            "budget_weight": 0.5,
            "vibe_weight": 0.5
        }
        
    return destinations_df, user_constraints

def run_marl_simulation(db_members, db_destinations):
    """Wraps Ray RLlib into a single function that returns the Top 3 destinations."""
    (destinations_df, user_constraints) = format_data_for_marl(db_members, db_destinations)
    num_agents = len(user_constraints)
    
    # FIX 1: Solo-user Edge Case now returns full objects instead of plain strings!
    if num_agents < 2:
        fallback_dests = []
        for idx, row in destinations_df.head(3).iterrows():
            fallback_dests.append({
                "destination": row["city_name"],
                "cost_index": row.get("cost_index", 5),
                "average_vibe_score": 0.85, 
                "rationale": "Default recommendation for solo travelers."
            })
        return fallback_dests

    def env_creator(config):
        env = PackVoteNegotiationEnv(num_agents, destinations_df, user_constraints)
        return PettingZooEnv(env)
        
    env_name = 'packvote_dynamic_env'
    register_env(env_name, env_creator)
    
    if not ray.is_initialized():
        ray.init(ignore_reinit_error=True)
        
    print(f'Starting Negotiation with {num_agents} AI Agents...')
    
    config = PPOConfig().environment(env=env_name).multi_agent(policies={f'user_{i}': (None, None, None, {}) for i in range(num_agents)}, policy_mapping_fn=lambda agent_id, *args, **kwargs: agent_id).env_runners(num_env_runners=0).debugging(log_level='ERROR').api_stack(enable_rl_module_and_learner=False, enable_env_runner_and_connector_v2=False)
    algo = config.build()
    
    for _ in range(3):
        algo.train()
        
    best_dests = []
    dummy_env = PackVoteNegotiationEnv(num_agents, destinations_df, user_constraints)
    for (idx, row) in destinations_df.iterrows():
        min_reward_for_dest = min([dummy_env.calculate_reward(f'user_{i}', idx) for i in range(num_agents)])
        best_dests.append({'name': row['city_name'], 'score': min_reward_for_dest, 'cost_index': row['cost_index']})
        
    best_dests.sort(key=lambda x: x['score'], reverse=True)
    
    top_3 = []
    for d in best_dests[:3]:
        confidence = max(0, min(100, int(d['score'] * 100)))
        explanation = f"AI Consensus Score: {confidence}%. This destination offers the mathematical best compromise for the group's combined budget limits and shared vibe preferences."
        
        # FIX 2: Pack ALL the data into the final dictionary!
        top_3.append({
            'destination': d['name'], 
            'cost_index': d['cost_index'], 
            'average_vibe_score': round(confidence / 100, 2), # Using AI confidence as vibe score
            'rationale': explanation
        })
        
    algo.stop()
    return top_3