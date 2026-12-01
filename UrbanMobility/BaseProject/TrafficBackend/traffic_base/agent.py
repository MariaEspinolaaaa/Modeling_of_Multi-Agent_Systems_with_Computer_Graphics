"""
Agents of the zoo mobility simulation.

Zoo theme (equivalent in the original traffic problem):
    Animal              -> car (moves through the zoo paths until it reaches its cage)
    Guard               -> traffic light (zookeeper that stops or lets the animals pass)
    Cage                -> building / obstacle
    CageEntrance        -> destination (entrance to the cage of a species)
    ZooPath             -> road (gives the direction in which animals can move)
    PedestrianCrossing  -> speed bump (people crossing, animals must slow down)
"""

from mesa.discrete_space import CellAgent, FixedAgent

# Extra cost per animal standing on a cell, used to avoid congested paths
CONGESTION_PENALTY = 3.0
# Steps blocked by another animal before trying a different lane/route
BLOCKED_BEFORE_REROUTE = 2

# Heading of the animal for each movement vector (also covers diagonal lane changes)
HEADINGS = {(0, 1): "Up", (0, -1): "Down", (-1, 0): "Left", (1, 0): "Right"}


class Animal(CellAgent):
    """
    Animal that walks through the zoo paths until it reaches the entrance of its cage.

    Subsumption architecture (the first layer whose condition holds wins):
        1. Arrive:          the next cell is its cage entrance -> enter and leave the simulation.
        2. Obey the guard:  the next cell has a guard in yellow or red -> stop.
        3. Don't block:     entering an intersection whose exit is occupied -> stop.
        4. Pedestrians:     the next cell is a pedestrian crossing -> stop before it (speed bump).
        5. Avoid collision: the next cell has another animal -> wait, and after a few
                            steps change lane or re-plan the route (avoid congestion).
        6. Move:            follow the planned route.
    """
    def __init__(self, model, cell, species = None, target = None):
        """
        Creates a new animal.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            species: Species of the animal (it goes to a cage of that species)
            target: CageEntrance agent the animal wants to reach
        """
        super().__init__(model)
        self.cell = cell
        self.species = species
        self.target = target

        # Heading used by the visualization to rotate the 3D model
        self.direction = model.path_directions.get(cell.coordinate, "Right")
        self.previous_position = cell.coordinate

        # Planned route: list of cells to visit, ending in the target
        self.route = []
        # Steps waiting behind another animal (resets when it moves)
        self.blocked_steps = 0
        # Steps already waited in front of the current pedestrian crossing
        self.crossing_wait = 0

        # Performance metrics of this agent
        self.spawn_step = model.steps
        self.steps_moving = 0
        self.steps_waiting = 0
        self.reroutes = 0
        self.lane_changes = 0
        # Last decision taken, useful for the visualization and the report
        self.status = "spawned"

        self.plan_route()

    # ---------- Perception ----------

    def agents_at(self, position, agent_type):
        """ Agents of a given type standing on a cell. """
        return [a for a in self.model.grid[position].agents if isinstance(a, agent_type)]

    def has_animal(self, position):
        return len(self.agents_at(position, Animal)) > 0

    def guard_at(self, position):
        guards = self.agents_at(position, Guard)
        return guards[0] if guards else None

    def crossing_at(self, position):
        crossings = self.agents_at(position, PedestrianCrossing)
        return crossings[0] if crossings else None

    def congestion_weight(self, u, v, data):
        """ Edge cost for A*: base cost + penalty if another animal is on the cell. """
        cost = data["weight"]
        if v in self.model.graph and v != self.target.cell.coordinate and self.has_animal(v):
            cost += CONGESTION_PENALTY
        return cost

    # ---------- Planning ----------

    def plan_route(self, start = None):
        """ Plans the route to the target avoiding congested cells. Returns True if it found one. """
        start = start or self.cell.coordinate
        route = self.model.find_route(start, self.target.cell.coordinate, self.congestion_weight)
        if route is not None:
            self.route = route
            return True
        return False

    def try_alternative(self):
        """
        When blocked: looks at the free cells it can reach in one move (other lanes,
        turns) and chooses the one with the cheapest route to the target.
        """
        current = self.cell.coordinate
        best = None
        for option in self.model.graph.successors(current):
            if option == self.route[0] or self.has_animal(option):
                continue
            guard = self.guard_at(option)
            if guard is not None and not guard.state:
                continue
            route = self.model.find_route(option, self.target.cell.coordinate, self.congestion_weight)
            if route is None:
                continue
            cost = len(route)
            if best is None or cost < best[0]:
                best = (cost, [option] + route)

        # Only take the detour if it is not much longer than waiting in line
        if best is not None and best[0] <= len(self.route) + 4:
            self.route = best[1]
            self.reroutes += 1
            return True
        return False

    # ---------- Actions ----------

    def wait(self, status):
        self.status = status
        self.steps_waiting += 1

    def move_to(self, position):
        """ Moves one cell along the route, updating the heading. """
        current = self.cell.coordinate
        dx = position[0] - current[0]
        dy = position[1] - current[1]

        if dx != 0 and dy != 0:
            self.lane_changes += 1
        # Heading: the direction of the path in the new cell (or the move itself)
        self.direction = self.model.path_directions.get(position) or HEADINGS.get((dx, dy), self.direction)

        self.previous_position = current
        self.cell = self.model.grid[position]
        self.route.pop(0)
        self.blocked_steps = 0
        self.crossing_wait = 0
        self.steps_moving += 1
        self.status = "moving"

    def arrive(self):
        """ Enters the cage and leaves the simulation. """
        self.model.register_arrival(self)
        self.status = "arrived"
        self.cell = None
        self.remove()

    def step(self):
        """
        Decides what to do in this step following the subsumption layers.
        """
        self.previous_position = self.cell.coordinate

        if not self.route and not self.plan_route():
            self.wait("no_route")
            return

        next_position = self.route[0]

        # 1. Arrive at the cage entrance
        if next_position == self.target.cell.coordinate:
            self.arrive()
            return

        # 2. Obey the guard of the next cell (yellow or red: do not enter)
        guard = self.guard_at(next_position)
        if guard is not None and not guard.state:
            self.wait("stopped_by_guard")
            return

        # 3. Don't block the intersection: only enter it if the cell after the guard is free
        if guard is not None and len(self.route) > 1 and self.has_animal(self.route[1]):
            self.wait("intersection_busy")
            return

        # 4. Pedestrian crossing: stop before it, like a speed bump
        crossing = self.crossing_at(next_position)
        if crossing is not None and self.crossing_wait < crossing.waitTime:
            self.crossing_wait += 1
            self.wait("pedestrian_crossing")
            return

        # 5. Avoid collisions: wait, and if it takes too long change lane or re-plan
        if self.has_animal(next_position):
            self.blocked_steps += 1
            if self.blocked_steps >= BLOCKED_BEFORE_REROUTE and self.try_alternative():
                next_position = self.route[0]
                guard = self.guard_at(next_position)
                if not self.has_animal(next_position) and (guard is None or guard.state):
                    self.move_to(next_position)
                    return
            self.wait("blocked")
            return

        # 6. Move along the route
        self.move_to(next_position)

