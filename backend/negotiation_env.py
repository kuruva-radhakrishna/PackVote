import numpy as np
from numpy.linalg import norm
from pettingzoo import AECEnv
from pettingzoo.utils import AgentSelector
from gymnasium import spaces

class PackVoteNegotiationEnv(AECEnv):
    metadata = {
        "render_modes": ["human"],
        "name": "packvote_negotiation_v1"
    }

    def __init__(self, num_agents, destinations_df, user_constraints):
        super().__init__()
        # 1. The Agents: Spin up a distinct AI agent for each user in the group
        self.agents = [f"user_{i}" for i in range(num_agents)]
        self.possible_agents = self.agents[:]
        self.agent_name_mapping = dict(zip(self.agents, list(range(num_agents))))
        
        # 2. The Board: Our converted MongoDB data
        self.destinations = destinations_df
        self.num_destinations = len(destinations_df)
        self.user_constraints = user_constraints
        
        # 3. The Action Space: Propose a destination index OR Accept the current proposal
        # Action Space size = number of destinations + 1 (the 'accept' action)
        self.action_spaces = {
            agent: spaces.Discrete(self.num_destinations + 1) for agent in self.agents
        }
        
        # 4. The State/Observation Space: The currently proposed destination ID
        self.observation_spaces = {
            agent: spaces.Discrete(self.num_destinations) for agent in self.agents
        }
        
        # Internal state tracking
        self.current_proposal = None
        self.acceptances = {agent: False for agent in self.agents}
        self.step_count = 0

    def reset(self, seed=None, options=None):
        """Resets the room for a new negotiation."""
        self.agents = self.possible_agents[:]
        self.rewards = {agent: 0 for agent in self.agents}
        self._cumulative_rewards = {agent: 0 for agent in self.agents}
        self.terminations = {agent: False for agent in self.agents}
        self.truncations = {agent: False for agent in self.agents}
        self.infos = {agent: {} for agent in self.agents}
        self.state = {agent: None for agent in self.agents}
        self.step_count = 0
        
        # Start with a random destination proposed to kick things off
        self.current_proposal = np.random.randint(self.num_destinations)
        self.acceptances = {agent: False for agent in self.agents}
        
        # PettingZoo requires an AgentSelector to manage turn-based logic
        self._agent_selector = AgentSelector(self.agents)
        self.agent_selection = self._agent_selector.next()

    def step(self, action):
        """Processes the agent's move (Propose or Accept) and calculates math."""
        if self.terminations[self.agent_selection] or self.truncations[self.agent_selection]:
            self._was_dead_step(action)
            return

        agent = self.agent_selection
        self.step_count += 1
        
        # Action Logic
        if action == self.num_destinations:
            # Action = "Accept" the current proposal
            self.acceptances[agent] = True
        else:
            # Action = "Counter-propose" a new destination
            self.current_proposal = action
            # Reset everyone else's acceptance since the proposal changed
            self.acceptances = {a: False for a in self.agents}
            self.acceptances[agent] = True

        # Check for Consensus (Nash Equilibrium)
        if all(self.acceptances.values()):
            # Everyone accepted! Calculate the final reward and end the game.
            for a in self.agents:
                self.rewards[a] = self.calculate_reward(a, self.current_proposal)
                self.terminations[a] = True
        else:
            # Game continues, pass to the next agent
            self.agent_selection = self._agent_selector.next()

    def action_space(self, agent):
        """Overrides the action_space function to fix PettingZoo UserWarning."""
        return self.action_spaces[agent]

    def observation_space(self, agent):
        """Overrides the observation_space function to fix PettingZoo UserWarning."""
        return self.observation_spaces[agent]

    def observe(self, agent):
        """What the agent 'sees' (the current proposed destination)."""
        return self.current_proposal
        
    def calculate_reward(self, agent_id, destination_id):
        """
        The mathematical core of the engine.
        Calculates how optimal the destination is for the specific user.
        """
        # Fetch the data
        user_data = self.user_constraints[agent_id]
        dest_data = self.destinations.iloc[destination_id]
        
        # ---------------------------------------------------------
        # Calculate Budget Score (0.0 to 1.0)
        # ---------------------------------------------------------
        user_budget = user_data['budget_index'] 
        dest_cost = dest_data['cost_index']     
        
        if dest_cost <= user_budget:
            f_budget = 1.0 # Perfect! It is within budget.
        else:
            # Heavy penalty for going over budget
            f_budget = max(0.0, 1.0 - ((dest_cost - user_budget) * 0.2))

        # ---------------------------------------------------------
        # Calculate Vibe Score (Cosine Similarity)
        # ---------------------------------------------------------
        user_vibe = np.array(user_data['vibe_vector'])
        dest_vibe = np.array(dest_data['vibe_vector'])
        
        # Prevent division by zero if vectors are entirely empty
        if norm(user_vibe) == 0 or norm(dest_vibe) == 0:
            f_vibe = 0.0
        else:
            f_vibe = np.dot(user_vibe, dest_vibe) / (norm(user_vibe) * norm(dest_vibe))
            
        # ---------------------------------------------------------
        # The Compromise Penalty
        # ---------------------------------------------------------
        # We apply a small negative reward for every turn that passes without consensus.
        p_compromise = 0.01 * self.step_count 
        
        # ---------------------------------------------------------
        # Final Reward Calculation
        # ---------------------------------------------------------
        w1 = user_data.get('budget_weight', 0.5)
        w2 = user_data.get('vibe_weight', 0.5)
        w3 = 1.0 
        
        reward = (w1 * f_budget) + (w2 * f_vibe) - (w3 * p_compromise)
        
        return reward