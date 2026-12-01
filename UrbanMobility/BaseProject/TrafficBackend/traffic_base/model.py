from mesa import Model, DataCollector
from mesa.discrete_space import OrthogonalMooreGrid
from .agent import *
import json
import os
import networkx as nx

# Base folder of the backend, so the files can be found no matter where the server is launched from
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Movement vector (dx, dy) for each path direction. The y axis grows upwards in the grid.
DIRECTION_VECTORS = {
    "Up": (0, 1),
    "Down": (0, -1),
    "Left": (-1, 0),
    "Right": (1, 0),
}

PATH_SYMBOLS = ["v", "^", ">", "<"]
GUARD_SYMBOLS = ["S", "s"]

# Cost of each type of movement in the path graph.
# Lane changes cost a bit more so animals only change lanes when it is worth it.
FORWARD_COST = 1.0
TURN_COST = 1.0
LANE_CHANGE_COST = 1.5

# Every block of connected cages holds one species
ZOO_SPECIES = ["lion", "elephant", "giraffe", "zebra", "penguin", "monkey"]


class ZooModel(Model):
    """
    Zoo mobility model, built from a city map:
        roads -> zoo paths, traffic lights -> guards, buildings -> cages,
        destinations -> cage entrances, cars -> animals.

    Args:
        N: Maximum number of animals added in each spawn round (one per free corner)
        seed: Random seed for the model
        map_file: Name of the map inside city_files
        guard_phase: Steps of each half of the guard cycle (green + yellow / red)
        yellow_time: Steps that each guard stays in yellow
        num_crossings: Number of pedestrian crossings placed on the paths
        spawn_interval: Every how many steps new animals enter the zoo
    """

    def __init__(self, N, seed=42, map_file="2025_base.txt", guard_phase=10,
                 yellow_time=2, num_crossings=8, spawn_interval=10):

        # The seed may arrive as text from the Solara input box
        super().__init__(rng=int(seed) if seed is not None else None)

        # Load the map dictionary. The dictionary maps the characters in the map file to the corresponding agent.
        with open(os.path.join(BASE_DIR, "city_files", "mapDictionary.json")) as dictFile:
            dataDictionary = json.load(dictFile)

        self.num_agents = N
        self.spawn_interval = spawn_interval

        # Performance metrics of the whole simulation
        self.spawned = 0
        self.arrived = 0
        self.travel_times = []      # steps from spawn to arrival of each animal
        self.waiting_times = []     # steps waiting of each animal that arrived
        self.total_reroutes = 0
        self.total_lane_changes = 0
        self.guards = []
        self.entrances = []
        self.cages = []
        self.crossings = []
        # Dictionary {(x, y): direction} with the direction of every walkable cell (paths and guards)
        self.path_directions = {}

        # Load the map file. The map file is a text file where each character represents an agent.
        with open(os.path.join(BASE_DIR, "city_files", map_file)) as baseFile:
            lines = [line.strip() for line in baseFile.readlines() if line.strip()]

        self.width = len(lines[0])
        self.height = len(lines)

        self.grid = OrthogonalMooreGrid(
            [self.width, self.height], capacity=100, torus=False, random=self.random
        )

        # Symbols indexed by grid coordinate (x, y). Row 0 of the file is the top of the grid.
        self.symbols = {
            (c, self.height - r - 1): col
            for r, row in enumerate(lines)
            for c, col in enumerate(row)
        }

        # Species of every cage/entrance cell, grouped by block
        self.species_map = self.assign_species()

        # Goes through each character in the map file and creates the corresponding agent.
        for (x, y), symbol in self.symbols.items():

            cell = self.grid[(x, y)]

            if symbol in PATH_SYMBOLS:
                direction = dataDictionary[symbol]
                ZooPath(self, cell, direction)
                self.path_directions[(x, y)] = direction

            elif symbol in GUARD_SYMBOLS:
                # Guards (traffic lights) stand over a path, so the cell also gets a ZooPath
                # agent with the direction of the flow that goes through it.
                direction = self.infer_guard_direction(x, y)
                ZooPath(self, cell, direction)
                self.path_directions[(x, y)] = direction

                # "S" guards (vertical paths) start in red and "s" guards (horizontal
                # paths) start in green. All of them use the same phase length:
                # the values of the dictionary (15 and 7) would make the two groups
                # drift apart and give green to crossing flows at the same time.
                agent = Guard(
                    self,
                    cell,
                    False if symbol == "S" else True,
                    guard_phase,
                    direction,
                    yellow_time,
                )
                self.guards.append(agent)

            elif symbol == "#":
                agent = Cage(self, cell, self.species_map.get((x, y)))
                self.cages.append(agent)

            elif symbol == "D":
                agent = CageEntrance(self, cell, self.species_map.get((x, y)))
                self.entrances.append(agent)

        # Animals enter the zoo through the corners of the map
        corners = [
            (0, 0),
            (0, self.height - 1),
            (self.width - 1, 0),
            (self.width - 1, self.height - 1),
        ]
        self.spawn_points = [pos for pos in corners if pos in self.path_directions]

        # Directed graph with every legal movement between cells, used for route planning
        self.graph = self.build_path_graph()

        # Pedestrian crossings (speed bumps) on straight segments of the paths
        self.place_crossings(num_crossings)

        # Metrics collected every step (useful for the report)
        self.datacollector = DataCollector(model_reporters={
            "Active animals": lambda m: len(m.animals),
            "Spawned": lambda m: m.spawned,
            "Arrived": lambda m: m.arrived,
            "Average travel time": lambda m: m.average(m.travel_times),
            "Waiting animals": lambda m: sum(1 for a in m.animals if a.status != "moving"),
        })

        # The first animals enter at step 0
        self.spawn_animals()
        self.datacollector.collect(self)

        self.running = True

    def infer_guard_direction(self, x, y):
        """
        Guards (traffic lights) do not have a direction in the map file.
        The direction is taken from the path that flows into the guard.
        If no path flows into it, the path that leaves the guard is used instead.
        """
        # 1. A neighbor path that points towards this cell
        for direction, (dx, dy) in DIRECTION_VECTORS.items():
            neighbor = (x - dx, y - dy)
            if self.symbols.get(neighbor) in PATH_SYMBOLS:
                if self.symbol_direction(self.symbols[neighbor]) == direction:
                    return direction

        # 2. A neighbor path that continues away from this cell
        for direction, (dx, dy) in DIRECTION_VECTORS.items():
            neighbor = (x + dx, y + dy)
            if self.symbols.get(neighbor) in PATH_SYMBOLS:
                if self.symbol_direction(self.symbols[neighbor]) == direction:
                    return direction

        return None

    def build_path_graph(self):
        """
        Builds a directed graph where the nodes are the walkable cells (paths and
        guards) plus the cage entrances. An edge (a, b) means that an animal
        standing on cell a can move to cell b in one step:

        - Forward: to the next cell in the direction of the path, unless that cell
          goes in the opposite direction.
        - Turn: to a side cell whose path leaves in that side's direction
          (e.g. from a "v" path into a ">" path on its right).
        - Lane change: diagonally forward into a parallel lane with the same direction.
        - Entrance: into a cage entrance next to the path. Entrances have
          no outgoing edges, since animals leave the simulation there.
        """
        graph = nx.DiGraph()
        entrance_cells = {pos for pos, symbol in self.symbols.items() if symbol == "D"}
        opposite = {"Up": "Down", "Down": "Up", "Left": "Right", "Right": "Left"}

        graph.add_nodes_from(self.path_directions)
        graph.add_nodes_from(entrance_cells)

        for (x, y), direction in self.path_directions.items():
            dx, dy = DIRECTION_VECTORS[direction]

            # Forward movement
            forward = (x + dx, y + dy)
            forward_direction = self.path_directions.get(forward)
            if forward_direction is not None and forward_direction != opposite[direction]:
                graph.add_edge((x, y), forward, weight=FORWARD_COST, move="forward")

            # The two side directions are perpendicular to the current one
            for side_direction, (sx, sy) in DIRECTION_VECTORS.items():
                if side_direction in (direction, opposite[direction]):
                    continue

                # Turn into a path that leaves to that side.
                # If the path ends (no forward cell), the animal may also move sideways
                # into any lane that does not come back towards it, so it never gets stuck.
                side = (x + sx, y + sy)
                side_road = self.path_directions.get(side)
                road_ends = forward not in self.path_directions
                if side_road == side_direction or (
                        road_ends and side_road is not None
                        and side_road != opposite[side_direction]):
                    graph.add_edge((x, y), side, weight=TURN_COST, move="turn")

                # Lane change: diagonal cell in a parallel lane with the same direction.
                # Only allowed if the lane next to the animal is also a parallel lane.
                diagonal = (x + dx + sx, y + dy + sy)
                if (self.path_directions.get(diagonal) == direction
                        and self.path_directions.get(side) == direction):
                    graph.add_edge((x, y), diagonal, weight=LANE_CHANGE_COST, move="lane_change")

            # Enter an adjacent cage entrance
            for nx_, ny_ in [(x + vx, y + vy) for vx, vy in DIRECTION_VECTORS.values()]:
                if (nx_, ny_) in entrance_cells:
                    graph.add_edge((x, y), (nx_, ny_), weight=FORWARD_COST, move="entrance")

        return graph

    @staticmethod
    def manhattan(a, b):
        """Heuristic for A*: Manhattan distance between two cells."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def find_route(self, start, goal, weight="weight"):
        """
        Shortest route from start to goal using A* over the path graph.
        `weight` can be the edge attribute name or a function (u, v, data) -> cost,
        which lets the animals add extra cost to congested cells.
        Returns the list of cells after `start` (ending in `goal`), or None if there is no route.
        """
        try:
            path = nx.astar_path(self.graph, start, goal, heuristic=self.manhattan, weight=weight)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        return path[1:]

    def reachable_entrances(self, start, species=None):
        """Cage entrances (optionally of one species) that can be reached from a given cell."""
        if start not in self.graph:
            return []
        reachable = nx.descendants(self.graph, start)
        return [e for e in self.entrances
                if e.cell.coordinate in reachable and (species is None or e.species == species)]

    @staticmethod
    def symbol_direction(symbol):
        return {"^": "Up", "v": "Down", "<": "Left", ">": "Right"}.get(symbol)

    def assign_species(self):
        """
        Groups the connected cage and entrance cells into blocks (flood fill)
        and assigns a random species to each block.
        Returns a dictionary {(x, y): species}.
        """
        species_map = {}
        block_cells = {pos for pos, symbol in self.symbols.items() if symbol in ["#", "D"]}

        for start in sorted(block_cells):
            if start in species_map:
                continue

            species = self.random.choice(ZOO_SPECIES)
            stack = [start]
            species_map[start] = species

            while stack:
                x, y = stack.pop()
                for dx, dy in DIRECTION_VECTORS.values():
                    neighbor = (x + dx, y + dy)
                    if neighbor in block_cells and neighbor not in species_map:
                        species_map[neighbor] = species
                        stack.append(neighbor)

        return species_map

    def cross_section(self, x, y):
        """
        Cells of the path that cross (x, y) perpendicular to its direction:
        all the parallel lanes with the same direction, side by side.
        Returns None if the section touches another path (it is an intersection).
        """
        direction = self.path_directions[(x, y)]
        dx, dy = DIRECTION_VECTORS[direction]
        sx, sy = dy, dx  # perpendicular axis
        section = [(x, y)]
        for sign in (1, -1):
            cx, cy = x + sign * sx, y + sign * sy
            while self.path_directions.get((cx, cy)) == direction:
                section.append((cx, cy))
                cx, cy = cx + sign * sx, cy + sign * sy
            # The section must end in a cage block or the border of the map
            if (cx, cy) in self.path_directions:
                return None
        return section

    def place_crossings(self, num_crossings, min_distance=6):
        """
        Places pedestrian crossings (speed bumps) across straight path segments,
        covering all the lanes of the segment and far from guards and intersections.
        """
        candidates = []
        for (x, y), direction in self.path_directions.items():
            if self.symbols[(x, y)] not in PATH_SYMBOLS:
                continue
            dx, dy = DIRECTION_VECTORS[direction]
            section = self.cross_section(x, y)
            if section is None or min(section) != (x, y):
                continue
            # The two cells before and after must be the same straight segment
            straight = True
            for k in (-2, -1, 1, 2):
                for (cx, cy) in section:
                    pos = (cx + k * dx, cy + k * dy)
                    if (self.symbols.get(pos) not in PATH_SYMBOLS
                            or self.path_directions.get(pos) != direction
                            or self.cross_section(*pos) is None):
                        straight = False
            if straight:
                candidates.append(sorted(section))

        # Sort first so the result only depends on the seed
        candidates.sort()
        self.random.shuffle(candidates)
        chosen = []
        for section in candidates:
            if len(chosen) >= num_crossings:
                break
            if all(self.manhattan(section[0], other[0]) >= min_distance for other in chosen):
                chosen.append(section)

        for section in chosen:
            for pos in section:
                crossing = PedestrianCrossing(self, self.grid[pos], self.path_directions[pos])
                self.crossings.append(crossing)

    @property
    def animals(self):
        """ Animals that are currently walking in the zoo. """
        return [a for a in self.agents if isinstance(a, Animal)]

    @staticmethod
    def average(values):
        return sum(values) / len(values) if values else 0

    def spawn_animals(self):
        """
        Adds one animal in every free corner (up to N per round).
        Each animal picks a random cage entrance and gets the species of that cage.
        Returns how many animals were added.
        """
        added = 0
        for position in self.spawn_points:
            if added >= self.num_agents:
                break
            cell = self.grid[position]
            if any(isinstance(a, Animal) for a in cell.agents):
                continue
            entrances = self.reachable_entrances(position)
            if not entrances:
                continue
            target = self.random.choice(entrances)
            Animal(self, cell, target.species, target)
            added += 1
        self.spawned += added
        return added

    def register_arrival(self, animal):
        """ Called by an animal when it reaches its cage entrance. """
        self.arrived += 1
        self.travel_times.append(self.steps - animal.spawn_step)
        self.waiting_times.append(animal.steps_waiting)
        self.total_reroutes += animal.reroutes
        self.total_lane_changes += animal.lane_changes

    def get_stats(self):
        """ Summary of the performance metrics of the simulation. """
        return {
            "step": self.steps,
            "running": self.running,
            "spawned": self.spawned,
            "arrived": self.arrived,
            "active": len(self.animals),
            "average_travel_time": round(self.average(self.travel_times), 2),
            "average_waiting_time": round(self.average(self.waiting_times), 2),
            "reroutes": self.total_reroutes,
            "lane_changes": self.total_lane_changes,
        }

    def step(self):
        """Advance the model by one step."""
        # Guards first, so every animal sees the same signal in this step
        for guard in self.guards:
            guard.step()

        # Animals move in random order (the list is a copy, arriving animals are removed)
        animals = self.animals
        self.random.shuffle(animals)
        for animal in animals:
            animal.step()

        # New animals enter every spawn_interval steps.
        # The simulation stops when no animal can be added (all corners are blocked).
        if self.steps % self.spawn_interval == 0:
            if self.spawn_animals() == 0:
                self.running = False

        self.datacollector.collect(self)
