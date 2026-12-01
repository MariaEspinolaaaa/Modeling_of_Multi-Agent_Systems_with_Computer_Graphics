# TC2008B. Sistemas Multiagentes y Gráficas Computacionales
# Runs the zoo simulation without the server or the visualization,
# and prints the performance metrics (useful for testing and for the report).
#
# Usage:
#   python simulate.py [max_steps] [seed]

import sys
from traffic_base.agent import Animal
from traffic_base.model import ZooModel


def main():
    max_steps = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 42

    model = ZooModel(4, seed=seed)

    while model.running and model.steps < max_steps:
        model.step()

        # Safety check: two animals must never share a cell
        positions = [a.cell.coordinate for a in model.agents if isinstance(a, Animal)]
        assert len(positions) == len(set(positions)), f"Collision at step {model.steps}"

        if model.steps % 100 == 0:
            print(model.get_stats())

    print("\nFinal metrics:")
    for key, value in model.get_stats().items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
