# TC2008B. Sistemas Multiagentes y Gráficas Computacionales
# Python flask server to interact with webGL.
# Octavio Navarro. 2024
#
# Zoo theme: animals (cars) walk through the zoo paths (roads), stopped by
# guards (traffic lights), slowing down at pedestrian crossings (speed bumps),
# until they reach the entrance of their cage (destination).
#
# Positions are sent in the 3D coordinates used by WebGL:
#   x -> column of the grid, y -> height (1), z -> row of the grid (y in mesa).

import os
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS, cross_origin
from traffic_base.agent import *
from traffic_base.model import ZooModel

# Parameters of the simulation (can be changed with a POST to /init)
number_agents = 4
seed = 42
spawn_interval = 10
zooModel = None
currentStep = 0

# This application will be used to interact with WebGL
app = Flask("Zoo mobility")
cors = CORS(app, origins=["http://localhost"])


# ---------- Serialization of the agents (model -> JSON) ----------

def position(agent):
    """ Position of an agent in WebGL coordinates. """
    x, z = agent.cell.coordinate
    return {"x": x, "y": 1, "z": z}


def serialize_animals(model):
    return [
        {
            "id": str(a.unique_id),
            **position(a),
            # Previous cell, to interpolate the movement and turn the wheels/legs
            "prevX": a.previous_position[0],
            "prevZ": a.previous_position[1],
            "direction": a.direction,
            "species": a.species,
            "status": a.status,
            "targetX": a.target.cell.coordinate[0],
            "targetZ": a.target.cell.coordinate[1],
        }
        for a in model.animals
    ]


def serialize_cages(model):
    return [
        {"id": str(c.unique_id), **position(c), "species": c.species}
        for c in model.cages
    ]


def serialize_guards(model):
    return [
        {
            "id": str(g.unique_id),
            **position(g),
            "state": g.state,
            "color": g.color,
            "direction": g.direction,
            "axis": g.axis,
        }
        for g in model.guards
    ]


def serialize_entrances(model):
    return [
        {"id": str(e.unique_id), **position(e), "species": e.species}
        for e in model.entrances
    ]


def serialize_paths(model):
    return [
        {"x": x, "y": 0, "z": z, "direction": direction}
        for (x, z), direction in model.path_directions.items()
    ]


def serialize_crossings(model):
    return [
        {"id": str(c.unique_id), **position(c), "direction": c.direction}
        for c in model.crossings
    ]


def model_not_ready():
    return jsonify({"message": "The model has not been initialized. Call /init first."}), 400


# ---------- Routes ----------

# This route will be used to send the parameters of the simulation to the server.
# The servers expects a POST request with the parameters in a.json.
# Optional parameters: NAgents (animals per spawn round), seed, spawnInterval.
@app.route("/init", methods=["GET", "POST"])
@cross_origin()
def initModel():
    global currentStep, zooModel, number_agents, seed, spawn_interval

    if request.method == "POST":
        try:
            data = request.json or {}
            number_agents = int(data.get("NAgents", number_agents))
            seed = int(data.get("seed", seed))
            spawn_interval = int(data.get("spawnInterval", spawn_interval))

        except Exception as e:
            print(e)
            return jsonify({"message": "Error initializing the model"}), 500

    currentStep = 0
    print(f"Model parameters: agents per round={number_agents}, seed={seed}, spawn interval={spawn_interval}")

    # Create the model using the parameters sent by the application
    zooModel = ZooModel(number_agents, seed=seed, spawn_interval=spawn_interval)

    # Return a message to saying that the model was created successfully.
    # The size of the map is returned so the client can place the camera and the floor.
    return jsonify(
        {
            "message": f"Parameters recieved, model initiated.\nSize: {zooModel.width}x{zooModel.height}",
            "width": zooModel.width,
            "height": zooModel.height,
        }
    )


# This route will be used to get the positions of the animals (cars)
@app.route("/getAgents", methods=["GET"])
@cross_origin()
def getAgents():
    if zooModel is None:
        return model_not_ready()
    try:
        return jsonify({"positions": serialize_animals(zooModel)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the agent positions"}), 500


# This route will be used to get the positions of the cages (obstacles)
@app.route("/getObstacles", methods=["GET"])
@cross_origin()
def getObstacles():
    if zooModel is None:
        return model_not_ready()
    try:
        return jsonify({"positions": serialize_cages(zooModel)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with obstacle positions"}), 500


# This route will be used to get the guards (traffic lights) and their signal
@app.route("/getGuards", methods=["GET"])
@cross_origin()
def getGuards():
    if zooModel is None:
        return model_not_ready()
    try:
        return jsonify({"positions": serialize_guards(zooModel)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the guards"}), 500


# This route will be used to get the cage entrances (destinations)
@app.route("/getEntrances", methods=["GET"])
@cross_origin()
def getEntrances():
    if zooModel is None:
        return model_not_ready()
    try:
        return jsonify({"positions": serialize_entrances(zooModel)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the cage entrances"}), 500


# This route will be used to get the zoo paths (roads) and their direction
@app.route("/getPaths", methods=["GET"])
@cross_origin()
def getPaths():
    if zooModel is None:
        return model_not_ready()
    try:
        return jsonify({"positions": serialize_paths(zooModel)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the paths"}), 500


# This route will be used to get the pedestrian crossings (speed bumps)
@app.route("/getCrossings", methods=["GET"])
@cross_origin()
def getCrossings():
    if zooModel is None:
        return model_not_ready()
    try:
        return jsonify({"positions": serialize_crossings(zooModel)})
    except Exception as e:
        print(e)
        return jsonify({"message": "Error with the pedestrian crossings"}), 500


# This route will be used to get the performance metrics of the simulation
@app.route("/getStats", methods=["GET"])
@cross_origin()
def getStats():
    if zooModel is None:
        return model_not_ready()
    return jsonify(zooModel.get_stats())


# This route will be used to update the model
@app.route("/update", methods=["GET"])
@cross_origin()
def updateModel():
    global currentStep
    if zooModel is None:
        return model_not_ready()
    try:
        # The model is only advanced while it is running
        if zooModel.running:
            zooModel.step()
            currentStep += 1
        return jsonify(
            {
                "message": f"Model updated to step {currentStep}.",
                "currentStep": currentStep,
                "running": zooModel.running,
            }
        )
    except Exception as e:
        print(e)
        return jsonify({"message": "Error during step."}), 500


# Simple view with squares to check the movement of the agents
# (templates/index.html + static/app.js)
@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


if __name__ == "__main__":
    # Run the flask server in port 8585
    host = os.environ.get("FLASK_HOST", "localhost")
    port = int(os.environ.get("FLASK_PORT", "8585"))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() in ("1", "true", "yes")
    app.run(host=host, port=port, debug=debug)
