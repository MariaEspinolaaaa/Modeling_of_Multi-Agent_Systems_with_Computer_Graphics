# TC2008B. Sistemas Multiagentes y Gráficas Computacionales
# Solara visualization of the zoo model (same format as BaseProject/Backend/app.py).
#
# Run from BaseProject/TrafficBackend with:
#   solara run app.py

from traffic_base.agent import (
    Animal, Guard, Cage, CageEntrance, ZooPath, PedestrianCrossing,
)
from traffic_base.model import ZooModel
from mesa.visualization import (
    Slider,
    SolaraViz,
    SpaceRenderer,
    make_plot_component,
)
from mesa.visualization.components import AgentPortrayalStyle

SPECIES_COLORS = {
    "lion": "orange",
    "elephant": "slategray",
    "giraffe": "gold",
    "zebra": "black",
    "penguin": "royalblue",
    "monkey": "saddlebrown",
}

GUARD_COLORS = {"green": "limegreen", "yellow": "yellow", "red": "red"}


def zoo_portrayal(agent):
    if agent is None:
        return

    portrayal = AgentPortrayalStyle(
        size=60,
        marker="s",
        zorder=1,
    )

    if isinstance(agent, Animal):
        portrayal.update(
            ("color", SPECIES_COLORS.get(agent.species, "blue")),
            ("marker", "o"), ("size", 45), ("zorder", 5),
        )
    elif isinstance(agent, Guard):
        portrayal.update(
            ("color", GUARD_COLORS[agent.color]),
            ("size", 35), ("zorder", 4),
        )
    elif isinstance(agent, PedestrianCrossing):
        portrayal.update(("color", "white"), ("size", 40), ("zorder", 3))
    elif isinstance(agent, CageEntrance):
        portrayal.update(("color", SPECIES_COLORS.get(agent.species, "gray")), ("zorder", 2))
    elif isinstance(agent, Cage):
        portrayal.update(("color", "darkseagreen"))
    elif isinstance(agent, ZooPath):
        portrayal.update(("color", "lightgray"))

    return portrayal


def post_process(ax):
    ax.figure.set_size_inches(7, 7)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])


model_params = {
    "seed": {
        "type": "InputText",
        "value": 42,
        "label": "Random Seed",
    },
    "N": Slider("Animals per spawn round", 4, 1, 4),
    "spawn_interval": Slider("Spawn every N steps", 10, 1, 20),
    "guard_phase": Slider("Guard phase (steps)", 10, 4, 30),
    "num_crossings": Slider("Pedestrian crossings", 8, 0, 15),
}


# Create the model using the initial parameters from the settings
model = ZooModel(
    N=model_params["N"].value,
    seed=model_params["seed"]["value"],
    spawn_interval=model_params["spawn_interval"].value,
    guard_phase=model_params["guard_phase"].value,
    num_crossings=model_params["num_crossings"].value,
)

renderer = (
    SpaceRenderer(
        model,
        backend="matplotlib",
    )
    .setup_agents(zoo_portrayal)
)

renderer.post_process = post_process
renderer.render()

# Plots with the performance metrics collected by the model
animals_plot = make_plot_component(["Active animals", "Waiting animals"])
arrivals_plot = make_plot_component(["Spawned", "Arrived"])

page = SolaraViz(
    model,
    renderer,
    components=[animals_plot, arrivals_plot],
    model_params=model_params,
    name="Zoo Model",
)