class Guard(FixedAgent):
    """
    Zoo guard that controls an intersection, like a traffic light.

    All the guards share the same clock (model.steps), so they are synchronized:
    guards on vertical paths and guards on horizontal paths are always in opposite
    phases, which means two crossing flows of animals never pass at the same time.

    Cycle of one guard (length 2 * timeToChange):
        green  -> timeToChange - yellowTime steps (animals may pass)
        yellow -> yellowTime steps (animals must not enter, the intersection clears)
        red    -> timeToChange steps (while the crossing flow has green + yellow)
    """
    def __init__(self, model, cell, state = False, timeToChange = 10, direction = None, yellowTime = 2):
        """
        Creates a new guard.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            state: Whether the guard starts letting animals pass (True) or stopping them (False)
            timeToChange: Duration of each half of the cycle (green + yellow, or red)
            direction: Direction of the flow that this guard controls ("Up", "Down", "Left", "Right")
            yellowTime: Steps in yellow at the end of the green phase
        """
        super().__init__(model)
        self.cell = cell
        self.timeToChange = timeToChange
        self.yellowTime = min(yellowTime, timeToChange - 1)
        self.direction = direction
        # "vertical" or "horizontal", depending on the path it controls
        self.axis = "vertical" if direction in ("Up", "Down") else "horizontal"
        # Guards that start stopping animals are shifted half a cycle
        self.offset = 0 if state else timeToChange

        # state: True only in green (animals may enter). color: "green", "yellow" or "red"
        self.state = state
        self.color = "green" if state else "red"
        self.update_color()

    def update_color(self):
        """ Computes the signal of the guard from the shared model clock. """
        t = (self.model.steps + self.offset) % (2 * self.timeToChange)
        if t < self.timeToChange - self.yellowTime:
            self.color = "green"
        elif t < self.timeToChange:
            self.color = "yellow"
        else:
            self.color = "red"
        self.state = self.color == "green"

    def step(self):
        """
        Updates the signal of the guard. Since it only depends on model.steps,
        the result is the same no matter in which order the agents are activated.
        """
        self.update_color()

class CageEntrance(FixedAgent):
    """
    Entrance to a cage. Each animal goes to an entrance of a cage of its species.
    """
    def __init__(self, model, cell, species = None):
        """
        Creates a new cage entrance
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            species: Species that lives in the cage
        """
        super().__init__(model)
        self.cell = cell
        self.species = species

class Cage(FixedAgent):
    """
    Cage. Animals cannot walk through it (obstacle).
    Every block of connected cages holds one species.
    """
    def __init__(self, model, cell, species = None):
        """
        Creates a new cage.

        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            species: Species that lives in this block of cages
        """
        super().__init__(model)
        self.cell = cell
        self.species = species

class ZooPath(FixedAgent):
    """
    Path of the zoo. Determines where the animals can move, and in which direction.
    """
    def __init__(self, model, cell, direction= "Left"):
        """
        Creates a new path cell.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            direction: Direction of the flow ("Up", "Down", "Left", "Right")
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction

class PedestrianCrossing(FixedAgent):
    """
    Pedestrian crossing (zoo visitors). It works like a speed bump:
    animals must stop before entering the cell, and then cross slowly.
    """
    def __init__(self, model, cell, direction = None, waitTime = 1):
        """
        Creates a new pedestrian crossing.
        Args:
            model: Model reference for the agent
            cell: The initial position of the agent
            direction: Direction of the path where the crossing is placed
            waitTime: Steps that an animal must wait before crossing
        """
        super().__init__(model)
        self.cell = cell
        self.direction = direction
        self.waitTime = waitTime
